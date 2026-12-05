"""B-102/T011: 统一 LLM 网关——有界重试、熔断与备用模型切换（FR-006）。

设计要点（对齐 design.md D05 与 spec FR-006）：
- 重试只针对可重试错误（429/5xx/超时/连接错误），参数类 4xx 不重试、不换模型。
- 指数退避 1s→3s，单个模型最多 3 次尝试（有界，绝不无限重试）。
- 熔断器（进程级）：单模型连续 5 次失败 → open 60 秒冷却，half-open 放行一次探测。
- 备用模型：主模型熔断/最终失败时按 OPENAI_FALLBACK_MODELS 顺序切换（重建实例）。
- 全部重试/切换/熔断事件打日志，供 FR-013 可观测链路聚合。
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field

logger = logging.getLogger("llm_gateway")

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS_PER_MODEL = 3
BACKOFF_SECONDS = (1.0, 3.0)


def classify_retryable(exc: Exception) -> bool:
    """区分可重试错误与永久错误（FR-006：参数类 4xx 不重试）。"""
    status = getattr(exc, "status_code", None)
    if status is None:
        code = getattr(exc, "code", None)
        if isinstance(code, int):
            status = code
    if isinstance(status, int):
        if status in RETRYABLE_STATUS:
            return True
        if 400 <= status < 500:
            return False  # 参数/鉴权类错误：重试无意义
    name = type(exc).__name__.lower()
    if "timeout" in name or "connection" in name or "apiconnection" in name:
        return True
    message = str(exc).lower()
    if re.search(r"\b(429|500|502|503|504)\b", message):
        return True
    return "rate limit" in message or "timeout" in message or "temporarily" in message


@dataclass
class CircuitBreaker:
    """单模型熔断器：连续失败 threshold 次 → open cooldown 秒。"""

    threshold: int = 5
    cooldown: float = 60.0
    consecutive_failures: int = 0
    opened_at: float = 0.0
    _half_open_probe: bool = field(default=False, repr=False)

    def allow(self) -> bool:
        if self.consecutive_failures < self.threshold:
            return True
        elapsed = time.monotonic() - self.opened_at
        if elapsed >= self.cooldown:
            if not self._half_open_probe:
                self._half_open_probe = True
                logger.info("llm_circuit_half_open probing after %.0fs", elapsed)
                return True
            return False  # 探测请求尚未返回期间继续拒绝
        return False

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.opened_at = 0.0
        self._half_open_probe = False

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        self._half_open_probe = False
        if self.consecutive_failures == self.threshold:
            self.opened_at = time.monotonic()
            logger.warning("llm_circuit_opened failures=%s cooldown=%.0fs", self.consecutive_failures, self.cooldown)


class ModelCircuitRegistry:
    """进程级熔断器注册表（per model name）。"""

    def __init__(self) -> None:
        self._breakers: dict[str, CircuitBreaker] = {}

    def get(self, model: str) -> CircuitBreaker:
        if model not in self._breakers:
            self._breakers[model] = CircuitBreaker()
        return self._breakers[model]


_BREAKERS = ModelCircuitRegistry()


def configured_models(primary: str | None = None) -> list[str]:
    """主模型 + 备用模型列表（OPENAI_FALLBACK_MODELS 逗号分隔，去重保序）。"""
    primary_model = primary or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    raw = os.getenv("OPENAI_FALLBACK_MODELS", "")
    fallbacks = [item.strip() for item in raw.split(",") if item.strip() and item.strip() != primary_model]
    return [primary_model, *fallbacks]


def invoke_with_gateway(
    prompt,
    variables: dict,
    *,
    build_llm,
    purpose: str = "llm-call",
    primary_model: str | None = None,
    sleep=time.sleep,
    budget_workspace: str | None = None,
    estimated_tokens: int = 2000,
    request_id: str = "",
):
    """经网关执行 (prompt | llm).invoke(variables)。

    - build_llm(model: str)：按模型名重建 ChatOpenAI（主/备同一构造逻辑）。
    - 主模型重试耗尽或熔断 → 依次切备用模型。
    - 全部失败抛 LLMGatewayError（调用方已有本地降级路径时捕获它）。
    """
    last_error: Exception | None = None
    reservation = None
    if budget_workspace:
        try:
            from .budget import reserve_budget

            reservation = reserve_budget(
                budget_workspace, purpose, estimated_tokens,
                model_name=primary_model or "", request_id=request_id,
            )
            if reservation is None:
                raise LLMGatewayError(f"budget denied for workspace={budget_workspace} purpose={purpose}")
        except ImportError:
            reservation = None
    for model_name in configured_models(primary_model):
        breaker = _BREAKERS.get(model_name)
        if not breaker.allow():
            logger.warning("llm_gateway_model_skipped model=%s purpose=%s reason=circuit_open", model_name, purpose)
            continue
        for attempt in range(1, MAX_ATTEMPTS_PER_MODEL + 1):
            try:
                llm = build_llm(model_name)
                if llm is None:
                    raise RuntimeError("llm credentials not configured")
                message = (prompt | llm).invoke(variables)
                breaker.record_success()
                if attempt > 1:
                    logger.info("llm_gateway_retry_success model=%s purpose=%s attempt=%s", model_name, purpose, attempt)
                if reservation is not None:
                    try:
                        from .budget import settle_budget

                        usage = getattr(message, "usage_metadata", None) or {}
                        actual = int(usage.get("total_tokens") or 0) or estimated_tokens
                        settle_budget(reservation, actual)
                    except ImportError:
                        pass
                return message
            except Exception as exc:  # noqa: BLE001 统一分类
                last_error = exc
                try:
                    from .secrets import sanitize_text

                    exc = type(exc)(sanitize_text(str(exc)))  # B-110: 错误消息密钥脱敏兜底
                except Exception:
                    pass
                if not classify_retryable(exc):
                    breaker.record_failure()
                    logger.warning(
                        "llm_gateway_permanent_error model=%s purpose=%s error=%s:%s",
                        model_name, purpose, type(exc).__name__, str(exc)[:120],
                    )
                    break  # 永久错误：不重试本模型，直接换下一模型
                breaker.record_failure()
                if attempt < MAX_ATTEMPTS_PER_MODEL:
                    delay = BACKOFF_SECONDS[min(attempt - 1, len(BACKOFF_SECONDS) - 1)]
                    logger.warning(
                        "llm_gateway_retry model=%s purpose=%s attempt=%s/%s backoff=%.1fs error=%s",
                        model_name, purpose, attempt, MAX_ATTEMPTS_PER_MODEL, delay, type(exc).__name__,
                    )
                    sleep(delay)
        # 该模型耗尽 → 换下一备用模型
        logger.warning("llm_gateway_model_exhausted model=%s purpose=%s", model_name, purpose)
    if reservation is not None:
        try:
            from .budget import release_budget

            release_budget(reservation)
        except ImportError:
            pass
    raise LLMGatewayError(f"all models failed for purpose={purpose}: {last_error}")


class LLMGatewayError(RuntimeError):
    """全部模型（含备用）失败的终态错误——调用方走本地降级路径。"""
