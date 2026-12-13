import random
from dataclasses import dataclass
from datetime import date, timedelta

from paisa_pilot.categoriser import Category
from paisa_pilot.parsers.bank.models import Direction
from paisa_pilot.storage.preferences import UserSettings

ACCOUNT = "priya-savings"
OPENING_BALANCE_PAISE = 120_000_00
MONTHS = 12

# (narration name, day of month, rupees, category) paid every month.
MONTHLY_DEBITS = [
    ("SHARMA RENTALS", 5, 22_000, Category.RENT),
    ("ZERODHA SIP", 7, 5_000, Category.INVESTMENT),
    ("ACT FIBERNET", 8, 799, Category.BILLS),
    ("BAJAJ FINANCE", 10, 8_450, Category.EMI),
    ("SPOTIFY", 12, 119, Category.ENTERTAINMENT),
    ("MG ROAD", 13, 2_000, Category.CASH),
    ("YOUTUBE PREMIUM", 15, 129, Category.ENTERTAINMENT),
    ("JIOHOTSTAR", 21, 299, Category.ENTERTAINMENT),
    ("AIRTEL POSTPAID", 22, 399, Category.BILLS),
    ("APPLE ICLOUD", 25, 75, Category.ENTERTAINMENT),
]
CHANNEL = {  # how each monthly payment shows up on the statement
    "ZERODHA SIP": "ACH/DR",
    "BAJAJ FINANCE": "ACH/DR",
    "MG ROAD": "ATM/WDL",
}
NETFLIX_OLD, NETFLIX_NEW = 649, 699  # a price rise under 10%, so it still reads as one subscription

# (card label, issuer key, last four, statement day, lowest and highest bill in rupees,
# payee name, bill email sender). Statements on the 12th and 27th, each bill paid 17 days
# later: whatever day the demo is reset, at least one bill is out and not yet paid.
CARDS = [
    (
        "hdfc-millennia", "hdfc", "4821", 12, 7_000, 20_000, "HDFC CARD",
        "statements@hdfc-cards.example",
    ),
    (
        "icici-amazon-pay", "icici", "3307", 27, 2_500, 7_500, "ICICI CARD",
        "statements@icici-cards.example",
    ),
]  # fmt: skip
DUPLICATE_RUPEES = 1_299


@dataclass(frozen=True)
class DemoTxn:
    txn_date: date
    narration: str
    direction: Direction
    amount_paise: int
    balance_paise: int
    category: Category


@dataclass(frozen=True)
class DemoStatement:
    period_start: date
    period_end: date
    opening_balance_paise: int
    closing_balance_paise: int
    transactions: tuple[DemoTxn, ...]


@dataclass(frozen=True)
class DemoCard:
    issuer: str  # a key of cardbills.reader.ISSUERS
    last4: str  # only ever the last four digits
    label: str
    sender: str  # where the bill emails come from (an invented .example address)


@dataclass(frozen=True)
class DemoCardBill:
    card_label: str
    statement_date: date
    due_date: date
    total_due_paise: int
    minimum_due_paise: int


@dataclass(frozen=True)
class DemoIou:
    """A transfer to a person that the owner marked, with the repayments she confirmed."""

    lent_on: date
    kind: str
    owed_paise: int
    person: str
    confirmed: tuple[date, ...]  # dates of credits from the same person, counted in full


@dataclass(frozen=True)
class DemoData:
    account: str
    statements: tuple[DemoStatement, ...]
    cards: tuple[DemoCard, ...]
    card_bills: tuple[DemoCardBill, ...]
    settings: UserSettings
    budgets: dict[Category, int]
    ious: tuple[DemoIou, ...] = ()


@dataclass(frozen=True)
class _Row:
    txn_date: date
    narration: str
    direction: Direction
    amount_paise: int
    category: Category


def month_start(day: date, back: int) -> date:
    """The 1st of the month `back` months before day's month (negative goes forward)."""
    year, month = divmod(day.year * 12 + day.month - 1 - back, 12)
    return date(year, month + 1, 1)


def month_end(start: date) -> date:
    return month_start(start, -1) - timedelta(days=1)


class _Builder:
    def __init__(self, end: date, seed: int) -> None:
        self.end = end
        self.seed = seed
        self.starts = [month_start(end, back) for back in range(MONTHS - 1, -1, -1)]
        self.rows: list[_Row] = []
        self.bills: list[DemoCardBill] = []
        self.recent: dict[str, list[_Row]] = {}  # rows per payee, to avoid accidental duplicates

    def stream(self, start: date, name: str) -> random.Random:
        """The random numbers for one part of one month.

        Each month draws from its own stream, so moving `end` within the current month never
        changes a finished month: a PDF written on Monday still matches a reset on Tuesday.
        A text seed is hashed the same way on every run and every machine.
        """
        return random.Random(f"{self.seed}:{start:%Y-%m}:{name}")

    @staticmethod
    def ref(rng: random.Random) -> str:
        return str(rng.randrange(10**11, 10**12))  # always 12 digits

    def add(
        self, day: date, narration: str, direction: Direction, rupees: float, category: Category
    ) -> None:
        if day <= self.end:
            self.rows.append(_Row(day, narration, direction, round(rupees * 100), category))

    def upi(
        self,
        rng: random.Random,
        day: date,
        name: str,
        rupees: float,
        category: Category,
        planted: bool = False,
    ) -> None:
        """A UPI payment. The same payee and amount within 2 days is the spec's duplicate
        alert, so a random purchase that would look like one is nudged up by a rupee; only
        the planted duplicate is allowed to match."""
        paise = round(rupees * 100)
        earlier = self.recent.setdefault(name, [])
        while not planted and any(
            r.amount_paise == paise and abs((r.txn_date - day).days) <= 2 for r in earlier
        ):
            paise += 100
        row = _Row(day, f"UPI/DR/{self.ref(rng)}/{name}", Direction.DEBIT, paise, category)
        if day <= self.end:
            self.rows.append(row)
            earlier.append(row)

    def monthly(self, index: int, start: date) -> None:
        rng = self.stream(start, "monthly")

        def some_day() -> date:
            return start.replace(day=rng.randint(1, 28))

        narration = f"NEFT/CR/{self.ref(rng)}/ACME SALARY"
        self.add(start, narration, Direction.CREDIT, 85_000, Category.SALARY)
        netflix = NETFLIX_NEW if index >= MONTHS - 2 else NETFLIX_OLD
        self.upi(rng, start.replace(day=3), "NETFLIX", netflix, Category.ENTERTAINMENT)
        for name, day, rupees, category in MONTHLY_DEBITS:
            if channel := CHANNEL.get(name):
                narration = f"{channel}/{self.ref(rng)}/{name}"
                self.add(start.replace(day=day), narration, Direction.DEBIT, rupees, category)
            else:
                self.upi(rng, start.replace(day=day), name, rupees, category)

        # Every random range spans at most 3x (lowest to highest), so no purchase is ever
        # more than 3x its payee's usual amount: the spec's "large charge" alert stays quiet.
        electricity_day = start.replace(day=rng.randint(16, 20))
        narration = f"BBPS/DR/{self.ref(rng)}/BESCOM"
        amount = rng.randint(1_100, 2_400)
        self.add(electricity_day, narration, Direction.DEBIT, amount, Category.BILLS)
        for _ in range(rng.randint(4, 8)):
            name = rng.choice(["UBER", "OLA"])
            self.upi(rng, some_day(), name, rng.randint(150, 450), Category.TRAVEL)
        for _ in range(rng.randint(1, 3)):
            rupees = rng.randint(800, 2_400)
            if rupees == DUPLICATE_RUPEES:  # keep the planted duplicate the only one of its kind
                rupees += 1
            name = rng.choice(["AMAZON", "MYNTRA"])
            self.upi(rng, some_day(), name, rupees, Category.SHOPPING)
        if rng.random() < 0.5:
            self.upi(rng, some_day(), "APOLLO PHARMACY", rng.randint(300, 900), Category.HEALTH)

        if start.month in (3, 6, 9, 12):
            last = month_end(start)
            narration = f"INT PD/{self.ref(rng)}/SAVINGS"
            self.add(last, narration, Direction.CREDIT, rng.randint(150, 400), Category.INTEREST)
            narration = f"SMS ALERT CHGS/{self.ref(rng)}"
            self.add(last, narration, Direction.DEBIT, 17.70, Category.CHARGES)

    def every_few_days(
        self,
        names: list[str],
        gap: tuple[int, int],
        fast_gap: tuple[int, int],
        rupees: tuple[int, int],
        category: Category,
    ) -> None:
        """A habit like groceries or food delivery: one purchase every few days.

        In the current month the gap is fast_gap, so the habit speeds up.
        """
        for start in self.starts:
            rng = self.stream(start, names[0])
            low, high = fast_gap if start == self.starts[-1] else gap
            day = start + timedelta(days=rng.randint(0, low - 1))
            while day <= month_end(start):
                self.upi(rng, day, rng.choice(names), rng.randint(*rupees), category)
                day += timedelta(days=rng.randint(low, high))

    def friend(self) -> tuple[DemoIou, ...]:
        """Transfers to Ankit. The ₹6,000 is marked as lent with the ₹2,000 repayment confirmed;
        the ₹1,500 is left to confirm and the ₹1,800 to mark, so both can be shown live."""
        days = []
        for back, day, direction, rupees in [
            (4, 14, Direction.DEBIT, 6_000),
            (3, 2, Direction.CREDIT, 2_000),
            (2, 9, Direction.CREDIT, 1_500),
            (1, 20, Direction.DEBIT, 1_800),
        ]:
            start = self.starts[MONTHS - 1 - back]
            way = "DR" if direction is Direction.DEBIT else "CR"
            narration = f"UPI/{way}/{self.ref(self.stream(start, 'friend'))}/ANKIT VERMA"
            self.add(start.replace(day=day), narration, direction, rupees, Category.PERSON_TRANSFER)
            days.append(start.replace(day=day))
        return (DemoIou(days[0], "lent", 6_000_00, "Ankit", (days[1],)),)

    def this_month_oddities(self) -> None:
        current = self.starts[-1]
        rng = self.stream(current, "oddities")
        first = max(1, self.end.day - 4)
        for day in (first, min(first + 1, self.end.day)):
            self.upi(
                rng,
                current.replace(day=day),
                "AMAZON",
                DUPLICATE_RUPEES,
                Category.SHOPPING,
                planted=True,
            )
        narration = f"DC ANNUAL FEE/{self.ref(rng)}"
        self.add(self.end, narration, Direction.DEBIT, 499, Category.CHARGES)
        narration = f"GST ON DC FEE/{self.ref(rng)}"
        self.add(self.end, narration, Direction.DEBIT, 89.82, Category.CHARGES)

    def card_bills(self) -> None:
        for label, _, _, statement_day, low, high, payee, _ in CARDS:
            for start in self.starts:
                statement_date = start.replace(day=statement_day)
                if statement_date > self.end:
                    continue
                rng = self.stream(start, label)
                total = rng.randint(low, high) * 100
                five_percent = round(total / 2000) * 100  # 5%, to the rupee
                minimum = min(max(five_percent, 20_000), total)
                due = statement_date + timedelta(days=20)
                self.bills.append(DemoCardBill(label, statement_date, due, total, minimum))
                narration = f"BILLDESK/{self.ref(rng)}/{payee}"
                pay_date = due - timedelta(days=3)
                self.add(pay_date, narration, Direction.DEBIT, total / 100, Category.CARD_PAYMENT)

    def statements(self) -> tuple[DemoStatement, ...]:
        # Credits before debits on the same day, then the order the rows were made.
        order = sorted(
            enumerate(self.rows),
            key=lambda pair: (pair[1].txn_date, pair[1].direction is Direction.DEBIT, pair[0]),
        )
        rows = [row for _, row in order]
        balance = OPENING_BALANCE_PAISE
        result = []
        for start in self.starts:
            end = min(month_end(start), self.end)
            opening = balance
            txns = []
            for row in rows:
                if start <= row.txn_date <= end:
                    sign = 1 if row.direction is Direction.CREDIT else -1
                    balance += sign * row.amount_paise
                    txns.append(
                        DemoTxn(
                            row.txn_date,
                            row.narration,
                            row.direction,
                            row.amount_paise,
                            balance,
                            row.category,
                        )
                    )
            result.append(DemoStatement(start, end, opening, balance, tuple(txns)))
        return tuple(result)


def generate(end: date, seed: int = 42) -> DemoData:
    """Priya's 12 statements up to `end`, her two cards and their bills, settings and budgets."""
    builder = _Builder(end, seed)
    for index, start in enumerate(builder.starts):
        builder.monthly(index, start)
    builder.every_few_days(
        ["BIGBASKET", "BLINKIT", "DMART"], (4, 8), (4, 8), (800, 2_400), Category.GROCERIES
    )
    builder.every_few_days(["SWIGGY", "ZOMATO"], (2, 4), (1, 2), (250, 700), Category.FOOD)
    ious = builder.friend()
    builder.this_month_oddities()
    builder.card_bills()
    return DemoData(
        account=ACCOUNT,
        statements=builder.statements(),
        cards=tuple(
            DemoCard(issuer, last4, label, sender) for label, issuer, last4, *_, sender in CARDS
        ),
        card_bills=tuple(builder.bills),
        settings=UserSettings(
            liquid_accounts=[ACCOUNT], nudge_categories=[Category.FOOD, Category.SHOPPING]
        ),
        budgets={Category.FOOD: 600_000, Category.SHOPPING: 500_000},
        ious=ious,
    )
