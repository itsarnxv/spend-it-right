import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { Session } from "../../src/services/session";
import Discovery from "../../src/modules/creator-network/Discovery";
import { AudiencePanel } from "../../src/modules/creator-network/Passport";
import { SocialCards } from "../../src/modules/creator-network/SocialCards";
import { isOpen } from "../../src/modules/creator-network/Marketplace";

function wrap(children: ReactNode) {
  const user = {
    role: "BRAND",
    id: "brand",
    email: "user@example.invalid",
    timezone: "UTC",
    language: "en",
  } as const;
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Session.Provider
          value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
        >
          {children}
        </Session.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("sends every discovery facet with encoded search values and stable sorting", async () => {
  const fetch = vi.fn<(path: string) => Promise<Response>>(async () => Response.json([]));
  vi.stubGlobal("fetch", fetch);
  const { container } = wrap(<Discovery />);
  await screen.findByText(/No public creator profiles/);
  const query = {
    q: "Gaming & tech",
    niche: "Gaming",
    platform: "YOUTUBE",
    location: "New Delhi",
    language: "hi",
    follower_tier: "MICRO",
    pricing_tier: "12000_39999",
    min_avg_views: "1200",
    min_engagement: "2.5",
    consistency: "CONSISTENT",
    audience_fit: "Mobile + PC",
  };
  for (const [name, value] of Object.entries(query))
    fireEvent.change(container.querySelector('[name="' + name + '"]')!, { target: { value } });
  fireEvent.click(screen.getByText("Apply filters"));
  fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "followers" } });
  await waitFor(() => {
    const url = new URL(fetch.mock.calls.at(-1)![0], "https://example.invalid");
    expect(url.pathname).toBe("/api/v1/creators");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      ...query,
      sort: "followers",
      direction: "asc",
      offset: "0",
      limit: "13",
    });
  });
});
it("fails closed for demographics even if a denied response contains private fields", () => {
  const data = {
    creator_id: "creator",
    has_private_consent: false,
    audience_insights: [
      {
        platform: "YOUTUBE",
        display_name: "Sensitive",
        segments: [{ age_group: "age25-34", viewer_percentage: 12.5 }],
      },
    ],
  };
  const view = wrap(<AudiencePanel data={data} />);
  screen.getByText("Request Creator Consent");
  expect(view.container.textContent).not.toMatch(/age25|Sensitive|12.5/);
  view.unmount();
  wrap(<AudiencePanel data={{ ...data, has_private_consent: true }} />);
  screen.getByText("age25-34");
});
it.each(["DISABLED", "NOT_CONFIGURED", "READY"])(
  "reports %s separately from connection and never shows revoked grants",
  (status) => {
    const act = vi.fn();
    render(
      <SocialCards
        providers={[{ platform: "TIKTOK", status, capabilities: ["profile"], required_scopes: [] }]}
        accounts={[
          {
            id: "old",
            platform: "TIKTOK",
            display_name: null,
            sync_status: "DISCONNECTED",
            last_synced_at: null,
            revoked_at: "2025-01-01",
            scopes: ["revoked-scope"],
          },
        ]}
        busy={false}
        act={act}
      />,
    );
    screen.getByText("Disconnected");
    screen.getByText(
      { DISABLED: "Disabled", NOT_CONFIGURED: "Not Configured", READY: "Ready" }[status]!,
    );
    expect(screen.queryByText("revoked-scope")).toBeNull();
    screen.getByText(/No private analytics/);
    const button = screen.getByRole("button", { name: "Reconnect" }) as HTMLButtonElement;
    expect(button.disabled).toBe(status !== "READY");
    fireEvent.click(button);
    expect(act).toHaveBeenCalledTimes(status === "READY" ? 1 : 0);
  },
);
it("excludes unverified, overdue and closed opportunities at render time", () => {
  const offer = {
    status: "VERIFIED_WITH_LIMITATIONS",
    review_due_at: "2026-12-01",
    application_deadline: null,
  };
  const now = Date.parse("2026-11-01");
  expect(isOpen(offer, now)).toBe(true);
  expect(isOpen({ ...offer, status: "AI_PRECHECKED" }, now)).toBe(false);
  expect(isOpen({ ...offer, application_deadline: "2026-10-01" }, now)).toBe(false);
  expect(isOpen(offer, Date.parse(offer.review_due_at))).toBe(false);
});
