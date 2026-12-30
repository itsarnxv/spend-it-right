import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, it, expect, vi } from "vitest";
import type { ReactNode } from "react";
import { Session, type Role } from "../../src/services/session";
import { Workspace } from "../../src/layouts/Workspace";
import Command from "../../src/modules/operations/Command";
import Settings from "../../src/modules/operations/Settings";
import Admin from "../../src/modules/operations/Admin";
import { permitted, screens } from "../../src/app/navigation/RoleGuard";

function mount(node: ReactNode, role: Role, reply?: unknown) {
  const user = { role, email: "test@example.invalid", language: "en", timezone: "UTC", id: "test" };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      Response.json(
        path.endsWith("/admin/agencies")
          ? [{ full_name: "Verifier One", email: "officer@example.com", active: true }]
          : path.includes("/admin/users?")
            ? { users: [], more: false }
            : path.includes("ingest")
              ? {
                  report: {
                    valid: false,
                    total_posts: 1,
                    unique_creators: 1,
                    duplicates_removed: 0,
                    noncompliant_creators: {},
                    errors: { minimum: { message: "At least 300 creators required", count: 1 } },
                  },
                }
              : (reply ?? {
                  account: user,
                  preferences: {},
                  profile: {},
                  history: [],
                  tickets: [],
                  social: [],
                  sync: [],
                }),
        { status: path.includes("ingest") ? 422 : 200 },
      ),
    ),
  );
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Session.Provider
          value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
        >
          {node}
        </Session.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("separates agent snapshots, coverage and approval policy", async () => {
  const metrics = { coverage: 0.8, count: 4, pinball_loss: { q10: 1, q50: 2, q90: 3 } };
  const context = { tuning: metrics, final_test: { ...metrics, coverage: 0.75 } };
  const names = [
    "Trend Scout",
    "Influencer Intel",
    "Campaign Auditor",
    "Ad Intelligence",
    "TrustGate AI",
    "Spending Planner",
  ];
  mount(<Command />, "BRAND", {
    agents: names.map((name) => ({
      name,
      status: "UNAVAILABLE",
      alerts: [],
      history: [],
      source: "DEMO_SEED",
    })),
    reports: {
      trend_scout: { window: "FINAL_TEST", dates: [], averages: {}, random_seeds: 100 },
      influencer_intel: { history_only: context, with_draft: context },
    },
  });
  expect(await screen.findByText(/human approval for financial spend/)).toBeTruthy();
  await screen.findByText(/Final test · 0 dates · 100 random seeds/);
  expect(screen.queryByText(/FINAL_TEST/)).toBeNull();
  fireEvent.click(await screen.findByRole("button", { name: "Influencer Intel" }));
  expect(screen.getAllByText("Outside band")).toHaveLength(2);
  expect(screen.getAllByText("In band")).toHaveLength(2);
  for (const name of names) expect(screen.getByRole("heading", { name })).toBeTruthy();
  expect(screen.queryByRole("combobox", { name: "Benchmark source" })).toBeNull();
});
it.each(["ADMIN", "AGENCY"] as const)("limits staff provisioning in the %s view", async (role) => {
  mount(<Admin />, role, {
    health: {},
    jobs: [],
    sync: [],
    integrations: {},
    errors: [],
    datasets: [],
  });
  fireEvent.click(await screen.findByText("Users"));
  await screen.findByText("No matching accounts.");
  if (role !== "ADMIN") {
    expect(screen.queryByText(/Provision Company Verifier/)).toBeNull();
    return;
  }
  screen.getByText("Provision Company Verifier / Agency");
  await screen.findByText("Verifier One");
  expect(screen.getByLabelText("Temporary password").getAttribute("type")).toBe("password");
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "New Reviewer" } });
  fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "new@example.com" } });
  fireEvent.change(screen.getByLabelText("Temporary password"), {
    target: { value: crypto.randomUUID() + "Aa7!" },
  });
  fireEvent.click(screen.getByText("Create verifier account"));
  await screen.findByText(/Verifier account created/);
  expect((screen.getByLabelText("Temporary password") as HTMLInputElement).value).toBe("");
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1/admin/provision-agency",
    expect.objectContaining({ method: "POST" }),
  );
});
it("shows invalid CSV feedback and blocks import", async () => {
  mount(<Admin />, "ADMIN", {
    health: { Redis: "ok" },
    jobs: [],
    sync: [],
    integrations: {},
    errors: [],
    datasets: [],
    threshold: 0.3,
  });
  fireEvent.click(await screen.findByText("Data & drift"));
  fireEvent.change(screen.getByLabelText("Benchmark CSV"), {
    target: { files: [new File(["invalid"], "bad.csv")] },
  });
  fireEvent.click(screen.getByText("Validate CSV"));
  expect(await screen.findByText(/At least 300 creators/)).toBeTruthy();
  expect((screen.getByText("Import validated CSV") as HTMLButtonElement).disabled).toBe(true);
  expect(vi.mocked(fetch).mock.calls.at(-1)?.[1]?.body).toBeInstanceOf(FormData);
});
it.each(["BRAND", "AGENCY", "INFLUENCER", "ADMIN"] as Role[])(
  "limits team controls and protected screens for %s",
  async (role) => {
    const settings = screens.find((s) => s.path === "/settings")!;
    mount(
      <Workspace screen={settings}>
        <Settings />
      </Workspace>,
      role,
    );
    expect(screen.getByRole("banner").querySelector("strong")?.textContent).toBe("Settings");
    const nav = await screen.findByRole("navigation", { name: "Settings sections" });
    const org = ["BRAND", "AGENCY"].includes(role);
    expect(nav.querySelectorAll("button")).toHaveLength(org ? 12 : 11);
    expect(!!screen.queryByText("Team & Access")).toBe(org);
    for (const s of screens.filter((s) => [23, 24].includes(s.number)))
      expect(permitted(s, role)).toBe(s.number === 23 ? role !== "INFLUENCER" : role === "ADMIN");
    fireEvent.click(screen.getByText("Notifications"));
    fireEvent.click(screen.getByLabelText("Campaign updates"));
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() =>
      expect(fetch).toHaveBeenCalledWith(
        "/api/v1/settings",
        expect.objectContaining({
          method: "PATCH",
          body: expect.stringContaining('"campaigns":false'),
        }),
      ),
    );
    fireEvent.click(screen.getByText("Danger Zone"));
    expect(screen.getByText("Permanently delete account", { selector: "summary" })).toBeTruthy();
    expect(screen.getByLabelText("Type DELETE to confirm").hasAttribute("required")).toBe(true);
  },
);
