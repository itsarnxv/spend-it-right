import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api, explanation, useAuth } from "../../services/session";
import { Loading, Failure, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, date, Empty, useResource } from "../../components/ui/Intelligence";
import { Photo, Drawer } from "./Shared";

type Listing = {
  product_id: string;
  campaign_id: string;
  name: string;
  status: string;
  category: string;
  description: string;
  sample_available: boolean;
  sample_requested: boolean;
  applied: boolean;
  brand: string | null;
  image_url: string | null;
  eligibility: string | null;
  compensation: string | null;
  deliverables: string | null;
  application_deadline: string | null;
  review_due_at: string;
};
type Passport = {
  name: string;
  status: string;
  review_due_at: string;
  verified_at: string;
  checks: { check_type: string; status: string; evidence_refs: string[] }[];
  verification_limitations: string[];
  verified_claims: { claim: string; evidence_refs: string[] }[];
  unverified_claims: string[];
};

function ProductPassport({ id }: { id: string }) {
  const q = useResource<Passport>("/products/" + id + "/trust-passport", true, 15000);
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  const p = q.data;
  return (
    <>
      <h3>{p.name}</h3>
      <span className="tag">{pretty(p.status)}</span>
      {p.verified_at && (
        <p>
          Verified {date(p.verified_at)} · Review due {date(p.review_due_at)}
        </p>
      )}
      <h3>Verification limitations</h3>
      {p.verification_limitations.map((s) => (
        <p key={s}>{s}</p>
      ))}
      {p.checks.map((c) => (
        <div key={c.check_type} className="record12">
          <b>{pretty(c.check_type)}</b>
          <span>{pretty(c.status)}</span>
        </div>
      ))}
      <h3>Verified claims</h3>
      {p.verified_claims.length ? (
        p.verified_claims.map((c) => (
          <p key={c.claim}>
            {c.claim}
            <small>Evidence · {c.evidence_refs.join(", ")}</small>
          </p>
        ))
      ) : (
        <small>None recorded.</small>
      )}
      <h3>Unverified claims</h3>
      {p.unverified_claims.length ? (
        p.unverified_claims.map((c) => <p key={c}>{c}</p>)
      ) : (
        <small>None listed.</small>
      )}
      <Link className="text-link" to={"/products/" + id + "/trust-passport"}>
        Full passport and unpaid reviews
      </Link>
    </>
  );
}
export function isOpen(
  p: Pick<Listing, "status" | "review_due_at" | "application_deadline">,
  now: number,
) {
  return (
    p.status === "VERIFIED_WITH_LIMITATIONS" &&
    Date.parse(p.review_due_at) > now &&
    (p.application_deadline == null || Date.parse(p.application_deadline) > now)
  );
}
export default function Marketplace() {
  const { user } = useAuth(),
    client = useQueryClient();
  const creator = user!.role === "INFLUENCER";
  const [offset, page] = useState(0),
    [open, show] = useState(""),
    [busy, wait] = useState(false),
    [notice, set] = useState("");
  const [now, tick] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const q = useResource<Listing[]>(
    "/marketplace/opportunities?limit=13&offset=" + offset,
    true,
    30000,
  );
  const rows = q.data?.slice(0, 12).filter((p) => isOpen(p, now)) ?? [];
  async function action(p: Listing, key: "apply" | "samples" | "decline") {
    if (
      key === "decline" &&
      !window.confirm("Decline " + p.name + "? This removes the opportunity from your marketplace.")
    )
      return;
    wait(true);
    set("");
    try {
      await api("/marketplace/opportunities/" + p.product_id + "/" + key, "POST");
      set(
        p.name +
          " · " +
          {
            apply: "Application submitted",
            samples: "Sample requested",
            decline: "Opportunity declined",
          }[key],
      );
      if (key === "decline" && offset && rows.length === 1) page(offset - 12);
      await client.invalidateQueries({ queryKey: ["overview"] });
    } catch (e) {
      set(explanation(e));
    } finally {
      await q.refetch();
      wait(false);
    }
  }
  return (
    <div className="intel12 network13">
      <Heading
        title="Creator Marketplace"
        subtitle={
          creator
            ? "Explore campaign opportunities with current TrustGate approval."
            : "Verified opportunities · Applications and sample requests are creator-only."
        }
      />
      {notice && (
        <p role="status" className="notice12">
          {notice}
        </p>
      )}
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <PageFailure error={q.error} retry={q.refetch} />
      ) : (
        <>
          {rows.length ? (
            <div className="cards13">
              {rows.map((p) => (
                <article className="panel11 offer13" key={p.product_id}>
                  <Photo url={p.image_url} product />
                  <div className="spread12">
                    <small>
                      {p.brand || "Brand name unavailable"} · {p.category}
                    </small>
                    <button className="tag" onClick={() => show(p.product_id)}>
                      <ShieldCheck size={15} />
                      Verified with limitations
                    </button>
                  </div>
                  <h2>{p.name}</h2>
                  <small>Campaign · {p.campaign_id}</small>
                  <p>{p.description}</p>
                  <dl>
                    <dt>Compensation</dt>
                    <dd>{p.compensation || "Not supplied"}</dd>
                    <dt>Deliverables</dt>
                    <dd>{p.deliverables || "Not supplied"}</dd>
                    <dt>Apply by</dt>
                    <dd>
                      {p.application_deadline
                        ? date(p.application_deadline, true)
                        : "No stated deadline"}
                    </dd>
                    <dt>Sample</dt>
                    <dd>{p.sample_available ? "Available" : "Unavailable"}</dd>
                    <dt>Eligibility</dt>
                    <dd>{p.eligibility || "Not supplied"}</dd>
                  </dl>
                  <button className="text-link" onClick={() => show(p.product_id)}>
                    Product Trust Passport
                  </button>
                  {creator && (
                    <div className="actions13">
                      <button
                        className="btn primary"
                        disabled={busy || p.applied}
                        onClick={() => action(p, "apply")}
                      >
                        {p.applied ? "Applied" : "Apply"}
                      </button>
                      <button
                        className="btn outline-btn"
                        disabled={busy || !p.sample_available || p.sample_requested}
                        onClick={() => action(p, "samples")}
                      >
                        {p.sample_requested ? "Sample requested" : "Request Sample"}
                      </button>
                      <button
                        className="danger13"
                        disabled={busy || p.applied || p.sample_requested}
                        onClick={() => action(p, "decline")}
                      >
                        Decline
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="panel11">
              <Empty>No verified opportunities are currently open.</Empty>
            </div>
          )}
          {(offset > 0 || q.data.length > 12) && (
            <div className="spread12 pages12">
              <button
                disabled={!offset}
                className="btn outline-btn"
                onClick={() => page(offset - 12)}
              >
                Previous
              </button>
              <button
                disabled={q.data.length <= 12}
                className="btn outline-btn"
                onClick={() => page(offset + 12)}
              >
                Next
              </button>
            </div>
          )}
          {open && rows.some((p) => p.product_id === open) && (
            <Drawer title="Product Trust Passport" close={() => show("")}>
              <ProductPassport id={open} />
            </Drawer>
          )}
        </>
      )}
    </div>
  );
}
