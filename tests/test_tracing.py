import sys
from types import SimpleNamespace

from pydantic import SecretStr

from paisa_pilot.tracing import NO_TRACE, NO_TRACER, LangfuseTracer, mask_hook, tracer_from_settings


class RaisingClient:
    """A Langfuse client that fails at everything."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise RuntimeError(f"langfuse down: {name}")

        return fail


class Untouchable:
    def __getattr__(self, name):
        raise AssertionError("langfuse must not be used without keys")


def test_mask_hook_hides_identifiers_keeps_money():
    data = {
        "messages": ["Paid ₹1,250 to Swiggy, call 9876543210, upi rahul@okaxis, acct 123456789012"]
    }
    text = mask_hook(data=data)["messages"][0]
    for raw in ("9876543210", "rahul@okaxis", "123456789012"):
        assert raw not in text
    assert "₹1,250" in text and "Swiggy" in text
    assert "XXXXXX3210" in text and "ra***@okaxis" in text


def test_no_keys_means_no_tracer(monkeypatch):
    monkeypatch.setitem(sys.modules, "langfuse", Untouchable())
    settings = SimpleNamespace(
        langfuse_public_key=None, langfuse_secret_key=None, langfuse_host="https://x"
    )
    assert tracer_from_settings(settings) is NO_TRACER
    half = SimpleNamespace(
        langfuse_public_key="pk", langfuse_secret_key=None, langfuse_host="https://x"
    )
    assert tracer_from_settings(half) is NO_TRACER
    other_half = SimpleNamespace(
        langfuse_public_key=None, langfuse_secret_key=SecretStr("sk"), langfuse_host="https://x"
    )
    assert tracer_from_settings(other_half) is NO_TRACER


def test_langfuse_errors_never_raise():
    tracer = LangfuseTracer(RaisingClient())
    trace = tracer.start("how much on food?", "user-1", ["real", "guardrail:off"])
    trace.event("guardrail", {"side": "question", "outcome": "allowed"})
    trace.finish("₹1,700", "checked", 1, 10, 5)
    trace.finish("", "error", 0, 0, 0, error="TimeoutError")
    tracer.flush()
    assert trace.callbacks == []


def test_no_trace_does_nothing():
    assert NO_TRACE.callbacks == []
    assert NO_TRACE.event("x", {}) is None
    assert NO_TRACE.finish("a", "checked", 1, 0, 0) is None
    assert NO_TRACER.start("q", "u", []) is NO_TRACE
    assert NO_TRACER.flush() is None


def test_langfuse_that_cannot_start_means_no_tracer(monkeypatch):
    class Broken:
        def Langfuse(self, **kwargs):  # noqa: N802
            raise ValueError("bad LANGFUSE_SAMPLE_RATE")

    monkeypatch.setitem(sys.modules, "langfuse", Broken())
    settings = SimpleNamespace(
        langfuse_public_key="pk", langfuse_secret_key=SecretStr("sk"), langfuse_host="https://x"
    )
    assert tracer_from_settings(settings) is NO_TRACER


def test_langfuse_gets_the_host_as_base_url(monkeypatch):
    made = {}

    class Recording:
        def Langfuse(self, **kwargs):  # noqa: N802
            made.update(kwargs)
            return object()

    monkeypatch.setitem(sys.modules, "langfuse", Recording())
    settings = SimpleNamespace(
        langfuse_public_key="pk",
        langfuse_secret_key=SecretStr("sk"),
        langfuse_host="https://jp.cloud.langfuse.com",
    )
    tracer_from_settings(settings)
    assert made["base_url"] == "https://jp.cloud.langfuse.com"
    assert "host" not in made
