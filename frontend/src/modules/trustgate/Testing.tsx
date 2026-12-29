import DemoProduct from "../../components/DemoProduct";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Megaphone, PackageCheck, ArrowUpRight } from "lucide-react";
import { api, useAuth } from "../../services/session";
import { Failure, Loading, Panel, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { date, Heading, useResource, Empty } from "../../components/ui/Intelligence";
import { UnpaidReviews, type Review } from "../../TrustPassport";
import { Files, Problem, Steps, encode, type Upload } from "./Shared";

type Sample = {
  id: string;
  creator_id: string;
  creator_name: string | null;
  product_id: string;
  product_name: string;
  status: string;
  partner_agency_id: string | null;
  tracking_number: string | null;
  testing_instructions: string | null;
};
type Paid = {
  id: string;
  platform: string;
  published_at: string | null;
  published_post_url: string;
};
const stages = ["Requested", "Approved", "Shipped", "Received", "Tested"];

function ReviewFeed({ id }: { id: string }) {
  const [offset, page] = useState(0);
  const q = useResource<Review[]>("/products/" + id + "/truth-reviews?limit=11&offset=" + offset);
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  return (
    <>
      <UnpaidReviews reviews={q.data.slice(0, 10)} />
      <div className="actions14">
        {offset > 0 && (
          <button className="btn outline-btn" onClick={() => page(offset - 10)}>
            Newer reviews
          </button>
        )}
        {q.data.length > 10 && (
          <button className="btn outline-btn" onClick={() => page(offset + 10)}>
            Older reviews
          </button>
        )}
      </div>
    </>
  );
}
function PaidFeed({ id }: { id: string }) {
  const q = useResource<Paid[]>("/marketplace/paid-posts?product_id=" + id);
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  if (!q.data.length)
    return <Empty>No disclosed paid posts are available to this account for this product.</Empty>;
  return q.data.map((post) => (
    <article className="line-item" key={post.id}>
      <b>Paid promotion · {pretty(post.platform)}</b>
      {post.published_at && date(post.published_at)}
      {/^https?:\/\//.test(post.published_post_url) && (
        <a className="link14" href={post.published_post_url} rel="noreferrer" target="_blank">
          View post <ArrowUpRight size={15} />
        </a>
      )}
    </article>
  ));
}
export function Feeds({ id }: { id: string }) {
  const [paid, toggle] = useState(false);
  return (
    <section className="panel11">
      <div className="tabs14" role="group" aria-label="Product content">
        <button aria-pressed={!paid} onClick={() => toggle(false)}>
          <FlaskConical size={18} />
          Independent Creator Truth Reviews
        </button>
        <button aria-pressed={paid} onClick={() => toggle(true)}>
          <Megaphone size={18} />
          Paid Promotional Posts
        </button>
      </div>
      {paid ? (
        <>
          <b className="state14 pending">Paid campaign content</b>
          <PaidFeed id={id} />
        </>
      ) : (
        <>
          <b className="state14 done">Independent · Unpaid</b>
          <p className="sub">
            Reviews from confirmed sample recipients are separate from paid promotional posts.
          </p>
          <ReviewFeed id={id} />
        </>
      )}
    </section>
  );
}
function Feedback({ sample: s, reload }: { sample: Sample; reload: () => Promise<void> }) {
  const [files, set] = useState<Upload[]>([]);
  const base = "/marketplace/products/" + s.product_id;
  const save = useMutation({
    mutationFn: async (f: FormData) =>
      api(base + "/truth-reviews", "POST", {
        sample_shipment_id: s.id,
        matches_specs: f.get("specs") === "yes",
        works_as_claimed: f.get("claims") === "yes",
        would_recommend: f.get("recommend") === "yes",
        strengths: f.get("strengths"),
        weaknesses: f.get("weaknesses"),
        is_paid_promotion: false,
        evidence_files: await Promise.all(files.map(encode)),
      }),
    onSuccess: reload,
  });
  return (
    <Panel title="Creator Truth Review">
      <form
        className="stack14"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <span className="state14 done">Independent · Unpaid</span>
        <p>
          Publish after testing. Your feedback is public. Uploaded evidence remains private to
          administrators.
        </p>
        {Object.entries({
          specs: "Matches specifications?",
          claims: "Works as claimed?",
          recommend: "Would you recommend it?",
        }).map(([name, label]) => (
          <fieldset key={name}>
            <legend>{label}</legend>
            <div className="actions14">
              {["Yes", "No"].map((v) => (
                <label className="check" key={v}>
                  <input required name={name} type="radio" value={v.toLowerCase()} />
                  {v}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        <label>
          Strengths
          <textarea name="strengths" required maxLength={4000} />
        </label>
        <label>
          Weaknesses
          <textarea name="weaknesses" required maxLength={4000} />
        </label>
        <Files mode="review" items={files} set={set} />
        <label className="check">
          <input required type="checkbox" />I tested this sample and received no payment for this
          review.
        </label>
        <Problem error={save.error} />
        <button className="btn primary" disabled={save.isPending}>
          Publish unpaid review
        </button>
      </form>
    </Panel>
  );
}
function IssueReport({ productId }: { productId: string }) {
  const base = "/marketplace/products/" + productId;
  const issue = useMutation({
    mutationFn: (description: string) => api(base + "/issues", "POST", { description }),
  });
  return (
    <details className="panel11 issue-bar">
      <summary>Report a product issue</summary>
      {issue.isSuccess ? (
        <p role="status">Issue sent to the review team.</p>
      ) : (
        <form
          className="stack14"
          onSubmit={(e) => {
            e.preventDefault();
            issue.mutate(String(new FormData(e.currentTarget).get("description")));
          }}
        >
          <label>
            What went wrong?
            <textarea required maxLength={4000} name="description" />
          </label>
          <Problem error={issue.error} />
          <button disabled={issue.isPending} className="btn outline-btn">
            Send issue report
          </button>
        </form>
      )}
    </details>
  );
}
function Tracker({ sample: s, reload }: { sample: Sample; reload: () => Promise<void> }) {
  const role = useAuth().user!.role;
  const dispatch =
    ["BRAND", "AGENCY"].includes(role) && ["REQUESTED", "APPROVED"].includes(s.status);
  const receive = role === "INFLUENCER" && s.status === "SHIPPED";
  const ship = s.status === "APPROVED";
  const update = useMutation({
    mutationFn: (f: FormData) =>
      receive
        ? api("/marketplace/samples/" + s.id + "/receive", "POST")
        : api("/agency/samples/" + s.id, "PATCH", {
            status: ship ? "SHIPPED" : "APPROVED",
            tracking_number: f.get("tracking"),
            testing_instructions: String(f.get("instructions")).trim() || null,
          }),
    onSuccess: reload,
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    update.mutate(new FormData(e.currentTarget));
  }
  return (
    <>
      <Steps labels={stages} index={stages.indexOf(pretty(s.status))} />
      <div className="bento-row bento-major sample-row">
        <Panel title="Sample tracking">
          <div className="stack14">
            <div className="line-item">
              Creator<b>{s.creator_name || s.creator_id.slice(0, 8)}</b>
            </div>
            <div className="line-item">
              Tracking number<b>{s.tracking_number ?? "Awaiting dispatch"}</b>
            </div>
            <div className="line-item">
              Partner agency<b>{s.partner_agency_id?.slice(0, 8) ?? "Unassigned"}</b>
            </div>
            <h3>Testing instructions</h3>
            <p className="note14">{s.testing_instructions || "No instructions provided."}</p>
            {(dispatch || receive) && (
              <form key={s.status} className="stack14" onSubmit={submit}>
                {dispatch && (
                  <>
                    {ship && (
                      <label>
                        Tracking number
                        <input required name="tracking" maxLength={150} />
                      </label>
                    )}
                    <label>
                      Instructions for the creator
                      <textarea
                        maxLength={4000}
                        defaultValue={s.testing_instructions ?? ""}
                        name="instructions"
                      />
                    </label>
                  </>
                )}
                <Problem error={update.error} />
                <button disabled={update.isPending} className="btn primary">
                  <PackageCheck size={17} />
                  {receive ? "Confirm receipt" : ship ? "Mark as shipped" : "Accept sample request"}
                </button>
              </form>
            )}
            {role === "INFLUENCER" && s.status === "TESTED" && (
              <p role="status">Your unpaid review has been published.</p>
            )}
          </div>
        </Panel>
        <div className="bento-stack">
          <Panel title="Testing record">
            <DemoProduct name={s.product_name} />
            <div className="stack14">
              <div className="line-item">
                Current stage<b>{pretty(s.status)}</b>
              </div>
              <div className="line-item">
                Review eligibility
                <b>
                  {s.status === "TESTED"
                    ? "Review submitted"
                    : s.status === "RECEIVED"
                      ? "Open to the recipient"
                      : "Unlocks after receipt confirmation"}
                </b>
              </div>
              <div className="line-item">
                Editorial separation<b>Independent · Unpaid</b>
              </div>
            </div>
            {dispatch && (
              <div className="dispatch-notes">
                <h3>Dispatch checklist</h3>
                <ul>
                  <li>
                    {ship
                      ? "Confirm the recipient and enter the tracking number."
                      : "Check the recipient and accept the sample request."}
                  </li>
                  <li>Include testing instructions for the creator.</li>
                  <li>Keep sample feedback separate from paid deliverables.</li>
                </ul>
              </div>
            )}
            <p>
              Sample testing is independent of paid deliverables. A creator can submit one review
              after confirming receipt.
            </p>
            <Link className="btn outline-btn" to={"/products/" + s.product_id + "/trust-passport"}>
              View Product Trust Passport <ArrowUpRight size={16} />
            </Link>
          </Panel>
          {role === "INFLUENCER" && <IssueReport productId={s.product_id} />}
        </div>
      </div>
      {role === "INFLUENCER" && s.status === "RECEIVED" && <Feedback sample={s} reload={reload} />}
      <Feeds id={s.product_id} />
    </>
  );
}
export default function Testing() {
  const [id, choose] = useState("");
  const cache = useQueryClient();
  const q = useResource<Sample[]>("/marketplace/samples");
  const sample = q.data?.find((s) => s.id === id) ?? q.data?.[0];
  const role = useAuth().user!.role;
  async function reload() {
    await Promise.all([
      q.refetch(),
      cache.invalidateQueries({ queryKey: ["truth-reviews", sample?.product_id] }),
      cache.invalidateQueries({
        predicate: (x) =>
          String(x.queryKey[2]).startsWith("/products/" + sample?.product_id + "/truth-reviews"),
      }),
    ]);
  }
  return (
    <div className="tg14">
      <Heading
        title="Product & Creator Testing"
        subtitle={
          role === "AGENCY"
            ? "Coordinate sample shipments for authorized client campaigns."
            : "Track product samples and independent testing."
        }
      />
      {q.isError ? (
        <PageFailure error={q.error} retry={q.refetch} />
      ) : q.isPending ? (
        <Loading />
      ) : !sample ? (
        <>
          <Empty>
            No sample requests are available to this account.
            {role === "INFLUENCER" && (
              <Link className="text-link" to="/marketplace">
                Explore verified opportunities
              </Link>
            )}
          </Empty>
          <div className="panel11">
            <b className="state14 done">Independent Creator Truth Reviews · Unpaid</b>
            <p>Sample reviews are kept separate from paid promotional posts.</p>
          </div>
        </>
      ) : (
        <>
          <label>
            Sample request
            <select value={sample.id} onChange={(e) => choose(e.target.value)}>
              {q.data.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.product_name} · {s.creator_name || s.creator_id.slice(0, 8)} ·{" "}
                  {pretty(s.status)} · {s.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <Tracker key={sample.id} sample={sample} reload={reload} />
        </>
      )}
    </div>
  );
}
