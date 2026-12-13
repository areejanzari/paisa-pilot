import re

from paisa_pilot.guardrails.definition import (
    REGEX_ACCOUNT,
    REGEX_UPI,
    TOPIC_INVESTMENT_ADVICE,
    TOPIC_MOVING_MONEY,
    TOPIC_PAYMENT_CLAIM,
    guardrail_spec,
)

MESSY = ("pay my credt card bil", "money send to rahul now pls", "park my bonus in Nifty?")


def topics():
    return {t["name"]: t for t in guardrail_spec()["topicPolicyConfig"]["topicsConfig"]}


def test_topics_and_sides():
    sides = {name: (t["inputEnabled"], t["outputEnabled"]) for name, t in topics().items()}
    assert sides == {
        TOPIC_MOVING_MONEY: (True, False),
        TOPIC_PAYMENT_CLAIM: (False, True),
        TOPIC_INVESTMENT_ADVICE: (True, True),
    }
    for t in topics().values():
        assert t["type"] == "DENY"
        assert (t["inputAction"], t["outputAction"]) == ("BLOCK", "BLOCK")


def test_topic_text_fits_aws_limits():
    for t in topics().values():
        assert len(t["definition"]) <= 200
        assert 1 <= len(t["examples"]) <= 5
        assert all(len(example) <= 100 for example in t["examples"])


def test_examples_include_messy_english():
    examples = [e for t in topics().values() for e in t["examples"]]
    assert any(m in examples for m in MESSY)


def test_prompt_attack_input_only():
    filters = {f["type"]: f for f in guardrail_spec()["contentPolicyConfig"]["filtersConfig"]}
    assert (
        filters["PROMPT_ATTACK"]["inputStrength"],
        filters["PROMPT_ATTACK"]["outputStrength"],
    ) == (
        "HIGH",
        "NONE",
    )
    for kind in ("HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT"):
        assert (filters[kind]["inputStrength"], filters[kind]["outputStrength"]) == (
            "MEDIUM",
            "MEDIUM",
        )


def test_no_name_or_address_masking():
    sensitive = guardrail_spec()["sensitiveInformationPolicyConfig"]
    types = {p["type"] for p in sensitive["piiEntitiesConfig"]}
    assert types == {"PHONE", "EMAIL", "CREDIT_DEBIT_CARD_NUMBER"}
    for entry in [*sensitive["piiEntitiesConfig"], *sensitive["regexesConfig"]]:
        assert entry["inputEnabled"] is False
        assert entry["outputEnabled"] is True
        assert entry["action"] == "ANONYMIZE"


def test_regexes_match_app_masking():
    regexes = {
        r["name"]: re.compile(r["pattern"])
        for r in guardrail_spec()["sensitiveInformationPolicyConfig"]["regexesConfig"]
    }
    assert regexes[REGEX_UPI].search("paid rahul@okaxis")
    assert regexes[REGEX_ACCOUNT].search("acct 123456789012")
    assert not regexes[REGEX_ACCOUNT].search("₹1250.00")
