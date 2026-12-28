import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import RubberSpheres from "../../src/components/landing/RubberSpheres";

const scene = vi.hoisted(() => ({ setActive: vi.fn(), dispose: vi.fn() }));
const mount = vi.hoisted(() => vi.fn());
vi.mock("../../src/components/landing/rubberScene", () => ({ mountSpheres: mount }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

function setup(motionEnabled: boolean) {
  const media = Object.assign(new EventTarget(), { matches: motionEnabled });
  vi.stubGlobal("matchMedia", () => media);
  vi.stubGlobal("ResizeObserver", class {});
  let intersect: (entries: { isIntersecting: boolean }[]) => void;
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(callback: typeof intersect) {
        intersect = callback;
      }
      observe() {}
      disconnect() {}
    },
  );
  const view = render(<RubberSpheres />);
  return {
    ...view,
    media,
    visible: (isIntersecting: boolean) => act(() => intersect([{ isIntersecting }])),
  };
}

it("keeps the illustration decorative and static for reduced motion", () => {
  const view = setup(false);
  view.visible(true);
  expect(view.container.firstElementChild?.getAttribute("aria-hidden")).toBe("true");
  expect(view.container.querySelectorAll("svg")).toHaveLength(2);
  expect(mount).not.toHaveBeenCalled();
});

it("loads once in view, pauses offscreen and disposes on navigation", async () => {
  mount.mockReturnValue(scene);
  const view = setup(true);
  expect(mount).not.toHaveBeenCalled();
  view.visible(true);
  await waitFor(() => expect(scene.setActive).toHaveBeenLastCalledWith(true));
  view.visible(false);
  expect(scene.setActive).toHaveBeenLastCalledWith(false);
  view.visible(true);
  expect(mount).toHaveBeenCalledTimes(1);
  view.media.matches = false;
  view.media.dispatchEvent(new Event("change"));
  expect(scene.setActive).toHaveBeenLastCalledWith(false);
  view.unmount();
  expect(scene.dispose).toHaveBeenCalledTimes(1);
});
