import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { StatusPage } from "../../src/StatusPage";

function renderStatus() {
  const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } });
  render(
    <QueryClientProvider client={client}>
      <StatusPage />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("requests the real health path without reporting success while waiting", () => {
  const request = vi.fn(() => new Promise<Response>(() => {}));
  vi.stubGlobal("fetch", request);
  renderStatus();
  expect(request).toHaveBeenCalledWith(
    "/api/v1/health",
    expect.objectContaining({ cache: "no-store" }),
  );
  expect(screen.getByRole("status").textContent).toContain("Checking services");
  expect(screen.queryByText("Operational")).toBeNull();
  expect(screen.getByRole("button", { name: "Refresh" }).hasAttribute("disabled")).toBe(true);
});

it("keeps dependency states unknown after a transport error and permits retry", async () => {
  const request = vi.fn().mockRejectedValue(new TypeError("Network unavailable"));
  vi.stubGlobal("fetch", request);
  renderStatus();
  await screen.findByText("API check failed");
  expect(screen.getAllByText("Unknown")).toHaveLength(2);
  expect(screen.queryByText("Operational")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
});

it.runIf(process.env.RUN_INTEGRATION === "1")(
  "shows live service checks through Vite",
  async () => {
    const request = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init: RequestInit) =>
      request(new URL(url, "http://127.0.0.1:5173"), init),
    );
    renderStatus();
    await screen.findByText("All systems operational", {}, { timeout: 4500 });
    expect(screen.getAllByText("Operational")).toHaveLength(3);
  },
);
