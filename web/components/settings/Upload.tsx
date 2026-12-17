"use client";

import { useRouter } from "next/navigation";
import { useId, useRef, useState, useTransition, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { plural } from "@/components/home/words";
import { apiSend } from "@/lib/client";
import styles from "./settings.module.css";

type UploadResult = {
  status: string;
  already_imported: boolean;
  inserted: number;
  skipped: number;
  categorised: boolean;
  categorise_error?: string | null;
};

/** Upload a bank statement PDF. The password is sent once and the field is cleared straight
 * after, whether the upload worked or not; it is never kept, logged or put in the address. */
export function Upload({ accounts = [] }: { accounts?: string[] }) {
  const router = useRouter();
  const ids = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const running = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [, startTransition] = useTransition();

  async function send(event: FormEvent) {
    event.preventDefault();
    if (running.current) return;
    setResult(null);
    if (file === null) return setError("Choose a PDF statement first.");
    const label = account.trim();
    if (label === "") return setError("Give the account a name, like priya-savings.");
    setError(null);

    const form = new FormData();
    form.set("file", file);
    form.set("account", label);
    if (password !== "") form.set("password", password);
    running.current = true;
    setBusy(true);
    const reply = await apiSend<UploadResult>("POST", "/statements", form);
    setPassword(""); // cleared after every send, success or not
    if (reply.ok) {
      setResult(reply.data);
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      startTransition(() => router.refresh());
    } else {
      setError(reply.detail);
    }
    running.current = false;
    setBusy(false);
  }

  return (
    <Card className={styles.section} id="upload" aria-labelledby="upload-title">
      <h2 id="upload-title" className={`h ${styles.sectionTitle}`}>
        Upload a statement
      </h2>
      <p className={styles.intro}>
        Add a bank statement PDF. Anything already imported is skipped.
      </p>
      <form className={styles.page} onSubmit={send} noValidate>
        <div className={styles.grid}>
          <div className={styles.field}>
            <label htmlFor={`${ids}-file`}>Statement PDF</label>
            <input
              id={`${ids}-file`}
              ref={fileInput}
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className={styles.field}>
            <label htmlFor={`${ids}-account`}>Account name</label>
            <input
              id={`${ids}-account`}
              list={`${ids}-accounts`}
              value={account}
              placeholder="priya-savings"
              onChange={(e) => setAccount(e.target.value)}
            />
            <datalist id={`${ids}-accounts`}>
              {accounts.map((a) => (
                <option key={a} value={a} />
              ))}
            </datalist>
          </div>
          <div className={styles.field}>
            <label htmlFor={`${ids}-password`}>PDF password (if it has one)</label>
            <input
              id={`${ids}-password`}
              type="password"
              autoComplete="off"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
        </div>
        <div className={styles.actions}>
          <Button type="submit" disabled={busy}>
            Upload
          </Button>
        </div>
      </form>
      {result !== null && (
        <>
          <p className={styles.result} role="status">
            {result.already_imported
              ? "This statement was already imported."
              : `Added ${plural(result.inserted, "payment")}`}
          </p>
          {result.categorise_error != null && (
            <p className={styles.sub}>Not sorted into categories yet: {result.categorise_error}</p>
          )}
        </>
      )}
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </Card>
  );
}
