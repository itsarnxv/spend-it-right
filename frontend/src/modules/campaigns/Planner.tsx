import { Modal, Slider } from "../../components/ui/Primitives";
import { readableMessage } from "../../services/format";
import { useState, useRef, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { LockKeyhole, RefreshCw, Play, Scale } from "lucide-react";
import { api, useAuth } from "../../services/session";
import { Loading, Panel, pretty } from "../../components/ui";
import { useResource, date } from "../../components/ui/Intelligence";
import { Allocation, type Decision, type Infeasible } from "./Allocation";
import {
  useCampaign,
  Frame,
  ErrorBox,
  Journey,
  money,
  num,
  creator,
  type Campaign,
} from "./Shared";

async function preview(base: string, budgets: number[]) {
  const result = await api<{ scenarios: (Decision | Infeasible)[] }>(base + "/preview", "POST", {
    budgets,
  });
  return result.scenarios;
}
function Simulator({ base, budget }: { base: string; budget: number }) {
  const [error, set] = useState("");
  const compare = useMutation({ mutationFn: (budgets: number[]) => preview(base, budgets) });
  function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const list = new FormData(e.currentTarget).getAll("budget").filter(Boolean).map(Number);
    if (new Set(list).size !== list.length) return set("Use different budgets for each scenario.");
    set("");
    compare.mutate(list);
  }
  return (
    <Panel title="Alternative allocation simulator">
      <form
        className="stack14"
        onSubmit={run}
        onChange={() => {
          compare.reset();
          set("");
        }}
      >
        <div className="sim15">
          {[budget, Math.max(1, Math.round(budget * 0.8)), undefined].map((value, i) => (
            <label key={i}>
              Budget {i + 1} {i === 2 ? "(optional)" : ""}
              <input
                name="budget"
                type="number"
                min="1"
                max={1e12}
                required={i !== 2}
                defaultValue={value}
              />
            </label>
          ))}
        </div>
        <button className="btn outline-btn" disabled={compare.isPending}>
          <Scale size={17} />
          {compare.isPending ? "Optimizing…" : "Compare budgets"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      <ErrorBox error={compare.error} />
      {compare.data && (
        <div className="sim15">
          {compare.data.map((s) => (
            <article key={s.budget}>
              <h3>{money(s.budget)}</h3>
              {"message" in s ? (
                <p>{readableMessage(s.message)}</p>
              ) : (
                <>
                  <p>{money(s.total_spend)} allocated</p>
                  <p>{money(s.unspent_reserve)} reserve</p>
                  <b>{num(s.median_estimate)} median views</b>
                  {s.allocations.map((a) => (
                    <div key={a.creator_id} className="line-item">
                      <span>
                        {creator(a.creator_id, s.names)} × {a.posts}
                      </span>
                      {money(a.allocation)}
                    </div>
                  ))}
                </>
              )}
            </article>
          ))}
        </div>
      )}
    </Panel>
  );
}
function Approval({
  plan,
  c,
  base,
  reload,
}: {
  plan: Decision;
  c: Campaign;
  base: string;
  reload: () => Promise<unknown>;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [review, check] = useState([false, false, false]);
  const ready = review.every(Boolean) && ((c.status === "DRAFT" && !!plan.revision) || !!c.plan_id);
  const save = useMutation({
    mutationFn: async () => {
      if (!ready) throw new Error("Review required");
      if (c.status === "DRAFT")
        await api(base + "/plan", "POST", { budget: plan.budget, revision: plan.revision });
      if (["DRAFT", "PLANNED"].includes(c.status)) await api(base + "/submit", "POST");
      await api(base + "/approve", "POST", { confirm: true });
    },
    onSettled: async () => {
      modal.current?.close();
      await reload();
    },
  });
  return (
    <Panel title="Human approval required">
      <div className="stack14">
        {[
          "I reviewed creator choices, exclusions and advertising restrictions.",
          "I understand the forecast ranges, fatigue and trust risks.",
          "I authorize " +
            money(plan.total_spend) +
            " allocated with " +
            money(plan.unspent_reserve) +
            " held in reserve.",
        ].map((s, i) => (
          <label className="check" key={s}>
            <input
              type="checkbox"
              checked={review[i]}
              onChange={() => check(review.map((v, j) => (i === j ? !v : v)))}
            />
            {s}
          </label>
        ))}
        <button
          className="btn primary"
          disabled={!ready || save.isPending}
          onClick={() => modal.current?.showModal()}
        >
          <LockKeyhole size={16} />
          Approve &amp; Lock Campaign Budget
        </button>
        <ErrorBox error={save.error} />
        <Modal
          className="lock15"
          ref={modal}
          aria-labelledby="confirm15"
          onCancel={(e) => {
            if (save.isPending) e.preventDefault();
          }}
        >
          <div className="stack14">
            <b className="gate-title">Human Approval Gate</b>
            <h2 id="confirm15">
              Lock {money(plan.budget)} for {c.name}?
            </h2>
            <p>
              {plan.allocations.length} creators · {money(plan.total_spend)} allocated ·{" "}
              {money(plan.unspent_reserve)} unspent
            </p>
            <p>
              The allocation becomes immutable. This records your approval. Activation is a separate
              step and no payment is made here.
            </p>
            <div className="actions14">
              <button
                className="btn outline-btn"
                disabled={save.isPending}
                onClick={() => modal.current?.close()}
              >
                Cancel
              </button>
              <button
                className="btn primary"
                disabled={!ready || save.isPending}
                onClick={() => save.mutate()}
              >
                {save.isPending ? "Saving…" : "Confirm approval"}
              </button>
            </div>
          </div>
        </Modal>
      </div>
    </Panel>
  );
}
export function Launch({
  base,
  c,
  reload,
}: {
  base: string;
  c: Campaign;
  reload: () => Promise<unknown>;
}) {
  const ready = c.status === "APPROVED" && !!c.approved_by && !!c.approved_at;
  const launch = useMutation({
    mutationFn: () => api(base + "/activate", "POST"),
    onSuccess: reload,
  });
  return (
    <Panel title="Campaign activation">
      <p className="sub">
        {ready
          ? "Approved " +
            date(c.approved_at!, true) +
            ". Activation checks product verification, dates and current permissions."
          : "Approval and a locked allocation are required before launch."}
      </p>
      <button
        className="btn primary mt-3"
        disabled={!ready || launch.isPending}
        onClick={() => {
          if (ready && window.confirm("Activate " + c.name + " and create tracking links?"))
            launch.mutate();
        }}
      >
        <Play size={16} />
        Activate campaign
      </button>
      <ErrorBox error={launch.error} />
    </Panel>
  );
}
function Workspace({
  base,
  c,
  reload,
}: {
  base: string;
  c: Campaign;
  reload: () => Promise<unknown>;
}) {
  const role = useAuth().user!.role;
  const draft = c.status === "DRAFT";
  const [budget, set] = useState(String(c.budget_inr));
  const [previous, remember] = useState<Decision>();
  const priorBudget = previous?.budget ?? c.budget_inr;
  const frozen = useResource<Decision>(base + "/recommendation", !!c.plan_id, 15000);
  const recalc = useMutation({
    mutationFn: async (n: number) => (await preview(base, [n]))[0] as Decision,
  });
  const rehearsal = import.meta.env.VITE_DEMO_MODE === "true" && c.brief?.startsWith("DEMO_SEED");
  const initial = useQuery({
    queryKey: ["showcase-preview", base, c.budget_inr, role],
    enabled: !!rehearsal && draft && budget === String(c.budget_inr),
    gcTime: 0,
    retry: false,
    queryFn: async () => (await preview(base, [c.budget_inr]))[0] as Decision,
  });
  const plan = draft
    ? (recalc.data ??
      (rehearsal && !recalc.isError && budget === String(c.budget_inr) ? initial.data : undefined))
    : frozen.isError
      ? undefined
      : frozen.data;
  const pending = draft || ["PLANNED", "PENDING_APPROVAL"].includes(c.status);
  function edit(value: string) {
    if (recalc.data) remember(recalc.data);
    set(value);
    recalc.reset();
  }
  return (
    <>
      <Journey stage={c.activated_at ? 3 : 2} />
      <Panel title="AI Creator Matching & Spending Planner">
        {c.brief && (
          <details>
            <summary>Review campaign brief</summary>
            <p>{c.brief}</p>
            <p>
              {c.objective && pretty(c.objective)} · {c.topics_json?.join(", ")}
            </p>
            {!!c.things_to_avoid_json?.length && <p>Avoid · {c.things_to_avoid_json.join(", ")}</p>}
            <Link className="text-link" to={"/products/" + c.product_id + "/trust-passport"}>
              Check Product Trust Passport
            </Link>
          </details>
        )}
        <p className="sub">
          {pretty(c.pricing_mode)} · Minimum {c.target_creators} creators · Up to 3 posts each ·
          OR-Tools CP-SAT
        </p>
        {draft ? (
          <form
            className="budget15"
            onSubmit={(e) => {
              e.preventDefault();
              recalc.mutate(Number(budget));
            }}
          >
            <label>
              Campaign budget (INR)
              <input
                required
                type="number"
                min="1"
                max={1e12}
                value={budget}
                onChange={(e) => edit(e.target.value)}
              />
            </label>
            <label>
              <b>{budget ? money(budget) : "Enter an amount"}</b>
              <Slider
                aria-label="Adjust budget"
                min="1"
                step="1"
                max={Math.max(2000000, c.budget_inr, Number(budget))}
                value={Number(budget)}
                onChange={(e) => edit(e.target.value)}
              />
            </label>
            <button className="btn primary" disabled={recalc.isPending}>
              <RefreshCw size={16} />
              {recalc.isPending ? "Optimizing…" : "Recalculate Plan"}
            </button>
          </form>
        ) : (
          <p className="note14">
            <LockKeyhole size={16} />
            {money(c.budget_inr)} · Saved allocation. Comparisons leave the saved plan unchanged.
          </p>
        )}
        {draft && budget && Number(budget) !== priorBudget && (
          <div className="budget-change" role="status">
            <b>
              {money(priorBudget)} → {money(budget)}
            </b>
            <span>
              {Number(budget) > priorBudget ? "Increase" : "Decrease"} of{" "}
              {money(Math.abs(Number(budget) - priorBudget))}
            </span>
            {previous && plan ? (
              <span>
                Creators {previous.allocations.length} → {plan.allocations.length} · Allocated{" "}
                {money(previous.total_spend)} → {money(plan.total_spend)}
              </span>
            ) : (
              !plan && <span>Recalculate to update allocations.</span>
            )}
          </div>
        )}
        <ErrorBox error={recalc.error || frozen.error || initial.error} />
        {rehearsal && (
          <p className="note14">
            {c.approved_at
              ? "Rehearsal complete. The plan is locked."
              : "Demo Seed · Approval ends this rehearsal."}{" "}
            No live spend or activation.
          </p>
        )}
        {!draft && frozen.isLoading && <Loading />}
        {!plan && draft && !recalc.isError && (
          <p className="note14">
            Recalculate to match consented applicants. You can adjust the budget until you save the
            allocation.
          </p>
        )}
      </Panel>
      {plan && <Allocation data={plan} />}
      {role === "BRAND" && pending && plan && (
        <Approval plan={plan} key={plan.revision ?? c.plan_id} c={c} base={base} reload={reload} />
      )}
      {role !== "BRAND" && pending && (
        <p className="note14">
          Only the owning brand can save, approve and activate the spending plan.
        </p>
      )}
      {!rehearsal && role === "BRAND" && (pending || c.status === "APPROVED") && (
        <Launch base={base} c={c} reload={reload} />
      )}
      {c.activated_at && (
        <Link className="link14" to={base + "/monitor"}>
          View campaign delivery
        </Link>
      )}
      {(draft || c.plan_id) && (
        <Simulator base={base} budget={plan?.budget ?? c.budget_inr} key={plan?.budget} />
      )}
    </>
  );
}
export default function Planner() {
  const { base, q } = useCampaign();
  return (
    <Frame base={base} q={q}>
      {q.data && (
        <Workspace
          base={base}
          key={base + q.data.campaign.status}
          c={q.data.campaign}
          reload={q.refetch}
        />
      )}
    </Frame>
  );
}
