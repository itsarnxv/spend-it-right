import { render, fireEvent, screen, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, it, expect, vi } from "vitest";
import { ExpandingEngineAccordion } from "../../src/components/landing/ExpandingEngineAccordion";
import { Session, type User } from "../../src/services/session";
import { engineLink } from "../../src/app/navigation/engineLink";

const brand: User = {
  id: "test",
  email: "test@example.com",
  role: "BRAND",
  language: "en",
  timezone: "UTC",
};
const creator: User = { ...brand, role: "INFLUENCER" };

function setup(user: User | null = null) {
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Session.Provider
        value={{ user, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
      >
        <ExpandingEngineAccordion />
      </Session.Provider>
    </MemoryRouter>,
  );
  return screen.getAllByRole("button");
}
afterEach(cleanup);

it("keeps all four disclosures closed until interaction and identifies each example", () => {
  const buttons = setup();
  expect(buttons).toHaveLength(4);
  expect(screen.queryByRole("link")).toBeNull();
  ["scout", "intel", "audit", "plan"].forEach((key, i) => {
    fireEvent.click(buttons[i]);
    expect(buttons.filter((b) => b.getAttribute("aria-expanded") === "true")).toEqual([buttons[i]]);
    screen.getByText("Illustrative example");
    const heading = screen.getByRole("heading", { level: 2 });
    expect(heading.nextElementSibling).toBe(screen.getByRole("link"));
    expect(screen.getByRole("link", { name: /Launch agent/i }).getAttribute("href")).toBe(
      "/login?engine=" + key,
    );
  });
  screen.getByText("Total budget: ₹10,00,000");
  fireEvent.click(buttons[3]);
  expect(screen.queryByText("Illustrative example")).toBeNull();
});

it("supports switching with the arrow keys, returning focus on Escape and opening the audit", () => {
  const [scout, , audit, plan] = setup(brand);
  fireEvent.keyDown(scout, { key: "ArrowLeft" });
  expect(document.activeElement).toBe(plan);
  expect(screen.getByRole("link").getAttribute("href")).toBe("/campaigns/new");
  fireEvent.keyDown(plan, { key: "ArrowUp" });
  const link = screen.getByRole("link");
  expect(link.getAttribute("href")).toBe("/ai-command-center?engine=audit");
  fireEvent.keyDown(link, { key: "Escape" });
  expect(document.activeElement).toBe(audit);
  expect(screen.queryByRole("link")).toBeNull();
});

it("previews on mouse hover, restores a pinned panel on exit and ignores touch hover", () => {
  const [scout, intel] = setup();
  // jsdom does not consistently implement the PointerEvent constructor.
  const hover = (pointerType: string) => {
    const event = new MouseEvent("pointermove", { bubbles: true });
    Object.defineProperty(event, "pointerType", { value: pointerType });
    fireEvent(intel, event);
  };
  fireEvent.click(scout);
  hover("touch");
  expect(scout.getAttribute("aria-expanded")).toBe("true");
  hover("mouse");
  expect(intel.getAttribute("aria-expanded")).toBe("true");
  fireEvent.pointerOut(intel);
  expect(scout.getAttribute("aria-expanded")).toBe("true");
});

it("resolves launch destinations by role and never accepts a redirect URL", () => {
  expect(engineLink("scout", creator).to).toBe("/trends");
  expect(engineLink("intel", creator).to).toBe("/creators/test/passport");
  expect(engineLink("intel", brand).to).toBe("/creators");
  expect(engineLink("audit", creator).to).toBe("/intelligence");
  expect(engineLink("plan", creator).to).toBe("/marketplace");
  expect(engineLink("https://example.com", brand).to).toBe("/dashboard");
});
