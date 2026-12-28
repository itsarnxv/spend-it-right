// Dot Cursor — Originkit. Adapted for the Spend It Right landing page.
import { useEffect, useRef, useState, type CSSProperties } from "react";

type Props = {
  label?: boolean;
  labelText?: string;
  labelColor?: string;
  labelFont?: CSSProperties;
  headColor?: string;
  trailColor?: string;
  size?: number;
  trailLength?: number;
  trailThickness?: number;
  style?: CSSProperties;
};

const DEFAULT_LABEL_FONT: CSSProperties = {
  fontFamily: "Inter Variable, sans-serif",
  fontWeight: 400,
  fontSize: "48px",
  lineHeight: "1.5em",
  letterSpacing: "0em",
  textAlign: "left",
};

// Exponential follow lag in seconds.
const FOLLOW_TAU = 0.01;
// Dot ⇄ ring morph rate, pinned to 10.
const SNAPPINESS = 10;
// Ring stroke and link underline weight.
const BORDER_WIDTH = 2;
// Ring diameter as a multiple of the dot size.
const HOVER_SCALE = 3.3;

const DEFAULTS = {
  label: true,
  labelText: "",
  labelColor: "#FFFFFF",
  headColor: "#9FFFCB",
  trailColor: "#15DCE7",
  size: 24,
  // 1 = a stub … 20 = a long comet tail (× 40ms, so 5 = 200ms)
  trailLength: 10,
  // 1 = hairline … 20 = as wide as the dot
  trailThickness: 12,
};

/** Re-alphas a hex, rgb() or rgba() color string. */
function withAlpha(input: string, alpha: number) {
  const a = Math.max(0, Math.min(1, alpha));
  if (typeof input !== "string") return `rgba(0,0,0,${a})`;
  const s = input.trim();

  const hex = s.match(/^#([0-9a-f]{3,8})$/i);
  if (hex) {
    let h = hex[1];
    if (h.length === 3 || h.length === 4) {
      h = h
        .split("")
        .map((c) => c + c)
        .join("");
    }
    const n = parseInt(h.slice(0, 6), 16);
    if (!Number.isFinite(n)) return `rgba(0,0,0,${a})`;
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }

  const rgb = s.match(/^rgba?\(([^)]+)\)/i);
  if (rgb) {
    const parts = rgb[1].split(",").map((v) => parseFloat(v));
    if (parts.length >= 3 && parts.slice(0, 3).every(Number.isFinite)) {
      return `rgba(${parts[0]},${parts[1]},${parts[2]},${a})`;
    }
  }
  return `rgba(0,0,0,${a})`;
}

const HIDE_SELECTOR = '[aria-label~="trail{hide}"],[data-framer-name~="trail{hide}"]';
const LINK_SELECTOR = '[aria-label~="trail{link}"],[data-framer-name~="trail{link}"]';
const RING_SELECTOR = 'a,button,summary,[role="button"]';

export default function DotCursor(props: Props) {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    const media = window.matchMedia?.(
      "(any-hover: hover) and (any-pointer: fine) and (prefers-reduced-motion: no-preference) and (forced-colors: none)",
    );
    if (!media) return;
    const update = () => setEnabled(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return enabled ? <CursorLayer {...props} /> : null;
}

function CursorLayer(props: Props) {
  const {
    headColor = DEFAULTS.headColor,
    trailColor = DEFAULTS.trailColor,
    size = DEFAULTS.size,
    trailLength = DEFAULTS.trailLength,
    trailThickness = DEFAULTS.trailThickness,
    label = DEFAULTS.label,
    labelText = DEFAULTS.labelText,
    labelColor = DEFAULTS.labelColor,
    style,
  } = props;

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);

  const labelFont = { ...DEFAULT_LABEL_FONT, ...props.labelFont };
  useEffect(() => {
    const canvas = canvasRef.current;
    const host = frameRef.current;
    const site = host?.parentElement;
    if (!canvas || !host || !site) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let raf = 0,
      last = 0,
      idleAt = 0;
    const trailMs = Math.max(1, trailLength) * 40;
    // Let the morph settle and the trail fade, then stop drawing until the next event.
    function wake() {
      const now = performance.now();
      idleAt = now + Math.max(650, trailMs + 120);
      if (!raf) {
        last = now - 16;
        raf = requestAnimationFrame(frame);
      }
    }
    let w = 1;
    let h = 1;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = Math.max(1, host.clientWidth);
      h = Math.max(1, host.clientHeight);
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (inside) refresh();
    };

    let ballX = 0,
      ballY = 0,
      targetX = 0,
      targetY = 0;
    let radius = size / 2,
      fillOpacity = 1,
      strokeOpacity = 0,
      lineOpacity = 0,
      lineWidth = 0;
    let inside = false,
      hitDirty = false,
      overRing = false,
      overHide = false;
    let linkEl: Element | null = null;
    type Point = { x: number; y: number; age: number };
    let points: Point[] = [];
    function leave() {
      if (!inside) return;
      inside = false;
      site?.removeAttribute("data-dot-active");
      wake();
    }
    function move(event: PointerEvent) {
      const { clientX: x, clientY: y } = event;
      if (event.pointerType !== "mouse" || x < 0 || y < 0 || x >= w || y >= h) {
        leave();
        return;
      }
      if (!inside) {
        inside = true;
        ballX = x;
        ballY = y;
        points = [];
        site?.setAttribute("data-dot-active", "");
      }
      targetX = x;
      targetY = y;
      hitDirty = true;
      wake();
    }
    const refresh = () => {
      if (!inside) return;
      hitDirty = true;
      wake();
    };
    const frame = (now: number) => {
      raf = 0;
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      ctx.clearRect(0, 0, w, h);
      if (hitDirty) {
        const el = document.elementFromPoint(targetX, targetY);
        overHide = !!el?.closest(HIDE_SELECTOR);
        linkEl = el?.closest(LINK_SELECTOR) ?? null;
        overRing = !!el?.closest(RING_SELECTOR);
        hitDirty = false;
      }
      if (overHide) {
        points = [];
        return;
      }
      // The fixed canvas and the hit-test coordinates both use viewport pixels.
      const followEase = 1 - Math.exp(-dt / FOLLOW_TAU);
      ballX += (targetX - ballX) * followEase;
      ballY += (targetY - ballY) * followEase;
      const link = linkEl?.getBoundingClientRect();
      const isLink = !!link;
      // Trail — sampled at the dot, aged out by wall time, drawn as ONE
      // tapered ribbon filled in a single pass so caps never composite
      // twice and bead the line.
      if (!isLink) {
        // Outside the window nothing new is laid down, but what is
        // already there keeps ageing — so the tail fades over its own
        // lifetime instead of blinking out the moment you leave.
        if (inside) points.push({ x: ballX, y: ballY, age: 0 });
        for (const pt of points) pt.age += dt * 1000;
        points = points.filter((pt) => pt.age < trailMs);

        const n = points.length;
        if (n > 1) {
          const maxHalf = Math.max(0.5, ((trailThickness / 20) * size) / 2);
          // Offset each sample along its own normal; the width falls
          // to zero at the oldest point, so the tail comes to a tip.
          const lx: number[] = [];
          const ly: number[] = [];
          const rx: number[] = [];
          const ry: number[] = [];
          // Carried forward so a stationary run of samples (zero
          // direction) reuses the last good normal instead of
          // collapsing the ribbon.
          let nx = 0;
          let ny = 0;
          for (let i = 0; i < n; i++) {
            const prev = points[Math.max(0, i - 1)];
            const next = points[Math.min(n - 1, i + 1)];
            const dx = next.x - prev.x;
            const dy = next.y - prev.y;
            const len = Math.hypot(dx, dy);
            if (len > 0.0001) {
              nx = -dy / len;
              ny = dx / len;
            }
            const t = Math.max(0, Math.min(1, 1 - points[i].age / trailMs));
            const half = maxHalf * t;
            lx.push(points[i].x + nx * half);
            ly.push(points[i].y + ny * half);
            rx.push(points[i].x - nx * half);
            ry.push(points[i].y - ny * half);
          }

          ctx.beginPath();
          ctx.moveTo(lx[0], ly[0]);
          for (let i = 1; i < n; i++) ctx.lineTo(lx[i], ly[i]);
          for (let i = n - 1; i >= 0; i--) ctx.lineTo(rx[i], ry[i]);
          ctx.closePath();
          ctx.fillStyle = trailColor;
          ctx.fill();
        }
      } else {
        points = [];
      }

      if (now < idleAt && (inside || points.length)) raf = requestAnimationFrame(frame);
      if (!inside) return;
      if (link) {
        ballX = link.left + link.width / 2;
        ballY = link.bottom;
      }
      const lineTargetWidth = link?.width ?? 0;
      // State morphs. Exponential smoothing so the rate is frame-rate
      // independent.
      const ease = 1 - Math.exp(-dt * (SNAPPINESS * 1.5));
      const targetRadius = overRing || isLink ? (size * HOVER_SCALE) / 2 : size / 2;
      radius += (targetRadius - radius) * ease;
      fillOpacity += ((overRing || isLink ? 0 : 1) - fillOpacity) * ease;
      strokeOpacity += ((overRing && !isLink ? 1 : 0) - strokeOpacity) * ease;
      lineOpacity += ((isLink ? 1 : 0) - lineOpacity) * ease;
      lineWidth += (lineTargetWidth - lineWidth) * ease;

      if (isLink && link && lineOpacity > 0.01) {
        const y = link.bottom + 1;
        const startX = link.left + (link.width - lineWidth) / 2;
        ctx.beginPath();
        ctx.moveTo(startX, y);
        ctx.lineTo(startX + lineWidth, y);
        ctx.strokeStyle = withAlpha(headColor, lineOpacity);
        ctx.lineWidth = BORDER_WIDTH;
        ctx.lineCap = "round";
        ctx.stroke();
      } else {
        ctx.beginPath();
        ctx.arc(ballX, ballY, Math.max(0.5, radius), 0, Math.PI * 2);
        // A fine black edge keeps the mint pointer visible on white and yellow.
        ctx.strokeStyle = withAlpha("#000", Math.max(fillOpacity, strokeOpacity));
        ctx.lineWidth = BORDER_WIDTH + 2 * strokeOpacity;
        ctx.stroke();
        if (strokeOpacity > 0.01) {
          ctx.strokeStyle = withAlpha(headColor, strokeOpacity);
          ctx.lineWidth = BORDER_WIDTH;
          ctx.stroke();
        }
        if (fillOpacity > 0.01) {
          ctx.fillStyle = withAlpha(headColor, fillOpacity);
          ctx.fill();
        }
      }
    };
    resize();
    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("pointerdown", move, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    window.addEventListener("blur", leave);
    window.addEventListener("resize", resize);
    window.addEventListener("scroll", refresh, { passive: true });
    return () => {
      cancelAnimationFrame(raf);
      site.removeAttribute("data-dot-active");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerdown", move);
      document.documentElement.removeEventListener("pointerleave", leave);
      window.removeEventListener("blur", leave);
      window.removeEventListener("resize", resize);
      window.removeEventListener("scroll", refresh);
    };
  }, [headColor, trailColor, trailLength, trailThickness, size]);
  return (
    <div className="dot-cursor" ref={frameRef} aria-hidden="true" style={style}>
      {label && labelText && <span style={{ ...labelFont, color: labelColor }}>{labelText}</span>}
      <canvas ref={canvasRef} />
    </div>
  );
}
