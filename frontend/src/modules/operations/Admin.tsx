import { pretty, readableMessage } from "../../services/format";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useAuth } from "../../services/session";
import { useQueryClient } from "@tanstack/react-query";
import { Failure, Loading, Panel } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, useResource, SearchBox } from "../../components/ui/Intelligence";
import { Table } from "../campaigns/Shared";
import { Badge, Grid, stamp, Tabs, useAction, Sync, type Run } from "./Shared";

type Person = {
  id: string;
  email: string;
  active: boolean;
  role: string;
  profile: string;
  review: { status?: string; evidence?: string; reviewer?: string; at?: string };
};
type Data = {
  health: Record<string, string>;
  integrations: Record<string, string>;
  sync: Run[];
  jobs: { kind: string; label: string; status: string; id: string }[];
  tickets: { id: string; user_id: string; created_at: string; kind: string; message: string }[];
  datasets: { id: string; created_at: string; t_end: string }[];
  errors: { observed_at: string; relative_error: number }[];
  threshold: number;
  logs: {
    actor_id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    created_at: string;
  }[];
};
type Officer = Pick<Person, "email" | "active"> & {
  full_name: string;
  employee_department?: string;
  provisioned_at: string;
};

function Verifiers() {
  const { user } = useAuth();
  const cache = useQueryClient();
  const list = useResource<Officer[]>("/admin/agencies", user?.role === "ADMIN");
  const { run, notice, busy } = useAction();
  if (user?.role !== "ADMIN") return null;
  return (
    <Panel title="Provision Company Verifier / Agency">
      <div className="pair16 staff16">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const fields = new FormData(form);
            void run(async () => {
              await api("/admin/provision-agency", "POST", {
                full_name: fields.get("full_name"),
                email: fields.get("email"),
                employee_department: fields.get("employee_department") || null,
                temporary_password: fields.get("temporary_password"),
              });
              form.reset();
              await cache.invalidateQueries({ queryKey: ["intelligence", user.id] });
            }, "Verifier account created. Share the credentials securely.");
          }}
        >
          <div className="pair16">
            <label>
              Full name
              <input required name="full_name" maxLength={160} pattern=".*\S.*" />
            </label>
            <label>
              Work email
              <input required name="email" type="email" autoComplete="off" maxLength={254} />
            </label>
          </div>
          <label>
            Department (optional)
            <input name="employee_department" maxLength={120} />
          </label>
          <label>
            Temporary password
            <input
              required
              name="temporary_password"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
              pattern="(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[^a-zA-Z0-9\s]).{12,128}"
              aria-describedby="password-rule"
            />
          </label>
          <small id="password-rule">
            Use 12 to 128 characters with uppercase, lowercase, a number and a symbol. Ask the
            employee to change it after signing in.
          </small>
          <button className="btn primary" disabled={busy}>
            {busy ? "Creating account…" : "Create verifier account"}
          </button>
          {notice}
        </form>
        <section>
          <h3>Provisioned staff</h3>
          {list.isPending ? (
            <Loading />
          ) : list.isError ? (
            <Failure retry={list.refetch} />
          ) : (
            <div className="staff-list16">
              {!list.data.length && <p>No verifiers provisioned yet.</p>}
              {list.data.map((person) => (
                <article key={person.email}>
                  <div className="row16">
                    <b>{person.full_name}</b>
                    <Badge value={person.active ? "ACTIVE" : "SUSPENDED"} />
                  </div>
                  <span>{person.email}</span>
                  <small>
                    {person.employee_department && person.employee_department + " \u00b7 "}
                    {stamp(person.provisioned_at)}
                  </small>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </Panel>
  );
}

function Directory({ pending }: { pending: boolean }) {
  const [q, search] = useState(""),
    [offset, page] = useState(0);
  const result = useResource<{ users: Person[]; more: boolean }>(
    "/admin/users?pending=" + pending + "&offset=" + offset + "&q=" + encodeURIComponent(q),
  );
  const { run, notice, busy } = useAction();
  function patch(u: Person, body: object) {
    void run(async () => {
      await api("/admin/users/" + u.id, "PATCH", body);
      await result.refetch();
    });
  }
  return (
    <Panel title={pending ? "Brand and creator verification queue" : "User and role management"}>
      <SearchBox
        value={q}
        onChange={(s) => {
          search(s);
          page(0);
        }}
        placeholder="Find by email"
      />
      <p className="sub">
        {pending
          ? "Review identity independently. Cite evidence without entering sensitive document contents. Identity review cannot approve a product."
          : "Only unused Brand and Creator profiles can switch account types. Provision verifiers separately. Suspension revokes sessions and analytics permissions."}
      </p>
      {notice}
      {result.isPending ? (
        <Loading />
      ) : result.isError ? (
        <Failure retry={result.refetch} />
      ) : (
        <>
          <Table
            headers={["Account and status", pending ? "Verification decision" : "Role and access"]}
          >
            {result.data.users.map((u) => (
              <tr key={u.id} className="person16">
                <td>
                  <strong>{u.email}</strong>
                  <p>{u.profile}</p>
                  <small>
                    {pretty(u.role)} · {u.id}
                  </small>
                  <div>
                    <Badge value={u.active ? "ACTIVE" : "SUSPENDED"} />{" "}
                    {["BRAND", "INFLUENCER"].includes(u.role) && (
                      <Badge value={u.review.status ?? "PENDING"} />
                    )}
                  </div>
                  {u.review.status && (
                    <details>
                      <summary>Review evidence</summary>
                      {u.review.evidence} · {stamp(u.review.at)} · {u.review.reviewer}
                      <button
                        disabled={busy || !u.active}
                        onClick={() =>
                          patch(u, { decision: "PENDING", evidence: "Reopen for review" })
                        }
                      >
                        Reopen review
                      </button>
                    </details>
                  )}
                </td>
                <td>
                  {pending ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        patch(u, Object.fromEntries(new FormData(e.currentTarget)));
                      }}
                    >
                      <label>
                        Evidence reference
                        <input name="evidence" required minLength={5} maxLength={500} />
                      </label>
                      <div className="row16">
                        <select
                          aria-label="Review decision"
                          name="decision"
                          required
                          defaultValue=""
                        >
                          <option value="" disabled>
                            Decision
                          </option>
                          <option value="VERIFIED">Verified</option>
                          <option value="REJECTED">Rejected</option>
                        </select>
                        <button disabled={busy}>Record review</button>
                      </div>
                    </form>
                  ) : u.role === "ADMIN" ? (
                    "Managed by CLI"
                  ) : (
                    <div className="row16">
                      {u.role === "AGENCY" ? (
                        <span>Agency</span>
                      ) : (
                        <select
                          aria-label={"Role for " + u.email}
                          value={u.role}
                          disabled={busy}
                          onChange={(e) => {
                            if (
                              window.confirm(
                                "Change account type and revoke sessions for " + u.email + "?",
                              )
                            )
                              patch(u, { role: e.target.value });
                          }}
                        >
                          {["BRAND", "INFLUENCER"].map((r) => (
                            <option value={r} key={r}>
                              {pretty(r)}
                            </option>
                          ))}
                        </select>
                      )}
                      <button
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm((u.active ? "Suspend " : "Restore ") + u.email + "?"))
                            patch(u, { active: !u.active });
                        }}
                      >
                        {u.active ? "Suspend" : "Restore"}
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          {!result.data.users.length && <p>No matching accounts.</p>}
          <div className="row16">
            <button disabled={!offset} onClick={() => page(offset - 25)}>
              Previous
            </button>
            <button disabled={!result.data.more} onClick={() => page(offset + 25)}>
              Next
            </button>
          </div>
        </>
      )}
    </Panel>
  );
}
type Result = {
  dataset_id: string | null;
  report: {
    valid: boolean;
    total_posts: number;
    unique_creators: number;
    duplicates_removed: number;
    errors: Record<string, { message: string; count: number }>;
    noncompliant_creators: Record<string, number>;
  };
};
export function Upload({ refresh }: { refresh: () => unknown }) {
  const [file, pick] = useState<File>(),
    [result, show] = useState<Result>(),
    [saved, save] = useState(false);
  const { busy, run, notice } = useAction();
  function send(dry: boolean) {
    if (!file) return;
    const body = new FormData();
    body.set("file", file);
    void run(async () => {
      const reply = await api<Result>("/admin/benchmarks/ingest?dry_run=" + dry, "POST", body);
      show(reply);
      save(reply.report.valid && !dry);
      if (!dry) await refresh();
    }, "");
  }
  const r = result?.report;
  return (
    <Panel title="Competition CSV">
      <p>
        Validate the official CSV before importing. Demo Seed files are rejected. Import stores an
        isolated snapshot and does not train models.
      </p>
      <input
        type="file"
        accept=".csv,text/csv"
        aria-label="Benchmark CSV"
        disabled={busy}
        onChange={(e) => {
          pick(e.target.files?.[0]);
          show(undefined);
          save(false);
        }}
      />
      <div className="row16">
        <button disabled={busy || !file} onClick={() => send(true)}>
          Validate CSV
        </button>
        <button
          disabled={busy || !r?.valid || saved}
          onClick={() => {
            if (window.confirm("Import this benchmark snapshot?")) send(false);
          }}
        >
          Import validated CSV
        </button>
      </div>
      {notice}
      {r && (
        <div role="status">
          <b>{saved ? "Snapshot stored" : r.valid ? "Validation passed" : "Validation failed"}</b>
          <p>
            {r.total_posts} posts · {r.unique_creators} creators · {r.duplicates_removed} duplicates
            removed
          </p>
          {Object.entries(r.errors).map(([k, v]) => (
            <p key={k}>
              {readableMessage(v.message)} ({v.count})
            </p>
          ))}
          {Object.keys(r.noncompliant_creators).length > 0 && (
            <details>
              <summary>Creators below 40 posts</summary>
              {Object.entries(r.noncompliant_creators).map(([k, n]) => (
                <p key={k}>
                  {k} · {n}
                </p>
              ))}
            </details>
          )}
        </div>
      )}
    </Panel>
  );
}
const tabs = [
  "System & workers",
  "Users",
  "Verification",
  "Data & drift",
  "Security logs",
  "Requests",
];
export default function Admin() {
  const [tab, set] = useState(tabs[0]);
  const result = useResource<Data>("/admin/operations", true, 30000);
  const { run, notice, busy } = useAction();
  if (result.isError) return <PageFailure error={result.error} retry={result.refetch} />;
  if (result.isPending) return <Loading />;
  const d = result.data;
  return (
    <div className="ops16">
      <Heading
        title="Admin & Data Operations"
        subtitle="Service health, access reviews and data quality."
      />
      <div className="row16">
        {Object.entries(d.health).map(([name, v]) => (
          <div key={name}>
            {pretty(name)} <Badge value={v} />
          </div>
        ))}
        <Link to="/status">Service diagnostics</Link>
      </div>
      <Tabs items={tabs} value={tab} change={set} />
      {notice}
      {tab === tabs[0] && (
        <>
          <Panel title="API integrations">
            <div className="integrations16">
              {Object.entries(d.integrations).map(([k, v]) => (
                <div key={k}>
                  {pretty(k)} <Badge value={v} />
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Failed worker jobs">
            <Grid
              columns={["Job", "Status", "Action"]}
              empty="No failed connections or current cycle failures to retry."
              rows={d.jobs.map((j) => [
                j.label + " · " + j.id,
                pretty(j.status),
                <button
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      const r = await api<{ status: string }>(
                        "/admin/operations/retry/" + j.kind + "/" + j.id,
                        "POST",
                      );
                      if (r.status !== "QUEUED")
                        window.alert("Job already queued or recently run.");
                      await result.refetch();
                    }, "Retry request processed.")
                  }
                >
                  Retry
                </button>,
              ])}
            />
          </Panel>
          <Panel title="Social sync logs">
            <Sync items={d.sync} />
          </Panel>
        </>
      )}
      {tab === tabs[1] && <Verifiers />}
      {[tabs[1], tabs[2]].includes(tab) && <Directory key={tab} pending={tab === tabs[2]} />}
      {tab === tabs[3] && (
        <>
          <Upload refresh={result.refetch} />
          <Panel title="Imported benchmark snapshots">
            <Grid
              columns={["Dataset", "Imported", "Through"]}
              rows={d.datasets.map((x) => [x.id, stamp(x.created_at), stamp(x.t_end)])}
            />
          </Panel>
          <Panel title="Model drift monitoring">
            <p>
              Latest {d.errors.length} prediction errors · recalibration alert above{" "}
              {(100 * d.threshold).toFixed(1)}% absolute relative error. These are warning signals,
              not statistical proof of drift.
            </p>
            <Grid
              columns={["Observed", "Error", "Signal"]}
              rows={d.errors.map((x) => [
                stamp(x.observed_at),
                (100 * x.relative_error).toFixed(1) + "%",
                x.relative_error > d.threshold ? "Recalibration alert" : "Within threshold",
              ])}
            />
          </Panel>
        </>
      )}
      {tab === tabs[4] && (
        <Panel title="Latest security events">
          <Grid
            columns={["When", "Action", "Actor", "Resource", "ID"]}
            rows={d.logs.map((x) => [
              stamp(x.created_at),
              pretty(x.action),
              x.actor_id,
              x.resource_type && pretty(x.resource_type),
              x.resource_id,
            ])}
          />
        </Panel>
      )}
      {tab === tabs[5] && (
        <Panel title="Open support and deletion requests">
          <p>Closing a request records resolution only. It does not delete the user.</p>
          <Grid
            columns={["When", "Account", "Type", "Request", "Action"]}
            rows={d.tickets.map((x) => [
              stamp(x.created_at),
              x.user_id,
              pretty(x.kind),
              x.message,
              <button
                disabled={busy}
                onClick={() => {
                  if (window.confirm("Record this request as resolved?"))
                    void run(async () => {
                      await api("/admin/operations/requests/" + x.id + "/resolve", "POST");
                      await result.refetch();
                    });
                }}
              >
                Resolve
              </button>,
            ])}
          />
        </Panel>
      )}
    </div>
  );
}
