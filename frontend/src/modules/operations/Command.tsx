import { pretty, readableMessage, formatPercent } from "../../services/format";
import {
  Activity,
  AudioLines,
  ChartNoAxesCombined,
  Fingerprint,
  MonitorPlay,
  Scale,
  ShieldCheck,
  RefreshCw,
} from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../../services/session";
import { Loading, Panel } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, useResource, date } from "../../components/ui/Intelligence";
import { Badge, Grid, stamp, Tabs } from "./Shared";

type Agent = {
  name: string;
  source: string;
  status: string;
  last_run: string | null;
  freshness: string | null;
  model: string | null;
  alerts: string[];
  history: string[];
};
type Metrics = Record<
  string,
  {
    precision_at_10: number;
    recall_at_10: number;
    ndcg_at_10: number;
    mae: number;
    mape_percent: number | null;
  }
>;
type Score = {
  coverage: number;
  count: number;
  pinball_loss: { q10: number; q50: number; q90: number };
  mae: number;
};
type Calibration = Record<"tuning" | "final_test", Score>;
type Audit = {
  campaign_auditor: { f1: number; roc_auc: number };
  largest_jump_baseline: { f1: number; roc_auc: number };
};
type Reports = {
  trend_scout?: {
    averages: Metrics;
    dates: { origin: string; scores: Metrics }[];
    window: string;
    random_seeds: number;
  };
  influencer_intel?: { history_only: Calibration; with_draft: Calibration };
  campaign_auditor?: { overall: Audit; per_alteration: Record<string, Audit> };
};
const pct = (x: number) => formatPercent(x, 2, 2);
const labels: Record<string, string> = {
  LastMonthFastestGrowersBaseline: "Last month’s fastest growers",
  RandomChoiceBaseline: "Random choice",
};
const tabs = ["Trend Scout", "Influencer Intel", "Campaign Auditor"];
export function Benchmarks({ reports: r, audit = false }: { reports: Reports; audit?: boolean }) {
  const [tab, choose] = useState(audit ? tabs[2] : tabs[0]),
    [day, setDay] = useState("");
  const t = r.trend_scout,
    i = r.influencer_intel,
    a = r.campaign_auditor;
  const selected = t?.dates.find((d) => d.origin === day);
  const unavailable = <p className="quiet16">No validated report for this source.</p>;
  return (
    <>
      <Tabs items={tabs} value={tab} change={choose} />
      {tab === tabs[0] ? (
        t ? (
          <>
            <div className="row16">
              <b>
                {pretty(t.window)} · {t.dates.length} dates · {t.random_seeds} random seeds
              </b>
              <select
                aria-label="Evaluation date"
                value={selected?.origin ?? ""}
                onChange={(e) => setDay(e.target.value)}
              >
                <option value="">All dates · average</option>
                {t.dates.map((d) => (
                  <option key={d.origin} value={d.origin}>
                    {date(d.origin)}
                  </option>
                ))}
              </select>
            </div>
            <Grid
              columns={["Forecast method", "Precision@10", "Recall@10", "NDCG@10", "MAE", "MAPE"]}
              rows={Object.entries(selected?.scores ?? t.averages).map(([key, m]) => [
                labels[key] ?? key,
                <span className="meter16">
                  <i style={{ width: pct(m.precision_at_10) }} />
                  {pct(m.precision_at_10)}
                </span>,
                pct(m.recall_at_10),
                m.ndcg_at_10.toFixed(3),
                m.mae.toFixed(2),
                m.mape_percent == null ? null : m.mape_percent.toFixed(2) + "%",
              ])}
            />
          </>
        ) : (
          unavailable
        )
      ) : tab === tabs[1] ? (
        i ? (
          <>
            <p>80% interval coverage · required range above 75% and below 85%</p>
            <Grid
              columns={[
                "Context",
                "Window",
                "Posts",
                "Coverage",
                "Target",
                "Pinball q10",
                "q50",
                "q90",
              ]}
              rows={[
                ["History", i.history_only],
                ["With draft", i.with_draft],
              ].flatMap(([label, report]) =>
                Object.entries(report as Calibration)
                  .filter(([key]) => key === "tuning" || key === "final_test")
                  .map(([key, m]) => [
                    String(label),
                    pretty(key),
                    m.count,
                    pct(m.coverage),
                    <Badge
                      value={m.coverage > 0.75 && m.coverage < 0.85 ? "In band" : "Outside band"}
                    />,
                    ...[m.pinball_loss.q10, m.pinball_loss.q50, m.pinball_loss.q90].map((v) =>
                      v.toFixed(2),
                    ),
                  ]),
              )}
            />
          </>
        ) : (
          unavailable
        )
      ) : a ? (
        <>
          <p>Paired synthetic alterations compared with the largest performance jump.</p>
          <Grid
            columns={[
              "Alteration",
              "Auditor F1",
              "Largest jump F1",
              "Auditor ROC-AUC",
              "Largest jump ROC-AUC",
            ]}
            rows={Object.entries({ Overall: a.overall, ...a.per_alteration }).map(([name, m]) => [
              pretty(name),
              ...[
                m.campaign_auditor.f1,
                m.largest_jump_baseline.f1,
                m.campaign_auditor.roc_auc,
                m.largest_jump_baseline.roc_auc,
              ].map((n) => n.toFixed(3)),
            ])}
          />
        </>
      ) : (
        unavailable
      )}
    </>
  );
}
const icons = [ChartNoAxesCombined, AudioLines, Fingerprint, MonitorPlay, ShieldCheck, Scale];
export default function Command() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [source, setSource] = useState("DEMO_SEED");
  const state = useResource<{ agents: Agent[]; reports: Reports }>(
    "/agents/command?source=" + source,
    true,
    30000,
  );
  return (
    <div className="ops16">
      <Heading
        title="AI Command Center"
        subtitle="Agent activity and published evaluation results · refreshes every 30 seconds."
      >
        <button
          className="btn outline-btn"
          onClick={() => state.refetch()}
          disabled={state.isFetching}
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </Heading>
      <div className="banner16">
        <ShieldCheck />
        AI recommendations require human approval for financial spend and product safety decisions.
      </div>
      <div className="row16">
        <b>Benchmark source</b>
        {user?.role === "ADMIN" ? (
          <select
            aria-label="Benchmark source"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="DEMO_SEED">Demo Seed</option>
            <option value="BENCHMARK_CSV">Benchmark CSV</option>
          </select>
        ) : (
          <Badge value={source} />
        )}
        <span className="sub">Offline results are separate from live records.</span>
      </div>
      {state.isError ? (
        <PageFailure error={state.error} retry={state.refetch} />
      ) : state.isPending ? (
        <Loading />
      ) : (
        <>
          <div className="agents16">
            {state.data.agents.map((a, i) => {
              const Icon = icons[i] ?? Activity;
              return (
                <article key={a.source + a.name}>
                  <div className="row16">
                    <Icon size={21} />
                    <h2>{a.name}</h2>
                    <Badge value={a.status} />
                  </div>
                  <small>{pretty(a.source)}</small>
                  <dl>
                    {[
                      [i < 3 ? "Last run publication" : "Last recorded run", stamp(a.last_run)],
                      ["Input as of", stamp(a.freshness)],
                      ["Model / version", a.model ?? "Unavailable"],
                    ].map(([label, v]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                  <details>
                    <summary>
                      {i < 3 ? "Prediction history" : "Activity history"} · {a.history.length}
                    </summary>
                    {i < 3 && <small>Latest outputs and dated prior runs for this dataset</small>}
                    {a.history.length ? (
                      a.history.map((h, j) => <p key={j}>{readableMessage(h)}</p>)
                    ) : (
                      <p>No recorded output.</p>
                    )}
                  </details>
                  <details>
                    <summary>Alerts & errors · {a.alerts.length}</summary>
                    {a.alerts.length ? (
                      a.alerts.map((h) => <p key={h}>{readableMessage(h)}</p>)
                    ) : (
                      <p>No reported alerts.</p>
                    )}
                  </details>
                </article>
              );
            })}
          </div>
          <Panel title={"Evaluation benchmarks · " + pretty(source)}>
            <Benchmarks
              key={source}
              reports={state.data.reports}
              audit={params.get("engine") === "audit"}
            />
          </Panel>
        </>
      )}
    </div>
  );
}
