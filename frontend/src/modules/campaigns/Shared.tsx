import { formatPercent, formatDate, readableMessage } from "../../services/format";
import { useParams, NavLink, Link } from "react-router-dom";
import { useState, type ReactNode } from "react";
import {
  Check,
  ClipboardList,
  ShieldCheck,
  UsersRound,
  Send,
  MousePointerClick,
  ReceiptIndianRupee,
} from "lucide-react";
import { useAuth, explanation, RequestError } from "../../services/session";
import { Heading, useResource } from "../../components/ui/Intelligence";
import { pretty, Loading } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";

export type Campaign = {
  id: string;
  name: string;
  status: string;
  budget_inr: number;
  target_creators: number;
  brief?: string;
  product_id?: string;
  objective?: string;
  topics_json?: string[];
  things_to_avoid_json?: string[];
  approved_at?: string;
  approved_by?: string;
  plan_id?: string;
  activated_at?: string;
  pricing_mode: string;
  start_date: string;
  end_date: string;
};
export type Delivery = {
  id: string;
  status: string;
  creator_id: string;
  ad_disclosure_verified: boolean;
  due_date: string;
  published_post_url?: string;
  actual_views?: number;
  actual_engagement?: number;
};
export type Tracking = {
  creator_id: string;
  utm_path: string;
  promo_code: string;
  clicks_count: number;
  conversions_count: number;
};
export type Detail = {
  campaign: Campaign;
  deliverables?: Delivery[];
  items?: Delivery[];
  tracking: Tracking | Tracking[] | null;
  available_posts?: { id: string; caption: string | null; published_at: string }[];
};
export type Direct = {
  clicks: number;
  site_visits: number;
  purchases: number;
  revenue_inr: string;
  cpa_inr: string | null;
  roas: string | null;
};
export type Attribution = {
  tracked_direct: Direct;
  model_estimated: { purchases: number; revenue_inr: string } | null;
};
export type Metrics = Attribution & {
  post_comparisons?: {
    slot: number;
    views: number;
    measured_low: number;
    measured_high: number;
    measured_prediction: number;
  }[];
  allocated_inr: number;
  views: number | null;
  engagement: number | null;
  predicted_views: number;
  measured_prediction: number | null;
  measured_low: number | null;
  measured_high: number | null;
  verified_posts: number;
  purchased_posts: number;
};
export type Analytics = {
  total?: Metrics;
  personal?: Metrics;
  by_creator?: Record<string, Metrics>;
  by_platform?: Record<string, Metrics>;
  alerts?: {
    deliverable_id: string;
    kind: string;
    suggestion: string;
    actual_views: number | null;
    expected_views: number;
  }[];
  budget_utilization?: number;
} & Partial<Attribution>;
export { formatINR as money } from "../../services/format";
export const num = (n: number | null | undefined) =>
  n == null ? "—" : Math.round(n).toLocaleString("en-IN");
export const pct = (n: number) => formatPercent(n);
export const creator = (id: string, names?: Record<string, string>) =>
  names?.[id] || "Creator " + id.slice(0, 8);
export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = (error instanceof RequestError && error.detail) || explanation(error);
  return (
    <div role="alert" className="error15">
      {readableMessage(msg)}
      {msg.includes("TUNING") && (
        <p>
          Planning needs consented applicants, current account forecasts and validated campaign
          signals. Retry once these inputs are published.
        </p>
      )}
    </div>
  );
}
export function Journey({ stage, blocker }: { stage: number; blocker?: string }) {
  const [detail, show] = useState<number | null>(null);
  const hints = [
    "Submit a product with supporting documents in TrustGate.",
    "An internal reviewer must verify the product before you can create a campaign.",
    "Match eligible creators and approve the spending plan before activation.",
    "Collect published post links and confirm advertising disclosures.",
    "Review views, clicks and ripple evidence in Monitoring.",
    "Compare tracked purchases and estimated impact in the attribution report.",
  ];
  const icons = [
    ClipboardList,
    ShieldCheck,
    UsersRound,
    Send,
    MousePointerClick,
    ReceiptIndianRupee,
  ];
  return (
    <div>
      <ol aria-label="Campaign journey" className="journey15">
        {[
          "Brand Submission",
          "Product Verification",
          "Creator Selection",
          "Publication",
          "Engagement",
          "Conversion",
        ].map((s, i) => {
          const Icon = i < stage ? Check : icons[i];
          return (
            <li
              key={s}
              className={i < stage ? "past" : blocker && i >= 2 ? "blocked" : ""}
              aria-current={stage === i ? "step" : undefined}
            >
              <button
                type="button"
                aria-expanded={detail === i}
                onClick={() => show(detail === i ? null : i)}
              >
                <span>
                  <Icon size={18} />
                </span>
                {s}
              </button>
            </li>
          );
        })}
      </ol>
      {detail !== null && <p className="stage-hint">{hints[detail]}</p>}
      {blocker && (
        <p className="stage-blocker" role="status">
          {blocker}
        </p>
      )}
    </div>
  );
}
export function Stats({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="stats15">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}
export function useCampaign() {
  const { id } = useParams();
  const base = "/campaigns/" + encodeURIComponent(id!);
  const q = useResource<Detail>(base, true, 15000);
  return { base, q };
}
export function Frame({
  q,
  base,
  children,
}: {
  q: ReturnType<typeof useCampaign>["q"];
  base: string;
  children: ReactNode;
}) {
  const personal = useAuth().user?.role === "INFLUENCER";
  if (q.isError) return <PageFailure error={q.error} retry={q.refetch} />;
  if (!q.data) return <Loading />;
  const c = q.data.campaign;
  return (
    <div className="tg14 camp15">
      <Heading
        title={c.name}
        subtitle={
          pretty(c.status) +
          (personal
            ? " · My assignment"
            : " · " + formatDate(c.start_date) + " — " + formatDate(c.end_date) + " UTC")
        }
      >
        {!personal && (
          <Link to="/campaigns/new" className="link14">
            Campaign Studio
          </Link>
        )}
      </Heading>
      <nav className="nav15" aria-label="Campaign screens">
        {!personal && <NavLink to={base + "/planner"}>Spending Planner</NavLink>}
        <NavLink to={base + "/monitor"}>Monitoring</NavLink>
        <NavLink to={base + "/report"}>Attribution report</NavLink>
      </nav>
      {children}
    </div>
  );
}
export { Table } from "../../components/ui/Primitives";
export function Chips({
  label,
  values,
  set,
  max = 50,
}: {
  label: string;
  values: string[];
  set: (v: string[]) => void;
  max?: number;
}) {
  const [input, edit] = useState("");
  function add() {
    const v = input.trim();
    if (v && values.length < max && !values.includes(v)) set([...values, v]);
    edit("");
  }
  return (
    <div>
      <label>
        {label}
        <input
          value={input}
          disabled={values.length >= max}
          maxLength={150}
          placeholder="Type and press Enter"
          onChange={(e) => edit(e.target.value)}
          onBlur={add}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add();
            }
          }}
        />
      </label>
      <div className="chips15">
        {values.map((v) => (
          <button
            key={v}
            type="button"
            aria-label={"Remove " + v}
            onClick={() => set(values.filter((x) => x !== v))}
          >
            {v} ×
          </button>
        ))}
      </div>
    </div>
  );
}
