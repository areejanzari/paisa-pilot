from botocore.exceptions import ClientError

from paisa_pilot.guardrails import cli
from paisa_pilot.guardrails.definition import GUARDRAIL_NAME, guardrail_spec
from paisa_pilot.guardrails.setup import Published, apply_definition


class FakeBedrock:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def list_guardrails(self, **kwargs):
        self.calls.append(("list", kwargs))
        index = int(kwargs.get("nextToken", 0))
        reply = {"guardrails": self.pages[index]}
        if index + 1 < len(self.pages):
            reply["nextToken"] = str(index + 1)
        return reply

    def create_guardrail(self, **kwargs):
        self.calls.append(("create", kwargs))
        return {"guardrailId": "gr-1", "version": "DRAFT"}

    def update_guardrail(self, **kwargs):
        self.calls.append(("update", kwargs))
        return {"guardrailId": kwargs["guardrailIdentifier"], "version": "DRAFT"}

    def create_guardrail_version(self, **kwargs):
        self.calls.append(("version", kwargs))
        return {"guardrailId": kwargs["guardrailIdentifier"], "version": "1"}


def test_creates_when_missing():
    client = FakeBedrock([[]])
    assert apply_definition(client) == Published("gr-1", "1", created=True)
    assert [c[0] for c in client.calls] == ["list", "create", "version"]
    assert client.calls[1][1] == guardrail_spec()


def test_updates_when_present():
    other = {"id": "gr-x", "name": "something-else"}
    ours = {"id": "gr-7", "name": GUARDRAIL_NAME}
    client = FakeBedrock([[other], [ours]])
    assert apply_definition(client) == Published("gr-7", "1", created=False)
    kinds = [c[0] for c in client.calls]
    assert "create" not in kinds and "update" in kinds
    update = next(c[1] for c in client.calls if c[0] == "update")
    assert update == {"guardrailIdentifier": "gr-7", **guardrail_spec()}


def test_setup_main_explains_access_denied(monkeypatch, capsys):
    class Denied:
        def list_guardrails(self, **kwargs):
            raise ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "no"}}, "ListGuardrails"
            )

    monkeypatch.setattr(cli, "get_settings", lambda: object())
    monkeypatch.setattr(cli, "aws_client", lambda service, settings: Denied())
    assert cli.setup_main() == 2
    assert "can't create guardrails" in capsys.readouterr().out


def test_setup_main_prints_env_lines(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: object())
    monkeypatch.setattr(cli, "aws_client", lambda service, settings: FakeBedrock([[]]))
    assert cli.setup_main() == 0
    out = capsys.readouterr().out
    assert "BEDROCK_GUARDRAIL_ID=gr-1" in out and "BEDROCK_GUARDRAIL_VERSION=1" in out
