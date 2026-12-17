"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { apiSend } from "@/lib/client";

/** One write at a time for a part of a page: a busy flag, the API's words when it says no, and
 * a page refresh when it says yes. A second call while one is on its way, or while the page is
 * still refreshing after it, does nothing. */
export function useAction() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();
  const running = useRef(false); // set at once, before React re-renders with `busy`
  const refreshing = useRef(false); // a refresh was started and has not finished yet
  const [refreshes, setRefreshes] = useState(0); // so the check below runs after each start

  // The old rows stay on screen until the refresh is done; only then is a new write allowed.
  useEffect(() => {
    if (!isPending && refreshing.current) {
      refreshing.current = false;
      running.current = false;
    }
  }, [isPending, refreshes]);

  async function act(
    method: "POST" | "PUT" | "DELETE",
    path: string,
    body?: unknown,
  ): Promise<boolean> {
    if (running.current) return false;
    running.current = true;
    setBusy(true);
    setError(null);
    const result =
      body === undefined
        ? await apiSend<unknown>(method, path)
        : await apiSend<unknown>(method, path, body);
    if (result.ok) {
      refreshing.current = true; // `running` is let go when the refresh settles
      setRefreshes((n) => n + 1);
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
      running.current = false;
    }
    setBusy(false);
    return result.ok;
  }

  return { busy: busy || isPending, error, act, clearError: () => setError(null) };
}
