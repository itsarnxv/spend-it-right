import { it, expect } from "vitest";
import {
  formatINR,
  formatDate,
  profileValue,
  readableMessage,
  pretty,
} from "../../src/services/format";

it("keeps financial values consistent and preserves missing observations", () => {
  expect([1000000, 350000, 12000, 0, null].map(formatINR)).toEqual([
    "₹10,00,000",
    "₹3,50,000",
    "₹12,000",
    "₹0",
    "—",
  ]);
  expect(readableMessage("INR 350,000 · AVOID_LIST_CONFLICT")).toBe(
    "₹3,50,000 · Conflict with the avoid list",
  );
  expect(formatDate("2026-02-01")).toBe("1 Feb 2026");
  expect(profileValue("custom_rates", { post: 123456 })).toBe("Post · ₹1,23,456");
});
it("translates machine values without exposing enum keys", () => {
  expect(
    [
      "VERIFIED_WITH_LIMITATIONS",
      "ABNORMAL_SPIKE",
      "COMPETITION_RATE_CARD",
      "TRACKED_DIRECT",
      "final_test",
    ].map(pretty),
  ).toEqual([
    "Verified (Limitations Apply)",
    "Unusual Performance Spike",
    "Standard Rate Card",
    "Tracked Direct",
    "Final test",
  ]);
});
