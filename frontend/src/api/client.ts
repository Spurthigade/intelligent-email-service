export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly data: unknown = null,
  ) {
    super(message);
  }
}

export async function request<T>(
  method: string,
  path: string,
  parse: (data: unknown) => T,
  body?: unknown,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, detailOf(data) ?? `HTTP ${response.status}`, data);
  }
  return parse(data);
}

function detailOf(data: unknown): string | null {
  if (isRecord(data) && typeof data.detail === "string") return data.detail;
  return null;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function invalid(what: string): never {
  throw new Error(`Invalid ${what} from the server`);
}
