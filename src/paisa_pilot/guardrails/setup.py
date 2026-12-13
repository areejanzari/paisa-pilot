from dataclasses import dataclass
from typing import Any

from paisa_pilot.guardrails.definition import GUARDRAIL_NAME, guardrail_spec


@dataclass(frozen=True)
class Published:
    guardrail_id: str
    version: str
    created: bool


def _find(client: Any) -> str | None:
    token = None
    while True:
        reply = client.list_guardrails(**({"nextToken": token} if token else {}))
        for guardrail in reply.get("guardrails", []):
            if guardrail["name"] == GUARDRAIL_NAME:
                return guardrail["id"]
        token = reply.get("nextToken")
        if not token:
            return None


def apply_definition(client: Any) -> Published:
    """Make the guardrail in AWS match definition.py, then publish it as a new version."""
    found = _find(client)
    if found is None:
        guardrail_id = client.create_guardrail(**guardrail_spec())["guardrailId"]
    else:
        guardrail_id = client.update_guardrail(guardrailIdentifier=found, **guardrail_spec())[
            "guardrailId"
        ]
    version = client.create_guardrail_version(guardrailIdentifier=guardrail_id)["version"]
    return Published(guardrail_id, version, created=found is None)
