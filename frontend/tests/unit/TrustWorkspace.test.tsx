import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { Session, type Role } from "../../src/services/session";
import { TrustPassport } from "../../src/TrustPassport";
import { checks } from "../../src/modules/trustgate/Shared";
import ReviewCenter from "../../src/modules/trustgate/ReviewCenter";
import Testing, { Feeds } from "../../src/modules/trustgate/Testing";
import Submission from "../../src/modules/trustgate/Submission";

const item = { product_id: "fixture", name: "Test item", category: "Test", status: "HUMAN_REVIEW" };
const dossier = {
  can_review: true,
  ...item,
  checks: Object.keys(checks).map((check_type, i) => ({
    check_type,
    status: i === 0 ? "VERIFIED" : i === 1 ? "IN_REVIEW" : "NOT_STARTED",
    evidence_refs: i ? [] : ["test-ref"],
  })),
  history: [],
  document_types: [],
  product: { name: "Test", advertised_claims_json: [], specifications_json: {} },
  evidence_documents: [],
  attachments: [],
};
function mount(node: ReactNode, role: Role = "BRAND") {
  const user = { id: "test", role, email: "test@example.invalid", language: "en", timezone: "UTC" };
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        initialEntries={["/products/fixture/trust-passport"]}
      >
        <Session.Provider
          value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
        >
          <Routes>
            <Route path="/products/:id/trust-passport" element={node} />
          </Routes>
        </Session.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("discloses every check, cited evidence, separate claims and safety limits without scoring", async () => {
  vi.stubGlobal("fetch", async (path: string) =>
    Response.json(
      path.endsWith("truth-reviews")
        ? []
        : {
            ...dossier,
            verified_at: null,
            review_due_at: null,
            verified_claims: [{ claim: "Fixture supported", evidence_refs: [] }],
            unverified_claims: ["Fixture unsupported"],
            verification_limitations: ["Independent laboratory testing has not been verified."],
            references: [{ id: "test-ref", doc_type: "BUSINESS_ID" }],
          },
    ),
  );
  const { container } = mount(<TrustPassport />);
  await screen.findByRole("complementary", { name: "Verification limitations" });
  expect(Object.keys(checks)).toHaveLength(7);
  for (const label of Object.values(checks)) screen.getByText(label);
  screen.getByText(/do not guarantee physical product safety/);
  screen.getByText(/Independent laboratory/);
  screen.getByText("Verified claims");
  screen.getByText("Unverified claims");
  const ref = screen.getByText(/Evidence · Business ID/);
  fireEvent.click(ref);
  expect(ref.closest("details")?.open).toBe(true);
  expect(container.textContent).not.toMatch(/\d+\s*(%|\/100)|trust score/i);
});
it("isolates unpaid reviews and disclosed paid posts across tabs", async () => {
  vi.stubGlobal("fetch", async (path: string) =>
    Response.json(
      path.includes("paid-posts")
        ? [{ id: "paid", platform: "YOUTUBE", published_post_url: "https://example.invalid/paid" }]
        : [
            {
              id: "review",
              is_paid_promotion: false,
              created_at: "2026-01-01",
              strengths: "Review only",
            },
            { id: "invalid", is_paid_promotion: true, strengths: "Wrong feed" },
          ],
    ),
  );
  mount(<Feeds id="test" />, "INFLUENCER");
  await screen.findByText("Review only");
  screen.getByText("Independent Creator Truth Reviews");
  screen.getByText("Independent · Unpaid");
  expect(screen.queryByText("Wrong feed")).toBeNull();
  fireEvent.click(screen.getByText("Paid Promotional Posts"));
  await screen.findByText("View post");
  expect(screen.queryByText("Review only")).toBeNull();
});
it.each(["BRAND", "AGENCY", "ADMIN"] as const)(
  "checks reviewer role in the %s view even with a full dossier",
  async (role) => {
    vi.stubGlobal("fetch", async (path: string) =>
      Response.json(path.includes("?") ? [item] : dossier),
    );
    mount(<ReviewCenter />, role);
    await screen.findByText("Decision history");
    for (const text of [
      "Approve with limitations",
      "Save check",
      "Reject",
      "Request missing information",
    ]) {
      expect(Boolean(screen.queryByText(text))).toBe(role !== "BRAND");
    }
  },
);
it.each(["ADMIN", "AGENCY"] as const)("hides review controls for a conflicted %s", async (role) => {
  vi.stubGlobal("fetch", async (path: string) =>
    Response.json(
      path.includes("?")
        ? [item]
        : { ...dossier, can_review: false, review_conflict: true, product: undefined },
    ),
  );
  mount(<ReviewCenter />, role);
  await screen.findByText(/Conflict of interest/);
  expect(screen.queryByText("Save check")).toBeNull();
  expect(screen.queryByText("Approve with limitations")).toBeNull();
});
it.each(["ADMIN", "BRAND", "AGENCY", "INFLUENCER"] as const)(
  "keeps the %s sample record beside tracking with role-specific actions",
  async (role) => {
    const sample = {
      id: "shipment",
      product_id: "fixture",
      creator_id: "test",
      status: "REQUESTED",
    };
    vi.stubGlobal("fetch", async (path: string) =>
      Response.json(path.endsWith("/marketplace/samples") ? [sample] : []),
    );
    mount(<Testing />, role);
    const row = (await screen.findByText("Sample tracking")).closest(".bento-row");
    expect(row?.contains(screen.getByText("Testing record"))).toBe(true);
    expect(row?.contains(screen.getByText("Independent Creator Truth Reviews"))).toBe(false);
    screen.getByText("Unlocks after receipt confirmation");
    expect(Boolean(screen.queryByText("Dispatch checklist"))).toBe(
      role === "BRAND" || role === "AGENCY",
    );
    expect(Boolean(screen.queryByText("Report a product issue"))).toBe(role === "INFLUENCER");
    expect(screen.queryByText("Publish unpaid review")).toBeNull();
  },
);
it("keeps the unlocked creator review outside the tracking row after receipt", async () => {
  vi.stubGlobal("fetch", async (path: string) =>
    Response.json(
      path.endsWith("/marketplace/samples")
        ? [{ id: "shipment", product_id: "fixture", creator_id: "test", status: "RECEIVED" }]
        : [],
    ),
  );
  mount(<Testing />, "INFLUENCER");
  const publish = await screen.findByText("Publish unpaid review");
  expect(publish.closest(".bento-row")).toBeNull();
  screen.getByText("Open to the recipient");
  screen.getByText("Report a product issue");
});
it("validates duplicate claims before attaching evidence", async () => {
  vi.stubGlobal("scrollTo", vi.fn());
  mount(<Submission />);
  for (const label of [/Product name/, /Category \*/, /Product description/])
    fireEvent.change(screen.getByLabelText(label), { target: { value: "Fixture" } });
  fireEvent.click(screen.getByText("Continue"));
  for (let i = 1; i <= 2; i++) {
    fireEvent.click(screen.getByText("Add claim"));
    fireEvent.change(screen.getByLabelText("Claim " + i), { target: { value: "Repeated" } });
  }
  fireEvent.click(screen.getByText("Continue"));
  await screen.findByText(/must be unique/);
});
