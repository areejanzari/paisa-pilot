from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import permutations

from paisa_pilot.parsers.bank.columns import Amount, Column, ColumnKind, column_for, parse_amount
from paisa_pilot.parsers.bank.layout import Line


@dataclass
class Row:
    cells: dict[int, Amount] = field(default_factory=dict)
    clashes: set[int] = field(default_factory=set)

    def get(self, index: int | None) -> Amount | None:
        if index is None or index in self.clashes:
            return None
        return self.cells.get(index)


@dataclass(frozen=True)
class Roles:
    balance: int
    withdrawal: int | None = None
    deposit: int | None = None
    amount: int | None = None
    newest_first: bool = False

    def moving_columns(self) -> set[int]:
        return {i for i in (self.withdrawal, self.deposit, self.amount) if i is not None}


@dataclass(frozen=True)
class Score:
    matched: int
    checked: int
    failures: tuple[int, ...]
    unreadable: tuple[int, ...]

    def rank(self) -> tuple[int, int]:
        return (self.matched, -len(self.failures))


class Verdict(StrEnum):
    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NO_FIT = "no_fit"
    TOO_FEW_ROWS = "too_few_rows"


@dataclass(frozen=True)
class RoleResult:
    verdict: Verdict
    roles: Roles | None = None
    score: Score | None = None
    rivals: tuple[Roles, ...] = ()


def read_cells(lines: list[Line], columns: list[Column]) -> list[Row]:
    """For each transaction line, the amount sitting in each amount column."""
    rows = []
    for line in lines:
        row = Row()
        for word in line.words:
            index = column_for(word, columns)
            amount = parse_amount(word.text, strict=False)
            if index is None or amount is None:
                continue
            if index in row.cells:
                row.clashes.add(index)
            else:
                row.cells[index] = amount
        rows.append(row)
    return rows


def balance_of(amount: Amount | None) -> int | None:
    """A balance in paise. 'Dr' or a minus sign means overdrawn, so negative."""
    if amount is None:
        return None
    if amount.marker == "dr":
        return -abs(amount.paise)
    return amount.paise


def _size(row: Row, index: int | None) -> int:
    amount = row.get(index)
    return 0 if amount is None else abs(amount.paise)


def score(rows: list[Row], roles: Roles, opening_balance_paise: int | None = None) -> Score:
    """Check the running balance on every pair of neighbouring rows, in time order.

    A known opening balance is checked against the first row too, as if it were a row.
    """
    order = list(range(len(rows)))
    if roles.newest_first:
        order.reverse()
    rows = list(rows)
    if opening_balance_paise is not None:
        rows.append(Row(cells={roles.balance: Amount(opening_balance_paise)}))
        order.insert(0, len(rows) - 1)

    needed = roles.moving_columns() | {roles.balance}
    matched = checked = 0
    failures, unreadable = [], []
    for before_i, after_i in zip(order, order[1:], strict=False):
        before, after = rows[before_i], rows[after_i]
        if needed & after.clashes or roles.balance in before.clashes:
            unreadable.append(after_i)
            continue
        old, new = balance_of(before.get(roles.balance)), balance_of(after.get(roles.balance))
        if old is None or new is None:
            continue
        checked += 1
        change = new - old
        if roles.amount is not None:
            ok = change != 0 and abs(change) == _size(after, roles.amount)
        else:
            ok = change == _size(after, roles.deposit) - _size(after, roles.withdrawal)
        if ok:
            matched += 1
        else:
            failures.append(after_i)
    return Score(matched, checked, tuple(failures), tuple(unreadable))


def candidate_roles(columns: list[Column]) -> list[Roles]:
    """Every way to assign balance, withdrawal and deposit (or one amount), in both orders."""
    amount_indexes = [i for i, c in enumerate(columns) if c.kind is ColumnKind.AMOUNT]
    candidates = []
    for balance in amount_indexes:
        others = [i for i in amount_indexes if i != balance]
        for withdrawal, deposit in permutations(others, 2):
            candidates.append(Roles(balance, withdrawal=withdrawal, deposit=deposit))
        for amount in others:
            candidates.append(Roles(balance, amount=amount))
    return [replace(c, newest_first=n) for c in candidates for n in (False, True)]


def agree(a: Roles, b: Roles) -> bool:
    """Would both readings produce the same transactions?

    A single-amount reading agrees with a two-column one when its amount column
    is one of the two: e.g. a statement with no deposits fits both equally well.
    """
    if (a.balance, a.newest_first) != (b.balance, b.newest_first):
        return False
    if a.amount is None and b.amount is None:
        return (a.withdrawal, a.deposit) == (b.withdrawal, b.deposit)
    return a.moving_columns() <= b.moving_columns() or b.moving_columns() <= a.moving_columns()


def find_roles(
    rows: list[Row],
    columns: list[Column],
    min_share: float = 0.9,
    min_checked: int = 3,
    opening_balance_paise: int | None = None,
) -> RoleResult:
    """Work out which amount column is which from the running-balance math."""
    scored = [
        (roles, score(rows, roles, opening_balance_paise)) for roles in candidate_roles(columns)
    ]
    if not scored:
        return RoleResult(Verdict.NO_FIT)

    best_roles, best = max(scored, key=lambda item: item[1].rank())
    if best.checked < min_checked:
        return RoleResult(Verdict.TOO_FEW_ROWS, best_roles, best)
    if best.matched < min_share * best.checked:
        return RoleResult(Verdict.NO_FIT, best_roles, best)

    rivals = tuple(
        roles for roles, s in scored if s.rank() == best.rank() and not agree(roles, best_roles)
    )
    if rivals:
        return RoleResult(Verdict.AMBIGUOUS, best_roles, best, rivals)
    return RoleResult(Verdict.FOUND, best_roles, best)
