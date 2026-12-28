import { formatPercent } from "../../services/format";
import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { BadgeCheck, ChevronLeft, ChevronRight } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Loading, Panel, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { date, Empty, Heading, useResource } from "../../components/ui/Intelligence";
import { useAuth } from "../../services/session";
import { Locked, Photo, creatorName, fmt, rate, platforms, scopes } from "./Shared";
import type { Creator } from "./Discovery";

type Month = {
  month: string;
  posts: number;
  median_views: number | null;
  view_growth: number | null;
  dominant_topic: string | null;
  topic_shift: boolean | null;
  format_counts: Record<string, number>;
  irregular_spikes: number | null;
  variation_pct: number | null;
  collaborations: number;
};
type Details = Creator & {
  bio: string | null;
  visibility: string;
  accounts: {
    platform: string;
    display_name: string | null;
    last_synced_at: string | null;
    followers: number | null;
    avg_views: number | null;
    posts: number;
  }[];
  months: Month[];
  collaborations: { brands: number; campaigns: number };
};
const measures = {
  median_views: "Median views",
  posts: "Post volume",
  variation_pct: "View variation (%)",
};
function Timeline({ months }: { months: Month[] }) {
  const [index, set] = useState(months.length - 1),
    [metric, choose] = useState<keyof typeof measures>("median_views");
  const m = months[index] ?? months[months.length - 1];
  const start = Math.max(0, Math.min(index - 6, months.length - 12));
  const rows = months.slice(start, start + 12);
  if (!m) return <Empty>No observed history for this profile.</Empty>;
  return (
    <>
      <div className="spread12">
        <select
          aria-label="History metric"
          value={metric}
          onChange={(e) => choose(e.target.value as keyof typeof measures)}
        >
          {Object.entries(measures).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <div className="actions13">
          <button aria-label="Earlier month" disabled={index === 0} onClick={() => set(index - 1)}>
            <ChevronLeft />
          </button>
          <select
            aria-label="Observed month"
            value={m.month}
            onChange={(e) => set(e.target.selectedIndex)}
          >
            {months.map((r) => (
              <option key={r.month}>{r.month}</option>
            ))}
          </select>
          <button
            aria-label="Later month"
            disabled={index >= months.length - 1}
            onClick={() => set(index + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      {rows.some((r) => r[metric] != null) ? (
        <div className="history13">
          <ResponsiveContainer>
            <BarChart data={rows} margin={{ top: 10, right: 10, left: -10 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 4" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} minTickGap={12} />
              <YAxis width={65} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar
                name={measures[metric]}
                dataKey={metric}
                maxBarSize={48}
                stroke="#000"
                isAnimationActive={false}
                onClick={(_, i) => set(start + i)}
              >
                {rows.map((r) => (
                  <Cell key={r.month} fill={r === m ? "#B18CFE" : "#8CEEFF"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <Empty>No public observations for this measure.</Empty>
      )}
      <div className="stats12">
        <div>
          Posts<strong>{m.posts}</strong>
        </div>
        <div>
          Median views<strong>{fmt(m.median_views)}</strong>
        </div>
        <div>
          View growth
          <strong>{m.view_growth == null ? "—" : formatPercent(m.view_growth, 1, 1)}</strong>
        </div>
      </div>
      <dl>
        <dt>Topic {m.topic_shift && "· Changed"}</dt>
        <dd>{m.dominant_topic || "No topic assigned"}</dd>
        <dt>Formats</dt>
        <dd>
          {Object.entries(m.format_counts)
            .map(([k, v]) => pretty(k) + " × " + v)
            .join(", ")}
        </dd>
        <dt>Collaborations</dt>
        <dd>{m.collaborations}</dd>
        <dt>View variation</dt>
        <dd>{m.variation_pct == null ? "Insufficient data" : m.variation_pct + "%"}</dd>
        <dt>Irregular spikes</dt>
        <dd>{fmt(m.irregular_spikes)}</dd>
      </dl>
      <small>
        Observed months only. Growth compares median views with the previous observed period. Lower
        variation means more consistent results across at least three videos. A spike is at least
        five times the prior median.
      </small>
    </>
  );
}
export default function Profile() {
  const { id } = useParams(),
    { user } = useAuth(),
    { hash } = useLocation();
  const q = useResource<Details>("/creators/" + id);
  const c = q.data,
    own = id === user!.id;
  useEffect(() => {
    if (c && hash === "#access") document.getElementById("access")?.scrollIntoView();
  }, [hash, c]);
  if (q.isPending) return <Loading />;
  if (q.isError || !c) return <PageFailure error={q.error} retry={q.refetch} />;
  return (
    <div className="intel12 network13">
      <Heading
        title="Creator Profile"
        subtitle={
          c.visibility === "PUBLIC"
            ? "Public profile · Linked account activity"
            : "Private profile · Only you can see this page"
        }
      >
        {own && (
          <Link to="/onboarding/profile" className="btn outline-btn">
            Edit profile
          </Link>
        )}
      </Heading>
      <section className="panel11 hero13">
        <div className="identity13">
          <Photo url={c.photo_url} />
          <div>
            <h2>{creatorName(c.id, c.name)}</h2>
            <small>{[c.niche, c.location, ...c.languages].filter(Boolean).join(" · ")}</small>
          </div>
        </div>
        <p>{c.bio || "No biography supplied."}</p>
        <div className="actions13">
          {c.platforms?.map((p) => (
            <span className="tag" key={p}>
              <BadgeCheck size={15} />
              {platforms[p]} linked
            </span>
          ))}
          {c.consistency && <span className="state12">{pretty(c.consistency)} · public views</span>}
        </div>
      </section>
      <div className="bento-row">
        <Panel title="Creator Time Machine">
          <Timeline months={c.months} />
        </Panel>
        <Panel title="Connected platforms">
          <div className="bento-list">
            {c.accounts.length ? (
              c.accounts.map((a, i) => (
                <div className="record12" key={i}>
                  <div>
                    <b>
                      {platforms[a.platform]} · {a.display_name}
                    </b>
                    <small>
                      {fmt(a.followers)} followers · {a.posts} posts · {fmt(a.avg_views)} avg views
                    </small>
                    <small>
                      {a.last_synced_at ? "Synced " + date(a.last_synced_at) : "Awaiting sync"}
                    </small>
                  </div>
                </div>
              ))
            ) : (
              <Empty>No linked platforms.</Empty>
            )}
          </div>
          <small>Only public YouTube views are shown here.</small>
        </Panel>
      </div>
      <div className="bento-row">
        <Panel title="Collaborations">
          <dl>
            <dt>Recorded history</dt>
            <dd>
              {c.collaborations.campaigns} campaigns · {c.collaborations.brands} brands
            </dd>
            <dt>Audience fit</dt>
            <dd>{c.audience_fit || "Unspecified"}</dd>
            <dt>Per post</dt>
            <dd>{rate(c.rate_inr)}</dd>
            <dt>Availability</dt>
            <dd>{c.availability || "Unspecified"}</dd>
          </dl>
        </Panel>
        {(own || user?.role !== "INFLUENCER") && (
          <div className="bento-stack" id="access">
            <Panel title="Creator Data Passport">
              <p className="sub">
                {own
                  ? "Manage access to your analytics and audience insights."
                  : "Private analytics and audience insights require separate permissions."}
              </p>
              {own || c.passport_access ? (
                <Link to={"/creators/" + id + "/passport"} className="btn primary">
                  View Data Passport
                </Link>
              ) : (
                scopes.map((s) => <Locked key={s} id={c.id} scope={s} />)
              )}
            </Panel>
          </div>
        )}
      </div>
    </div>
  );
}
