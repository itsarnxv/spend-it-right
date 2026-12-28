import { useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { api, useAuth } from "../../services/session";
import { Panel, pretty, Loading } from "../../components/ui";
import { useResource, Empty } from "../../components/ui/Intelligence";
import {
  type Campaign,
  type Metrics,
  type Analytics,
  type Attribution,
  Table,
  ErrorBox,
  Stats,
  creator,
  money,
  num,
  pct,
  Frame,
  useCampaign,
} from "./Shared";

export function AttributionBanner({ data }: { data: Attribution }) {
  const d = data.tracked_direct,
    m = data.model_estimated;
  return (
    <section className="split15">
      <div>
        <h2>Tracked Direct Conversions</h2>
        <strong>
          {num(d.purchases)} purchases · {money(d.revenue_inr)}
        </strong>
        <p>
          {num(d.clicks)} clicks · {num(d.site_visits)} site visits
        </p>
        <small>Link and promo events only</small>
      </div>
      <div>
        <h2>Model-Attributed Estimates</h2>
        {m ? (
          <strong>
            {num(m.purchases)} estimated purchases · {money(m.revenue_inr)}
          </strong>
        ) : (
          <p>No model estimate available.</p>
        )}
        <small>Kept separate from tracked totals, CPA and ROAS.</small>
      </div>
    </section>
  );
}
function Breakdown({
  title,
  rows,
  budget,
}: {
  title: string;
  rows: Record<string, Metrics>;
  budget?: number;
}) {
  return (
    <Panel title={title + " performance"}>
      <Table
        headers={[
          title,
          "Views",
          "Clicks",
          "Purchases",
          "Revenue",
          "CPA",
          "ROAS",
          "Allocated",
          ...(budget ? ["Budget share"] : []),
        ]}
      >
        {Object.entries(rows).map(([name, m]) => {
          const d = m.tracked_direct;
          return (
            <tr key={name}>
              <td>
                <b>{name}</b>
              </td>
              <td>{num(m.views)}</td>
              <td>{num(d.clicks)}</td>
              <td>{num(d.purchases)}</td>
              <td>{money(d.revenue_inr)}</td>
              <td>{money(d.cpa_inr)}</td>
              <td>{d.roas == null ? "—" : d.roas + "×"}</td>
              <td>{money(m.allocated_inr)}</td>
              {budget && <td>{pct(m.allocated_inr / budget)}</td>}
            </tr>
          );
        })}
      </Table>
    </Panel>
  );
}
export function Actuals({ rows }: { rows: Record<string, Metrics> }) {
  const [posts, toggle] = useState(true);
  type ChartPoint = {
    name: string;
    m: Pick<Metrics, "views" | "measured_low" | "measured_high" | "measured_prediction">;
  };
  const points = Object.entries(rows).flatMap<ChartPoint>(([name, m]) =>
    posts && m.post_comparisons?.length
      ? m.post_comparisons.map((p) => ({ name: name + " · Post " + p.slot, m: p }))
      : [{ name, m }],
  );
  const max = Math.max(1, ...points.map(({ m }) => Math.max(m.views ?? 0, m.measured_high ?? 0)));
  return (
    <Panel title="Actual vs. predicted views">
      <div className="tabs14">
        <button aria-pressed={posts} onClick={() => toggle(true)}>
          Per post
        </button>
        <button aria-pressed={!posts} onClick={() => toggle(false)}>
          Creator totals
        </button>
      </div>
      <p className="sub">
        Verified posts with view counts only. The band shows the 80% per-post forecast range. Summed
        bounds for multiple posts are scenarios with unknown joint coverage.
      </p>
      <div className="legend15">
        <span>Forecast range</span>
        <span>Median</span>
        <span>Actual</span>
      </div>
      {points.map(({ name, m }) => {
        const lo = m.measured_low,
          hi = m.measured_high,
          v = m.views,
          mid = m.measured_prediction;
        if (v == null || lo == null || hi == null || mid == null)
          return (
            <div key={name} className="line-item">
              {name}
              <small>Awaiting verified views</small>
            </div>
          );
        const inside = v >= lo && v <= hi;
        return (
          <div className="measure15" key={name}>
            <b>{name}</b>
            <div>
              <div
                className="track15"
                role="img"
                aria-label={
                  name +
                  " actual " +
                  num(v) +
                  ", median " +
                  num(mid) +
                  ", low " +
                  num(lo) +
                  ", high " +
                  num(hi)
                }
              >
                <span style={{ left: pct(lo / max), width: pct((hi - lo) / max) }} />
                <i style={{ left: pct(mid / max) }} />
                <b style={{ left: pct(v / max) }} />
              </div>
              <small>
                {num(lo)} – {num(hi)} · Median {num(mid)}
              </small>
            </div>
            <div>
              <b>{num(v)} actual</b>
              <small className={inside ? "good15" : "warn15"}>
                {inside ? "Inside range" : v < lo ? "Below range" : "Above range"}
              </small>
            </div>
          </div>
        );
      })}
    </Panel>
  );
}
type Regret = {
  regret_score: number | null;
  status: string;
  optimal_performance: number | null;
  chosen_performance: number | null;
  basis: string;
  missing_creators: string[];
};
export function RegretGauge({ result: r }: { result: Regret }) {
  const score = r.regret_score;
  return (
    <div className="stack14">
      {score == null ? (
        <p className="note14">
          {r.status === "ZERO_DENOMINATOR"
            ? "No positive hindsight optimum."
            : "Insufficient history for " +
              r.missing_creators.length +
              " creators. No score calculated."}
        </p>
      ) : (
        <>
          <div
            className="regret15"
            role="meter"
            aria-label="Budget Regret Score"
            aria-valuemin={0}
            aria-valuemax={1}
            aria-valuenow={score}
          >
            <span aria-hidden="true" style={{ width: pct(score) }} />
            <b>{pct(score)}</b>
          </div>
          <p>
            {num(r.chosen_performance)} chosen views · {num(r.optimal_performance)} hindsight
            optimum
          </p>
          <small>
            Lower regret means the chosen allocation was closer to the best feasible hindsight plan.
          </small>
        </>
      )}
      <small>{r.basis}</small>
    </div>
  );
}
function Analysis<T>({
  path,
  title,
  children,
}: {
  path: string;
  title: string;
  children: (data: T) => ReactNode;
}) {
  const q = useResource<T>(path);
  return (
    <Panel title={title}>
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} /> : children(q.data)}
    </Panel>
  );
}
type Scenario = {
  excluded_creator: string;
  alternative_posts: Record<string, number>;
  spend_inr: number;
  reserve_inr: number;
  chosen_expected: number;
  alternative_expected: number;
  chosen_observed: number | null;
  alternative_observed_proxy: number | null;
  basis: string;
};
type Autopsy = {
  result: string;
  findings: string[];
  topic_momentum: { creator_id: string; topic: string; forecast_growth: number }[];
  creator_evidence: { creator_id: string; views: number | null; delta: number | null }[];
};
type Fatigue = {
  placements: {
    deliverable_id: string;
    creator_id: string;
    previous_count: number;
    views: number;
    change: number;
    diminishing_returns: boolean;
  }[];
  basis: string;
};
type Pairs = {
  pairs: {
    creators: string[];
    shared_topics: string[];
    complementary_topics: string[];
    demographic_overlap_proxy: number;
  }[];
  basis: string;
};

function Counterfactual({
  path,
  keys,
  complete,
}: {
  path: string;
  keys: string[];
  complete: boolean;
}) {
  const [id, select] = useState(keys[0]);
  const scenario = useMutation({
    mutationFn: (uid: string) => api<Scenario>(path + "/counterfactual/" + uid),
  });
  const s = scenario.data;
  return (
    <>
      <div className="bento-row bento-major">
        <Panel title="What if we hadn’t hired this creator?">
          <p className="sub">
            Reallocate the same budget with OR-Tools using the frozen candidate pool. This won’t
            change the campaign.
          </p>
          <div className="row14">
            <label>
              Exclude creator
              <select
                value={id}
                onChange={(e) => {
                  select(e.target.value);
                  scenario.reset();
                }}
              >
                {keys.map((k) => (
                  <option key={k} value={k}>
                    {creator(k)}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="btn primary"
              disabled={!id || scenario.isPending}
              onClick={() => scenario.mutate(id)}
            >
              Simulate
            </button>
          </div>
          <ErrorBox error={scenario.error} />
        </Panel>
        {complete ? (
          <Analysis<Regret> path={path + "/budget-regret"} title="Budget Regret Score">
            {(r) => <RegretGauge result={r} />}
          </Analysis>
        ) : (
          <Panel title="Budget Regret Score">
            Available after campaign completion if comparable outcomes exist.
          </Panel>
        )}
      </div>
      {s && (
        <Panel title="Reallocated budget">
          <div className="item15">
            <h3>
              {num(s.chosen_expected)} <ArrowRight size={17} />
              {num(s.alternative_expected)} expected views
            </h3>
            <p>
              Observed {num(s.chosen_observed)} · Alternative proxy{" "}
              {num(s.alternative_observed_proxy)}
            </p>
            <p>
              {money(s.spend_inr)} allocated · {money(s.reserve_inr)} reserve
            </p>
            <small>{s.basis}</small>
          </div>
          <div className="bento-list spec-cells">
            {Object.entries(s.alternative_posts).map(([uid, n]) => (
              <div key={uid} className="line-item">
                {creator(uid)}
                <b>{n} posts</b>
              </div>
            ))}
          </div>
        </Panel>
      )}
      <PanelAutopsy path={path} />
      <div className="bento-row">
        <Analysis<Fatigue> title="Audience fatigue" path={path + "/fatigue"}>
          {(f) => (
            <>
              <div className="bento-list">
                <p className="sub">Rolling 60 days · {f.basis}</p>
                {f.placements.some((p) => p.diminishing_returns) ? (
                  f.placements
                    .filter((p) => p.diminishing_returns)
                    .map((p) => (
                      <article key={p.deliverable_id} className="item15">
                        <b className="warn15">
                          {creator(p.creator_id)} · {pct(p.change)}
                        </b>
                        <p>
                          {num(p.views)} views after {p.previous_count} prior placements. Consider
                          rotating the audience or spacing posts.
                        </p>
                      </article>
                    ))
                ) : (
                  <Empty>
                    {f.placements.length
                      ? "No decline flagged in comparable placements."
                      : "No comparable placements available."}
                  </Empty>
                )}
              </div>
            </>
          )}
        </Analysis>
        <Analysis<Pairs> title="Creator Collaboration Finder" path={path + "/collaborations"}>
          {(data) => (
            <>
              <div className="bento-list">
                <p className="sub">{data.basis}</p>
                {!data.pairs.length && (
                  <Empty>No qualifying pairs with authorized audience data.</Empty>
                )}
                {data.pairs.map((p) => (
                  <article key={p.creators.join()} className="item15">
                    <b>{p.creators.map((id) => creator(id)).join(" + ")}</b>
                    <p>Shared · {p.shared_topics.join(", ")}</p>
                    {!!p.complementary_topics.length && (
                      <p>Complementary · {p.complementary_topics.join(", ")}</p>
                    )}
                    <small>{pct(p.demographic_overlap_proxy)} overlap proxy</small>
                  </article>
                ))}
              </div>
            </>
          )}
        </Analysis>
      </div>
    </>
  );
}
function PanelAutopsy({ path }: { path: string }) {
  return (
    <Analysis<Autopsy> title="Campaign Autopsy" path={path + "/autopsy"}>
      {(a) => (
        <>
          <b className="tag">{pretty(a.result)}</b>
          {a.findings.map((s) => (
            <p className="item15" key={s}>
              {s}
            </p>
          ))}
          <Table
            headers={[
              "Creator",
              "Verified views",
              "Difference from median",
              "Topic",
              "Forecast growth",
            ]}
          >
            {a.creator_evidence.map((r) => {
              const t = a.topic_momentum.find((t) => t.creator_id === r.creator_id);
              return (
                <tr key={r.creator_id}>
                  <td>{creator(r.creator_id)}</td>
                  <td>{num(r.views)}</td>
                  <td>{num(r.delta)}</td>
                  <td>{t?.topic}</td>
                  <td>{t && pct(t.forecast_growth)}</td>
                </tr>
              );
            })}
          </Table>
        </>
      )}
    </Analysis>
  );
}
function AttributionReport({ path, c }: { path: string; c: Campaign }) {
  const q = useResource<Analytics>(path, true, 15000),
    [tab, set] = useState(false),
    role = useAuth().user!.role;
  if (q.isError) return <ErrorBox error={q.error} />;
  if (q.isPending) return <Loading />;
  const d = q.data,
    m = d.personal ?? d.total,
    rows = d.personal
      ? { "My posts": d.personal }
      : Object.fromEntries(Object.entries(d.by_creator ?? {}).map(([id, v]) => [creator(id), v]));
  const full = d.by_creator && ["BRAND", "AGENCY"].includes(role);
  return (
    <>
      <AttributionBanner data={m ?? (d as Attribution)} />
      {full && (
        <div className="tabs14">
          <button aria-pressed={!tab} onClick={() => set(false)}>
            Attribution
          </button>
          <button aria-pressed={tab} onClick={() => set(true)}>
            Campaign Counterfactual Engine
          </button>
        </div>
      )}
      {tab && full ? (
        <Counterfactual
          path={path}
          keys={Object.keys(d.by_creator!)}
          complete={c.status === "COMPLETED"}
        />
      ) : m ? (
        <>
          <Stats
            items={[
              ["Allocated", money(m.allocated_inr)],
              ["Verified views", num(m.views)],
              ["Engagement", num(m.engagement)],
              d.budget_utilization != null
                ? ["Budget utilization", pct(d.budget_utilization)]
                : ["Verified posts", m.verified_posts + " / " + m.purchased_posts],
            ]}
          />
          <Actuals rows={rows} />
          <Breakdown title="Creator" rows={rows} budget={c.budget_inr} />
          {d.by_platform && (
            <Breakdown
              title="Platform"
              rows={Object.fromEntries(
                Object.entries(d.by_platform).map(([p, m]) => [pretty(p), m]),
              )}
              budget={c.budget_inr}
            />
          )}
          <p className="sub">
            Budget utilization uses allocated INR. A dash means the metric is unavailable or the
            denominator is zero.
          </p>
        </>
      ) : (
        <p className="note14">
          Administrative reporting includes campaign conversion totals. Creator analytics require
          authorized access.
        </p>
      )}
    </>
  );
}
export default function Report() {
  const { base, q } = useCampaign(),
    c = q.data?.campaign;
  return (
    <Frame base={base} q={q}>
      {c?.activated_at ? (
        <AttributionReport key={base} path={base + "/analytics"} c={c} />
      ) : (
        <Empty>Reporting opens when the campaign is activated.</Empty>
      )}
    </Frame>
  );
}
