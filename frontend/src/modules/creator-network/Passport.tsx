import { formatDate } from "../../services/format";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api, explanation, useAuth } from "../../services/session";
import { Heading, Empty, SearchBox, date, useResource } from "../../components/ui/Intelligence";
import { Failure, Loading, Panel, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Locked, Photo, creatorName, fmt, platforms, scopes, type Scope } from "./Shared";

type Grant = { grantee_org_id: string; scope: Scope };
type Org = { id: string; role: string; company: string | null };
type Forecast = {
  data_source_type: string;
  target_coverage: number;
  creator_id: string;
  as_of: string;
  metric: string;
  pred_low: number;
  pred_high: number;
  pred_median: number;
  consistency: string;
};
type Performance = {
  observations: number;
  median_views: number | null;
  recent_median_views: number | null;
  previous_median_views: number | null;
};
type Signal = {
  platform: string;
  display_name: string | null;
  segments: {
    age_group: string;
    gender?: string;
    followers?: number;
    viewer_percentage?: number;
    start_date?: string;
    end_date?: string;
  }[];
};
export type Audience = {
  creator_id: string;
  has_private_consent: boolean;
  audience_insights?: Signal[];
};
type Passport = Audience & {
  name: string | null;
  photo_url: string | null;
  niche: string | null;
  data_source_type: string;
  strongest_platform: string | null;
  accounts: { platform: string; display_name: string | null; last_synced_at: string | null }[];
  confidence_level: string;
  last_synced_at: string | null;
  has_analytics_consent: boolean;
  influencer_intel?: Forecast | null;
  topic_expertise: { topic_id: string; posts: number }[];
  public_activity: { platform: string; post_count: number; performance: Performance | null }[];
  private_analytics?: { platform: string; performance: Performance }[];
  collaboration_history: { campaigns: number; brands: number };
};

export function Manager() {
  const [search, find] = useState(""),
    [scope, select] = useState<Scope>("PRIVATE_ANALYTICS");
  const [busy, wait] = useState(false),
    [notice, set] = useState("");
  const matches = useResource<Org[]>(
    "/privacy/organizations?q=" + encodeURIComponent(search.trim()),
    search.trim().length >= 2,
  );
  const grants = useResource<(Grant & Org & { revoked_at: string | null })[]>(
    "/privacy/consents",
    true,
    15000,
  );
  const requests = useResource<(Grant & Omit<Org, "id">)[]>("/privacy/requests", true, 15000);
  async function update(g: Grant, id?: string) {
    if (
      !window.confirm(
        (id ? "Revoke " : "Grant ") +
          pretty(g.scope) +
          (id ? " from " : " for ") +
          g.grantee_org_id +
          "?",
      )
    )
      return;
    wait(true);
    set("");
    try {
      if (id) await api("/privacy/consents/" + id, "DELETE");
      else
        await api("/privacy/consents", "POST", {
          scope: g.scope,
          grantee_org_id: g.grantee_org_id,
        });
      await Promise.all([grants.refetch(), requests.refetch()]);
      set(id ? "Access revoked." : "Access granted.");
    } catch (e) {
      set(explanation(e));
    } finally {
      wait(false);
    }
  }
  const active = grants.data?.filter((g) => !g.revoked_at);
  return (
    <Panel title="Consent Manager">
      <p>Control analytics and audience access separately for each organization.</p>
      {notice && (
        <p role="status" className="notice12">
          {notice}
        </p>
      )}
      <h3>Access requests</h3>
      <div className="bento-list consent-list">
        {requests.isPending ? (
          <Loading />
        ) : requests.isError ? (
          <Failure retry={requests.refetch} />
        ) : requests.data.length ? (
          requests.data.map((g) => (
            <div className="record12" key={g.grantee_org_id + g.scope}>
              <div>
                <b>
                  {g.company || pretty(g.role)} · {pretty(g.scope)}
                </b>
                <small>{g.grantee_org_id}</small>
              </div>
              <button className="btn outline-btn" disabled={busy} onClick={() => update(g)}>
                Grant
              </button>
            </div>
          ))
        ) : (
          <small>No pending requests.</small>
        )}
      </div>
      <h3>Grant access</h3>
      <div className="consent-fields">
        <SearchBox placeholder="Brand or org ID" value={search} onChange={find} />
        <select
          aria-label="Consent scope"
          value={scope}
          onChange={(e) => select(e.target.value as Scope)}
        >
          {scopes.map((s) => (
            <option key={s} value={s}>
              {pretty(s)}
            </option>
          ))}
        </select>
      </div>
      <div className="bento-list consent-list">
        {search.trim().length >= 2 &&
          (matches.isPending ? (
            <Loading />
          ) : matches.isError ? (
            <Failure retry={matches.refetch} />
          ) : matches.data.length ? (
            matches.data.map((o) => (
              <div className="record12" key={o.id}>
                <div>
                  <b>{o.company || pretty(o.role)}</b>
                  <small>{o.id}</small>
                </div>
                <button
                  className="btn outline-btn"
                  disabled={
                    busy || active?.some((g) => g.grantee_org_id === o.id && g.scope === scope)
                  }
                  onClick={() => update({ grantee_org_id: o.id, scope })}
                >
                  Grant
                </button>
              </div>
            ))
          ) : (
            <small>No matching organization.</small>
          ))}
      </div>
      <h3>Active access</h3>
      <div className="bento-list consent-list">
        {grants.isPending ? (
          <Loading />
        ) : grants.isError ? (
          <Failure retry={grants.refetch} />
        ) : active?.length ? (
          active.map((g) => (
            <div className="record12" key={g.id}>
              <div>
                <b>
                  {g.company || pretty(g.role)} · {pretty(g.scope)}
                </b>
                <small>{g.grantee_org_id}</small>
              </div>
              <button className="danger13" disabled={busy} onClick={() => update(g, g.id)}>
                Revoke
              </button>
            </div>
          ))
        ) : (
          <small>No active grants.</small>
        )}
      </div>
    </Panel>
  );
}
export function AudiencePanel({ data: d }: { data: Audience }) {
  return (
    <Panel title="Audience insights">
      <div className="bento-list">
        {d.has_private_consent !== true ? (
          <Locked id={d.creator_id} scope="AUDIENCE_DEMOGRAPHICS" />
        ) : d.audience_insights?.length ? (
          d.audience_insights.map((a, i) => (
            <section key={i}>
              <h3>
                {platforms[a.platform]} · {a.display_name}
              </h3>
              {a.segments.map((s, j) => (
                <div key={j} className="record12">
                  <div>
                    <b>
                      {s.age_group} {s.gender}
                    </b>
                    {s.start_date && (
                      <small>
                        {formatDate(s.start_date)} – {formatDate(s.end_date)}
                      </small>
                    )}
                  </div>
                  <span>
                    {s.viewer_percentage != null
                      ? s.viewer_percentage + "% of viewers"
                      : s.followers != null
                        ? fmt(s.followers) + " followers"
                        : "Unavailable"}
                  </span>
                </div>
              ))}
            </section>
          ))
        ) : (
          <Empty>No demographic breakdown supplied.</Empty>
        )}
      </div>
    </Panel>
  );
}
function Gauge({ f }: { f: Forecast }) {
  const span = f.pred_high - f.pred_low;
  const marker = span > 0 ? (100 * (f.pred_median - f.pred_low)) / span : 50;
  return (
    <>
      <div className="spread12">
        <b>Next post · {f.metric}</b>
        <span className="state12 ACTIVE">{pretty(f.consistency)}</span>
      </div>
      <div className="gauge13" aria-hidden>
        <i style={{ left: marker + "%" }} />
      </div>
      <div className="stats12">
        <div>
          Low<strong>{fmt(f.pred_low)}</strong>
        </div>
        <div>
          Median<strong>{fmt(f.pred_median)}</strong>
        </div>
        <div>
          High<strong>{fmt(f.pred_high)}</strong>
        </div>
      </div>
      <small>Influencer Intel · 80% prediction interval · {date(f.as_of, true)}</small>
    </>
  );
}
function performance(p: Performance) {
  return (
    <>
      <div>
        <dt>Median views</dt>
        <dd>{fmt(p.median_views)}</dd>
      </div>
      <div>
        <dt>Previous 10</dt>
        <dd>{fmt(p.previous_median_views)}</dd>
      </div>
      <div>
        <dt>Latest 10</dt>
        <dd>{fmt(p.recent_median_views)}</dd>
      </div>
    </>
  );
}
export default function PassportPage() {
  const { id } = useParams(),
    { user } = useAuth();
  const q = useResource<Passport>("/creators/" + id + "/passport", true, 15000);
  const d = q.data;
  if (q.isPending) return <Loading />;
  const demo = import.meta.env.VITE_DEMO_MODE === "true";
  if (
    q.isError ||
    !d ||
    d.creator_id !== id ||
    d.data_source_type !== (demo ? "DEMO_SEED" : "OAUTH_VERIFIED")
  )
    return (
      <PageFailure
        error={q.error}
        retry={q.refetch}
        message="Passport unavailable. Please check current access."
      />
    );
  const owner = user!.id === id;
  const f = d.has_analytics_consent === true ? d.influencer_intel : null;
  return (
    <div className="intel12 network13">
      <Heading
        title="Creator Data Passport"
        subtitle={
          demo
            ? "Demo Seed · Synthetic post history. No verified social analytics."
            : "Authorized accounts, observed history and sharing permissions."
        }
      >
        {owner && (
          <Link className="btn outline-btn" to="/connect-accounts">
            Manage accounts
          </Link>
        )}
      </Heading>
      <section className="panel11 hero13">
        <div className="spread12">
          <div className="identity13">
            <Photo url={d.photo_url} />
            <div>
              <h2>{creatorName(d.creator_id, d.name)}</h2>
              <small>
                {d.niche && d.niche + " · "}
                {d.last_synced_at ? "Synced " + date(d.last_synced_at, true) : "No completed sync"}
              </small>
            </div>
          </div>
          <span className="tag">
            <ShieldCheck size={15} />
            Confidence · {pretty(d.confidence_level)}
          </span>
        </div>
        <div className="actions13">
          {d.accounts.map((a, i) => (
            <span key={i} className="tag">
              {platforms[a.platform]} · {a.display_name || "Linked"}
            </span>
          ))}
        </div>
        <div className="stats12">
          <div>
            Strongest by followers
            <strong>{d.strongest_platform ? platforms[d.strongest_platform] : "—"}</strong>
          </div>
          <div>
            Campaigns<strong>{d.collaboration_history.campaigns}</strong>
          </div>
          <div>
            Brands<strong>{d.collaboration_history.brands}</strong>
          </div>
        </div>
      </section>
      <div className="bento-row">
        <Panel title="Historical content">
          <div className="bento-list">
            {d.public_activity.length ? (
              d.public_activity.map((p) => (
                <dl className="platform-cells" key={p.platform}>
                  <div>
                    <dt>Platform &amp; posts</dt>
                    <dd>
                      {platforms[p.platform]} · {p.post_count} posts
                    </dd>
                  </div>
                  {p.performance && performance(p.performance)}
                </dl>
              ))
            ) : (
              <Empty>No synchronized posts available.</Empty>
            )}
            {d.topic_expertise.map((t) => (
              <div className="record12" key={t.topic_id}>
                <b>Topic · {t.topic_id}</b>
                <span>{t.posts} posts</span>
              </div>
            ))}
          </div>
        </Panel>
        <AudiencePanel data={d} />
      </div>
      <div className="bento-row">
        <Panel title="Private analytics">
          {d.has_analytics_consent !== true ? (
            <Locked id={d.creator_id} scope="PRIVATE_ANALYTICS" />
          ) : (
            <>
              <div className="bento-list">
                {d.private_analytics?.map((a) => (
                  <dl key={a.platform} className="platform-cells">
                    <div>
                      <dt>Private activity</dt>
                      <dd>
                        {platforms[a.platform]} · {a.performance.observations} view observations
                      </dd>
                    </div>
                    {performance(a.performance)}
                  </dl>
                ))}
              </div>
              <h3>Influencer Intel</h3>
              {f &&
              f.data_source_type === d.data_source_type &&
              f.creator_id === id &&
              f.target_coverage === 0.8 ? (
                <Gauge f={f} />
              ) : (
                <Empty>No current authorized forecast or consistency classification.</Empty>
              )}
            </>
          )}
        </Panel>
        {owner && <Manager />}
      </div>
    </div>
  );
}
