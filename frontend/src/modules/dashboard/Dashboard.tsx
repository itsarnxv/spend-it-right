import { formatINR, formatDate } from "../../services/format";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router-dom";
import {
  Activity,
  Bell,
  Boxes,
  CircleDollarSign,
  ClipboardCheck,
  Eye,
  IndianRupee,
  Megaphone,
  Radio,
  RefreshCw,
  ShoppingBag,
  Lightbulb,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useState, useEffect } from "react";
import { api, useAuth } from "../../services/session";
import { Loading, Failure, pretty, Panel, count } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import type { Connected } from "../authentication/Account";

type Series = { day: string; value: number }[];
type Campaign = { id: string; name: string; status: string; created_at: string };
type Base = { source: "OAUTH_VERIFIED" | "DEMO_SEED"; as_of: string; series: Series };
type Business = Base & {
  role: "BRAND" | "AGENCY" | "ADMIN";
  totals: {
    accounts: number;
    creators: number;
    products: number;
    active: number;
    allocated: number;
    purchases: number;
  };
  recent: Campaign[];
  pending: Campaign[];
  trends: { topic: string; current_week: number; previous_week: number }[];
  opportunities: { topic: string; basis: string }[];
  last_sync: string | null;
};
type Personal = Base & {
  role: "INFLUENCER";
  accounts: Connected[];
  work: { campaign_id: string; id: string; name: string; status: string; due_date: string }[];
  opportunities: { id: string; name: string; category: string }[];
  product_count: number;
};
type Overview = Business | Personal;
function Metric({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <article className="kpi">
      <i>
        <Icon size={19} />
      </i>
      <h3>{label}</h3>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </article>
  );
}
function Chart({
  series,
  title,
  unit,
  asOf,
}: {
  series: Series;
  title: string;
  unit: string;
  asOf: string;
}) {
  const [days, setDays] = useState(30);
  const rows = series.filter(
    (x) =>
      Date.parse(x.day + "T00:00:00Z") >=
      Date.parse(asOf.slice(0, 10) + "T00:00:00Z") - (days - 1) * 86400000,
  );
  const high = Math.max(1, ...rows.map((x) => x.value));
  return (
    <Panel title={title}>
      <div className="line-item">
        <span>{unit} by day</span>
        <select
          aria-label="Chart range"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
        >
          <option value={30}>Last 30 days</option>
          <option value={7}>Last 7 days</option>
        </select>
      </div>
      {rows.length ? (
        <>
          <div className="bars" aria-label={unit + " chart"}>
            {rows.map((row) => (
              <div
                key={row.day}
                tabIndex={0}
                aria-label={row.day + " · " + count(row.value) + " " + unit}
                style={{ height: (row.value / high) * 100 + "%" }}
              >
                <span>
                  {row.day}
                  <br />
                  {count(row.value)} {unit}
                </span>
              </div>
            ))}
          </div>
          <div className="line-item">
            <small>{rows[0].day}</small>
            <small>{rows.at(-1)?.day}</small>
          </div>
          <p className="sub">Only days with recorded observations are shown.</p>
        </>
      ) : (
        <p className="empty">
          <Activity />
          No {unit.toLowerCase()} recorded for this period.
        </p>
      )}
    </Panel>
  );
}
function Businesses({ data: d }: { data: Business }) {
  const t = d.totals;
  return (
    <>
      <div className="metrics">
        <Metric icon={Radio} label="Connected social accounts" value={count(t.accounts)} />
        <Metric
          icon={Users}
          label="Total creators"
          value={count(t.creators)}
          hint={d.role === "ADMIN" ? "Active creators" : "Across campaign plans"}
        />
        <Metric icon={Boxes} label="Verified products" value={count(t.products)} />
        <Metric icon={Megaphone} label="Active campaigns" value={count(t.active)} />
        <Metric
          icon={IndianRupee}
          label="Total spending"
          value={formatINR(t.allocated)}
          hint="Allocated · settlement unavailable"
        />
        <Metric
          icon={CircleDollarSign}
          label="Tracked conversions"
          value={count(t.purchases)}
          hint="Direct purchases"
        />
      </div>
      <div className="bento-rows">
        <div className="bento-row bento-major">
          <Chart
            series={d.series}
            asOf={d.as_of}
            title="Campaign performance"
            unit="Tracked purchases"
          />
          <Panel title="Trending topics">
            <div className="bento-list">
              {d.trends.length ? (
                d.trends.map((t) => (
                  <div key={t.topic} className="line-item">
                    <strong>{t.topic}</strong>
                    {t.previous_week} → {t.current_week} posts
                  </div>
                ))
              ) : (
                <p className="empty">No recent weekly surges to show.</p>
              )}
            </div>
          </Panel>
        </div>
        <div className="bento-row">
          <Panel title="Recent campaign activity">
            <div className="bento-list">
              {d.recent.length ? (
                d.recent.map((c) => (
                  <Link key={c.id} to={"/campaigns/" + c.id + "/monitor"} className="line-item">
                    <strong>{c.name}</strong>
                    <small>{formatDate(c.created_at)}</small>
                    <span className="tag">{pretty(c.status)}</span>
                  </Link>
                ))
              ) : (
                <p className="empty">Your campaign history will appear here.</p>
              )}
            </div>
          </Panel>
          <Panel title="AI opportunities">
            <div className="bento-list">
              {d.opportunities.length ? (
                d.opportunities.map((o) => (
                  <div key={o.topic} className="line-item">
                    <Lightbulb size={17} />
                    {o.topic}
                    <span>{o.basis}</span>
                  </div>
                ))
              ) : (
                <p className="empty">No opportunities from the latest intelligence cycle.</p>
              )}
            </div>
          </Panel>
        </div>
        <div className="bento-row">
          <div id="notifications" className="bento-stack">
            <Panel title="Notifications">
              <div className="line-item">
                <Bell size={17} />
                {d.pending.length
                  ? count(d.pending.length) + " campaigns awaiting brand approval."
                  : "No new approval requests."}
              </div>
              <div className="line-item">
                <RefreshCw size={17} />
                {d.last_sync
                  ? "Latest intelligence sync · " + formatDate(d.last_sync, true)
                  : "Waiting for the first intelligence sync."}
              </div>
            </Panel>
          </div>
          <Panel title="Pending approvals">
            <div className="bento-list">
              {d.pending.length ? (
                d.pending.map((c) => (
                  <Link key={c.id} className="line-item" to={"/campaigns/" + c.id + "/planner"}>
                    {c.name}
                    <span>Review plan</span>
                  </Link>
                ))
              ) : (
                <p className="empty">No plans awaiting approval.</p>
              )}
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
function Creator({ data: d }: { data: Personal }) {
  const views = d.series.reduce((sum, x) => sum + x.value, 0);
  const history = useQuery({
    queryKey: ["assignments"],
    queryFn: () => api<Campaign[]>("/campaigns/assigned/me"),
    retry: false,
  });
  return (
    <>
      <div className="metrics personal">
        <Metric
          icon={Eye}
          label="My views"
          value={d.series.length ? count(views) : "—"}
          hint="Posts from the last 30 days"
        />
        <Metric icon={Radio} label="Connected accounts" value={count(d.accounts.length)} />
        <Metric icon={ClipboardCheck} label="Active deliverables" value={count(d.work.length)} />
        <Metric icon={ShoppingBag} label="Verified opportunities" value={count(d.product_count)} />
      </div>
      <div className="bento-rows">
        <div className="bento-row bento-major">
          <Chart series={d.series} asOf={d.as_of} title="Personal performance" unit="Views" />
          <Panel title="Account health">
            <div className="bento-list">
              {d.accounts.map((a) => (
                <div key={a.id} className="line-item">
                  {a.display_name || pretty(a.platform)}
                  <span className="tag">{pretty(a.sync_status)}</span>
                </div>
              ))}
              {!d.accounts.length && (
                <p className="empty">Connect an account to sync your performance.</p>
              )}
            </div>
            <Link to="/connect-accounts" className="text-link">
              Manage connections
            </Link>
          </Panel>
        </div>
        <div className="bento-row">
          <div className="bento-stack" id="notifications">
            <Panel title="My deliverables">
              <div className="bento-list">
                {d.work.length ? (
                  d.work.map((x) => (
                    <Link
                      className="line-item"
                      key={x.id}
                      to={"/campaigns/" + x.campaign_id + "/monitor"}
                    >
                      <strong>{x.name}</strong>Due {formatDate(x.due_date)}
                      <span className="tag">{pretty(x.status)}</span>
                    </Link>
                  ))
                ) : (
                  <p className="empty">No open campaign assignments.</p>
                )}
                {history.isError ? (
                  <Failure retry={history.refetch} />
                ) : (
                  Array.isArray(history.data) &&
                  history.data.map((c) => (
                    <Link key={c.id} className="line-item" to={"/campaigns/" + c.id + "/report"}>
                      {c.name}
                      <span className="tag">My report</span>
                    </Link>
                  ))
                )}
              </div>
            </Panel>
          </div>
          <Panel title="Verified product opportunities">
            <div className="bento-list">
              {d.opportunities.length ? (
                d.opportunities.map((p) => (
                  <Link
                    key={p.id}
                    className="line-item"
                    to={"/products/" + p.id + "/trust-passport"}
                  >
                    <strong>{p.name}</strong>
                    {p.category}
                  </Link>
                ))
              ) : (
                <p className="empty">No verified products are available right now.</p>
              )}
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
export function Dashboard() {
  const { user } = useAuth();
  const query = useQuery({
    queryKey: ["overview", user!.id],
    queryFn: async () => {
      const result = await api<Overview>("/overview");
      const source = import.meta.env.VITE_DEMO_MODE === "true" ? "DEMO_SEED" : "OAUTH_VERIFIED";
      if (result.role !== user!.role || result.source !== source)
        throw new Error("Unexpected data source");
      return result;
    },
    retry: false,
    refetchInterval: 60000,
    gcTime: 0,
  });
  const location = useLocation();
  useEffect(() => {
    if (query.isSuccess && location.hash === "#notifications")
      document.getElementById("notifications")?.scrollIntoView();
  }, [location, query.isSuccess]);
  if (query.isPending) return <Loading />;
  if (query.isError) return <PageFailure error={query.error} retry={query.refetch} />;
  const d = query.data;
  return (
    <>
      <div className="overview-title">
        <div>
          <h1>{d.role === "INFLUENCER" ? "Creator overview" : "Overview"}</h1>
          <p className="sub">Updated {formatDate(d.as_of, true)}</p>
        </div>
        <button
          onClick={() => query.refetch()}
          disabled={query.isFetching}
          className="btn outline-btn"
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>
      {d.role === "INFLUENCER" ? <Creator data={d} /> : <Businesses data={d} />}
    </>
  );
}
