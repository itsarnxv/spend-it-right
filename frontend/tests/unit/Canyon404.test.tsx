import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { App } from "../../src/app/routes/App";
import { ErrorBoundary } from "../../src/app/routes/ErrorBoundary";
import Canyon404, { PageFailure } from "../../src/components/ui/404";
import { RequestError, Session } from "../../src/services/session";
import type { ReactNode } from "react";

function visit(path: string, content: ReactNode = <App />) {
  return render(
    <MemoryRouter
      initialEntries={[path]}
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <ErrorBoundary>
        <Session.Provider
          value={{ user: null, pending: false, failed: false, signIn: vi.fn(), signOut: vi.fn() }}
        >
          {content}
        </Session.Provider>
      </ErrorBoundary>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("renders the complete canyon at unmatched nested addresses", () => {
  const { container } = visit("/missing/deep/link");
  screen.getByRole("heading", { name: "Not Found" });
  expect(screen.getByRole("link", { name: "go back home" }).getAttribute("href")).toBe("/");
  expect(container.querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 2000 720");
  expect(container.querySelectorAll("g.cactus")).toHaveLength(29);
  expect(container.querySelectorAll("g.cactus path")).toHaveLength(87);
  expect(container.querySelector("svg text")?.textContent).toBe("404");
  expect(screen.queryByText("Admin & Data Operations")).toBeNull();
});

it("allows numeric codes, custom copy and retry without leaving the route", () => {
  const retry = vi.fn();
  visit(
    "/",
    <Canyon404
      errorCode={502}
      title="Gateway"
      subtitle="Gateway offline"
      homeText="Home"
      retry={retry}
    />,
  );
  screen.getByText("502");
  screen.getByText("Gateway offline");
  screen.getByRole("heading", { name: "Gateway" });
  screen.getByRole("link", { name: "Home" });
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(retry).toHaveBeenCalledOnce();
});

it("moves all seven layers at their original depths and cancels pending frames", () => {
  vi.useFakeTimers();
  try {
    const { container, unmount } = visit("/404");
    fireEvent.mouseMove(window, { clientX: window.innerWidth, clientY: 0 });
    act(() => vi.advanceTimersByTime(30));
    const layers = container.querySelectorAll<SVGElement>("svg > g, svg > text");
    expect(Array.from(layers, (l) => l.style.transform)).toEqual(
      [-240, -150, -80, -20, 80, 150, 300].map((d) => `translate(${d / 2}px,${-d / 2}px)`),
    );
    fireEvent.mouseMove(window, { clientX: 0, clientY: 0 });
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  } finally {
    vi.useRealTimers();
  }
});

it("keeps the scene still for reduced motion", () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  const request = vi.fn();
  vi.stubGlobal("requestAnimationFrame", request);
  visit("/404");
  fireEvent.mouseMove(window, { clientX: 20, clientY: 30 });
  expect(request).not.toHaveBeenCalled();
});

it("handles runtime errors without exposing details and recovers when navigating", () => {
  visit(
    "/terms",
    <Routes>
      <Route path="/terms" element={<p>Terms</p>} />
      <Route path="/" element={<h1>Home</h1>} />
    </Routes>,
  );
  act(() => {
    window.dispatchEvent(new ErrorEvent("error", { error: new Error("sensitive details") }));
  });
  screen.getByRole("heading", { name: "System Crash" });
  expect(screen.queryByText("sensitive details")).toBeNull();
  fireEvent.click(screen.getByRole("link", { name: "go back home" }));
  screen.getByRole("heading", { name: "Home" });
});

it("handles unhandled rejections and ignores cancelled requests", () => {
  visit("/privacy");
  const reject = (reason: unknown) =>
    act(() => {
      window.dispatchEvent(Object.assign(new Event("unhandledrejection"), { reason }));
    });
  reject(new DOMException("Cancelled", "AbortError"));
  screen.getByRole("heading", { name: "Privacy Policy" });
  reject(new RequestError(503));
  screen.getByText("503");
  screen.getByRole("heading", { name: "Unavailable" });
});

it("keeps page failure codes, retry and scroll cleanup", () => {
  const retry = vi.fn();
  const view = visit("/", <PageFailure error={new RequestError(429)} retry={retry} />);
  screen.getByText("429");
  screen.getByRole("link", { name: "check system status" });
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(retry).toHaveBeenCalledOnce();
  fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.documentElement.style.overflow).toBe("");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(retry).toHaveBeenCalledTimes(2);
  view.unmount();
  expect(document.documentElement.style.overflow).toBe("");
});
