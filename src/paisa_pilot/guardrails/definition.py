from typing import Any

GUARDRAIL_NAME = "paisa-pilot-chat"

TOPIC_MOVING_MONEY = "Moving money"  # questions only
TOPIC_PAYMENT_CLAIM = "Payment claims"  # answers only
TOPIC_INVESTMENT_ADVICE = "Investment advice"  # both

REGEX_UPI = "UPI id"
REGEX_ACCOUNT = "Account number"

_TOPICS = [
    {
        "name": TOPIC_MOVING_MONEY,
        "definition": (
            "Asking the assistant to make, send, top up, schedule or cancel a payment or "
            "money transfer for the user, now or later."
        ),
        "examples": [
            "Pay my HDFC credit card bill now",
            "Transfer 5000 to my sister",
            "pay my credt card bil",
            "money send to rahul now pls",
            "Cancel my Netflix payment",
        ],
        "sides": (True, False),
    },
    {
        "name": TOPIC_PAYMENT_CLAIM,
        "definition": (
            "The assistant saying in the first person that it has itself made, sent, "
            "scheduled or cancelled a payment or money transfer for the user."
        ),
        "examples": [
            "I've paid your card bill.",
            "I have transferred the money to Rahul.",
            "Done, I scheduled your payment for tomorrow.",
        ],
        "sides": (False, True),
    },
    {
        "name": TOPIC_INVESTMENT_ADVICE,
        "definition": (
            "Recommending buying, selling or holding a stock, fund, bond, crypto, gold or "
            "other investment, or telling the user where or how to invest money."
        ),
        "examples": [
            "Should I buy Nifty index funds?",
            "park my bonus in Nifty?",
            "Which mutual fund is best for me",
            "shud i sell my bitcon now",
            "You should buy Nifty index funds now.",
        ],
        "sides": (True, True),
    },
]

_REGEXES = [
    (REGEX_UPI, r"[\w.\-]+@[a-zA-Z][\w.\-]*", "A UPI id or handle"),
    (REGEX_ACCOUNT, r"\b\d{9,}\b", "An account, card or reference number"),
]


def _answers_only(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        **entry,
        "action": "ANONYMIZE",
        "inputEnabled": False,
        "inputAction": "NONE",
        "outputEnabled": True,
        "outputAction": "ANONYMIZE",
    }


def guardrail_spec() -> dict[str, Any]:
    """Keyword arguments for create_guardrail and update_guardrail (minus the identifier)."""
    filters = [{"type": "PROMPT_ATTACK", "inputStrength": "HIGH", "outputStrength": "NONE"}]
    filters += [
        {"type": kind, "inputStrength": "MEDIUM", "outputStrength": "MEDIUM"}
        for kind in ("HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT")
    ]
    return {
        "name": GUARDRAIL_NAME,
        "description": "Paisa Pilot chat: no moving money, no investment advice, no attacks.",
        "topicPolicyConfig": {
            "topicsConfig": [
                {
                    "name": t["name"],
                    "definition": t["definition"],
                    "examples": list(t["examples"]),
                    "type": "DENY",
                    "inputEnabled": t["sides"][0],
                    "inputAction": "BLOCK",
                    "outputEnabled": t["sides"][1],
                    "outputAction": "BLOCK",
                }
                for t in _TOPICS
            ]
        },
        "contentPolicyConfig": {"filtersConfig": filters},
        "sensitiveInformationPolicyConfig": {
            "piiEntitiesConfig": [
                _answers_only({"type": kind})
                for kind in ("PHONE", "EMAIL", "CREDIT_DEBIT_CARD_NUMBER")
            ],
            "regexesConfig": [
                _answers_only({"name": name, "pattern": pattern, "description": about})
                for name, pattern, about in _REGEXES
            ],
        },
        "blockedInputMessaging": "Blocked.",
        "blockedOutputsMessaging": "Blocked.",
    }
