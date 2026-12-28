import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowUpRight,
  Building2,
  Clapperboard,
  Handshake,
  ShieldCheck,
  Menu,
  X,
  ChevronDown,
  ScanSearch,
  ChartNoAxesCombined,
  AudioLines,
} from "lucide-react";
import { Logo } from "../components/ui";
import DotCursor from "../components/landing/DotCursor";
import IntroSplash from "../components/landing/IntroSplash";
import RubberSpheres from "../components/landing/RubberSpheres";
import { ExpandingEngineAccordion } from "../components/landing/ExpandingEngineAccordion";
import { ModuleArt, ProofEmblem } from "./LandingArt";
import { Platforms } from "../components/ui/Platforms";
import { useAuth } from "../services/session";
export const roles = [
  {
    name: "Brand",
    role: "BRAND",
    icon: Building2,
    copy: "Find creators, plan your budget and measure campaign results.",
  },
  {
    name: "Creator",
    role: "INFLUENCER",
    icon: Clapperboard,
    copy: "Show your reach, discover verified products and manage collaborations.",
  },
  {
    name: "Agency",
    role: "AGENCY",
    icon: Handshake,
    copy: "Manage client brands, coordinate creators and track commissions.",
  },
] as const;
const agents = [
  [
    ChartNoAxesCombined,
    "Trend Scout",
    "Spot rising topics with four-week time-series forecasts across 50+ fixed topics.",
  ],
  [
    AudioLines,
    "Influencer Intel",
    "Estimate next-post views with quantile models and calibrated 80% prediction intervals.",
  ],
  [
    ScanSearch,
    "Campaign Auditor",
    "Catch unusual spikes, missing history and content that clashes with your brief.",
  ],
] as const;
const steps = [
  ["Verify", "Brands submit product evidence to TrustGate for a human-reviewed passport."],
  ["Connect", "Creators link authorized accounts and control access to their Data Passport."],
  [
    "Optimize",
    "Three ML agents inform an OR-Tools allocation within your budget and campaign limits.",
  ],
  [
    "Measure",
    "Track clicks, promo codes and ripple chains. Compare results with hindsight using Budget Regret.",
  ],
];
const questions = [
  [
    "How does TrustGate verify products?",
    "An assistant checks documents against claims. An administrator reviews the evidence and records seven individual checks. The passport lists limitations, including any tests that were never performed.",
  ],
  [
    "Why use ML + OR-Tools instead of an LLM?",
    "Forecasts come from measured post histories. OR-Tools compares feasible allocations under explicit constraints. You review and approve the plan before activation.",
  ],
  [
    "How are creator analytics protected?",
    "Creators decide which brands and agencies can read private insights. They can revoke each permission or disconnect an account at any time.",
  ],
  [
    "Does the platform fabricate ad spend?",
    "No. Public ad libraries show observed ads. Private spend, impressions and conversion figures are unavailable in that view.",
  ],
];
const ribbon =
  "★ No blind influencer spend ★ 80% prediction intervals ★ Verified products only ★ OR-Tools budget optimizer ★ Zero fake metrics ";
function LandingIntro() {
  const { search, hash } = useLocation();
  const navigate = useNavigate();
  const replay = new URLSearchParams(search).get("replayIntro") === "1";
  useEffect(() => {
    if (!replay) return;
    // Consume the demo link once so Back and Reload respect the session.
    const params = new URLSearchParams(search);
    params.delete("replayIntro");
    navigate({ search: params.toString(), hash }, { replace: true });
  }, [replay, search, hash, navigate]);
  return <IntroSplash replay={replay} />;
}

export function Landing() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const close = () => {
    setOpen(false);
    setMenu(false);
  };
  const start = user ? "/dashboard" : "/onboarding/role";
  return (
    <div
      className="site"
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      {import.meta.env.MODE !== "test" && <LandingIntro />}
      <DotCursor />
      <header className="public-head">
        <div className="wrap head-inner">
          <Logo />
          <nav aria-label="Main" className={open ? "open" : ""}>
            <div
              className="solutions"
              onBlur={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget)) setMenu(false);
              }}
            >
              <button onClick={() => setMenu(!menu)} aria-expanded={menu}>
                Solutions <ChevronDown size={15} />
              </button>
              {menu && (
                <div className="drop">
                  {roles.map(({ name, role, icon: Icon }) => (
                    <Link onClick={close} key={role} to={user ? start : "/register?role=" + role}>
                      <Icon size={18} />
                      For {name === "Agency" ? "Agencies" : name + "s"}
                    </Link>
                  ))}
                </div>
              )}
            </div>
            <a onClick={close} href="#how">
              How It Works
            </a>
            <a onClick={close} href="#trustgate">
              TrustGate
            </a>
            <a onClick={close} href="#integrations">
              Platforms
            </a>
            {!user && (
              <Link className="mobile-login" to="/login">
                Sign In
              </Link>
            )}
          </nav>
          <div className="head-actions">
            {!user && (
              <Link className="signin" to="/login">
                Sign In
              </Link>
            )}
            <Link to={start} className="btn primary">
              {user ? "Dashboard" : "Get Started"}
              <ArrowUpRight size={17} />
            </Link>
            <button
              className="menu-toggle"
              aria-label={open ? "Close navigation" : "Open navigation"}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main onClick={close}>
        <section className="launch">
          <h1 aria-label="Make every rupee count. Smarter.">
            <span>Make every</span>
            <span>
              <mark>Rupee</mark> <em>Count.</em>
            </span>
            <span>
              <strong>Smarter.</strong>
            </span>
          </h1>
          <p>
            Predict views with 80% intervals, flag irregular creator histories and verify products
            before promotion. Optimize your budget with math.
          </p>
          <div className="launch-actions">
            <Link
              className="btn primary"
              to={
                !user
                  ? "/register?role=BRAND"
                  : user.role === "INFLUENCER"
                    ? start
                    : "/campaigns/new"
              }
            >
              {user?.role === "INFLUENCER" ? "Open Dashboard" : "Start Campaign"}{" "}
              <ArrowUpRight size={20} />
            </Link>
            <a href="#engines" className="btn">
              Explore Platform
            </a>
          </div>
          <div className="join-links" id="solutions">
            {roles.map(({ name, role, copy }) => (
              <Link key={role} title={copy} to={user ? start : "/register?role=" + role}>
                Join as {name}
              </Link>
            ))}
          </div>
        </section>
        <div className="tape-frame">
          <div className="tape">
            <div>
              {[0, 1, 2, 3].map((i) => (
                <span key={i} aria-hidden={i !== 0}>
                  {ribbon}
                </span>
              ))}
            </div>
          </div>
        </div>
        <ExpandingEngineAccordion />
        <section id="stack" className="wrap block-section reveal">
          <div className="section-rule">
            <h2>The Intelligence Stack</h2>
            <b>/// 01</b>
          </div>
          <div className="grid-three">
            {agents.map(([Icon, title, copy]) => (
              <article className="agent-tile" key={title}>
                <Icon size={46} strokeWidth={2.4} />
                <h3>{title}</h3>
                <p>{copy}</p>
              </article>
            ))}
          </div>
        </section>
        <section className="split-proof reveal" id="trustgate">
          <div>
            <div className="proof-seal">
              <ProofEmblem />
              <b>Proven Math</b>
            </div>
          </div>
          <div>
            <h2>
              Don’t guess
              <br />
              your spend.
            </h2>
            <p>
              Mathematical ILP optimization and verified products keep spending decisions grounded
              in evidence.
            </p>
            <ul>
              {[
                "OR-Tools ILP budget engine",
                "Human-approved spending gates",
                "Itemized Product Trust Passports",
              ].map((label) => (
                <li key={label}>→ {label}</li>
              ))}
            </ul>
          </div>
        </section>
        <section className="wrap block-section centered reveal">
          <h2>Platform Modules</h2>
          <p className="kicker">/// Explore our intelligence engine</p>
          <div className="grid-three">
            {[
              ["Verification", "TrustGate Passport"],
              ["Network Map", "Knowledge Graph"],
              ["Optimization", "Spending Planner"],
            ].map(([title, name], i) => (
              <article className="module-tile" key={name}>
                <ModuleArt index={i} />
                <div>
                  <small>{title}</small>
                  <h3>{name}</h3>
                </div>
              </article>
            ))}
          </div>
        </section>
        <section className="teams centered reveal">
          <div className="wrap block-section">
            <h2>Built for teams that demand proof</h2>
            <h3 className="kicker">Make Every Marketing Investment Count.</h3>
            <div className="team-grid">
              <article>
                <span aria-hidden="true">★★★★★</span>
                <p>
                  See who fits the brief, why they were selected and how much stays in reserve
                  before approving a plan.
                </p>
                <b>
                  <ShieldCheck size={32} />
                  Brand Teams // Spending Planner
                </b>
              </article>
              <article>
                <span aria-hidden="true">★★★★★</span>
                <p>
                  Choose collaborations with clear product evidence. Share your insights on your
                  terms and keep independent reviews separate.
                </p>
                <b>
                  <img
                    width="64"
                    height="42"
                    loading="lazy"
                    src="/images/creators.png"
                    alt="A podcaster, a photographer and a fitness creator"
                  />
                  Creators &amp; Agencies // Trusted Marketplace
                </b>
              </article>
            </div>
          </div>
        </section>
        <section id="how" className="wrap block-section reveal">
          <div className="section-rule">
            <h2>How It Works</h2>
            <b>/// 02</b>
          </div>
          <div className="grid-four">
            {steps.map(([title, text], i) => (
              <article className="process-tile" key={title}>
                <b>0{i + 1}</b>
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
        </section>
        <Platforms />
        <section className="faq wrap block-section reveal">
          <h2>F.A.Q.</h2>
          {questions.map(([question, answer]) => (
            <details key={question}>
              <summary>
                {question}
                <span aria-hidden="true">★</span>
              </summary>
              <p>{answer}</p>
            </details>
          ))}
        </section>
        <section className="launch-end centered reveal">
          <RubberSpheres />
          <h2>
            Ready to
            <br />
            spend it right?
          </h2>
          <Link className="btn nb-shadow-lg" to={start}>
            Launch Platform <ArrowUpRight />
          </Link>
        </section>
      </main>
      <footer>
        <div className="wrap">
          <b>© {new Date().getFullYear()} Spend It Right.</b>
          <a href="/status">System status</a>
          <Link to="/terms">Terms</Link>
          <Link to="/privacy">Privacy</Link>
          <Link to="/contact">Contact</Link>
        </div>
      </footer>
    </div>
  );
}
