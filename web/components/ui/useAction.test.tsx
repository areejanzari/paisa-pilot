import { act as flush, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Suspense, use, useEffect, useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAction } from "./useAction";

// The page refresh is slow on purpose: it shows new data only once `gate` opens, the way
// Next.js keeps the old page on screen until the fresh one arrives.
let openGate: () => void = () => {};
let gate: Promise<void> = Promise.resolve();
// What the test reaches into: set from effects, so rendering stays pure.
const hold: { startRefresh: () => void; action: ReturnType<typeof useAction> | null } = {
  startRefresh: () => {},
  action: null,
};

const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const send = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send }));

function SlowPage() {
  const [refreshed, setRefreshed] = useState(false);
  useEffect(() => {
    hold.startRefresh = () => setRefreshed(true);
  }, []);
  if (refreshed) use(gate);
  return null;
}

function Row() {
  const action = useAction();
  useEffect(() => {
    hold.action = action;
  });
  return (
    <button type="button" disabled={action.busy} onClick={() => action.act("DELETE", "/x/1")}>
      Forget
    </button>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  gate = new Promise((resolve) => (openGate = resolve));
  router.refresh.mockImplementation(() => hold.startRefresh());
  send.mockResolvedValue({ ok: true, data: null });
});

function setup() {
  render(
    <>
      <Row />
      <Suspense fallback={null}>
        <SlowPage />
      </Suspense>
    </>,
  );
}

describe("useAction", () => {
  it("sends nothing on a second click while the page is still refreshing", async () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Forget" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
    // The send has come back but the fresh page has not: the button stays busy...
    expect(screen.getByRole("button", { name: "Forget" })).toBeDisabled();
    // ...and even a call that gets past the disabled button sends nothing.
    let second: boolean | undefined;
    await flush(async () => {
      second = await hold.action!.act("DELETE", "/x/1");
    });
    expect(second).toBe(false);
    expect(send).toHaveBeenCalledTimes(1);

    // Once the fresh page is in, the button works again.
    await flush(async () => openGate());
    await waitFor(() => expect(screen.getByRole("button", { name: "Forget" })).toBeEnabled());
    await flush(async () => {
      await hold.action!.act("DELETE", "/x/2");
    });
    expect(send).toHaveBeenCalledTimes(2);
  });

  it("frees the button at once after a refusal, with the API's words", async () => {
    send.mockResolvedValue({ ok: false, status: 404, detail: "no such fact" });
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Forget" }));
    await waitFor(() => expect(hold.action?.error).toBe("no such fact"));
    expect(router.refresh).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Forget" })).toBeEnabled();
  });
});
