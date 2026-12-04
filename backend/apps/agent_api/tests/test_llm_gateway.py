"""B-102/T011: LLM 网关确定性测试（mock，无真实调用）。"""

from agent import llm_gateway
from agent.llm_gateway import (
    CircuitBreaker,
    LLMGatewayError,
    classify_retryable,
    invoke_with_gateway,
)


class FakeMessage:
    def __init__(self, content="ok"):
        self.content = content


class FakeChain:
    """(prompt | llm).invoke 的替身：按预设脚本抛错/返回。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def invoke(self, variables):
        self.calls += 1
        item = self.script.pop(0) if self.script else None
        if isinstance(item, Exception):
            raise item
        return FakeMessage(item or "ok")


class FakePrompt:
    def __or__(self, llm):
        return llm  # FakeChain 直接当链用


def make_build_llm(log):
    def build(model):
        log.append(("build", model))
        return FakeLLMHolder(model)
    return build


class FakeLLMHolder:
    """让 (prompt | llm) 语义成立：__or__ 返回按模型注册的 chain。"""

    chains = {}

    def __init__(self, model):
        self.model = model

    def invoke(self, variables):
        return FakeLLMHolder.chains[self.model].invoke(variables)


def reset_registry():
    llm_gateway._BREAKERS = llm_gateway.ModelCircuitRegistry()


def test_classify_retryable():
    assert classify_retryable(Exception("HTTP 429 rate limit"))
    assert classify_retryable(Exception("APITimeoutError"))
    assert not classify_retryable(Exception("400 invalid api key"))
    assert not classify_retryable(Exception("401 unauthorized"))


def test_retry_then_success():
    reset_registry()
    sleeps = []
    FakeLLMHolder.chains["m1"] = FakeChain([Exception("HTTP 429"), Exception("HTTP 429"), "answered"])
    log = []
    message = invoke_with_gateway(
        FakePrompt(), {"q": 1},
        build_llm=make_build_llm(log),
        purpose="test", primary_model="m1",
        sleep=lambda s: sleeps.append(s),
    )
    assert message.content == "answered"
    assert len(sleeps) == 2  # 两次失败各退避一次


def test_permanent_error_switches_model():
    reset_registry()
    FakeLLMHolder.chains["m1"] = FakeChain([Exception("400 bad parameter")])
    FakeLLMHolder.chains["m2"] = FakeChain(["fallback-answer"])
    log = []
    import os
    os.environ["OPENAI_FALLBACK_MODELS"] = "m2"
    try:
        message = invoke_with_gateway(
            FakePrompt(), {},
            build_llm=make_build_llm(log), purpose="test", primary_model="m1",
            sleep=lambda s: None,
        )
        assert message.content == "fallback-answer"
        assert ("build", "m2") in log  # 确实切换到了备用模型
    finally:
        os.environ.pop("OPENAI_FALLBACK_MODELS", None)


def test_circuit_breaker_skips_model():
    reset_registry()
    breaker = llm_gateway._BREAKERS.get("bad-model")
    for _ in range(5):
        breaker.record_failure()
    FakeLLMHolder.chains["bad-model"] = FakeChain(["should-not-run"])
    FakeLLMHolder.chains["m2"] = FakeChain(["via-fallback"])
    import os
    os.environ["OPENAI_FALLBACK_MODELS"] = "m2"
    try:
        message = invoke_with_gateway(
            FakePrompt(), {}, build_llm=make_build_llm([]), purpose="test",
            primary_model="bad-model", sleep=lambda s: None,
        )
        assert message.content == "via-fallback"
        assert FakeLLMHolder.chains["bad-model"].calls == 0  # 熔断中根本没调用
    finally:
        os.environ.pop("OPENAI_FALLBACK_MODELS", None)


def test_all_models_fail_raises():
    reset_registry()
    FakeLLMHolder.chains["m1"] = FakeChain([Exception("HTTP 500")] * 3)
    FakeLLMHolder.chains["m2"] = FakeChain([Exception("HTTP 500")] * 3)
    import os
    os.environ["OPENAI_FALLBACK_MODELS"] = "m2"
    try:
        invoke_with_gateway(
            FakePrompt(), {}, build_llm=make_build_llm([]), purpose="test",
            primary_model="m1", sleep=lambda s: None,
        )
        raise AssertionError("should raise")
    except LLMGatewayError:
        pass
    finally:
        os.environ.pop("OPENAI_FALLBACK_MODELS", None)


if __name__ == "__main__":
    test_classify_retryable()
    test_retry_then_success()
    test_permanent_error_switches_model()
    test_circuit_breaker_skips_model()
    test_all_models_fail_raises()
    print("ALL GATEWAY TESTS PASSED")
