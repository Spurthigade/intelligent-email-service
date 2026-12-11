import { vi } from "vitest";

type Route = { status: number; body: unknown };

/** Stubs fetch for backend routes keyed by "METHOD /path" (without the /api prefix). */
export function mockApi(routes: Record<string, Route | unknown>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const path = String(input).replace(/^\/api/, "");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ method, path, body });
    const key = `${method} ${path}`;
    if (!(key in routes)) {
      return new Response(JSON.stringify({ detail: "Not mocked" }), { status: 404 });
    }
    const route = routes[key];
    const { status, body: responseBody } =
      isRoute(route) ? route : { status: 200, body: route };
    return new Response(JSON.stringify(responseBody), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls };
}

function isRoute(value: unknown): value is Route {
  return typeof value === "object" && value !== null && "body" in value && "status" in value;
}
