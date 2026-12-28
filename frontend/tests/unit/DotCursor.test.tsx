import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import DotCursor from "../../src/components/landing/DotCursor";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("does not initialize a canvas when pointer animation is unavailable", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  const { container } = render(<DotCursor />);
  expect(container.querySelector("canvas")).toBeNull();
});

it("only replaces a mouse cursor and restores it when motion preferences change", () => {
  const media = Object.assign(new EventTarget(), { matches: true });
  vi.stubGlobal("matchMedia", () => media);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    setTransform: vi.fn(),
  } as unknown as CanvasRenderingContext2D);
  vi.stubGlobal(
    "requestAnimationFrame",
    vi.fn(() => 17),
  );
  const cancel = vi.fn();
  vi.stubGlobal("cancelAnimationFrame", cancel);
  const { container } = render(<DotCursor />);
  function pointer(pointerType: string) {
    const event = new MouseEvent("pointermove");
    Object.defineProperty(event, "pointerType", { value: pointerType });
    fireEvent(window, event);
  }
  expect(container.hasAttribute("data-dot-active")).toBe(false);
  pointer("mouse");
  expect(container.hasAttribute("data-dot-active")).toBe(true);
  pointer("touch");
  expect(container.hasAttribute("data-dot-active")).toBe(false);
  pointer("mouse");
  act(() => {
    media.matches = false;
    media.dispatchEvent(new Event("change"));
  });
  expect(cancel).toHaveBeenCalledWith(17);
  expect(container.querySelector("canvas")).toBeNull();
  pointer("mouse");
  expect(container.hasAttribute("data-dot-active")).toBe(false);
});
