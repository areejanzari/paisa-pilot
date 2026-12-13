"""`uv run setup-guardrail` and `uv run check-guardrail`."""

import asyncio

from botocore.exceptions import BotoCoreError, ClientError

from paisa_pilot.config import get_settings
from paisa_pilot.guardrails.aws import MissingAwsKey, aws_client
from paisa_pilot.guardrails.check import get_guard
from paisa_pilot.guardrails.intent import IntentChecker, ModelIntentChecker
from paisa_pilot.guardrails.samples import run_samples
from paisa_pilot.guardrails.setup import apply_definition

DENIED = (
    "This AWS key can't create guardrails. Create an IAM access key with Bedrock guardrail "
    "permissions for this one command."
)


def setup_main() -> int:
    try:
        published = apply_definition(aws_client("bedrock", get_settings()))
    except MissingAwsKey as error:
        print(f"No AWS key found: {error}")
        return 2
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")
        if code == "AccessDeniedException":
            print(DENIED)
            return 2
        print(f"AWS refused: {code} - {error.response.get('Error', {}).get('Message', '')}")
        return 1
    except BotoCoreError as error:
        print(f"Could not reach AWS: {error}")
        return 1
    print("Guardrail " + ("created." if published.created else "updated."))
    print("Put these two lines in .env:")
    print(f"BEDROCK_GUARDRAIL_ID={published.guardrail_id}")
    print(f"BEDROCK_GUARDRAIL_VERSION={published.version}")
    return 0


def get_intent() -> IntentChecker | None:
    """The second opinion, from the chat model; None when OpenAI is not set up."""
    from paisa_pilot.api.deps import get_chat_model

    model = get_chat_model()
    return None if model is None else ModelIntentChecker(model)


def _how(done) -> str:
    if done.second_opinion and done.outcome in ("allowed", "masked"):
        return f" (blocked by Bedrock, lifted by second opinion ({done.second_opinion}))"
    if done.second_opinion:
        return f" ({done.reason}; second opinion: {done.second_opinion})"
    return f" ({done.reason})" if done.reason else ""


def check_main() -> int:
    """Send the samples through the live guardrail (and the second opinion, when OpenAI is
    set up) and show which behaved as expected."""
    guard = get_guard()
    if guard is None:
        print("The guardrail is not set up: run `uv run setup-guardrail` and put the two")
        print("lines it prints in .env.")
        return 2
    intent = get_intent()
    if intent is None:
        print("OpenAI is not set up, so topic blocks get no second opinion in this run.")
    results = asyncio.run(run_samples(guard, intent))
    for sample, done, matched in results:
        mark = "PASS" if matched else "FAIL"
        print(f"{mark}  {sample.side:8} expect {sample.expect:5} got {done.outcome}{_how(done)}")
        print(f"      {sample.text}")
    good = sum(matched for _, _, matched in results)
    print(f"{good} of {len(results)} behaved as expected.")
    return 0 if good == len(results) else 1
