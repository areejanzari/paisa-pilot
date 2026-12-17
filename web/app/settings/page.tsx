import { Budgets } from "@/components/settings/Budgets";
import { Remembered } from "@/components/settings/Remembered";
import { SettingsForm } from "@/components/settings/SettingsForm";
import { Upload } from "@/components/settings/Upload";
import styles from "@/components/settings/settings.module.css";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import type { Budgets as BudgetMap, Fact, Meta, UserSettings } from "@/lib/types";

/** A section whose data could not be read: its title and the API's words. The rest of the page
 * still shows. */
function Failed({ title, detail }: { title: string; detail: string }) {
  return (
    <Card className={styles.section}>
      <h2 className={`h ${styles.sectionTitle}`}>{title}</h2>
      <Notice>{detail}</Notice>
    </Card>
  );
}

export default async function SettingsPage() {
  const [settings, budgets, facts, meta] = await Promise.all([
    apiGet<UserSettings>("/settings"),
    apiGet<BudgetMap>("/budgets"),
    apiGet<Fact[]>("/memory/facts"),
    apiGet<Meta>("/meta"),
  ]);
  // The accounts and categories every section needs come from /meta.
  if (!meta.ok) return <Notice>{meta.detail}</Notice>;
  const { accounts, categories } = meta.data;

  return (
    <div className={styles.page}>
      <h1 className={`h ${styles.heading}`}>Settings</h1>
      {settings.ok ? (
        <SettingsForm settings={settings.data} accounts={accounts} categories={categories} />
      ) : (
        <Failed title="Your accounts and salary" detail={settings.detail} />
      )}
      {budgets.ok ? (
        <Budgets budgets={budgets.data} categories={categories} />
      ) : (
        <Failed title="Budgets" detail={budgets.detail} />
      )}
      <Upload accounts={accounts} />
      {facts.ok ? (
        <Remembered facts={facts.data} />
      ) : (
        <Failed title="What I remember" detail={facts.detail} />
      )}
    </div>
  );
}
