import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Radio,
  ScanText,
  Database,
  Scale,
  BrainCircuit,
  Lightbulb,
  ChevronRight,
  RefreshCw,
  TrendingUp,
  ArrowUpRight,
} from "lucide-react";
import { Loading, Failure, pretty, Panel, count } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, date, useResource, Empty } from "../../components/ui/Intelligence";
import { useAuth } from "../../services/session";
import { screens, permitted } from "../../app/navigation/RoleGuard";
import type { PublicAd } from "../advertisement-intelligence/Ads";

type Signal = {
  basis?: string;
  kind: string;
  topic?: string;
  previous_week?: number;
  current_week?: number;
};
type Status = {
  last_sync_at: string | null;
  cycle: null | { status: string; started_at: string; stages: { stage: string; status: string }[] };
  sources: Record<string, { status: string; count?: number }>;
  feed: Signal[];
  posts: {
    id: string;
    creator_id: string;
    platform: string;
    caption: string | null;
    published_at: string;
    media_format: string;
  }[];
  accounts: {
    display_name: string | null;
    platform: string;
    sync_status: string;
    last_synced_at: string | null;
    restriction: string | null;
    recorded_at: string | null;
  }[];
};
const stages = [
  ["observe", Radio, "Collect authorized posts, public ads and campaign events."],
  ["understand", ScanText, "Identify topics, brand mentions and links between posts."],
  ["remember", Database, "Save new observations and update the relationship graph."],
  ["compare", Scale, "Look for changes in volume, ad activity and creator performance."],
  ["learn", BrainCircuit, "Compare measured results with earlier predictions."],
  ["recommend", Lightbulb, "Surface new trends, opportunities and creator relationships."],
] as const;
const restrictions: Record<string, string> = {
  posts: "No eligible social account was available during this run.",
  analytics: "No eligible account granted read access to insights.",
  meta_ad_library: "The Meta library configuration or provider access was unavailable.",
  RATE_LIMITED: "The provider’s request limit was reached.",
  REAUTH_REQUIRED: "The provider requires a new sign-in. Reconnect the account.",
  INSIGHTS_UNAVAILABLE: "The provider could not supply insights for this account.",
  PROFESSIONAL_REQUIRED: "Instagram requires a Creator or Business account.",
  FAILED: "Collection failed. No additional detail was recorded.",
  RESTRICTED: "Provider access is restricted.",
  NOT_CONFIGURED: "Provider credentials are not configured.",
};
function State({ value }: { value: string }) {
  return <span className={"state12 " + value}>{pretty(value)}</span>;
}
function Activity({ enabled }: { enabled: boolean }) {
  const ads = useResource<PublicAd[]>("/ads?latest_first=true&limit=5", enabled, 60000);
  if (!enabled) return null;
  return (
    <Panel title="Advertising activity">
      <div className="bento-list">
        {ads.isPending ? (
          <Loading />
        ) : ads.isError ? (
          <Failure retry={ads.refetch} />
        ) : ads.data.length ? (
          ads.data.map((a) => (
            <div className="record12" key={a.platform + ":" + a.ad_external_id}>
              <div>
                <b>{a.advertiser_name}</b>
                <small>
                  {pretty(a.platform)} · Last seen {date(a.last_seen_at)}
                </small>
              </div>
              <span className="tag">{a.product_category || pretty(a.data_source_label)}</span>
            </div>
          ))
        ) : (
          <Empty>No public ads collected yet.</Empty>
        )}
      </div>
      <Link className="text-link" to="/ad-intelligence">
        Explore public ads <ArrowUpRight size={15} />
      </Link>
    </Panel>
  );
}
export default function Center() {
  const status = useResource<Status>("/intelligence/status", true, 30000);
  const [selected, select] = useState(0);
  const { user } = useAuth();
  const showAds = permitted(screens.find((s) => s.number === 8)!, user!.role);
  const data = status.data;
  const warnings = data?.feed.filter((s) => s.kind === "TREND_EARLY_WARNING");
  const matches = data?.feed.filter(
    (s) => s.kind === "MARKETING_OPPORTUNITY" && s.basis?.startsWith("YouTube snapshot"),
  );
  return (
    <div className="intel12">
      <Heading
        title="Intelligence Center"
        subtitle={
          data?.last_sync_at
            ? "Last sync · " + date(data.last_sync_at, true)
            : "Collection status and emerging signals"
        }
      >
        <button
          className="btn outline-btn"
          disabled={status.isFetching}
          onClick={() => status.refetch()}
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </Heading>
      {status.isPending ? (
        <Loading />
      ) : status.isError || !data ? (
        <PageFailure error={status.error} retry={status.refetch} />
      ) : (
        <>
          <section className="panel11 cycle12">
            <div className="spread12">
              <h2>Autonomous intelligence cycle</h2>
              <State value={data.cycle?.status ?? "NO_RUN"} />
            </div>
            <div className="steps12">
              {stages.map(([name, Icon], i) => {
                const recorded = data.cycle?.stages.find((s) => s.stage === name);
                const value =
                  recorded?.status ??
                  (!data.cycle
                    ? "Waiting"
                    : data.cycle.status === "RUNNING"
                      ? "Pending"
                      : "Not recorded");
                return (
                  <button key={name} onClick={() => select(i)} aria-pressed={i === selected}>
                    <span className="tile12">
                      <Icon size={23} />
                    </span>
                    <strong>{pretty(name)}</strong>
                    <small className={value}>{value === "OK" ? "Completed" : pretty(value)}</small>
                    {i < 5 && <ChevronRight className="arrow12" size={18} />}
                  </button>
                );
              })}
            </div>
            <div className="explain12">
              <b>{pretty(stages[selected][0])}</b> {stages[selected][2]}
              {data.cycle && <small>Run started {date(data.cycle.started_at, true)}</small>}
            </div>
          </section>
          <div className="bento-row bento-major">
            <Panel title="Collection sources">
              <div className="bento-list source-list">
                {Object.keys(data.sources).length ? (
                  Object.entries(data.sources).map(([key, s]) => (
                    <div className="record12" key={key}>
                      <div>
                        <b>{pretty(key)}</b>
                        {s.status === "FAILED" || s.status === "RESTRICTED" ? (
                          <small>
                            {restrictions[s.status === "FAILED" ? "FAILED" : key] ||
                              restrictions.RESTRICTED}
                          </small>
                        ) : (
                          s.count != null && <small>{count(s.count)} records</small>
                        )}
                      </div>
                      <State value={s.status} />
                    </div>
                  ))
                ) : (
                  <Empty>No source report yet.</Empty>
                )}
              </div>
            </Panel>
            <div className="bento-stack">
              <Panel title="Emerging topics">
                <div className="bento-list feed-list">
                  {warnings?.length ? (
                    warnings.map((s) => (
                      <div key={s.topic} className="record12">
                        <TrendingUp size={19} />
                        <b>{s.topic}</b>
                        <span>
                          {s.previous_week} → {s.current_week} posts /{" "}
                          {s.basis?.startsWith("Trend Scout") ? "4 weeks · forecast" : "week"}
                        </span>
                      </div>
                    ))
                  ) : (
                    <Empty>No topic surge reported in the latest feed.</Empty>
                  )}
                  {matches?.map((s) => (
                    <div key={s.topic} className="record12">
                      <b>{s.topic}</b>
                      <small>{s.basis}</small>
                    </div>
                  ))}
                </div>
              </Panel>
              <Panel title="Latest collected posts">
                <div className="bento-list feed-list">
                  {data.posts.length ? (
                    data.posts.map((p) => (
                      <article key={p.id} className="post12">
                        <div className="spread12">
                          <strong>
                            {pretty(p.platform)} · {pretty(p.media_format)}
                          </strong>
                          <small>{date(p.published_at, true)}</small>
                        </div>
                        <p>{p.caption || "No caption"}</p>
                        {p.media_format === "PUBLIC_SNAPSHOT" ? (
                          <a
                            className="text-link"
                            target="_blank"
                            rel="noreferrer"
                            href={"https://www.youtube.com/watch?v=" + encodeURIComponent(p.id)}
                          >
                            Watch on YouTube ↗
                          </a>
                        ) : (
                          <Link className="text-link" to={"/creators/" + p.creator_id}>
                            Creator profile <ArrowUpRight size={15} />
                          </Link>
                        )}
                      </article>
                    ))
                  ) : (
                    <Empty>No eligible posts have been collected.</Empty>
                  )}
                </div>
              </Panel>
            </div>
          </div>
          <div className="bento-row">
            <Panel title="Social account health">
              <div className="bento-list">
                {data.accounts.length ? (
                  data.accounts.map((a, i) => (
                    <div className="record12" key={i}>
                      <div>
                        <b>{a.display_name || pretty(a.platform)}</b>
                        <small>
                          {pretty(a.platform)} ·{" "}
                          {a.last_synced_at
                            ? "Synced " + date(a.last_synced_at, true)
                            : "No completed sync"}
                        </small>
                        {a.restriction && (
                          <small>
                            {restrictions[a.restriction] ?? pretty(a.restriction)}{" "}
                            {a.recorded_at && date(a.recorded_at, true)}
                          </small>
                        )}
                      </div>
                      <State value={a.sync_status} />
                    </div>
                  ))
                ) : (
                  <Empty>No authorized accounts in this workspace.</Empty>
                )}
              </div>
              {user!.role !== "ADMIN" && (
                <Link to="/connect-accounts" className="text-link">
                  Account connections <ArrowUpRight size={15} />
                </Link>
              )}
            </Panel>
            <Activity enabled={showAds} />
          </div>
        </>
      )}
    </div>
  );
}
