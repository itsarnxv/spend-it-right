import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { Landing } from "../../src/modules/Landing";
import { Session, type Role } from "../../src/services/session";

function landing(role?: Role) {
  const user = role
    ? { id: "test", email: "test@example.com", role, language: "en", timezone: "UTC" }
    : null;
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Session.Provider
        value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
      >
        <Landing />
      </Session.Provider>
    </MemoryRouter>,
  );
}
afterEach(cleanup);
it("directs visitors into brand registration and explains evidence checks", () => {
  landing();
  screen.getByRole("heading", { level: 1, name: "Make every rupee count. Smarter." });
  expect(screen.queryByText(/3 ML Agents \+ TrustGate Live/i)).toBeNull();
  expect(screen.getByRole("link", { name: /start campaign/i }).getAttribute("href")).toBe(
    "/register?role=BRAND",
  );
  const summary = screen.getByText("How does TrustGate verify products?");
  const details = summary.closest("details");
  expect(details?.open).toBe(false);
  fireEvent.click(summary);
  expect(details?.open).toBe(true);
  fireEvent.click(summary);
  expect(details?.open).toBe(false);
  for (const name of [
    "Instagram",
    "YouTube",
    "TikTok",
    "Facebook",
    "LinkedIn",
    "Meta Ad Library",
    "OR-Tools ILP",
    "Neo4j Graph",
  ])
    screen.getByText(name);
});
it.each(["BRAND", "AGENCY"] as const)("links %s users directly to the campaign studio", (role) => {
  landing(role);
  expect(screen.getByRole("link", { name: /start campaign/i }).getAttribute("href")).toBe(
    "/campaigns/new",
  );
});
it("keeps the campaign studio action out of the creator landing page", () => {
  landing("INFLUENCER");
  expect(screen.queryByRole("link", { name: /start campaign/i })).toBeNull();
  expect(screen.getByRole("link", { name: /open dashboard/i }).getAttribute("href")).toBe(
    "/dashboard",
  );
});
