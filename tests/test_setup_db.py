from paisa_pilot.setup_db import run


class Calls:
    def __init__(self, empty: bool = True) -> None:
        self.empty = empty
        self.migrated = False
        self.seeded = False

    def migrate(self) -> None:
        self.migrated = True

    def is_empty(self) -> bool:
        return self.empty

    def seed(self) -> None:
        self.seeded = True


def _run(calls: Calls, mode: str) -> str:
    return run(calls.migrate, mode, calls.is_empty, calls.seed)


def test_real_mode_only_migrates():
    calls = Calls(empty=True)
    assert _run(calls, "real") == "real mode"
    assert calls.migrated
    assert not calls.seeded


def test_demo_mode_seeds_an_empty_database():
    calls = Calls(empty=True)
    assert _run(calls, "demo") == "seeded"
    assert calls.migrated
    assert calls.seeded


def test_demo_mode_leaves_existing_data_alone():
    calls = Calls(empty=False)
    assert _run(calls, "demo") == "has data"
    assert calls.migrated
    assert not calls.seeded
