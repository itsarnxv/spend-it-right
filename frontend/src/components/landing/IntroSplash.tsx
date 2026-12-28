import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import "./intro.css";

const seenKey = "sir_intro_seen";
const motionQuery = "(prefers-reduced-motion: reduce)";
const revealAt = 1850;
const wipeMs = 550;
let seenWithoutStorage = false;

function hasSeenIntro() {
  try {
    return sessionStorage.getItem(seenKey) === "1";
  } catch {
    return seenWithoutStorage;
  }
}

function markSeen() {
  try {
    sessionStorage.setItem(seenKey, "1");
  } catch {
    seenWithoutStorage = true;
  }
}

// Each contour has its own normalized length so counters and outer edges finish together.
const i = "M0 0H22V100H0Z";
const t = "M0 0H76V20H49V100H27V20H0Z";
const bowl = "M22 19H39C57 19 57 47 39 47H22Z";
const letters = [
  [
    0,
    "M77 30H55C54 21 48 17 38 17C29 17 23 21 23 27C23 43 78 34 78 69C78 90 62 102 39 102C16 102 0 90 0 68H22C23 79 30 84 40 84C50 84 56 80 56 73C56 56 1 66 1 30C1 11 16 -2 38 -2C60 -2 76 10 77 30Z",
  ],
  [87, "M0 0H40C85 0 85 66 40 66H22V100H0Z", bowl],
  [170, "M0 0H66V20H22V40H61V59H22V80H66V100H0Z"],
  [246, "M0 0H21L58 60V0H80V100H59L22 40V100H0Z"],
  [338, "M0 0H34C65 0 80 19 80 50S65 100 34 100H0Z", "M22 20H33C50 20 57 30 57 50S50 80 33 80H22Z"],
  [458, i],
  [489, t],
  [605, "M0 0H40C61 0 74 12 74 33C74 47 68 57 56 62L78 100H53L34 66H22V100H0Z", bowl],
  [692, i],
  [
    724,
    "M85 32H62C60 23 53 18 44 18C29 18 22 30 22 50S29 82 44 82C56 82 63 75 64 63H43V45H86V55C86 85 70 102 44 102C16 102 0 82 0 50S17 -2 44 -2C67 -2 82 11 85 32Z",
  ],
  [820, "M0 0H22V39H56V0H78V100H56V60H22V100H0Z"],
  [907, t],
] as const;

function Wordmark() {
  return (
    <svg
      role="img"
      aria-label="Spend It Right"
      viewBox="-5 -7 993 114"
      fill="transparent"
      stroke="#FFFFFF"
      strokeWidth={2}
      strokeLinecap="square"
      strokeLinejoin="miter"
    >
      {letters.map(([x, outline, counter]) => (
        <g
          key={x}
          transform={`translate(${x} 0)`}
          className={x >= 605 ? "intro-accent" : undefined}
        >
          <path d={outline} pathLength={1} />
          {counter && <path d={counter} pathLength={1} className="intro-counter" />}
        </g>
      ))}
    </svg>
  );
}

export default function IntroSplash({ replay = false }: { replay?: boolean }) {
  const [visible, setVisible] = useState(
    () => !window.matchMedia?.(motionQuery).matches && (replay || !hasSeenIntro()),
  );
  const [leaving, setLeaving] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const skip = useRef<() => void>(() => {});

  useLayoutEffect(() => {
    const panel = dialog.current;
    if (!visible || !panel) return;
    const motion = window.matchMedia?.(motionQuery);
    const root = document.documentElement;
    const previousRoot = root.style.overflow;
    const previousBody = document.body.style.overflow;
    root.style.overflow = document.body.style.overflow = "hidden";
    if (panel.showModal) panel.showModal();
    else panel.open = true;

    let wipeTimer: number | undefined;
    function finish() {
      markSeen();
      setVisible(false);
    }
    function reveal() {
      if (wipeTimer !== undefined) return;
      setLeaving(true);
      wipeTimer = window.setTimeout(finish, wipeMs);
    }
    skip.current = () => {
      markSeen();
      reveal();
    };
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        skip.current();
      }
    }
    function onMotionChange() {
      if (motion?.matches) finish();
    }
    const drawTimer = window.setTimeout(reveal, revealAt);
    window.addEventListener("keydown", onKey);
    motion?.addEventListener?.("change", onMotionChange);
    return () => {
      clearTimeout(drawTimer);
      clearTimeout(wipeTimer);
      window.removeEventListener("keydown", onKey);
      motion?.removeEventListener?.("change", onMotionChange);
      panel.close?.();
      root.style.overflow = previousRoot;
      document.body.style.overflow = previousBody;
    };
  }, [visible]);

  if (!visible) return null;
  return createPortal(
    <dialog
      ref={dialog}
      aria-label="Opening animation"
      className="intro-splash"
      data-leaving={leaving}
      style={{ animationDuration: `${wipeMs}ms` }}
      onClick={() => skip.current()}
      onCancel={(event) => {
        event.preventDefault();
        skip.current();
      }}
    >
      <Wordmark />
      <span>/// AI INFLUENCER INTELLIGENCE ENGINE</span>
      <button type="button">SKIP INTRO [ESC]</button>
    </dialog>,
    document.body,
  );
}
