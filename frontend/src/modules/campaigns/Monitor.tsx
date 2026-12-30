import { formatDate } from "../../services/format";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Copy, ArrowRight, ExternalLink, Radio } from "lucide-react";
import { api, useAuth } from "../../services/session";
import { apiOrigin } from "../../services/origin";
import { Panel, pretty, Loading, Failure } from "../../components/ui";
import { useResource, date, Empty } from "../../components/ui/Intelligence";
import {
  type Delivery,
  type Detail,
  type Analytics,
  ErrorBox,
  Journey,
  Stats,
  creator,
  money,
  num,
  pct,
  Frame,
  useCampaign,
} from "./Shared";
import { Launch } from "./Planner";

type Ripple = {
  parent_post: string;
  child_post: string;
  parent_creator: string;
  responding_creator: string;
  evidence_source: string;
  confidence: number;
};
export function Chains({ links }: { links: Ripple[] }) {
  const roots = links.filter((e) => !links.some((p) => p.child_post === e.parent_post));
  function branch(e: Ripple, seen: Set<string>): Ripple[][] {
    const next = links.filter((p) => p.parent_post === e.child_post && !seen.has(p.child_post));
    return next.length
      ? next.flatMap((p) => branch(p, new Set([...seen, p.child_post])).map((path) => [e, ...path]))
      : [[e]];
  }
  return roots
    .flatMap((e) => branch(e, new Set([e.parent_post, e.child_post])))
    .map((path, i) => (
      <div className="ripple15" key={i}>
        <b>{creator(path[0].parent_creator)}</b>
        {path.map((edge) => (
          <span key={edge.child_post}>
            <span className="tag">
              {pretty(edge.evidence_source)} · {pct(edge.confidence)}
            </span>
            <ArrowRight size={16} />
            <b>{creator(edge.responding_creator)}</b>
          </span>
        ))}
      </div>
    ));
}
function Ripples({ base }: { base: string }) {
  const q = useResource<{ links: Ripple[]; truncated: boolean }>(
    base + "/analytics/ripples",
    true,
    30000,
  );
  return (
    <Panel title="Ripple detection chains">
      {q.isError ? (
        <Failure retry={q.refetch} />
      ) : q.isPending ? (
        <Loading />
      ) : (
        <>
          {q.data.links.length ? (
            <>
              <p className="sub">
                Original creator → responding creator · Evidence and confidence per link
              </p>
              <Chains links={q.data.links} />
            </>
          ) : (
            <Empty>No visible ripple links recorded for this campaign.</Empty>
          )}
          {q.data.truncated && (
            <p className="note14">Showing a bounded graph. Further relationships may exist.</p>
          )}
        </>
      )}
    </Panel>
  );
}
function CopyValue({ label, value }: { label: string; value: string }) {
  const [message, show] = useState("");
  return (
    <div className="row14">
      <label>
        {label}
        <input readOnly value={value} onFocus={(e) => e.target.select()} />
      </label>
      <button
        aria-label={"Copy " + label}
        className="btn outline-btn"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            show("Copied");
          } catch {
            show("Select and copy manually");
          }
        }}
      >
        <Copy size={15} />
      </button>
      {message && <small role="status">{message}</small>}
    </div>
  );
}
function Checklist({
  base,
  d,
  data,
  reload,
}: {
  base: string;
  d: Delivery;
  data: Detail;
  reload: () => Promise<unknown>;
}) {
  const role = useAuth().user!.role;
  const path = base + "/deliverables/" + d.id + "/";
  const submit = useMutation({
    mutationFn: ({ action, body }: { action: string; body?: unknown }) =>
      api(path + action, "POST", body),
    onSuccess: reload,
  });
  function act(e: FormEvent<HTMLFormElement>, action: string) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    submit.mutate({
      action,
      body:
        action === "submit"
          ? Object.fromEntries(form)
          : { ad_disclosure_verified: form.has("disclosure") },
    });
  }
  return (
    <article className="item15">
      <div className="spread12">
        <b>
          {role === "INFLUENCER" ? "My post" : creator(d.creator_id)} · {d.id.slice(0, 6)}
        </b>
        <span className={d.status === "VERIFIED" ? "good15" : "tag"}>{pretty(d.status)}</span>
      </div>
      <p>
        Due {formatDate(d.due_date)} · Ad disclosure{" "}
        {d.ad_disclosure_verified ? "verified" : "pending"}
      </p>
      {d.published_post_url && (
        <a className="link14" href={d.published_post_url} target="_blank" rel="noreferrer">
          Inspect post <ExternalLink size={13} />
        </a>
      )}
      {["PUBLISHED", "VERIFIED"].includes(d.status) && (
        <small>
          {num(d.actual_views)} views · {num(d.actual_engagement)} engagements
        </small>
      )}
      {data.campaign.status === "ACTIVE" && (
        <fieldset disabled={submit.isPending}>
          {role === "INFLUENCER" &&
            d.status === "PENDING" &&
            (data.available_posts?.length ? (
              <form className="stack14" onSubmit={(e) => act(e, "submit")}>
                <label>
                  Synced campaign post
                  <select required name="post_id">
                    <option value="">Select a post</option>
                    {data.available_posts.map((p) => (
                      <option key={p.id} value={p.id}>
                        {date(p.published_at, true)} · {p.caption?.slice(0, 60) || p.id.slice(0, 8)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Published post URL
                  <input name="published_post_url" required type="url" pattern="https://.+" />
                </label>
                <button className="btn primary">Submit for disclosure review</button>
              </form>
            ) : (
              <Link className="text-link" to="/connect-accounts">
                Sync an eligible post to submit
              </Link>
            ))}
          {["BRAND", "AGENCY"].includes(role) &&
            d.status === "SUBMITTED" &&
            d.published_post_url && (
              <form onSubmit={(e) => act(e, "publish")}>
                <label className="check">
                  <input type="checkbox" required name="disclosure" />I checked the required ad
                  disclosure on this post.
                </label>
                <button className="btn outline-btn">Confirm publication</button>
              </form>
            )}
          {role === "BRAND" && d.status === "PUBLISHED" && (
            <button className="btn outline-btn" onClick={() => submit.mutate({ action: "verify" })}>
              Verify synced metrics
            </button>
          )}
          <ErrorBox error={submit.error} />
        </fieldset>
      )}
    </article>
  );
}

function Live({
  base,
  data,
  reload,
}: {
  base: string;
  data: Detail;
  reload: () => Promise<unknown>;
}) {
  const role = useAuth().user!.role,
    c = data.campaign;
  const report = useResource<Analytics>(base + "/analytics", true, 15000);
  const alerts = report.data?.alerts;
  const rows = data.deliverables ?? data.items ?? [];
  const links = Array.isArray(data.tracking) ? data.tracking : data.tracking ? [data.tracking] : [];
  const direct = (report.data?.total ?? report.data?.personal ?? report.data)?.tracked_direct;
  const finish = useMutation({
    mutationFn: () => api(base + "/complete", "POST"),
    onSuccess: reload,
  });
  return (
    <>
      <Journey
        stage={
          direct?.purchases ? 5 : direct?.clicks || rows.some((d) => d.actual_engagement) ? 4 : 3
        }
      />
      <div className="spread12">
        <span className="link14">
          <Radio size={16} />
          Refreshes every 15 seconds
        </span>
        {c.status === "ACTIVE" && role === "BRAND" && (
          <button
            className="btn outline-btn"
            disabled={finish.isPending}
            onClick={() => {
              if (
                window.confirm(
                  "Complete this campaign? Tracking redirects will stop and unfinished posts will stay incomplete.",
                )
              )
                finish.mutate();
            }}
          >
            Complete campaign
          </button>
        )}
      </div>
      <ErrorBox error={finish.error} />
      <Stats
        items={[
          [
            "Verified posts",
            rows.filter((d) => d.status === "VERIFIED").length + " / " + rows.length,
          ],
          ["Tracked clicks", num(direct?.clicks)],
          ["Tracked purchases", num(direct?.purchases)],
          ["Tracked revenue", money(direct?.revenue_inr)],
        ]}
      />
      {report.isError && <ErrorBox error={report.error} />}
      {alerts && (
        <Panel title="Live Campaign Copilot">
          {alerts.length ? (
            alerts.map((a) => (
              <article className="item15" key={a.kind + a.deliverable_id}>
                <b className="warn15">{pretty(a.kind)}</b> · Post {a.deliverable_id.slice(0, 6)}
                {a.actual_views != null && (
                  <small>
                    {num(a.actual_views)} actual vs {num(a.expected_views)} expected views
                  </small>
                )}
                <p>{a.suggestion}</p>
              </article>
            ))
          ) : (
            <p className="sub">No current anomalies or overdue deliverables.</p>
          )}
        </Panel>
      )}
      <div className="bento-row">
        <Panel title="Deliverable checklist">
          <div className="bento-list deliverables">
            {rows.map((d) => (
              <Checklist
                key={d.id + d.status}
                base={base}
                d={d}
                data={data}
                reload={async () => Promise.all([reload(), report.refetch()])}
              />
            ))}
          </div>
        </Panel>
        <Panel title="UTM links & promo codes">
          {c.status !== "ACTIVE" && (
            <p className="note14">Campaign closed. Redirects are inactive.</p>
          )}
          <div className="bento-list deliverables">
            {links.map((l) => (
              <article key={l.creator_id} className="item15">
                <b>{creator(l.creator_id)}</b>
                <small>
                  {num(l.clicks_count)} clicks · {num(l.conversions_count)} conversions
                </small>
                <CopyValue
                  label="UTM tracking link"
                  value={new URL(l.utm_path, apiOrigin || window.location.origin).href}
                />
                <CopyValue label="Promo code" value={l.promo_code} />
              </article>
            ))}
          </div>
        </Panel>
      </div>
      {role !== "INFLUENCER" && <Ripples base={base} />}
    </>
  );
}
export default function Monitor() {
  const { base, q } = useCampaign(),
    role = useAuth().user?.role;
  const c = q.data?.campaign;
  return (
    <Frame base={base} q={q}>
      {c &&
        q.data &&
        (c.activated_at ? (
          <Live base={base} data={q.data} reload={q.refetch} />
        ) : (
          <>
            <Journey stage={2} />
            <Panel title="Campaign has not launched">
              <p>Deliverables and tracking links are created on activation.</p>
              {role !== "INFLUENCER" && (
                <Link className="text-link" to={base + "/planner"}>
                  Review the spending plan
                </Link>
              )}
            </Panel>
            {role === "BRAND" && <Launch base={base} c={c} reload={q.refetch} />}
          </>
        ))}
    </Frame>
  );
}
