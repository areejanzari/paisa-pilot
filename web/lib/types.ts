// The JSON of every API endpoint the screens use. Each type is named after the Python
// dataclass it mirrors. as_json renames fields on the way out: `x_paise` arrives as
// `x_rupees` (exact rupee text like "126400.00") and `x_bps` as `x_pct` (percent text like
// "10.5"). Dates arrive as ISO text ("2026-12-14"); Decimal values arrive as text.
// Later tasks add their own types here; they never redefine these.

type IsoDate = string;
type Rupees = string;

// ---- GET /meta (built in api/meta.py) ----
export type Meta = {
  mode: "real" | "demo";
  has_data: boolean;
  data_up_to: IsoDate | null;
  days_old: number | null;
  stale: boolean;
  accounts: string[];
  categories: string[];
  small_purchase_limit_rupees: Rupees;
};

// ---- shared ----
export type Gap = { account: string; start: IsoDate; end: IsoDate };

export type AccountBalance = { account: string; as_of: IsoDate; balance_rupees: Rupees };

// ---- GET /insights/calendar/{month} (404 when no statement covers the month) ----
export type DayEvent = {
  kind: "card_bill" | "salary" | "regular";
  label: string;
  amount_rupees: Rupees | null; // null for an expected salary
  expected: boolean;
};

export type CalendarDay = {
  day: IsoDate;
  spent_rupees: Rupees | null; // null after the data ends: show blank, never ₹0
  payments: number;
  events: DayEvent[];
};

export type MonthCalendar = {
  month: IsoDate;
  data_to: IsoDate;
  today: IsoDate;
  complete: boolean;
  spent_rupees: Rupees;
  days: CalendarDay[];
};

// ---- GET /insights/trend?months=6 ----
export type TrendLine = { category: string; total_rupees: Rupees };

export type TrendMonth = {
  month: IsoDate;
  complete: boolean;
  data_to: IsoDate;
  income_rupees: Rupees;
  spending_rupees: Rupees;
  kept_rupees: Rupees;
  savings_rate_pct: string | null;
  lines: TrendLine[]; // categories that count as spending, biggest first
};

export type Trend = { months: TrendMonth[] };

// ---- GET /transactions ----
export type TxnRow = {
  id: number;
  txn_date: IsoDate;
  account: string;
  direction: "debit" | "credit";
  amount_rupees: Rupees;
  narration: string;
  payee_name: string | null;
  category: string | null;
  category_source: "llm" | "user" | null;
};

export type TxnPage = { rows: TxnRow[]; total: number; page: number; page_size: number };

// ---- GET /insights/forecast (404 before any transaction) ----
export type ExpectedDebit = {
  name: string;
  account: string;
  category: string | null;
  due_date: IsoDate;
  amount_rupees: Rupees;
  overdue: boolean;
};

export type CardBillDue = {
  card: string;
  due_date: IsoDate;
  total_rupees: Rupees;
  paid_seen: boolean;
};

export type Forecast = {
  as_of: IsoDate | null;
  salary_date: IsoDate | null;
  salary_day_source: "settings" | "history" | null;
  balance_rupees: Rupees;
  balances: AccountBalance[];
  no_balance: string[];
  expected: ExpectedDebit[];
  expected_rupees: Rupees;
  card_bills: CardBillDue[];
  card_bills_rupees: Rupees;
  card_bills_tracked: boolean;
  forecast_rupees: Rupees | null;
  stale: boolean;
  days_old: number | null;
};

// ---- GET /insights/spending (404 before any transaction) ----
export type CategoryLine = {
  category: string;
  spent_rupees: Rupees;
  pace_rupees: Rupees | null;
  usual_rupees: Rupees | null;
  budget_rupees: Rupees | null;
  budget_left_rupees: Rupees | null;
  above_usual: boolean | null;
  over_budget: boolean | null;
  nudge_ready: boolean;
};

export type SpendingMonth = {
  month: IsoDate;
  data_to: IsoDate;
  complete: boolean;
  fresh: boolean;
  accounts: string[];
  behind: string[];
  spent_rupees: Rupees;
  card_bills_paid_rupees: Rupees;
  has_usual: boolean;
  lines: CategoryLine[];
  gaps: Gap[];
};

// ---- GET /insights/summary/{month}?paragraph=true (404 when the month has no data) ----
export type SummaryLine = {
  category: string;
  transactions: number;
  total_rupees: Rupees;
  counted: boolean;
  usual_rupees: Rupees | null;
  budget_rupees: Rupees | null;
};

export type MerchantLine = { merchant: string; transactions: number; total_rupees: Rupees };

export type BigDebit = {
  txn_date: IsoDate;
  merchant: string;
  category: string;
  amount_rupees: Rupees;
};

export type SmallLeaks = {
  limit_rupees: Rupees;
  transactions: number;
  total_rupees: Rupees;
  share_pct: number; // a whole percent from the settings, not basis points
  flagged: boolean;
};

export type MonthlySummary = {
  month: IsoDate;
  data_to: IsoDate;
  complete: boolean;
  accounts: string[];
  behind: string[];
  debits_rupees: Rupees;
  income_rupees: Rupees;
  spending_rupees: Rupees;
  card_bills_paid_rupees: Rupees;
  needs_rupees: Rupees;
  wants_rupees: Rupees;
  recurring_rupees: Rupees;
  one_off_rupees: Rupees;
  savings_rate_pct: string | null;
  lines: SummaryLine[];
  merchants: MerchantLine[];
  biggest: BigDebit[];
  small_leaks: SmallLeaks;
  gaps: Gap[];
};

export type Paragraph = {
  text: string | null;
  status: "not_requested" | "not_configured" | "failed" | "checked" | "dropped";
};

export type MonthlySummaryReply = MonthlySummary & { paragraph: Paragraph };

// ---- GET /insights/emergency-cover (404 before any transaction) ----
export type EmergencyCover = {
  liquid_rupees: Rupees;
  balances: AccountBalance[];
  no_balance: string[];
  months_used: IsoDate[]; // newest first
  essential_monthly_rupees: Rupees | null;
  cover_months: string | null; // one decimal place, like "4.2"
  target_months: number;
  below_target: boolean | null;
  as_of: IsoDate | null;
  stale: boolean;
};

// ---- GET /insights/subscriptions (404 before any transaction) ----
export type PriceRise = { previous_rupees: Rupees; latest_rupees: Rupees; since: IsoDate };

export type Recurring = {
  payee_key: string;
  name: string;
  account: string;
  category: string | null;
  cadence: "monthly" | "weekly";
  charges: number;
  first_date: IsoDate;
  last_date: IsoDate;
  median_rupees: Rupees;
  latest_rupees: Rupees;
  monthly_rupees: Rupees;
  usual_day: number; // day of month (monthly) or ISO weekday, Monday = 1 (weekly)
  next_date: IsoDate;
  active: boolean;
  price_rise: PriceRise | null;
};

export type Subscriptions = {
  active: Recurring[];
  monthly_total_rupees: Rupees;
  price_rises: number;
};

export type RecurringReport = { subscriptions: Subscriptions; recurring: Recurring[] };

// ---- GET /insights/odd-charges ----
export type OddCharge = {
  key: string;
  kind: "duplicate" | "new_fee" | "charges_above_usual" | "large";
  account: string;
  txn_date: IsoDate;
  name: string;
  amount_rupees: Rupees;
  reference_rupees: Rupees | null;
  txn_id: number | null;
};

// ---- GET /insights/coverage ----
export type AccountCoverage = {
  account: string;
  first_day: IsoDate;
  last_day: IsoDate;
  gaps: Gap[];
  days_old: number;
  stale: boolean;
};

// ---- GET /ious ----
export type Iou = {
  id: number;
  txn_id: number;
  kind: "lent" | "split";
  owed_rupees: Rupees;
  person: string;
  note: string | null;
};

export type RepaymentLine = { txn_id: number; txn_date: IsoDate; amount_rupees: Rupees };

/** insights/ious.py Suggestion: a later credit that may be a repayment. */
export type Suggestion = {
  txn_id: number;
  txn_date: IsoDate;
  account: string;
  credit_rupees: Rupees;
  unused_rupees: Rupees;
  key: string;
};

export type IouStatus = {
  iou: Iou;
  lent_on: IsoDate;
  account: string;
  counterparty: string;
  repaid_rupees: Rupees;
  outstanding_rupees: Rupees;
  repayments: RepaymentLine[];
  suggestions: Suggestion[];
};

/** GET /ious/candidates: a transfer to a person that is not marked yet. */
export type IouCandidate = {
  txn_id: number;
  txn_date: IsoDate;
  account: string;
  counterparty: string;
  amount_rupees: Rupees;
};

export type IousReport = { ious: IouStatus[]; owed_rupees: Rupees };

// ---- GET /bills and GET /cards ----
export type Card = {
  id: number;
  label: string;
  issuer: string;
  last4: string;
  senders: string[];
  payee_match: string;
};

export type BillStatus = {
  bill_id: number;
  card: string;
  issuer: string;
  last4: string;
  statement_date: IsoDate;
  due_date: IsoDate;
  total_rupees: Rupees;
  minimum_rupees: Rupees | null;
  status: "nothing_due" | "paid_seen" | "past_due" | "due";
  paid_on: IsoDate | null;
  paid_rupees: Rupees | null;
  days_left: number; // negative once the due date has passed
};

export type UnreadEmail = { id: number; sender: string; received_on: IsoDate; reason: string };

export type BillsReport = {
  bills: BillStatus[];
  unread: UnreadEmail[];
  cards: Card[];
  data_up_to: IsoDate | null;
};

/** The Gmail part of GET /bills (built in api/bills.py). */
export type GmailStatus = {
  status: "demo" | "not_connected" | "needs_reconnect" | "connected";
  connected_at: string | null;
  last_synced_at: string | null;
  reconnect_by: IsoDate | null;
};

export type BillsReply = BillsReport & { gmail: GmailStatus };

// ---- GET /loans and GET /loans/{id}/prepay ----
export type LoanTerms = {
  id: number;
  payee_key: string;
  lender: string;
  kind: "home" | "car" | "personal" | "education" | "gold" | "other";
  purpose: string | null;
  rate_pct: string;
  outstanding_rupees: Rupees;
  remaining_months: number;
  emi_rupees: Rupees;
  as_of: IsoDate;
};

export type LoanStatus = {
  terms: LoanTerms;
  months_left: number;
  payoff_month: IsoDate;
  interest_left_rupees: Rupees;
  check_figures: boolean;
};

export type LoansReport = { loans: LoanStatus[]; proposals: Recurring[] };

export type PrepayComparison = {
  prepay_rupees: Rupees;
  loan_rate_pct: string;
  interest_saved_rupees: Rupees;
  months_saved: number;
  loan_closed: boolean;
  return_rate_pct: string;
  invest_months: number;
  invest_value_rupees: Rupees;
  invest_growth_rupees: Rupees;
};

// ---- GET /settings and GET /budgets ----
/** Sent as it is stored (not through as_json): the limit stays in paise. */
export type UserSettings = {
  liquid_accounts: string[];
  essential_categories: string[];
  nudge_categories: string[];
  nudge_threshold_pct: number;
  salary_day: number | null;
  emergency_target_months: number;
  small_purchase_limit_paise: number;
  small_leak_share_pct: number;
  stale_data_days: number;
  count_card_payments: boolean;
};

/** Category -> monthly limit as rupee text. */
export type Budgets = Record<string, Rupees>;

// ---- GET /memory/facts ----
export type Fact = {
  id: number;
  subject: string;
  text: string;
  told_on: IsoDate;
  last_used: IsoDate;
};

// ---- POST /chat ----
/** A fact the answer remembered (api/memory.py shown). */
export type RememberedFact = Fact;

/** memory.py MemoryNotice: what happened to a fact the answer remembered. */
export type MemoryNotice = {
  kind: "remembered" | "updated" | "not_remembered";
  fact: RememberedFact | null;
  /** The fact an update replaced, sent back by Undo. */
  previous: { subject: string; text: string; told_on: IsoDate } | null;
  reason: string | null;
};

/** The /chat reply, built from chat.py ChatReply. */
export type ChatReply = {
  answer: string;
  status: "checked" | "unverified" | "failed" | "refused" | "unavailable" | "limit_reached";
  attempts: number;
  conversation_id: string | null;
  memory: MemoryNotice | null;
};
