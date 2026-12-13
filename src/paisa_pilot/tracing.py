import logging
from contextlib import AbstractContextManager
from functools import lru_cache
from typing import Any, Protocol

from paisa_pilot.mcp.masking import mask_value

log = logging.getLogger(__name__)


class QuestionTrace(Protocol):
    callbacks: list[Any]

    def event(self, name: str, data: dict[str, Any]) -> None: ...

    def finish(
        self,
        answer: str,
        status: str,
        attempts: int,
        input_tokens: int,
        output_tokens: int,
        error: str | None = None,
    ) -> None: ...


class Tracer(Protocol):
    def start(self, question: str, user_id: str, tags: list[str]) -> QuestionTrace: ...

    def flush(self) -> None: ...


class _NoTrace:
    def __init__(self) -> None:
        self.callbacks: list[Any] = []

    def event(self, name: str, data: dict[str, Any]) -> None:
        return None

    def finish(
        self,
        answer: str,
        status: str,
        attempts: int,
        input_tokens: int,
        output_tokens: int,
        error: str | None = None,
    ) -> None:
        return None


class _NoTracer:
    def start(self, question: str, user_id: str, tags: list[str]) -> QuestionTrace:
        return NO_TRACE

    def flush(self) -> None:
        return None


NO_TRACE: QuestionTrace = _NoTrace()
NO_TRACER: Tracer = _NoTracer()


def mask_hook(data: Any = None, **kwargs: Any) -> Any:
    """Langfuse's mask function: hide identifiers in everything it sends."""
    return mask_value(data)


class _LangfuseTrace:
    def __init__(
        self, root: Any, contexts: list[AbstractContextManager[Any]], callbacks: list[Any]
    ):
        self.root = root
        self.contexts = contexts
        self.callbacks = callbacks
        self.finished = False

    def event(self, name: str, data: dict[str, Any]) -> None:
        try:
            self.root.create_event(name=name, metadata=data)
        except Exception:
            log.warning("tracing: could not record event %s", name, exc_info=True)

    def finish(
        self,
        answer: str,
        status: str,
        attempts: int,
        input_tokens: int,
        output_tokens: int,
        error: str | None = None,
    ) -> None:
        if self.finished:
            return
        self.finished = True
        try:
            self.root.update(
                output=answer,
                level="ERROR" if error else "DEFAULT",
                status_message=error,
                metadata={
                    "status": status,
                    "attempts": attempts,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
            )
        except Exception:
            log.warning("tracing: could not finish the trace", exc_info=True)
        for context in self.contexts:
            try:
                context.__exit__(None, None, None)
            except Exception:
                log.warning("tracing: could not close the trace", exc_info=True)


class LangfuseTracer:
    def __init__(self, client: Any) -> None:
        self.client = client

    def start(self, question: str, user_id: str, tags: list[str]) -> QuestionTrace:
        contexts: list[AbstractContextManager[Any]] = []
        try:
            from langfuse import propagate_attributes
            from langfuse.langchain import CallbackHandler

            root_context = self.client.start_as_current_observation(
                name="chat", as_type="agent", input=question
            )
            root = root_context.__enter__()
            contexts.append(root_context)
            attributes = propagate_attributes(user_id=user_id, tags=tags, trace_name="chat")
            attributes.__enter__()
            contexts.insert(0, attributes)
            return _LangfuseTrace(root, contexts, [CallbackHandler()])
        except Exception:
            log.warning("tracing: could not start a trace", exc_info=True)
            for context in contexts:
                try:
                    context.__exit__(None, None, None)
                except Exception:
                    pass
            return _NoTrace()

    def flush(self) -> None:
        try:
            self.client.flush()
        except Exception:
            log.warning("tracing: could not flush", exc_info=True)


def tracer_from_settings(settings: Any) -> Tracer:
    if not settings.langfuse_public_key or settings.langfuse_secret_key is None:
        return NO_TRACER
    try:
        from langfuse import Langfuse

        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            base_url=settings.langfuse_host,
            mask=mask_hook,
        )
    except Exception:
        log.warning("tracing: Langfuse could not start, so chats are not traced", exc_info=True)
        return NO_TRACER
    return LangfuseTracer(client)


@lru_cache
def get_tracer() -> Tracer:
    from paisa_pilot.config import get_settings

    return tracer_from_settings(get_settings())


def flush_tracer() -> None:
    """Send what is queued, if tracing was ever started. Never raises."""
    if get_tracer.cache_info().currsize == 0:
        return
    try:
        get_tracer().flush()
    except Exception:
        log.warning("tracing: could not flush", exc_info=True)
