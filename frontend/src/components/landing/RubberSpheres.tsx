import { useEffect, useRef } from "react";

// A static, local illustration also covers reduced motion and unavailable WebGL.
const circles = [
  [37, 35, 32, "cyan"],
  [87, 77, 37, "pink"],
  [89, 153, 29, "mint"],
  [24, 166, 38, "lav"],
  [71, 210, 33, "cyan"],
  [16, 94, 34, "coral"],
  [51, 116, 34, "pink"],
  [100, 125, 19, "lav"],
] as const;

function SpherePrint() {
  return (
    <svg viewBox="0 0 127 246" focusable="false">
      {circles.map(([x, y, r, color]) => (
        <g key={x} transform={"translate(" + x + " " + y + ") scale(" + r / 32 + ")"}>
          <circle r="32" fill={"var(--" + color + ")"} stroke="black" strokeWidth="2" />
          <path d="M-27 15A31 31 0 0 0 27 -15A34 34 0 0 1 -27 15" opacity=".17" />
          <ellipse cx="-12" cy="-14" rx="8" ry="5" transform="rotate(-35 -12 -14)" fill="white" />
        </g>
      ))}
    </svg>
  );
}

export default function RubberSpheres() {
  const field = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const host = field.current;
    if (!host || !window.IntersectionObserver || !window.ResizeObserver || !window.matchMedia)
      return;
    const motion = window.matchMedia(
      "(prefers-reduced-motion: no-preference) and (forced-colors: none)",
    );
    let inView = false;
    let disposed = false;
    let scene: ReturnType<typeof import("./rubberScene").mountSpheres>;
    let loading = false;
    const update = () => {
      if (disposed) return;
      const active = motion.matches && inView && !document.hidden;
      if (scene) {
        scene.setActive(active);
        return;
      }
      if (!active || loading) return;
      loading = true;
      void import("./rubberScene")
        .then(({ mountSpheres }) => {
          if (disposed || !motion.matches || !inView || document.hidden) {
            loading = false;
            return;
          }
          scene = mountSpheres(host);
          scene?.setActive(true);
        })
        .catch((error: unknown) => {
          // Loading the optional illustration should never interrupt navigation.
          console.warn("Using the static sphere illustration.", error);
        });
    };
    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      update();
    });
    observer.observe(host);
    motion.addEventListener("change", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      disposed = true;
      observer.disconnect();
      document.removeEventListener("visibilitychange", update);
      motion.removeEventListener("change", update);
      scene?.dispose();
    };
  }, []);
  return (
    <div className="rubber-field" ref={field} aria-hidden="true">
      <SpherePrint />
      <SpherePrint />
    </div>
  );
}
