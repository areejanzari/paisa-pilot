// Browser only: changes go to the site's own /api path, which Next.js passes to the API.
import { SERVER_DOWN, toResult, type ApiResult } from "./result";

export type { ApiResult } from "./result";

export async function apiSend<T>(
  method: "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown | FormData,
): Promise<ApiResult<T>> {
  const init: RequestInit = { method };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.headers = { "content-type": "application/json" };
    init.body = JSON.stringify(body);
  }
  try {
    return await toResult<T>(await fetch(`/api${path}`, init));
  } catch {
    return { ok: false, status: 0, detail: SERVER_DOWN };
  }
}

/** A read from the browser, for answers that depend on what was just typed (no page reload). */
export async function apiRead<T>(path: string): Promise<ApiResult<T>> {
  try {
    return await toResult<T>(await fetch(`/api${path}`, { cache: "no-store" }));
  } catch {
    return { ok: false, status: 0, detail: SERVER_DOWN };
  }
}
