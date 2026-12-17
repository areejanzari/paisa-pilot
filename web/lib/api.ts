// Server only: pages and the layout read the API with this before the page is sent.
import { unstable_rethrow } from "next/navigation";
import { SERVER_DOWN, toResult, type ApiResult } from "./result";

export type { ApiResult } from "./result";

export async function apiGet<T>(path: string): Promise<ApiResult<T>> {
  const base = process.env.API_URL ?? "http://127.0.0.1:8000";
  try {
    // A server that never answers ends as "can't reach" after 15 seconds, not a hung page.
    const response = await fetch(`${base}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
    return await toResult<T>(response);
  } catch (error) {
    unstable_rethrow(error); // Next.js signals (such as "render this per request") pass through
    return { ok: false, status: 0, detail: SERVER_DOWN };
  }
}
