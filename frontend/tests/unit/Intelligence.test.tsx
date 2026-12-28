import { cleanup, render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import { afterEach, it, expect, vi } from "vitest";
import { buildSeries, ForecastChart, type Topic } from "../../src/modules/trend-explorer/Explorer";
import { AdCard, Disclosure } from "../../src/modules/advertisement-intelligence/Ads";
import { GraphExplorer, type GraphData } from "../../src/modules/knowledge-graph/Graph";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
it("keeps the four forecasts and interval strictly after solid observed values", async () => {
  const topic: Topic = {
    topic_id: 1,
    label: "Test",
    eligible: true,
    history: [1, 4, 3, 2, 3, 5, 2, 4],
    forecast: [4, 6, 5, 8],
    lower: [3, 4, 3, 7],
    upper: [6, 7, 9, 10],
    growth_rate: 9 / 14,
    growth_delta: 9,
    related_creators: [],
    related_brands: [],
    brand_data_available: false,
  };
  const origin = "2025-02-01T00:00:00Z";
  const rows = buildSeries(topic, origin);
  expect(rows.filter((x) => x.observed !== null).map((x) => x.observed)).toEqual(topic.history);
  expect(rows.slice(0, -4).every((x) => x.forecast === null && x.interval === null)).toBe(true);
  expect(rows.slice(-4).map((x) => x.forecast)).toEqual(topic.forecast);
  expect(rows.slice(-4).every((x) => x.observed === null)).toBe(true);
  expect(rows.at(-4)).toMatchObject({ week: "2025-02-01", interval: [3, 6], previous: 3 });
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
      unobserve() {}
    },
  );
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 680, 300));
  const { container } = render(<ForecastChart topic={topic} origin={origin} />);
  const curve = (name: string) => container.querySelector("." + name + " .recharts-line-curve");
  await waitFor(() => expect(curve("forecast-line")?.getAttribute("stroke-dasharray")).toBe("6 4"));
  expect(curve("observed-line")?.getAttribute("stroke-dasharray")).toBeNull();
  expect(
    container.querySelector(".forecast-interval .recharts-area-area")?.getAttribute("fill"),
  ).toBe("#8adacb");
  fireEvent.click(screen.getByRole("checkbox"));
  screen.getByText("4 weeks earlier", { selector: "span" });
  fireEvent.click(screen.getByLabelText("Zoom in"));
  expect(container.querySelectorAll("tbody tr").length).toBeLessThan(rows.length);
  fireEvent.click(screen.getByLabelText("Reset view"));
  expect(container.querySelectorAll("tbody tr")).toHaveLength(rows.length);
});
it("keeps the public library notice and only displays allowlisted ad content", () => {
  const ad = {
    platform: "META",
    brand_id: "brand",
    advertiser_name: "Test advertiser",
    ad_external_id: "fixture",
    creative_url: null,
    ad_copy: "Public creative",
    product_category: "Tech",
    cta_text: "Learn more",
    landing_page_url: "https://example.invalid",
    first_seen_at: "2025-02-01T00:00:00Z",
    last_seen_at: "2025-02-02T00:00:00Z",
    data_source_label: "PUBLIC_SNAPSHOT",
    private_spend_available: false,
    spend: "hidden",
    conversions: "hidden",
    impressions: "hidden",
  } as const;
  render(
    <>
      <Disclosure />
      <AdCard ad={ad} />
    </>,
  );
  expect(screen.getByRole("note").textContent).toContain(
    "do not expose private advertiser spend, impressions, or conversion figures",
  );
  expect(screen.getByRole("article").textContent).not.toMatch(
    /spend|conversion|impression|hidden|₹/i,
  );
  expect(screen.queryByRole("columnheader", { name: /spend/i })).toBeNull();
  screen.getByText("Public creative");
  expect(screen.getByRole("link").getAttribute("href")).toBe("https://example.invalid/");
});
it("opens a node inspector with directed ripple evidence and traverses to a neighbor", async () => {
  const data: GraphData = {
    nodes: [
      { id: "Content:a", kind: "Content", label: "Original", properties: {} },
      { id: "Content:b", kind: "Content", label: "Follow-up", properties: {} },
      { id: "Creator:c", kind: "Creator", label: "Creator 1", properties: {} },
    ],
    edges: [
      {
        source: "Content:b",
        target: "Content:a",
        kind: "RIPPLED_FROM",
        properties: {},
        evidence_source: "HASHTAG",
        confidence: 0.88,
      },
    ],
    truncated: false,
  };
  render(<GraphExplorer initial={data} />);
  fireEvent.click(screen.getByLabelText("Ripple chains only"));
  expect(screen.queryByText("Creator 1")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Follow-up/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Relationship inspector" }));
  dialog.getByRole("heading", { name: "Follow-up" });
  dialog.getByText(/Hashtag · 88% confidence/);
  const request = vi.fn(async () => Response.json(data));
  vi.stubGlobal("fetch", request);
  fireEvent.click(dialog.getByRole("button", { name: "Expand neighbors" }));
  await dialog.findByText(/No additional visible/);
  expect(request.mock.calls[0]).toContain(
    "/api/v1/graph/explore?depth=1&limit=150&node_id=Content%3Ab",
  );
  fireEvent.click(dialog.getByRole("button", { name: /Original/ }));
  screen.getByRole("heading", { name: "Original" });
  fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});
