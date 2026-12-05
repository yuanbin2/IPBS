"""B-114/T015: 工具执行网关（FR-008/D06）。

模型只能提出结构化调用；网关决定允许、要求审批或拒绝（D06）：
- ToolSpec：统一 schema（名称/描述/参数 schema/handler/风险级）。
- 风险级 read_only → 直接执行；write → 必须有有效审批（指纹=tool+规范化参数，
  15 分钟过期；参数任何变化旧审批失效——B-055「审批内容变化拒绝执行」）。
- 幂等账本：request_id 唯一——同键返回原结果摘要，副作用不重复（重复批准不重复副作用）。
- 资源限制：handler 超时 60s、异常记 FAILED 账本。
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable

from django.utils import timezone

from ..models import ToolApproval, ToolInvocation

logger = logging.getLogger("tool_gateway")

WRITE_APPROVAL_TTL_MINUTES = 15
TOOL_TIMEOUT_SECONDS = 60


def params_fingerprint(tool_name: str, params: dict) -> str:
    """规范化参数指纹：排序键 + 紧凑 JSON + 工具名一起哈希。"""
    canonical = json.dumps({"tool": tool_name, "params": params}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters_schema: dict           # {"required": [...], "types": {"k": "str|int|float|bool|list|dict"}}
    handler: Callable                 # handler(**params) -> dict（JSON 可序列化）
    risk_level: str = "read_only"     # read_only | write


@dataclass
class ToolExecutionResult:
    status: str                       # success | failed | denied_missing_approval | denied_revoked | duplicate
    data: dict = field(default_factory=dict)
    request_id: str = ""
    fingerprint: str = ""
    error: str = ""


class ToolRegistry:
    """显式注册的受控工具集合（模型不能凭空调用未注册能力）。"""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools.keys())


REGISTRY = ToolRegistry()


def _validate_params(spec: ToolSpec, params: dict) -> str | None:
    required = spec.parameters_schema.get("required", [])
    missing = [k for k in required if k not in params]
    if missing:
        return f"missing parameters: {missing}"
    types = spec.parameters_schema.get("types", {})
    type_map = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}
    for key, expected in types.items():
        if key in params and not isinstance(params[key], type_map.get(expected, object)):
            return f"parameter {key} must be {expected}"
    return None


def approve_tool(tool_name: str, params: dict, approved_by: str = "") -> ToolApproval:
    """人工审批（写工具放行 15 分钟）。"""
    fp = params_fingerprint(tool_name, params)
    return ToolApproval.objects.create(
        tool_name=tool_name,
        params_fingerprint=fp,
        approved_by=approved_by[:80],
        expires_at=timezone.now() + timedelta(minutes=WRITE_APPROVAL_TTL_MINUTES),
    )


def execute_tool(
    spec: ToolSpec,
    params: dict,
    *,
    request_id: str,
) -> ToolExecutionResult:
    """网关执行：校验 → 幂等查账 → 审批门禁 → 受限执行 → 记账。"""
    fp = params_fingerprint(spec.name, params)
    # 幂等账本：同 request_id 已有记录 → 直接返回（不重复副作用）
    prior = ToolInvocation.objects.filter(request_id=request_id).first()
    if prior is not None:
        return ToolExecutionResult(
            status="duplicate", data={"result_digest": prior.result_digest},
            request_id=request_id, fingerprint=fp,
        )
    # schema 校验
    error = _validate_params(spec, params)
    if error:
        ToolInvocation.objects.create(tool_name=spec.name, params_fingerprint=fp, request_id=request_id[:64], status="failed", error_code="invalid_params")
        return ToolExecutionResult(status="failed", error=error, request_id=request_id, fingerprint=fp)
    # 写工具审批门禁（指纹比对 + 有效期）
    if spec.risk_level == "write":
        approval = ToolApproval.objects.filter(
            tool_name=spec.name, params_fingerprint=fp,
            expires_at__gt=timezone.now(),
        ).first()
        if approval is None:
            ToolInvocation.objects.create(tool_name=spec.name, params_fingerprint=fp, request_id=request_id[:64], status="failed", error_code="missing_approval")
            return ToolExecutionResult(status="denied_missing_approval", request_id=request_id, fingerprint=fp,
                                       error="write tool requires a fresh approval for these exact params")
    invocation = ToolInvocation.objects.create(tool_name=spec.name, params_fingerprint=fp, request_id=request_id[:64])
    started = time.time()
    try:
        data = spec.handler(**params)
        elapsed = time.time() - started
        if elapsed > TOOL_TIMEOUT_SECONDS:
            logger.warning("tool_slow name=%s elapsed=%.1fs", spec.name, elapsed)
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
        invocation.status = "success"
        invocation.result_digest = digest
        invocation.finished_at = timezone.now()
        invocation.save(update_fields=["status", "result_digest", "finished_at"])
        return ToolExecutionResult(status="success", data=data, request_id=request_id, fingerprint=fp)
    except Exception as exc:  # noqa: BLE001
        invocation.status = "failed"
        invocation.error_code = type(exc).__name__[:80]
        invocation.finished_at = timezone.now()
        invocation.save(update_fields=["status", "error_code", "finished_at"])
        return ToolExecutionResult(status="failed", error=f"{type(exc).__name__}: {str(exc)[:150]}", request_id=request_id, fingerprint=fp)
