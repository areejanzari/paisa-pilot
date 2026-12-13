"""Stand-ins for the guardrail and the tracer. Nothing here calls AWS or Langfuse."""

from typing import Any

from paisa_pilot.guardrails.check import Verdict

ALLOWED = Verdict("allowed")


class FakeGuard:
    """Gives a fixed verdict per side and records every text it was asked about."""

    def __init__(self, question: Verdict = ALLOWED, answer: Verdict = ALLOWED) -> None:
        self.verdicts = {"question": question, "answer": answer}
        self.seen: list[tuple[str, str]] = []

    def check(self, text: str, side: str) -> Verdict:
        self.seen.append((side, text))
        return self.verdicts[side]


class RecordingTrace:
    def __init__(self) -> None:
        self.callbacks: list[Any] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.finished: list[dict[str, Any]] = []

    def event(self, name: str, data: dict[str, Any]) -> None:
        self.events.append((name, data))

    def finish(self, answer, status, attempts, input_tokens, output_tokens, error=None) -> None:
        self.finished.append(
            {
                "answer": answer,
                "status": status,
                "attempts": attempts,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "error": error,
            }
        )


class RecordingTracer:
    def __init__(self) -> None:
        self.started: list[dict[str, Any]] = []
        self.traces: list[RecordingTrace] = []

    def start(self, question: str, user_id: str, tags: list[str]) -> RecordingTrace:
        self.started.append({"question": question, "user_id": user_id, "tags": tags})
        trace = RecordingTrace()
        self.traces.append(trace)
        return trace

    def flush(self) -> None:
        return None


class FakeIntent:
    """A second opinion with a fixed label per side; records what it was asked."""

    def __init__(self, question="lookup", answer="report", tokens=(300, 10), error=None):
        self.labels = {"question": question, "answer": answer}
        self.tokens = tokens
        self.error = error
        self.seen: list[tuple[str, str]] = []

    async def check(self, text: str, side: str):
        from paisa_pilot.guardrails.intent import ALLOWED_LABEL, IntentResult

        self.seen.append((side, text))
        if self.error:
            return IntentResult("error", False, error=self.error)
        label = self.labels[side]
        return IntentResult(label, label == ALLOWED_LABEL[side], *self.tokens)
