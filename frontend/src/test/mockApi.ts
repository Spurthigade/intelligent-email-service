import { vi } from "vitest";

type Route = { status: number; body: unknown };

/**
 * Stubs fetch for backend routes keyed by "METHOD /path" (without the /api prefix),
 * and EventSource; `sse.emit(path, data)` pushes a message to open streams.
 */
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
    return new Response(status === 204 ? null : JSON.stringify(responseBody), { status });
  });
  vi.stubGlobal("fetch", fetchMock);

  const streams = new Set<FakeEventSource>();
  class FakeEventSource {
    onmessage: ((event: MessageEvent) => void) | null = null;
    onopen: (() => void) | null = null;
    readonly path: string;
    constructor(url: string) {
      this.path = url.replace(/^\/api/, "");
      streams.add(this);
    }
    close() {
      streams.delete(this);
    }
  }
  vi.stubGlobal("EventSource", FakeEventSource);

  const sse = {
    emit(path: string, data: unknown) {
      for (const stream of streams) {
        if (stream.path === path) {
          stream.onmessage?.(new MessageEvent("message", { data: JSON.stringify(data) }));
        }
      }
    },
    open(path: string) {
      for (const stream of streams) if (stream.path === path) stream.onopen?.();
    },
    isOpen(path: string) {
      return [...streams].some((stream) => stream.path === path);
    },
  };
  return { calls, sse };
}

function isRoute(value: unknown): value is Route {
  return typeof value === "object" && value !== null && "body" in value && "status" in value;
}

/** mockApi with a signed-in auth status, unless the routes set one. Mutating `routes` later still applies. */
export function mockSignedInApi(routes: Record<string, unknown>) {
  routes["GET /auth/status"] ??= { status: "signed_in" };
  routes["GET /settings/model/status"] ??= { problem: null };
  return mockApi(routes);
}
