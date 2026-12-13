"""Why an email from an approved sender could not become a bill."""

REASONS = (
    "no_bill_figures",
    "conflicting_figures",
    "figures_dont_add_up",
    "unknown_card",
    "sender_not_verified",
    "conflicts_with_earlier_bill",
    "too_large",
)


class Unreadable(Exception):
    """The email can't be read as a bill. `reason` is one of REASONS."""

    def __init__(self, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError(f"unknown reason {reason!r}")
        super().__init__(reason)
        self.reason = reason
