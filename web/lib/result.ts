// What every API call gives back, on the server (api.ts) and in the browser (client.ts).

/** `fields` is only there for a validation error (422 with a list): the first message for
 * each body field, by field name, so a form can show it under the field. */
export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; detail: string; fields?: Record<string, string> };

export const SERVER_DOWN = "Can't reach Paisa Pilot's server right now.";

/** FastAPI sends {"detail": "..."}; a validation error sends a list of {msg}. */
function detailOf(body: unknown): string | null {
  if (typeof body !== "object" || body === null || !("detail" in body)) return null;
  const detail = body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (typeof item?.msg === "string" ? item.msg : null))
      .filter((msg): msg is string => msg !== null);
    if (messages.length > 0) return messages.join("; ");
  }
  return null;
}

/** FastAPI's loc is like ["body", "salary_day"] or ["body", "liquid_accounts", 0]. */
function fieldsOf(body: unknown): Record<string, string> | null {
  if (typeof body !== "object" || body === null || !("detail" in body)) return null;
  if (!Array.isArray(body.detail)) return null;
  const fields: Record<string, string> = {};
  for (const item of body.detail) {
    const loc: unknown = item?.loc;
    const name = Array.isArray(loc) && loc[0] === "body" ? loc[1] : undefined;
    if (typeof name !== "string" || typeof item?.msg !== "string") continue;
    fields[name] ??= item.msg.replace(/^Value error, /, "");
  }
  return Object.keys(fields).length > 0 ? fields : null;
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === "") return null;
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export async function toResult<T>(response: Response): Promise<ApiResult<T>> {
  const body = await readJson(response);
  if (response.ok) {
    if (body === undefined) return { ok: false, status: response.status, detail: SERVER_DOWN };
    return { ok: true, data: body as T };
  }
  const detail = detailOf(body);
  if (detail !== null) {
    const fields = fieldsOf(body);
    return fields === null
      ? { ok: false, status: response.status, detail }
      : { ok: false, status: response.status, detail, fields };
  }
  const fallback =
    response.status >= 500 ? SERVER_DOWN : `That didn't work (error ${response.status}).`;
  return { ok: false, status: response.status, detail: fallback };
}
