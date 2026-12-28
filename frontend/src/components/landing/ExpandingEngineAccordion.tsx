import { useEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowUpRight,
  AudioLines,
  ChartNoAxesCombined,
  GitFork,
  Pin,
  Plus,
  ScanSearch,
} from "lucide-react";
import { Link } from "react-router-dom";
import { engineLink } from "../../app/navigation/engineLink";
import { formatINR } from "../../services/format";
import { useAuth } from "../../services/session";
import "./engine.css";

const budget = formatINR(1_000_000);
const engines = [
  {
    key: "scout",
    name: "Trend Scout",
    icon: ChartNoAxesCombined,
    title: "Predict Next-Month",
    highlight: "Viral Topics",
  },
  {
    key: "intel",
    name: "Influencer Intel",
    icon: AudioLines,
    title: "Quantile Next-Post",
    highlight: "Predictions",
  },
  {
    key: "audit",
    name: "Campaign Auditor",
    icon: ScanSearch,
    title: "Guard Against",
    highlight: "Altered Histories",
  },
  {
    key: "plan",
    name: "Spending Planner",
    icon: GitFork,
    title: "Mathematical",
    highlight: "OR-Tools Optimization",
  },
] as const;

type Engine = (typeof engines)[number]["key"];
const spring = { type: "spring", stiffness: 220, damping: 25 } as const;

// Illustrations supplied in the marketing brief. Never read or write agent results.
function Illustration({ engine }: { engine: Engine }) {
  return (
    <div className="engine-hud">
      <div className="engine-hud-title">Illustrative example</div>
      {engine === "scout" && (
        <>
          <div className="engine-numbers">
            <span>
              Gaming laptops <b>+180%</b>
            </span>
            <span>
              AI tools <b>+350%</b>
            </span>
          </div>
          <svg viewBox="0 0 284 39" aria-hidden="true">
            <path
              d="M0 37H284M0 21H284M0 5H284"
              stroke="white"
              strokeOpacity=".3"
              strokeDasharray="3 5"
            />
            <path
              d="M1 34L21 30 43 33 59 23 83 28 103 20 122 24 144 17 164 19 186 14 209 20 229 10 248 13 280 3M269 3H280V14"
              fill="none"
              stroke="currentColor"
              strokeWidth="3"
            />
          </svg>
          <div className="engine-ticker">50+ topics &nbsp; / &nbsp; 4-week outlook</div>
        </>
      )}
      {engine === "intel" && (
        <>
          <b>Predicted range: 80K–120K views</b>
          <div className="engine-interval">
            <span>Q10</span>
            <i />
            <span>Q90</span>
          </div>
          <div className="engine-meter">
            Consistency <span aria-hidden="true">▰▰▰▰▱</span>
          </div>
          <div className="engine-platforms">
            <span>✓ Instagram</span>
            <span>✓ YouTube</span>
          </div>
        </>
      )}
      {engine === "audit" && (
        <div className="engine-alerts">
          <span>Spike detected (+500%)</span>
          <span>Timeline gap: 33% deleted</span>
          <span>Topic drift detected</span>
        </div>
      )}
      {engine === "plan" && (
        <>
          <b>Total budget: {budget}</b>
          <svg viewBox="0 0 284 52" aria-label="Sample budget flowing to four creators" role="img">
            {[0, 1, 2, 3].map((i) => (
              <g key={i}>
                <path
                  d={`M8 ${14 + i * 8} C116 ${14 + i * 8}, 118 ${5 + i * 14}, 210 ${5 + i * 14}`}
                  stroke={["#B18CFE", "#8CEEFF", "#FF85E4", "#FFE14D"][i]}
                  strokeWidth="7"
                  fill="none"
                />
                <text x="218" y={9 + i * 14} fill="white" fontSize="10">
                  Creator {"ABCD"[i]}
                </text>
              </g>
            ))}
            <rect x="0" y="9" width="8" height="34" fill="white" />
          </svg>
          <div>{formatINR(350_000)} cap each · Max 2 mega</div>
        </>
      )}
    </div>
  );
}

export function ExpandingEngineAccordion() {
  const { user } = useAuth();
  const reduced = useReducedMotion();
  const [mobile, setMobile] = useState(false);
  const [pinned, pin] = useState<Engine | null>(null);
  const [preview, peek] = useState<Engine | null>(null);
  // After a manual choice the spring can move a different panel under a stationary mouse.
  const manual = useRef(false);
  const controls = useRef<Array<HTMLButtonElement | null>>([]);
  const active = preview ?? pinned;

  useEffect(() => {
    const query = window.matchMedia?.("(max-width: 767px)");
    if (!query) return;
    const update = () => {
      setMobile(query.matches);
      peek(null);
    };
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  return (
    <section
      id="engines"
      aria-label="Explore the four engines"
      className="engine-showcase"
      onPointerLeave={() => {
        manual.current = false;
        peek(null);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && active) {
          manual.current = true;
          controls.current[engines.findIndex((item) => item.key === active)]?.focus({
            preventScroll: true,
          });
          pin(null);
          peek(null);
        }
      }}
    >
      {engines.map(({ key, name, icon: Icon, title, highlight }, i) => {
        const expanded = active === key;
        const number = "0" + (i + 1);
        const link = engineLink(key, user);
        const size = !active ? 25 : mobile ? (expanded ? 73 : 9) : expanded ? 55 : 15;
        return (
          <motion.div
            key={key}
            data-engine={key}
            data-open={expanded}
            data-pinned={pinned === key}
            className="engine-panel"
            initial={false}
            animate={{ flexGrow: size }}
            transition={reduced ? { duration: 0 } : spring}
            onPointerEnter={(event) => {
              if (!manual.current && !mobile && event.pointerType === "mouse" && !event.buttons)
                peek(key);
            }}
            onPointerMove={(event) => {
              if (!manual.current || mobile || event.pointerType !== "mouse" || event.buttons)
                return;
              manual.current = false;
              if (active !== key) peek(key);
            }}
          >
            <img src={"/images/engine-" + key + ".jpg"} alt="" decoding="async" loading="lazy" />
            <button
              type="button"
              className="engine-toggle"
              aria-label={name}
              aria-expanded={expanded}
              aria-controls={"detail-" + key}
              ref={(node) => {
                controls.current[i] = node;
              }}
              onClick={() => {
                manual.current = true;
                peek(null);
                pin(pinned === key ? null : key);
              }}
              onKeyDown={(event) => {
                const next = ["ArrowRight", "ArrowDown"].includes(event.key);
                if (!next && !["ArrowLeft", "ArrowUp"].includes(event.key)) return;
                event.preventDefault();
                manual.current = true;
                const j = (i + (next ? 1 : -1) + engines.length) % engines.length;
                controls.current[j]?.focus({ preventScroll: true });
                peek(null);
                pin(engines[j].key);
              }}
            >
              <span className="engine-icon">
                <Icon size={23} strokeWidth={2.5} />
              </span>
              <span className="engine-label">
                {key} <span>//</span> <b>{number}</b>
              </span>
              <span className="engine-plus">
                {expanded && pinned !== key ? <Pin size={20} /> : <Plus size={23} />}
              </span>
            </button>
            <div id={"detail-" + key} hidden={!expanded} className="engine-body">
              {expanded && (
                <motion.div
                  className="engine-reveal"
                  initial={reduced ? false : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={reduced ? { duration: 0 } : { delay: 0.12, duration: 0.2 }}
                >
                  <Illustration engine={key} />
                  <div className="engine-copy">
                    <h2>
                      {title} <mark>{highlight}</mark>
                    </h2>
                    <Link className="btn engine-launch" to={link.to}>
                      {link.label} <ArrowUpRight size={19} />
                    </Link>
                  </div>
                </motion.div>
              )}
            </div>
          </motion.div>
        );
      })}
    </section>
  );
}
