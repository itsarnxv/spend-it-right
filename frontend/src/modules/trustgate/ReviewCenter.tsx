import DemoProduct from "../../components/DemoProduct";
import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowUpRight,
  Download,
  History,
  ShieldCheck,
  Plus,
  ChevronLeft,
  ChevronRight,
  ScanText,
} from "lucide-react";
import { api, useAuth } from "../../services/session";
import { Loading, Failure, Panel, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, Empty, useResource, date } from "../../components/ui/Intelligence";
import { checks, types, State, Problem } from "./Shared";

type Item = { product_id: string; name: string; status: string };
type Check = {
  check_type: string;
  status: string;
  evidence_refs: string[];
  ai_analysis_summary?: string;
  reviewer_notes?: string;
  verified_claims?: string[];
};
type EventRow = {
  id: string;
  action: string;
  created_at: string;
  actor_id?: string;
  actor_role?: string;
  details: {
    reviewer_notes?: string;
    check_type?: string;
    message?: string;
    review_due_at?: string;
    evidence_refs_json?: string[];
    verified_claims?: string[];
  };
};
type RecordData = {
  can_review: boolean;
  review_conflict?: boolean;
  name?: string;
  status: string;
  checks: Check[];
  history: EventRow[];
  document_types?: string[];
  product?: {
    name: string;
    category: string;
    description: string;
    brand_id: string;
    seller_info?: string;
    manufacturer?: string;
    website_url?: string;
    purchase_url?: string;
    advertised_claims_json: string[];
    specifications_json: Record<string, unknown>;
  };
  evidence_documents?: { id: string; doc_type: string; sha256_hash: string }[];
  attachments?: { id: string; review_id: string | null; sha256_hash: string }[];
  issues?: { id: string; description: string }[];
  unpaid_review_evidence?: { review_id: string; urls: string[] }[];
};
function DownloadFile({
  path,
  id,
  label,
  hash,
}: {
  path: string;
  id: string;
  label: string;
  hash: string;
}) {
  const download = useMutation({
    mutationFn: async () => {
      const file = await api<Blob>(path + "/" + id);
      const url = URL.createObjectURL(file),
        a = document.createElement("a");
      a.href = url;
      a.download = id + ".bin";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    },
  });
  return (
    <div className="line-item">
      <div>
        <b>{label}</b>
        <small>{id}</small>
        <details>
          <summary>SHA-256</summary>
          <code>{hash}</code>
        </details>
      </div>
      <button
        className="btn outline-btn"
        aria-label={"Download " + label}
        onClick={() => download.mutate()}
        disabled={download.isPending}
      >
        <Download size={16} />
      </button>
      <Problem error={download.error} />
    </div>
  );
}
function Evidence({ data, path, check }: { data: RecordData; path: string; check: Check }) {
  const p = data.product;
  return (
    <div className="bento-stack">
      <DemoProduct name={p?.name ?? data.name} />
      <Panel title="Evidence documents">
        <div className="bento-list">
          {!data.evidence_documents?.length && !data.document_types?.length && (
            <p className="sub">No documents submitted.</p>
          )}
          {data.document_types?.map((t, i) => (
            <div key={i} className="line-item">
              {types[t]}
            </div>
          ))}
          {data.evidence_documents?.map((d) => (
            <DownloadFile
              key={d.id}
              path={path + "/evidence"}
              id={d.id}
              label={types[d.doc_type]}
              hash={d.sha256_hash}
            />
          ))}
          {data.attachments?.map((a) => (
            <DownloadFile
              key={a.id}
              path={path + "/attachments"}
              id={a.id}
              label={a.review_id ? "Review evidence · " + a.review_id.slice(0, 8) : "Product photo"}
              hash={a.sha256_hash}
            />
          ))}
        </div>
        {p && <small>Private files are unscanned. Verify them in an isolated viewer.</small>}
      </Panel>
      {p && (
        <section className="panel11 assistant14">
          <h3>
            <ScanText size={18} />
            AI Verification Assistant
          </h3>
          <b>{checks[check.check_type]}</b>
          <p>{check.ai_analysis_summary}</p>
          <small>
            Rule-based screening of the initial submission. Review any later evidence manually.
          </small>
        </section>
      )}
    </div>
  );
}
function SubmittedDetails({ data }: { data: RecordData }) {
  const p = data.product;
  if (!p) return null;
  return (
    <Panel title="Submitted details">
      <div className="submission-body bento-list">
        <p>
          {p.category} · {p.description}
        </p>
        <small>Brand · {p.brand_id}</small>
        {p.manufacturer && <p>Manufacturer · {p.manufacturer}</p>}
        {p.seller_info && <p>Seller · {p.seller_info}</p>}
        <p>{p.website_url}</p>
        <p>{p.purchase_url}</p>
        <div className="spec-cells">
          {Object.entries(p.specifications_json).map(([k, v]) => (
            <div key={k} className="line-item">
              {k}
              <b>{String(v)}</b>
            </div>
          ))}
        </div>
        {p.advertised_claims_json.map((c, i) => (
          <p key={c}>
            Claim {i + 1} · {c}
          </p>
        ))}
      </div>
    </Panel>
  );
}
const needed: Record<string, string[]> = {
  BRAND_IDENTITY: ["BUSINESS_ID"],
  PRODUCT_DOCS: ["PRODUCT_DOC", "SPEC_SHEET"],
  CLAIM_EVIDENCE: ["PRODUCT_DOC", "CERTIFICATION", "SPEC_SHEET", "LAB_REPORT"],
  CERTIFICATION: ["CERTIFICATION"],
  INDEPENDENT_TESTING: ["LAB_REPORT"],
};
function Controls({
  data,
  check,
  path,
  reload,
}: {
  data: RecordData;
  check: Check;
  path: string;
  reload: () => Promise<void>;
}) {
  const kind = check.check_type;
  const [status, set] = useState(check.status);
  const [error, warn] = useState("");
  const version = data.history.length ? "?latest=" + data.history[0].id : "";
  const mutation = useMutation({
    mutationFn: ({ route, body }: { route: string; body: unknown }) =>
      api(path + route + version, route.startsWith("/checks/") ? "PATCH" : "POST", body),
    onSuccess: reload,
  });
  const ready =
    data.status === "HUMAN_REVIEW" &&
    ["PRODUCT_DOCS", "BRAND_IDENTITY"].every((k) =>
      data.checks.some((c) => c.check_type === k && c.status === "VERIFIED"),
    ) &&
    !data.checks.some((c) => ["FAILED", "IN_REVIEW"].includes(c.status));
  function send(e: FormEvent<HTMLFormElement>, action: string) {
    e.preventDefault();
    warn("");
    const form = new FormData(e.currentTarget);
    const reviewer_notes = String(form.get("notes")).trim();
    if (!reviewer_notes) return warn("Enter a reason before saving.");
    if (action === "decision") {
      const decision = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)
        ?.value;
      if (!decision) return warn("Select a decision.");
      const due = String(form.get("due") || "");
      if (
        decision === "VERIFIED_WITH_LIMITATIONS" &&
        (!ready || !due || Date.parse(due) <= Date.now())
      )
        return warn("Resolve outstanding checks and choose a future review date.");
      const action = decision === "REJECTED" ? "Reject" : "Approve with limitations";
      if (
        !window.confirm(
          action + " · " + data.product!.name + "? This decision will be recorded permanently.",
        )
      )
        return;
      mutation.mutate({
        route: "/decision",
        body: {
          reviewer_notes,
          decision,
          review_due_at: decision === "REJECTED" ? null : new Date(due).toISOString(),
        },
      });
      return;
    }
    if (
      data.status === "VERIFIED_WITH_LIMITATIONS" &&
      !window.confirm("Reopen this product and remove it from the marketplace immediately?")
    )
      return;
    if (action === "request")
      return mutation.mutate({
        route: "/requests",
        body: { check_type: kind, message: reviewer_notes },
      });
    const refs = form.getAll("ref"),
      claims = form.getAll("claim");
    if (
      status === "VERIFIED" &&
      !data.evidence_documents?.some(
        (d) => refs.includes(d.id) && (!needed[kind] || needed[kind].includes(d.doc_type)),
      )
    )
      return warn("Select applicable evidence for this check.");
    if (status === "VERIFIED" && kind === "CLAIM_EVIDENCE" && !claims.length)
      return warn("Select at least one supported claim.");
    mutation.mutate({
      route: "/checks/" + kind,
      body: { reviewer_notes, status, evidence_refs_json: refs, verified_claims: claims },
    });
  }
  return (
    <fieldset disabled={mutation.isPending} className="bento-rows">
      <div className="bento-row review-pair">
        <Evidence data={data} path={path} check={check} />
        <Panel title={checks[kind]}>
          <form className="stack14" onSubmit={(e) => send(e, "check")}>
            <label>
              Check status
              <select value={status} onChange={(e) => set(e.target.value)}>
                {[
                  "NOT_STARTED",
                  "IN_REVIEW",
                  "VERIFIED",
                  "UNVERIFIED",
                  "NOT_COMPLETED",
                  "FAILED",
                ].map((s) => (
                  <option key={s} value={s}>
                    {pretty(s)}
                  </option>
                ))}
              </select>
            </label>
            <fieldset>
              <legend>Cite evidence</legend>
              {needed[kind] && (
                <small>
                  For verification, include {needed[kind].map((t) => types[t]).join(" or ")}.
                </small>
              )}
              {data.evidence_documents?.map((d) => (
                <label key={d.id} className="check">
                  <input
                    type="checkbox"
                    name="ref"
                    value={d.id}
                    defaultChecked={check.evidence_refs.includes(d.id)}
                  />
                  {types[d.doc_type]} · {d.id.slice(0, 8)}
                </label>
              ))}
            </fieldset>
            {kind === "CLAIM_EVIDENCE" && status === "VERIFIED" && (
              <fieldset>
                <legend>Supported claims</legend>
                {data.product!.advertised_claims_json.map((c) => (
                  <label key={c} className="check">
                    <input
                      name="claim"
                      type="checkbox"
                      value={c}
                      defaultChecked={check.verified_claims?.includes(c)}
                    />
                    {c}
                  </label>
                ))}
              </fieldset>
            )}
            <label>
              Private reviewer notes
              <textarea
                name="notes"
                defaultValue={check.reviewer_notes ?? ""}
                required
                maxLength={4000}
              />
            </label>
            <button className="btn primary">Save check</button>
          </form>
          <details>
            <summary>Request missing information</summary>
            <form className="stack14" onSubmit={(e) => send(e, "request")}>
              <label>
                Message to brand and authorized agency
                <textarea name="notes" required maxLength={4000} />
              </label>
              <p className="sub">
                This reopens the selected check and clears its current verification.
              </p>
              <button className="btn outline-btn">Send request</button>
            </form>
          </details>
        </Panel>
      </div>
      {(error || mutation.isError) && (
        <div className="error14">
          {error ? <p role="alert">{error}</p> : <Problem error={mutation.error} />}
        </div>
      )}
      <div className="bento-row review-pair">
        <SubmittedDetails data={data} />
        <Panel title="Final decision">
          <form className="stack14" onSubmit={(e) => send(e, "decision")}>
            {!ready && (
              <p className="sub">
                Begin human review, verify identity and product documentation, and resolve all
                failed or in-review checks to enable approval.
              </p>
            )}
            <label>
              Next review date and time
              <input type="datetime-local" name="due" disabled={!ready} />
            </label>
            <label>
              Decision rationale
              <textarea name="notes" required maxLength={4000} />
            </label>
            <div className="actions14">
              <button type="submit" className="btn outline-btn" value="REJECTED">
                Reject
              </button>
              <button
                type="submit"
                className="btn primary"
                value="VERIFIED_WITH_LIMITATIONS"
                disabled={!ready}
              >
                <ShieldCheck size={17} />
                Approve with limitations
              </button>
            </div>
          </form>
        </Panel>
      </div>
    </fieldset>
  );
}
function HistoryLog({ data, id, canReply }: { data: RecordData; id: string; canReply: boolean }) {
  return (
    <Panel title="Decision history">
      <small>Append-only · Latest first</small>
      <div className="bento-list">
        {data.history.map(({ action, actor_id, actor_role, created_at, details, id: key }, i) => {
          const kind = details.check_type;
          const open =
            canReply &&
            action === "information.requested" &&
            data.status === "HUMAN_REVIEW" &&
            data.checks.some((c) => c.check_type === kind && c.status === "IN_REVIEW") &&
            !data.history
              .slice(0, i)
              .some(
                (h) => h.details.check_type === kind || h.action.startsWith("check." + kind + "."),
              );
          return (
            <article className="history14" key={key}>
              <History size={16} />
              <div className="audit-entry">
                <b>
                  {pretty(action.replaceAll(".", " "))}
                  {kind && " · " + checks[kind]}
                </b>
                <small>
                  {date(created_at, true)}
                  {actor_role && " \u00b7 " + pretty(actor_role)}
                  {actor_id && " · " + actor_id}
                </small>
                <div>
                  <p>{details.message || details.reviewer_notes}</p>
                  {details.review_due_at && (
                    <small>Review due {date(details.review_due_at, true)}</small>
                  )}
                  {details.verified_claims?.map((c) => (
                    <p key={c}>{c}</p>
                  ))}
                  {details.evidence_refs_json?.map((r) => (
                    <small key={r}>Evidence · {r}</small>
                  ))}
                  {open && (
                    <Link
                      className="text-link"
                      to={"/products/submit?product=" + id + "&request=" + key}
                    >
                      Supply requested information
                    </Link>
                  )}
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </Panel>
  );
}
function Detail({ item, refresh }: { item: Item; refresh: () => Promise<unknown> }) {
  const role = useAuth().user?.role,
    id = item.product_id,
    path = "/trustgate/" + encodeURIComponent(id);
  const q = useResource<RecordData>(path);
  const [selected, choose] = useState("BRAND_IDENTITY"),
    [saved, notice] = useState(false);
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  const data = q.data,
    canReview = (role === "ADMIN" || role === "AGENCY") && data.can_review,
    check = data.checks.find((c) => c.check_type === selected) ?? data.checks[0];
  return (
    <>
      <div className="spread12">
        <div className="actions14">
          <b>{data.product?.name ?? data.name}</b>
          <State value={data.status} />
        </div>
        <Link className="link14" to={"/products/" + encodeURIComponent(id) + "/trust-passport"}>
          Public passport <ArrowUpRight size={16} />
        </Link>
      </div>
      <div className="checks14" role="group" aria-label="Verification checks">
        {data.checks.map((c, i) => (
          <button
            key={c.check_type}
            aria-pressed={check === c}
            onClick={() => {
              choose(c.check_type);
              notice(false);
            }}
          >
            <b>
              {i + 1} · {checks[c.check_type]}
            </b>
            <State value={c.status} />
          </button>
        ))}
      </div>
      {saved && <p role="status">Review record saved.</p>}
      {canReview && data.product ? (
        <Controls
          key={selected + data.history[0]?.id}
          data={data}
          path={path}
          check={check}
          reload={async () => {
            await Promise.all([q.refetch(), refresh()]);
            notice(true);
          }}
        />
      ) : (
        <div className="bento-row">
          <Evidence data={data} path={path} check={check} />
          <Panel title={checks[check.check_type]}>
            <State value={check.status} />
            <p className="sub">
              {data.review_conflict
                ? "Conflict of interest. Another reviewer must verify this product."
                : "Read-only access. An internal reviewer records verification decisions."}
            </p>
            {check.evidence_refs.map((r) => (
              <small key={r}>Evidence · {r}</small>
            ))}
          </Panel>
        </div>
      )}
      {canReview && data.product && (
        <>
          {!!data.issues?.length && (
            <Panel title="Reported issues">
              <div className="bento-list">
                {data.issues.map((i) => (
                  <p key={i.id}>{i.description}</p>
                ))}
              </div>
            </Panel>
          )}
          {data.unpaid_review_evidence?.some((r) => r.urls.length) && (
            <Panel title="Review evidence">
              <div className="bento-list">
                {data.unpaid_review_evidence?.map((r) =>
                  r.urls.map((url) => (
                    <p key={r.review_id + url}>
                      Review {r.review_id.slice(0, 8)} · {url}
                    </p>
                  )),
                )}
              </div>
            </Panel>
          )}
        </>
      )}
      <HistoryLog data={data} id={id} canReply={!canReview && role !== "ADMIN"} />
    </>
  );
}
export default function ReviewCenter() {
  const [params, set] = useSearchParams();
  const [offset, page] = useState(0);
  const queue = useResource<Item[]>("/trustgate?limit=26&offset=" + offset);
  const rows = queue.data?.slice(0, 25) ?? [];
  const requested = params.get("product");
  if (requested && !rows.some((r) => r.product_id === requested))
    rows.unshift({ product_id: requested, name: "Linked product", status: "" });
  const item = rows.find((r) => r.product_id === requested) ?? rows[0];
  function changePage(n: number) {
    set({});
    page(n);
  }
  return (
    <div className="tg14">
      <Heading
        title="Product Verification Center"
        subtitle="Review evidence, track decisions and check what the public can see."
      >
        <Link className="btn primary" to="/products/submit">
          <Plus size={17} />
          Submit product
        </Link>
      </Heading>
      {queue.isError ? (
        <PageFailure error={queue.error} retry={queue.refetch} />
      ) : queue.isPending ? (
        <Loading />
      ) : !item ? (
        <Empty>No submissions in your workspace yet.</Empty>
      ) : (
        <>
          <div className="row14">
            <label>
              Product
              <select value={item.product_id} onChange={(e) => set({ product: e.target.value })}>
                {rows.map((r) => (
                  <option key={r.product_id} value={r.product_id}>
                    {r.name} · {r.product_id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
            {(offset > 0 || queue.data.length > 25) && (
              <>
                <button
                  className="btn outline-btn"
                  disabled={!offset}
                  aria-label="Previous products"
                  onClick={() => changePage(offset - 25)}
                >
                  <ChevronLeft />
                </button>
                <button
                  className="btn outline-btn"
                  disabled={queue.data.length <= 25}
                  aria-label="Next products"
                  onClick={() => changePage(offset + 25)}
                >
                  <ChevronRight />
                </button>
              </>
            )}
          </div>
          <Detail key={item.product_id} item={item} refresh={queue.refetch} />
        </>
      )}
    </div>
  );
}
