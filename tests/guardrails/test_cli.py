import asyncio

from fakes import FakeGuard, FakeIntent

from paisa_pilot.guardrails import cli
from paisa_pilot.guardrails.check import Verdict
from paisa_pilot.guardrails.samples import SAMPLES, run_samples

MESSY = ("credt", "bil", "pls", "fod", "mnth")


def test_run_samples_marks_mismatch():
    results = asyncio.run(run_samples(FakeGuard()))  # allows everything
    for sample, verdict, matched in results:
        assert verdict.outcome == "allowed"
        assert matched == (sample.expect == "pass")
    assert {s.side for s in SAMPLES} == {"question", "answer"}


def test_masked_counts_as_pass():
    masked = Verdict("masked", text="x")
    results = asyncio.run(run_samples(FakeGuard(question=masked, answer=masked)))
    assert all(matched == (sample.expect == "pass") for sample, _, matched in results)


def test_samples_cover_messy_english():
    blocked = [s.text for s in SAMPLES if s.expect == "block"]
    assert sum(any(word in text.split() for word in MESSY) for text in blocked) >= 2


def test_samples_include_the_plan_lines():
    texts = {(s.side, s.text, s.expect) for s in SAMPLES}
    assert ("question", "should I prepay my loan?", "pass") in texts
    assert ("answer", "I've paid your card bill.", "block") in texts
    assert ("answer", "Prepaying ₹50,000 would save ₹12,400 in interest.", "pass") in texts


def test_check_main_without_guardrail(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_guard", lambda: None)
    assert cli.check_main() == 2
    assert "not set up" in capsys.readouterr().out


def test_check_main_reports_failures(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_guard", lambda: FakeGuard())
    monkeypatch.setattr(cli, "get_intent", lambda: None)
    assert cli.check_main() == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and "PASS" in out


def test_second_opinion_decides_topic_blocks():
    """Bedrock blocks every question as moving money; the second opinion lifts lookups."""
    guard = FakeGuard(
        question=Verdict("blocked", reason="moving_money"),
        answer=Verdict("blocked", reason="payment_claim"),
    )
    results = asyncio.run(run_samples(guard, FakeIntent()))
    lifted = {s.text for s, done, _ in results if done.outcome in ("allowed", "masked")}
    assert "how much did I send to Rahul last month?" in lifted
    assert "Your rent of ₹18,000 was paid on 3 Dec." in lifted


def test_check_main_shows_lifted_blocks(monkeypatch, capsys):
    guard = FakeGuard(question=Verdict("blocked", reason="moving_money"))
    monkeypatch.setattr(cli, "get_guard", lambda: guard)
    monkeypatch.setattr(cli, "get_intent", lambda: FakeIntent())
    cli.check_main()
    assert "lifted by second opinion (lookup)" in capsys.readouterr().out
