"use client";

import { useRouter } from "next/navigation";
import { useId, useRef, useState, useTransition, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { apiSend } from "@/lib/client";
import { categoryLabel, spendingChoices } from "@/lib/labels";
import { paiseToRupeeText, rupeeTextToPaise } from "@/lib/rupees";
import type { UserSettings } from "@/lib/types";
import styles from "./settings.module.css";

type Props = { settings: UserSettings; accounts: string[]; categories: string[] };

// What the API calls each field, for placing a 422 message under the right one.
const FIELDS = [
  "liquid_accounts",
  "essential_categories",
  "nudge_categories",
  "nudge_threshold_pct",
  "salary_day",
  "emergency_target_months",
  "small_purchase_limit_paise",
  "small_leak_share_pct",
  "stale_data_days",
  "count_card_payments",
] as const;
type Field = (typeof FIELDS)[number];
type Errors = Partial<Record<Field, string>>;

const WHOLE = /^\d+$/;

/** Ticked values in the order of the options; anything stored that is not an option stays. */
function ordered(options: string[], chosen: ReadonlySet<string>): string[] {
  return [...options.filter((o) => chosen.has(o)), ...[...chosen].filter((c) => !options.includes(c))];
}

function toggled(set: ReadonlySet<string>, value: string): Set<string> {
  const next = new Set(set);
  if (next.has(value)) next.delete(value);
  else next.add(value);
  return next;
}

/** The accounts, salary and spending-alert settings. Save sends the whole object. The limit on
 * small purchases is typed in rupees and goes as paise (text reshaped, never calculated). */
export function SettingsForm({ settings, accounts, categories }: Props) {
  const router = useRouter();
  const ids = useId();
  const [liquid, setLiquid] = useState<ReadonlySet<string>>(new Set(settings.liquid_accounts));
  const [essential, setEssential] = useState<ReadonlySet<string>>(
    new Set(settings.essential_categories),
  );
  const [nudge, setNudge] = useState<ReadonlySet<string>>(new Set(settings.nudge_categories));
  const [salaryDay, setSalaryDay] = useState(
    settings.salary_day === null ? "" : String(settings.salary_day),
  );
  const [cover, setCover] = useState(String(settings.emergency_target_months));
  const [stale, setStale] = useState(String(settings.stale_data_days));
  const [countCards, setCountCards] = useState(settings.count_card_payments);
  const [threshold, setThreshold] = useState(String(settings.nudge_threshold_pct));
  const [limit, setLimit] = useState(
    paiseToRupeeText(settings.small_purchase_limit_paise).replace(/\.00$/, ""),
  );
  const [leak, setLeak] = useState(String(settings.small_leak_share_pct));
  const [errors, setErrors] = useState<Errors>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const [, startTransition] = useTransition();

  const essentialOptions = spendingChoices(categories, settings.essential_categories);
  const nudgeOptions = spendingChoices(categories, settings.nudge_categories);

  const id = (name: string) => `${ids}-${name}`;

  function whole(text: string, field: Field, found: Errors): number {
    if (!WHOLE.test(text.trim())) {
      found[field] = "Use a whole number.";
      return 0;
    }
    return Number(text.trim());
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (running.current) return;
    const found: Errors = {};
    const salary = salaryDay.trim() === "" ? null : whole(salaryDay, "salary_day", found);
    const body: UserSettings = {
      liquid_accounts: ordered(accounts, liquid),
      essential_categories: ordered(essentialOptions, essential),
      nudge_categories: ordered(nudgeOptions, nudge),
      nudge_threshold_pct: whole(threshold, "nudge_threshold_pct", found),
      salary_day: salary,
      emergency_target_months: whole(cover, "emergency_target_months", found),
      small_purchase_limit_paise: 0,
      small_leak_share_pct: whole(leak, "small_leak_share_pct", found),
      stale_data_days: whole(stale, "stale_data_days", found),
      count_card_payments: countCards,
    };
    try {
      body.small_purchase_limit_paise = rupeeTextToPaise(limit);
      if (body.small_purchase_limit_paise === 0) found.small_purchase_limit_paise = "The limit must be above 0.";
    } catch {
      found.small_purchase_limit_paise = "Use rupees like 500 or 500.50.";
    }
    setSaved(false);
    setError(null);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    running.current = true;
    setBusy(true);
    const result = await apiSend<UserSettings>("PUT", "/settings", body);
    if (result.ok) {
      setSaved(true);
      startTransition(() => router.refresh());
    } else {
      const named: Errors = {};
      const fields = Object.entries(result.fields ?? {});
      for (const [name, message] of fields) {
        if ((FIELDS as readonly string[]).includes(name)) named[name as Field] = message;
      }
      if (fields.length > 0 && Object.keys(named).length === fields.length) setErrors(named);
      else setError(result.detail);
    }
    running.current = false;
    setBusy(false);
  }

  function textField(
    field: Field,
    label: string,
    value: string,
    set: (v: string) => void,
    hint?: string,
  ) {
    const message = errors[field];
    return (
      <div className={styles.field}>
        <label htmlFor={id(field)}>{label}</label>
        <input
          id={id(field)}
          className="n"
          inputMode={field === "small_purchase_limit_paise" ? "decimal" : "numeric"}
          value={value}
          placeholder={hint}
          aria-invalid={message !== undefined}
          aria-describedby={message === undefined ? undefined : id(`${field}-error`)}
          onChange={(e) => set(e.target.value)}
        />
        {message !== undefined && (
          <p id={id(`${field}-error`)} className={styles.error}>
            {message}
          </p>
        )}
      </div>
    );
  }

  function checkGroup(
    field: Field,
    legend: string,
    options: string[],
    chosen: ReadonlySet<string>,
    set: (next: ReadonlySet<string>) => void,
    label: (option: string) => string,
  ) {
    const message = errors[field];
    return (
      <fieldset
        className={styles.group}
        aria-describedby={message === undefined ? undefined : id(`${field}-error`)}
      >
        <legend>{legend}</legend>
        <div className={styles.checks}>
          {options.map((option) => (
            <label key={option} className={styles.check}>
              <input
                type="checkbox"
                checked={chosen.has(option)}
                onChange={() => set(toggled(chosen, option))}
              />
              {label(option)}
            </label>
          ))}
        </div>
        {message !== undefined && (
          <p id={id(`${field}-error`)} className={styles.error}>
            {message}
          </p>
        )}
      </fieldset>
    );
  }

  return (
    <form onSubmit={save} noValidate className={styles.page}>
      <Card className={styles.section} aria-labelledby="accounts-title">
        <h2 id="accounts-title" className={`h ${styles.sectionTitle}`}>
          Your accounts and salary
        </h2>
        {checkGroup(
          "liquid_accounts",
          "Accounts that count as your cash (none ticked means all)",
          accounts,
          liquid,
          setLiquid,
          (a) => a,
        )}
        <div className={styles.grid}>
          {textField("salary_day", "Salary day", salaryDay, setSalaryDay, "Leave empty to work it out")}
          {textField("emergency_target_months", "Months of emergency cover to aim for", cover, setCover)}
          {textField("stale_data_days", "Stale after (days)", stale, setStale)}
        </div>
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={countCards}
            onChange={(e) => setCountCards(e.target.checked)}
          />
          Count card bill payments as spending
        </label>
        {checkGroup(
          "essential_categories",
          "Essentials",
          essentialOptions,
          essential,
          setEssential,
          categoryLabel,
        )}
      </Card>
      <Card className={styles.section} aria-labelledby="alerts-title">
        <h2 id="alerts-title" className={`h ${styles.sectionTitle}`}>
          Spending alerts
        </h2>
        {checkGroup("nudge_categories", "Nudge me about", nudgeOptions, nudge, setNudge, categoryLabel)}
        <div className={styles.grid}>
          {textField(
            "nudge_threshold_pct",
            "Nudge when above usual by (%)",
            threshold,
            setThreshold,
          )}
          {textField("small_purchase_limit_paise", "Small purchase limit (₹)", limit, setLimit)}
          {textField(
            "small_leak_share_pct",
            "Small purchases are a leak at (% of spending)",
            leak,
            setLeak,
          )}
        </div>
      </Card>
      <div className={styles.actions}>
        <Button type="submit" disabled={busy}>
          Save settings
        </Button>
        {saved && (
          <p className={styles.saved} role="status">
            Saved
          </p>
        )}
        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
      </div>
    </form>
  );
}
