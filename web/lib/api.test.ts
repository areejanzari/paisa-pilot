// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "./api";
import { apiSend } from "./client";

const DOWN = "Can't reach Paisa Pilot's server right now.";

function reply(status: number, body: string, type = "application/json"): Response {
  return new Response(body, { status, headers: { "content-type": type } });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("apiGet", () => {
  it("gives the plain line when the server can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await apiGet("/meta")).toEqual({ ok: false, status: 0, detail: DOWN });
  });

  it("passes on the API's detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(404, '{"detail": "x"}')));
    expect(await apiGet("/insights/calendar/2026-01")).toEqual({
      ok: false,
      status: 404,
      detail: "x",
    });
  });

  it("gives the plain line for a server error without a detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(reply(500, "Internal Server Error", "text/plain")),
    );
    expect(await apiGet("/meta")).toEqual({ ok: false, status: 500, detail: DOWN });
  });

  it("reads API_URL, asks for fresh data and returns the JSON", async () => {
    vi.stubEnv("API_URL", "http://api.test:9000");
    const fetch = vi.fn().mockResolvedValue(reply(200, '{"mode": "demo"}'));
    vi.stubGlobal("fetch", fetch);
    expect(await apiGet("/meta")).toEqual({ ok: true, data: { mode: "demo" } });
    expect(fetch).toHaveBeenCalledWith("http://api.test:9000/meta", {
      cache: "no-store",
      signal: expect.any(AbortSignal),
    });
  });

  it("falls back to the local API address", async () => {
    vi.stubEnv("API_URL", undefined);
    const fetch = vi.fn().mockResolvedValue(reply(200, "{}"));
    vi.stubGlobal("fetch", fetch);
    await apiGet("/meta");
    expect(fetch).toHaveBeenCalledWith("http://127.0.0.1:8000/meta", {
      cache: "no-store",
      signal: expect.any(AbortSignal),
    });
  });

  it("gives up after 15 seconds with the plain line, without throwing", async () => {
    const clock = new AbortController();
    const timeout = vi.spyOn(AbortSignal, "timeout").mockReturnValue(clock.signal);
    // A server that never answers: only the timeout ends the wait.
    const fetch = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(init.signal?.reason));
        }),
    );
    vi.stubGlobal("fetch", fetch);
    const pending = apiGet("/meta");
    clock.abort(new DOMException("The operation timed out.", "TimeoutError"));
    expect(await pending).toEqual({ ok: false, status: 0, detail: DOWN });
    expect(timeout).toHaveBeenCalledWith(15_000);
    timeout.mockRestore();
  });
});

describe("apiSend", () => {
  it("sends JSON to the site's own /api path", async () => {
    const fetch = vi.fn().mockResolvedValue(reply(200, '{"changed": 3}'));
    vi.stubGlobal("fetch", fetch);
    const result = await apiSend("PUT", "/transactions/7/category", { category: "food" });
    expect(result).toEqual({ ok: true, data: { changed: 3 } });
    expect(fetch).toHaveBeenCalledWith("/api/transactions/7/category", {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: '{"category":"food"}',
    });
  });

  it("sends a form as it is", async () => {
    const fetch = vi.fn().mockResolvedValue(reply(201, "{}"));
    vi.stubGlobal("fetch", fetch);
    const form = new FormData();
    form.set("account", "hdfc");
    await apiSend("POST", "/uploads", form);
    expect(fetch).toHaveBeenCalledWith("/api/uploads", { method: "POST", body: form });
  });

  it("accepts an empty 204 reply", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    expect(await apiSend("DELETE", "/memory/facts/1")).toEqual({ ok: true, data: null });
  });

  it("passes on a refusal and the plain line when down", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(reply(422, '{"detail": "That category is only for money coming in."}')),
    );
    expect(await apiSend("PUT", "/transactions/7/category", { category: "salary" })).toEqual({
      ok: false,
      status: 422,
      detail: "That category is only for money coming in.",
    });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    expect(await apiSend("POST", "/bills/sync")).toEqual({ ok: false, status: 0, detail: DOWN });
  });
});

describe("apiRead", () => {
  it("reads from the site's own /api path and gives the plain line when down", async () => {
    const { apiRead } = await import("./client");
    const ok = vi.fn().mockResolvedValue(reply(200, '{"a": 1}'));
    vi.stubGlobal("fetch", ok);
    expect(await apiRead("/loans/3/prepay?x=1")).toEqual({ ok: true, data: { a: 1 } });
    expect(ok.mock.calls[0][0]).toBe("/api/loans/3/prepay?x=1");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await apiRead("/x")).toEqual({ ok: false, status: 0, detail: DOWN });
  });
});

describe("field errors", () => {
  it("keeps the detail text and also names the field of each validation error", async () => {
    const body = JSON.stringify({
      detail: [
        { type: "less_than_equal", loc: ["body", "salary_day"], msg: "Input should be at most 31" },
        { loc: ["body", "liquid_accounts", 0], msg: "Value error, bad label" },
        { loc: ["body", "salary_day"], msg: "second message is ignored" },
      ],
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(422, body)));
    expect(await apiSend("PUT", "/settings", {})).toEqual({
      ok: false,
      status: 422,
      detail: "Input should be at most 31; Value error, bad label; second message is ignored",
      fields: { salary_day: "Input should be at most 31", liquid_accounts: "bad label" },
    });
  });
});
