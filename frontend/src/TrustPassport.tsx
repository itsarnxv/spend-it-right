import DemoProduct from "./components/DemoProduct";
import { apiOrigin } from "./services/origin";
import { pretty, formatDate as date } from "./services/format";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { PageFailure } from "./components/ui/404";
import { RequestError } from "./services/session";
import { checks, types, State } from "./modules/trustgate/Shared";
import {
  ClipboardCheck,
  FileSearch,
  Info,
  MessageSquareText,
  Shield,
  ArrowLeft,
} from "lucide-react";

type Passport = {
  references?: { id: string; doc_type: string }[];
  name: string;
  category: string;
  status: string;
  verified_at: string | null;
  review_due_at: string | null;
  checks: { check_type: string; status: string; evidence_refs: string[] }[];
  verified_claims: { claim: string; evidence_refs: string[] }[];
  unverified_claims: string[];
  verification_limitations: string[];
};

export type Review = {
  id: string;
  is_paid_promotion: false;
  strengths: string;
  weaknesses: string;
  matches_specs: boolean;
  works_as_claimed: boolean;
  would_recommend: boolean;
  created_at: string;
};

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(apiOrigin + "/api/v1/products/" + path, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw new RequestError(response.status);
  return response.json();
}

function References({ ids, docs }: { ids: string[]; docs: Passport["references"] }) {
  if (!ids.length) return null;
  return (
    <div className="mt-2 text-xs text-black">
      {ids.map((id) => {
        const kind = docs?.find((d) => d.id === id)?.doc_type;
        return (
          <details key={id}>
            <summary className="cursor-pointer font-semibold text-black">
              Evidence · {kind ? types[kind] : "Reference"} · {id.slice(0, 8)}
            </summary>
            <code className="mt-1 block break-all">{id}</code>
            <p>Original documents are restricted to administrators.</p>
          </details>
        );
      })}
    </div>
  );
}

export function UnpaidReviews({ reviews }: { reviews: Review[] }) {
  const unpaid = reviews.filter((item) => item.is_paid_promotion === false);
  return (
    <div className="mt-4 space-y-4">
      {!unpaid.length && <p>No unpaid sample reviews have been submitted.</p>}
      {unpaid.map((r) => (
        <article key={r.id} className="border border-black bg-white p-5">
          <header className="flex flex-wrap justify-between gap-2 text-sm">
            <strong className="text-black">Unpaid sample review</strong>
            <time dateTime={r.created_at}>{date(r.created_at)}</time>
          </header>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="font-bold">Strengths</dt>
              <dd>{r.strengths}</dd>
            </div>
            <div>
              <dt className="font-bold">Weaknesses</dt>
              <dd>{r.weaknesses}</dd>
            </div>
          </dl>
          <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-2 border-t pt-4 text-sm">
            <li>
              Matches specs <b>{r.matches_specs ? "Yes" : "No"}</b>
            </li>
            <li>
              Works as claimed <b>{r.works_as_claimed ? "Yes" : "No"}</b>
            </li>
            <li>
              Would recommend <b>{r.would_recommend ? "Yes" : "No"}</b>
            </li>
          </ul>
        </article>
      ))}
    </div>
  );
}

export function TrustPassport() {
  const { id } = useParams();
  const key = encodeURIComponent(id ?? "");
  const passport = useQuery({
    queryKey: ["passport", key],
    queryFn: ({ signal }) => read<Passport>(key + "/trust-passport", signal),
    retry: false,
    refetchInterval: 30000,
  });
  const reviews = useQuery({
    queryKey: ["truth-reviews", key],
    queryFn: ({ signal }) => read<Review[]>(key + "/truth-reviews", signal),
    enabled: passport.isSuccess,
    retry: false,
  });
  const p = passport.data;
  return (
    <main className="ledger mx-auto max-w-5xl break-words px-5 py-10 sm:px-10">
      <a className="inline-flex items-center gap-2 text-sm font-bold text-black" href="/">
        <ArrowLeft size={16} /> Spend It Right
      </a>
      {passport.isError ? (
        <PageFailure
          error={passport.error}
          message="Passport unavailable. Check the product link or try again."
          retry={passport.refetch}
        />
      ) : !p ? (
        <p className="py-10" role="status">
          Loading product checks…
        </p>
      ) : (
        <>
          <header className="summary my-6 p-7 sm:p-10">
            <p className="flex items-center gap-2 text-sm font-bold text-black">
              <Shield size={20} />
              Product Trust Passport
            </p>
            <h1 className="mt-5 text-3xl font-extrabold tracking-tight sm:text-4xl">{p.name}</h1>
            <DemoProduct name={p.name} />
            <p className="mt-1 text-black">{p.category}</p>
            <div className="mt-6 flex flex-wrap items-center gap-5 text-sm">
              <strong className="bg-white px-4 py-2">{pretty(p.status)}</strong>
              <span>
                Verified <b>{date(p.verified_at)}</b>
              </span>
              <span>
                Review due <b>{date(p.review_due_at)}</b>
              </span>
            </div>
          </header>
          <aside
            aria-label="Verification limitations"
            className="mb-6 border border-black limitations p-5 text-sm text-black"
          >
            <h2 className="mb-2 flex items-center gap-2 font-bold">
              <Info size={18} />
              Verification limitations
            </h2>
            <strong>Document checks do not guarantee physical product safety.</strong>
            {p.verification_limitations.map((note) => (
              <p key={note}>{note}</p>
            ))}
          </aside>
          <div className="bento-row bento-major">
            <section className="border bg-white p-6">
              <h2 className="mb-3 flex items-center gap-2 text-lg font-bold">
                <ClipboardCheck size={20} />
                Verification checks
              </h2>
              <ul className="divide-y bento-list">
                {p.checks.map((c) => (
                  <li key={c.check_type} className="py-3 text-sm">
                    <div className="flex flex-wrap justify-between gap-2">
                      <b>{checks[c.check_type] ?? pretty(c.check_type)}</b>
                      <State value={c.status} />
                    </div>
                    <References ids={c.evidence_refs} docs={p.references} />
                  </li>
                ))}
              </ul>
            </section>
            <section className="border bg-white p-6">
              <h2 className="flex items-center gap-2 text-lg font-bold">
                <FileSearch size={20} />
                Product claims
              </h2>
              <div className="bento-list">
                <h3 className="mb-2 mt-5 font-bold text-black">Verified claims</h3>
                {!p.verified_claims.length && (
                  <p className="text-sm text-black">No claims currently verified.</p>
                )}
                {p.verified_claims.map((c) => (
                  <div key={c.claim} className="mb-3">
                    {c.claim}
                    <References ids={c.evidence_refs} docs={p.references} />
                  </div>
                ))}
                <h3 className="mb-2 mt-5 border-t pt-5 font-bold">Unverified claims</h3>
                {p.unverified_claims.length ? (
                  <ul className="list-disc space-y-2 pl-5">
                    {p.unverified_claims.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-black">None listed.</p>
                )}
              </div>
            </section>
          </div>
          <section aria-labelledby="truth" className="mt-7 border border-black bg-white p-6">
            <h2 id="truth" className="flex items-center gap-2 text-xl font-extrabold text-black">
              <MessageSquareText size={22} /> Creator Truth Reviews
            </h2>
            <p className="mt-2 text-sm text-black">
              Creators confirmed receipt of a sample. These unpaid reviews are separate from paid
              campaign posts.
            </p>
            {reviews.isError ? (
              <p role="alert">Reviews unavailable.</p>
            ) : reviews.data ? (
              <UnpaidReviews reviews={reviews.data} />
            ) : (
              <p role="status">Loading reviews…</p>
            )}
          </section>
        </>
      )}
    </main>
  );
}
