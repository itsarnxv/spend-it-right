import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { Session, type Role } from "../../src/services/session";
import Studio from "../../src/modules/campaigns/Studio";
import Planner from "../../src/modules/campaigns/Planner";
import Report from "../../src/modules/campaigns/Report";
import { Chains } from "../../src/modules/campaigns/Monitor";

const c = {
  id: "test",
  name: "Fixture",
  status: "DRAFT",
  budget_inr: 1000000,
  target_creators: 4,
  pricing_mode: "COMPETITION_RATE_CARD",
  start_date: "2026-01-01",
  end_date: "2026-01-31",
};
function mount(node: ReactNode, role: Role = "BRAND") {
  const user = {
    id: "owner",
    role,
    email: "test@example.invalid",
    language: "en",
    timezone: "UTC",
  };
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        initialEntries={["/campaigns/test/planner"]}
      >
        <Session.Provider
          value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
        >
          <Routes>
            <Route path="/campaigns/:id/planner" element={node} />
          </Routes>
        </Session.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
it("disables unverified products and blocks a forced invalid selection", async () => {
  const post = vi.fn();
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    if (init.method === "POST") post();
    return Response.json(
      path.includes("trustgate")
        ? [
            { product_id: "bad", name: "Pending item", status: "HUMAN_REVIEW" },
            { product_id: "ok", name: "Eligible item", status: "VERIFIED_WITH_LIMITATIONS" },
          ]
        : [],
    );
  });
  const view = mount(<Studio />);
  fireEvent.click(screen.getByRole("button", { name: "Product Verification" }));
  screen.getByText(/An internal reviewer must verify/);
  await screen.findByText(/Creator selection is locked/);
  const bad = (await screen.findByRole("option", { name: /Pending item/ })) as HTMLOptionElement;
  expect(bad.disabled).toBe(true);
  expect(
    (screen.getByRole("option", { name: /Eligible item/ }) as HTMLOptionElement).disabled,
  ).toBe(false);
  fireEvent.change(bad.parentElement!, { target: { value: "bad" } });
  fireEvent.submit(view.container.querySelector("form")!);
  screen.getByText(/Choose a currently verified/);
  expect(post).not.toHaveBeenCalled();
});
function proposal(budget: number) {
  const amount = budget === 600000 ? 120000 : 240000;
  return {
    budget,
    revision: "a".repeat(64),
    total_spend: amount * 4,
    unspent_reserve: budget - amount * 4,
    allocations: [1, 2, 3, 4].map((i) => ({
      creator_id: String(i),
      followers: 280000,
      posts: amount / 120000,
      allocation: amount,
      first_low: 100,
      first_high: 160,
      low_estimate: 100,
      high_estimate: 160,
      topic_growth: 0.12,
      trust_risk_score: 0.1,
      flags: [],
      reasons: ["Test evidence"],
    })),
    risks: [],
    sensitivity: [],
    rejected_alternatives: [],
    names: {},
  };
}
it("recalculates through the live campaign route and requires confirmed approval before activation", async () => {
  const writes: string[] = [];
  let approved = false;
  const fetch = vi.fn(async (path: string, init: RequestInit) => {
    if (init.method === "POST") writes.push(path.split("/").pop()!);
    if (path.endsWith("/preview"))
      return Response.json({ scenarios: [proposal(JSON.parse(String(init.body)).budgets[0])] });
    if (path.endsWith("/recommendation")) return Response.json(proposal(600000));
    if (path.endsWith("/approve")) approved = JSON.parse(String(init.body)).confirm;
    return Response.json({
      campaign: approved
        ? {
            ...c,
            status: "APPROVED",
            budget_inr: 600000,
            plan_id: "plan",
            approved_by: "owner",
            approved_at: "2026-01-01",
          }
        : c,
    });
  });
  vi.stubGlobal("fetch", fetch);
  const view = mount(<Planner />);
  const modal = HTMLDialogElement.prototype;
  if (!modal.showModal)
    Object.defineProperty(modal, "showModal", {
      configurable: true,
      value: function () {
        this.setAttribute("open", "");
      },
    });
  if (!modal.close)
    Object.defineProperty(modal, "close", {
      configurable: true,
      value: function () {
        this.removeAttribute("open");
      },
    });
  const button = await screen.findByText("Recalculate Plan");
  fireEvent.click(button);
  await screen.findByText("₹9,60,000", { selector: "dd" });
  fireEvent.change(screen.getByLabelText("Adjust budget"), { target: { value: "600000" } });
  screen.getByText("Decrease of ₹4,00,000");
  expect(screen.queryByText("Approve & Lock Campaign Budget")).toBeNull();
  fireEvent.click(button);
  await screen.findByText("₹4,80,000", { selector: "dd" });
  screen.getByText(/Allocated ₹9,60,000 → ₹4,80,000/);
  expect(
    fetch.mock.calls
      .filter(([path]) => path === "/api/v1/campaigns/test/preview")
      .map(([, init]) => JSON.parse(String(init.body)).budgets),
  ).toEqual([[1000000], [600000]]);
  expect(view.container.querySelectorAll(".flow15 path").length).toBeGreaterThan(4);
  const launch = () => screen.getByText("Activate campaign") as HTMLButtonElement;
  const lock = screen.getByText("Approve & Lock Campaign Budget") as HTMLButtonElement;
  expect(lock.disabled).toBe(true);
  expect(launch().disabled).toBe(true);
  screen.getAllByRole("checkbox").forEach((x) => fireEvent.click(x));
  fireEvent.click(lock);
  expect(writes).toEqual(["preview", "preview"]);
  fireEvent.click(screen.getByText("Confirm approval"));
  await waitFor(() => expect(launch().disabled).toBe(false));
  expect(writes).toEqual(["preview", "preview", "plan", "submit", "approve"]);
  expect(approved).toBe(true);
});
it("shows solver shortfall and keeps approval unavailable", async () => {
  vi.stubGlobal("fetch", async (path: string) =>
    path.endsWith("preview")
      ? Response.json(
          {
            detail: {
              code: "InfeasibleBudgetError",
              message: "4 creators need INR 20,000. Add INR 1.",
            },
          },
          { status: 422 },
        )
      : Response.json({ campaign: { ...c, budget_inr: 19999 } }),
  );
  mount(<Planner />);
  fireEvent.click(await screen.findByText("Recalculate Plan"));
  await screen.findByText(/4 creators need ₹20,000\. Add ₹1\./);
  expect(screen.queryByText("Confirm approval")).toBeNull();
});
it("separates tracked and estimated conversions and renders zero regret as a real score", async () => {
  const metrics = {
    tracked_direct: {
      purchases: 3,
      revenue_inr: "1500",
      clicks: 12,
      site_visits: 10,
      cpa_inr: "500",
      roas: "1",
    },
    model_estimated: { purchases: 1, revenue_inr: "40" },
    views: 120,
    measured_prediction: 120,
    measured_low: 90,
    measured_high: 120,
  };
  vi.stubGlobal("fetch", async (path: string) => {
    if (path.endsWith("/analytics"))
      return Response.json({
        total: metrics,
        by_creator: { a: metrics },
        by_platform: { YOUTUBE: metrics },
      });
    if (path.endsWith("/budget-regret"))
      return Response.json({ regret_score: 0, basis: "Test replay" });
    if (path.endsWith("/autopsy"))
      return Response.json({ result: "ON_TARGET", findings: [], creator_evidence: [] });
    if (path.endsWith("/fatigue")) return Response.json({ placements: [] });
    if (path.endsWith("/collaborations")) return Response.json({ pairs: [] });
    return Response.json({ campaign: { ...c, status: "COMPLETED", activated_at: "2026-01-02" } });
  });
  mount(<Report />);
  const direct = await screen.findByText("Tracked Direct Conversions");
  expect(direct.parentElement?.textContent).toContain("3 purchases · ₹1,500");
  expect(direct.parentElement?.textContent).not.toContain("₹40");
  expect(screen.getByText("Model-Attributed Estimates").parentElement?.textContent).toContain(
    "1 estimated purchases · ₹40",
  );
  screen.getByText("Inside range");
  fireEvent.click(screen.getByText("Campaign Counterfactual Engine"));
  expect((await screen.findByRole("meter", { name: "Budget Regret Score" })).textContent).toBe(
    "0%",
  );
});
it("connects ripple links by post and preserves provenance", () => {
  render(
    <Chains
      links={[
        {
          parent_post: "a",
          child_post: "b",
          parent_creator: "A",
          responding_creator: "B",
          confidence: 0.75,
          evidence_source: "HASHTAG",
        },
        {
          parent_post: "b",
          child_post: "c",
          parent_creator: "B",
          responding_creator: "C",
          confidence: 0.9,
          evidence_source: "MENTION",
        },
      ]}
    />,
  );
  screen.getByText("Creator B");
  screen.getByText("Hashtag · 75%");
  screen.getByText("Mention · 90%");
});
