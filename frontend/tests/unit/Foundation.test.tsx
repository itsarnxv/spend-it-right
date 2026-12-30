import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, it, expect, vi } from "vitest";
import { Session, type Role } from "../../src/services/session";
import { App } from "../../src/app/routes/App";
import { screens, permitted } from "../../src/app/navigation/RoleGuard";
import { SourceBanner } from "../../src/components/ui";

function visit(path: string, role?: Role) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  const user = role
    ? { role, id: "test", language: "en", timezone: "UTC", email: "test@example.com" }
    : null;
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter
        initialEntries={[path]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <Session.Provider
          value={{ user, signIn: vi.fn(), signOut: vi.fn(), pending: false, failed: false }}
        >
          <App />
        </Session.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("presents the public entry points and carries the selected role into registration", () => {
  visit("/");
  expect(screen.queryByRole("button", { name: "AI Copilot" })).toBeNull();
  screen.getByRole("heading", { name: "Make Every Marketing Investment Count." });
  for (const name of [
    "Join as Brand",
    "Join as Creator",

    "Explore Platform",
    "Sign In",
    "Get Started",
  ]) {
    expect(screen.getAllByRole("link", { name }).length).toBeGreaterThan(0);
  }
  expect(screen.queryByRole("link", { name: /Join as Agency/i })).toBeNull();
  fireEvent.click(screen.getByRole("link", { name: "Join as Creator" }));
  expect((screen.getByLabelText("Account type") as HTMLSelectElement).value).toBe("INFLUENCER");
  expect(screen.queryByRole("option", { name: /admin|agency/i })).toBeNull();
  expect((screen.getByRole("checkbox") as HTMLInputElement).required).toBe(true);
  expect((screen.getByRole("button", { name: /Google/ }) as HTMLButtonElement).disabled).toBe(true);
});
it.each(["/register?role=AGENCY", "/login"])("explains internal sign-in at %s", (url) => {
  visit(url);
  screen.getByText(
    /Company verification staff & administrators sign in using internally provisioned credentials/,
  );
  expect(screen.queryByRole("option", { name: /agency|admin/i })).toBeNull();
});
it("introduces creators without pricing or follower tiers on the landing page", () => {
  const view = visit("/");
  const image = screen.getByRole("img", {
    name: /podcaster, a photographer and a fitness creator/i,
  });
  expect(image.getAttribute("src")).toBe("/images/creators.png");
  expect(view.container.textContent).not.toMatch(
    /₹|followers|rate card|posts per creator|over cap/i,
  );
  expect(screen.queryByRole("table")).toBeNull();
});
it("keeps registration public roles only through the role selection step", () => {
  visit("/onboarding/role");
  expect(screen.queryByText(/admin/i)).toBeNull();
  expect(screen.queryByRole("button", { name: /Agency/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Brand/ }));
  expect(screen.getByRole("link", { name: "Continue as Brand" }).getAttribute("href")).toBe(
    "/register?role=BRAND",
  );
});
it("denies every forbidden URL before rendering a workspace or fetching private data", () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  expect(new Set(screens.map((x) => x.number)).size).toBe(25);
  for (const role of ["BRAND", "INFLUENCER", "AGENCY", "ADMIN"] as const) {
    for (const s of screens.filter((x) => !permitted(x, role))) {
      const view = visit(s.path.replace(":id", "test"), role);
      screen.getByRole("heading", { name: /403/ });
      view.unmount();
    }
  }
  expect(fetch).not.toHaveBeenCalled();
});
it("blocks a direct visit to another creator’s passport on server denial", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(null, { status: 403 })),
  );
  visit("/creators/other/passport", "INFLUENCER");
  await screen.findByRole("heading", { name: /403/ });
});
const empty = {
  source: "OAUTH_VERIFIED",
  series: [],
  as_of: "2026-01-01T00:00:00Z",
  opportunities: [],
};
async function openCopilot() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  let signal: AbortSignal | undefined;
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, options: RequestInit) => {
      if (path.endsWith("/copilot/status"))
        return Response.json({ configured: true, role: "BRAND", model: "test" });
      if (path.endsWith("/copilot/stream")) {
        signal = options.signal!;
        expect(JSON.parse(String(options.body))).toEqual({
          message: "Explain",
          history: [],
          current_route: "/dashboard",
          entity_id: null,
        });
        signal.addEventListener("abort", () =>
          controller.error(new DOMException("Stopped", "AbortError")),
        );
        return new Response(stream, { headers: { "content-type": "text/event-stream" } });
      }
      return Response.json({
        ...empty,
        role: "BRAND",
        totals: { accounts: 0, creators: 0, products: 0, active: 0, allocated: 0, purchases: 0 },
        pending: [],
        recent: [],
        trends: [],
      });
    }),
  );
  visit("/dashboard", "BRAND");
  fireEvent.click(screen.getByRole("button", { name: "AI Copilot" }));
  await screen.findByText("Real-time");
  const input = screen.getByLabelText("Message Copilot");
  fireEvent.change(input, { target: { value: "Explain" } });
  fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
  expect(signal).toBeUndefined();
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => expect(signal).toBeDefined());
  return { controller, signal };
}
it("renders split UTF-8 events progressively and supports minimizing and clearing", async () => {
  const { controller } = await openCopilot();
  const bytes = new TextEncoder().encode('data: {"type":"delta","text":"₹10"}\r\n\r\n');
  controller.enqueue(bytes.slice(0, -9));
  controller.enqueue(bytes.slice(-9));
  await screen.findByText("₹10");
  screen.getByRole("button", { name: /Stop/i });
  controller.enqueue(
    new TextEncoder().encode(
      'data: {"type":"delta","text":" **example**"}\n\ndata: {"type":"done"}\n\n',
    ),
  );
  controller.close();
  expect((await screen.findByText("example")).tagName).toBe("STRONG");
  await waitFor(() => expect(screen.queryByRole("button", { name: /Stop/i })).toBeNull());
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("dialog", { name: "AI Copilot" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "AI Copilot" }));
  screen.getByText("example");
  fireEvent.click(screen.getByLabelText("Clear chat"));
  expect(screen.queryByText("example")).toBeNull();
});
it("aborts the active Copilot request on Stop", async () => {
  const { signal } = await openCopilot();
  fireEvent.click(screen.getByRole("button", { name: /Stop/i }));
  expect(signal?.aborted).toBe(true);
  screen.getByText("Response stopped.");
  screen.getByRole("button", { name: /Send/i });
});
it.each(["BRAND", "AGENCY", "ADMIN"] as const)("renders business KPIs for %s", async (role) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json({
        ...empty,
        role,
        totals: { accounts: 0, creators: 0, products: 0, active: 0, allocated: 0, purchases: 0 },
        recent: [],
        pending: [],
        trends: [],
        last_sync: null,
      }),
    ),
  );
  visit("/dashboard", role);
  await screen.findByText("Total spending");
  for (const label of [
    "Tracked conversions",
    "Verified products",
    "Active campaigns",
    "Connected social accounts",
    "Total creators",
  ])
    screen.getByText(label);
  expect(screen.queryByText("My views")).toBeNull();
  expect(screen.queryAllByText("Admin Operations").length > 0).toBe(role === "ADMIN");
});
it("renders only creator KPIs and omits Ad Intelligence and Admin Operations", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json({ ...empty, role: "INFLUENCER", accounts: [], work: [], product_count: 0 }),
    ),
  );
  visit("/dashboard", "INFLUENCER");
  await screen.findByText("My views");
  const destinations = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  for (const entry of screens.filter((s) => !permitted(s, "INFLUENCER"))) {
    const prefix = entry.path.split(":id")[0];
    const suffix = entry.path.split(":id")[1];
    expect(
      destinations.some((path) =>
        suffix ? path?.startsWith(prefix) && path.endsWith(suffix) : path === prefix,
      ),
    ).toBe(false);
  }
  for (const label of [
    "Account health",
    "Active deliverables",
    "Verified product opportunities",
    "Live Authorized",
  ])
    screen.getByText(label);
  for (const label of [
    "Total spending",
    "Ad Intelligence",
    "Admin Operations",
    "Tracked conversions",
  ])
    expect(screen.queryByText(label)).toBeNull();
});
it("renders loading and an actionable failure without fallback KPIs", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(null, { status: 503 })),
  );
  visit("/dashboard", "BRAND");
  screen.getByRole("status");
  await screen.findByRole("alert");
  screen.getByRole("button", { name: "Try again" });
  expect(screen.queryByText("₹0")).toBeNull();
});
it("keeps benchmark and demo labels distinct", () => {
  render(
    <>
      <SourceBanner source="BENCHMARK_CSV" />
      <SourceBanner source="DEMO_SEED" />
    </>,
  );
  screen.getByText("Benchmark Mode");
  screen.getByText("Demo Seed");
});
it.runIf(process.env.RUN_INTEGRATION === "1")(
  "forwards same-origin session requests through Vite",
  async () => {
    const host = "http://127.0.0.1:5173";
    const check = (Origin: string) =>
      fetch(host + "/api/v1/auth/refresh", { method: "POST", headers: { Origin } });
    expect((await check(host)).status).toBe(401);
    expect((await check("https://outside.invalid")).status).toBe(403);
  },
);
