import { StrictMode } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import IntroSplash from "../../src/components/landing/IntroSplash";

const key = "sir_intro_seen";
const tick = (ms: number) =>
  act(() => {
    vi.advanceTimersByTime(ms);
  });
let motion: EventTarget & { matches: boolean };

beforeEach(() => {
  vi.useFakeTimers();
  motion = Object.assign(new EventTarget(), { matches: false });
  vi.stubGlobal("matchMedia", (query: string) => {
    expect(query).toBe("(prefers-reduced-motion: reduce)");
    return motion;
  });
});

afterEach(() => {
  cleanup();
  sessionStorage.removeItem(key);
  document.body.style.overflow = "";
  document.documentElement.style.overflow = "";
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("traces all twelve letters and their counters, then reveals the page once per session", () => {
  const first = render(
    <StrictMode>
      <IntroSplash />
    </StrictMode>,
  );
  const svg = screen.getByRole("img", { name: "Spend It Right" });
  expect(svg.querySelectorAll("g")).toHaveLength(12);
  expect(svg.querySelectorAll('path[pathLength="1"]')).toHaveLength(15);
  expect(svg.getAttribute("stroke-width")).toBe("2");
  expect(screen.getByRole("button", { name: "SKIP INTRO [ESC]" })).toBeTruthy();
  expect(document.body.style.overflow).toBe("hidden");
  const dialog = screen.getByRole("dialog");
  tick(1849);
  expect(dialog.dataset.leaving).toBe("false");
  tick(1);
  expect(dialog.dataset.leaving).toBe("true");
  tick(549);
  expect(sessionStorage.getItem(key)).toBeNull();
  tick(1);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.body.style.overflow).toBe("");
  expect(sessionStorage.getItem(key)).toBe("1");
  first.unmount();
  render(<IntroSplash />);
  expect(screen.queryByRole("dialog")).toBeNull();
  render(<IntroSplash replay />);
  expect(screen.getByRole("dialog")).toBeTruthy();
});

it.each(["Escape", "button", "wordmark", "background"])("starts a single wipe on %s", (target) => {
  render(<IntroSplash />);
  if (target === "Escape") fireEvent.keyDown(window, { key: "Escape" });
  else
    fireEvent.click(
      screen.getByRole(target === "wordmark" ? "img" : target === "background" ? "dialog" : target),
    );
  expect(sessionStorage.getItem(key)).toBe("1");
  expect(screen.getByRole("dialog").dataset.leaving).toBe("true");
  tick(300);
  fireEvent.keyDown(window, { key: "Escape" });
  tick(250);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.documentElement.style.overflow).toBe("");
});

it("bypasses even a requested replay with reduced motion", () => {
  motion.matches = true;
  render(<IntroSplash replay />);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.body.style.overflow).toBe("");
});

it("immediately releases the page when motion is reduced during playback", () => {
  render(<IntroSplash />);
  motion.matches = true;
  act(() => {
    motion.dispatchEvent(new Event("change"));
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.body.style.overflow).toBe("");
});

it("restores previous scroll styles and cancels timers on early navigation", () => {
  document.documentElement.style.overflow = "auto";
  document.body.style.overflow = "scroll";
  const view = render(<IntroSplash />);
  view.unmount();
  tick(3000);
  expect(document.documentElement.style.overflow).toBe("auto");
  expect(document.body.style.overflow).toBe("scroll");
  expect(sessionStorage.getItem(key)).toBeNull();
});
