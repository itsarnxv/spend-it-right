import { profileValue } from "../../services/format";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, authRequest, useAuth, type User } from "../../services/session";
import { Failure, Loading, Panel, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { Heading, useResource } from "../../components/ui/Intelligence";
import { GoogleSettings } from "../authentication/Google";
import { Manager } from "../creator-network/Passport";
import { Badge, Grid, stamp, Sync, useAction, type Run } from "./Shared";

const sections = [
  "General",
  "Account",
  "Connected Accounts",
  "Privacy & Permissions",
  "Notifications",
  "Security",
  "Billing & Payments",
  "Team & Access",
  "AI Preferences",
  "Data Management",
  "Help & Support",
  "Danger Zone",
];
type Account = User & { totp_enabled: boolean; is_email_verified: boolean; is_active: boolean };
type SettingsData = {
  account: Account;
  preferences: Record<string, string | number | boolean>;
  review: string | null;
  profile: Record<string, unknown> | null;
  sync: Run[];
  social: { platform: string; sync_status: string; last_synced_at: string }[];
  ad_library: boolean;
  tickets: { kind: string; created_at: string; resolved_at: string | null; message: string }[];
  history: SessionInfo[];
};
type SessionInfo = {
  created_at: string;
  revoked_at: string | null;
  login_ip: string | null;
  user_agent: string | null;
};
type Session = SessionInfo & { id: string; current: boolean; expires_at: string };
type Props = { data: SettingsData; refresh: () => unknown };
function values(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
}
function Secure({
  user,
  action,
}: {
  user: Account;
  action: "EMAIL" | "PASSWORD" | "DELETE" | "DEACTIVATE";
}) {
  const { busy, run, notice } = useAction();
  const closing = action === "DELETE" || action === "DEACTIVATE";
  const title = {
    EMAIL: "Change email",
    PASSWORD: "Change password",
    DELETE: "Permanently delete account",
    DEACTIVATE: "Deactivate account",
  }[action];
  return (
    <details>
      <summary>{title}</summary>
      <form
        onSubmit={(e) => {
          const body = values(e);
          const form = e.currentTarget;
          if (closing && !window.confirm(title + " for " + user.email + "?")) return;
          void run(async () => {
            await api("/settings/security", "POST", { ...body, action });
            form.reset();
            if (closing) window.dispatchEvent(new Event("sir-expired"));
            else if (action === "EMAIL") window.location.reload();
          }, "Updated. Other sessions were signed out.");
        }}
      >
        {action === "EMAIL" && (
          <>
            <p>Changing email removes Google linking and resets identity and email verification.</p>
            <label>
              New email
              <input required type="email" name="email" />
            </label>
          </>
        )}
        {action === "PASSWORD" && (
          <label>
            New password
            <input
              type="password"
              autoComplete="new-password"
              name="new_password"
              required
              minLength={12}
              maxLength={128}
            />
          </label>
        )}
        <label>
          Current password
          <input autoComplete="current-password" required type="password" name="password" />
        </label>
        {user.totp_enabled && (
          <label>
            Fresh authenticator code
            <input required inputMode="numeric" pattern="[0-9]{6}" name="code" />
          </label>
        )}
        {closing && (
          <label>
            Type {action} to confirm
            <input required autoComplete="off" name="confirmation" pattern={action} />
          </label>
        )}
        <button disabled={busy} className={closing ? "danger16" : ""}>
          {title}
        </button>
        {notice}
      </form>
    </details>
  );
}

function Security({ data, refresh }: Props) {
  const sessions = useResource<Session[]>("/auth/sessions");
  const [secret, setSecret] = useState("");
  const { busy, run, notice } = useAction();
  return (
    <>
      <Secure user={data.account} action="PASSWORD" />
      <h3>Two-factor authentication</h3>
      {data.account.totp_enabled ? (
        <Badge value="ACTIVE" />
      ) : (
        <form
          key={secret ? "verify" : "start"}
          onSubmit={(e) => {
            const body = values(e);
            void run(
              async () => {
                if (!secret) {
                  const r = (await authRequest("2fa/setup", body)) as { provisioning_uri: string };
                  setSecret(new URL(r.provisioning_uri).searchParams.get("secret") ?? "");
                } else {
                  await authRequest("2fa/verify", body);
                  setSecret("");
                  await refresh();
                  await sessions.refetch();
                }
              },
              secret ? "Two-factor authentication enabled." : "",
            );
          }}
        >
          {secret ? (
            <>
              <p>
                Enter this private setup key in your authenticator app. It expires in 10 minutes.
              </p>
              <code>{secret}</code>
              <label>
                Six-digit code
                <input required name="code" inputMode="numeric" pattern="[0-9]{6}" />
              </label>
            </>
          ) : (
            <label>
              Confirm your password
              <input type="password" autoComplete="current-password" name="password" required />
            </label>
          )}
          <button disabled={busy}>{secret ? "Verify code" : "Set up authenticator"}</button>
        </form>
      )}
      {notice}
      <h3>Active sessions</h3>
      {sessions.isPending ? (
        <Loading />
      ) : sessions.isError ? (
        <Failure retry={sessions.refetch} />
      ) : (
        <Grid
          columns={["Signed in", "IP", "Device", "Action"]}
          rows={sessions.data.map((s) => [
            stamp(s.created_at),
            s.login_ip,
            s.user_agent,
            s.current ? (
              "This device"
            ) : (
              <button
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await api("/auth/sessions/" + s.id, "DELETE");
                    await sessions.refetch();
                    await refresh();
                  }, "Session revoked.")
                }
              >
                Revoke
              </button>
            ),
          ])}
        />
      )}
      <h3>Login history</h3>
      <Grid
        columns={["Sign-in time", "IP", "Device", "Revoked"]}
        rows={data.history.map((s) => [
          stamp(s.created_at),
          s.login_ip,
          s.user_agent,
          s.revoked_at ? stamp(s.revoked_at) : "—",
        ])}
      />
      <GoogleSettings />
    </>
  );
}

function Team() {
  const owner = useAuth().user!.id;
  const members =
    useResource<
      { id: string; owner_id: string; email: string; access: string; accepted: boolean }[]
    >("/settings/team");
  const { busy, run, notice } = useAction();
  function mutate(path: string, method: string, body?: unknown) {
    void run(async () => {
      await api("/settings/team" + path, method, body);
      await members.refetch();
    });
  }
  return (
    <>
      <p>
        Invite an existing brand or agency in the app. Team roles record coordination
        responsibilities only. Campaign access and spending approvals remain separate.
      </p>
      <form onSubmit={(e) => mutate("", "POST", values(e))}>
        <label>
          Member email
          <input type="email" required name="email" />
        </label>
        <label>
          Assignment
          <select name="access">
            <option value="VIEWER">Viewer</option>
            <option value="COORDINATOR">Coordinator</option>
          </select>
        </label>
        <button disabled={busy}>Invite or reassign</button>
      </form>
      {notice}
      {members.isError ? (
        <Failure retry={members.refetch} />
      ) : members.isPending ? (
        <Loading />
      ) : (
        <Grid
          columns={["Account", "Role", "Status", "Actions"]}
          rows={members.data.map((m) => [
            m.email,
            pretty(m.access),
            m.accepted ? "Accepted" : "Pending",
            <div className="row16">
              {m.owner_id !== owner && !m.accepted && (
                <button disabled={busy} onClick={() => mutate("/" + m.id + "/accept", "POST")}>
                  Accept
                </button>
              )}
              <button disabled={busy} onClick={() => mutate("/" + m.id, "DELETE")}>
                {owner === m.owner_id ? "Remove" : m.accepted ? "Leave" : "Decline"}
              </button>
            </div>,
          ])}
        />
      )}
    </>
  );
}
function download(data: SettingsData, format: "json" | "csv") {
  const content =
    format === "json"
      ? JSON.stringify(data, null, 2)
      : "section,json\r\n" +
        Object.entries(data)
          .map(([k, v]) => k + ',"' + JSON.stringify(v).replaceAll('"', '""') + '"')
          .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([content], { type: format === "json" ? "application/json" : "text/csv" }),
  );
  a.download = "my-account." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function Section({ tab, data, refresh }: Props & { tab: string }) {
  const { account: u, preferences: p } = data;
  const creator = u.role === "INFLUENCER";
  const { notice, run, busy } = useAction();
  const save = <button disabled={busy}>Save changes</button>;
  const general = tab === sections[0],
    ai = tab === sections[8];
  const choices = ai
    ? ["personalization"]
    : ["campaigns", "applications", "approvals", "alerts"].filter(
        (k) => k !== "approvals" || !creator,
      );
  function submit(e: FormEvent<HTMLFormElement>) {
    const body = values(e);
    void run(async () => {
      if (general) {
        await api("/settings", "PATCH", body);
      } else {
        await api("/settings", "PATCH", {
          ...Object.fromEntries(choices.map((k) => [k, body[k] === "on"])),
          ...(ai ? { confidence: Number(body.confidence) } : {}),
        });
      }
      await refresh();
    });
  }
  const deletion = tab === sections[9];
  return (
    <Panel title={tab}>
      {general && (
        <>
          <form onSubmit={submit}>
            <div className="pair16">
              <label>
                Name
                <input
                  name="name"
                  maxLength={120}
                  required
                  defaultValue={String(p.name ?? data.profile?.display_name ?? "")}
                />
              </label>
              <label>
                Photo URL
                <input
                  type="url"
                  name="photo"
                  pattern="https://.+"
                  defaultValue={String(p.photo ?? "")}
                  placeholder="https://…"
                />
              </label>
              <label>
                Phone
                <input
                  type="tel"
                  name="phone"
                  defaultValue={String(p.phone ?? "")}
                  maxLength={25}
                />
              </label>
              <label>
                Language code
                <input name="language" required defaultValue={u.language} />
              </label>
              <label>
                Time zone
                <input name="timezone" required defaultValue={u.timezone} list="zones16" />
                <datalist id="zones16">
                  {["UTC", ...(Intl.supportedValuesOf?.("timeZone") ?? [])].map((z) => (
                    <option key={z}>{z}</option>
                  ))}
                </datalist>
              </label>
            </div>
            {save}
          </form>
          <p>
            {u.email} · {u.is_email_verified ? "Email verified" : "Email unverified"}
          </p>
          <Secure user={u} action="EMAIL" />
        </>
      )}
      {tab === sections[1] && (
        <>
          <p>
            {pretty(u.role)} · <Badge value={u.is_active ? "ACTIVE" : "SUSPENDED"} />
          </p>
          {(creator || u.role === "BRAND") && (
            <p>Identity review · {pretty(data.review ?? "Pending")}</p>
          )}
          <Link to="/onboarding/profile">Edit profile</Link>
          {data.profile && (
            <dl>
              {Object.entries(data.profile)
                .filter(([k, v]) => k !== "id" && v != null)
                .map(([k, v]) => (
                  <div key={k}>
                    <dt>{pretty(k)}</dt>
                    <dd>{profileValue(k, v)}</dd>
                  </div>
                ))}
            </dl>
          )}
        </>
      )}
      {tab === sections[2] && (
        <>
          {u.role !== "ADMIN" ? (
            <>
              <Link to="/connect-accounts">Manage social connections</Link>
              <Grid
                columns={["Platform", "Status", "Last sync"]}
                rows={data.social.map((a) => [
                  pretty(a.platform),
                  pretty(a.sync_status),
                  stamp(a.last_synced_at),
                ])}
              />
            </>
          ) : (
            <Link to="/admin/operations">View integration configuration</Link>
          )}
          {!creator && (
            <p>
              Meta Ad Library · {data.ad_library ? "Configured" : "Not configured"} · public
              observations only
            </p>
          )}
          <GoogleSettings />
        </>
      )}
      {tab === sections[3] &&
        (creator ? (
          <>
            <form
              onSubmit={(e) => {
                const body = values(e);
                void run(async () => {
                  await api("/users/me/onboarding", "PATCH", {
                    visibility: body.visibility,
                    publish_rate: body.publish_rate === "on",
                  });
                  await refresh();
                });
              }}
            >
              <label>
                Profile visibility
                <select name="visibility" defaultValue={String(data.profile?.visibility)}>
                  <option value="PRIVATE">Private</option>
                  <option value="PUBLIC">Public</option>
                </select>
              </label>
              <label>
                <input
                  name="publish_rate"
                  type="checkbox"
                  defaultChecked={!!data.profile?.publish_rate}
                />{" "}
                Publish my rate
              </label>
              {save}
            </form>
            <div className="creator13">
              <Manager />
            </div>
          </>
        ) : (
          <>
            <p>
              Private analytics and audience demographics are separately controlled by creators.
              Access ends when they revoke consent.
            </p>
            <Link to="/creators">Find creator passports</Link>
            <Link to="/privacy">Privacy policy</Link>
          </>
        ))}
      {(tab === sections[4] || ai) && (
        <form onSubmit={submit}>
          {ai ? (
            <>
              <p>Personal preferences never change model calibration, consent or approval rules.</p>
              <label>
                Preferred minimum confidence (%)
                <input
                  type="number"
                  name="confidence"
                  min="0"
                  max="100"
                  required
                  defaultValue={Number(p.confidence ?? 80)}
                />
              </label>
            </>
          ) : (
            <p>Save your notification preferences. External delivery is not configured.</p>
          )}
          {choices.map((k) => (
            <label key={k}>
              <input type="checkbox" name={k} defaultChecked={Boolean(p[k] ?? !ai)} />{" "}
              {k === "personalization"
                ? "Allow optional use of my preferences for personalization"
                : k === "campaigns"
                  ? "Campaign updates"
                  : pretty(k)}
            </label>
          ))}
          {save}
        </form>
      )}
      {tab === sections[5] && <Security data={data} refresh={refresh} />}
      {tab === sections[6] && (
        <>
          <p>No billing service is configured. Plan approval does not move money.</p>
          <Grid
            columns={["Service", "Availability"]}
            rows={(creator
              ? ["Creator payouts", "Payment methods", "Invoices", "Subscription"]
              : [
                  "Subscription",
                  "Invoices",
                  "Payment methods",
                  ...(u.role === "ADMIN" ? ["Creator payouts"] : []),
                ]
            ).map((k) => [k, "Not connected"])}
          />
        </>
      )}
      {tab === sections[7] && ["BRAND", "AGENCY"].includes(u.role) && <Team />}
      {deletion && (
        <>
          <p>
            Download account details, preferences, profile, recent logins, support requests and sync
            history.
          </p>
          <div className="row16">
            <button onClick={() => download(data, "json")}>Export JSON</button>
            <button onClick={() => download(data, "csv")}>Export CSV</button>
          </div>
          <h3>Sync history</h3>
          <Sync items={data.sync} />
        </>
      )}
      {tab === sections[10] && (
        <div className="row16">
          <a href="/docs" target="_blank" rel="noreferrer">
            API documentation
          </a>
          <Link to="/privacy">Privacy guide</Link>
          <Link to="/terms">Terms</Link>
          <Link to="/contact">Contact support</Link>
        </div>
      )}
      {(deletion || tab === sections[10]) && (
        <>
          <form
            onSubmit={(e) => {
              const body = values(e);
              const form = e.currentTarget;
              void run(async () => {
                await api("/settings/requests", "POST", {
                  ...body,
                  kind: deletion ? "DELETION" : "SUPPORT",
                });
                form.reset();
                await refresh();
              }, "Request sent to workspace administrators.");
            }}
          >
            <label>
              {deletion ? "Account deletion request" : "Report an issue"}
              <textarea
                name="message"
                required
                maxLength={2000}
                placeholder="Do not include passwords, codes or tokens."
              />
            </label>
            <button disabled={busy}>{deletion ? "Request deletion review" : "Submit issue"}</button>
          </form>
          <Grid
            columns={["Request", "Sent", "Status"]}
            rows={data.tickets
              .filter((t) => t.kind === (deletion ? "DELETION" : "SUPPORT"))
              .map((t) => [t.message, stamp(t.created_at), t.resolved_at ? "Closed" : "Pending"])}
          />
        </>
      )}
      {tab === sections[11] && (
        <>
          <p>
            Deactivation signs out all sessions and revokes analytics grants. An administrator can
            restore the account. Permanent deletion cannot be undone. Disconnect providers first.
            Linked evidence or campaign records may require a deletion review.
          </p>
          <Secure user={u} action="DEACTIVATE" />
          <Secure user={u} action="DELETE" />
        </>
      )}
      {notice}
    </Panel>
  );
}
export default function Settings() {
  const result = useResource<SettingsData>("/settings");
  const [tab, set] = useState(sections[0]);
  if (result.isPending) return <Loading />;
  if (result.isError) return <PageFailure error={result.error} retry={result.refetch} />;
  const u = result.data.account;
  const visible = sections.filter((s, i) => i !== 7 || ["BRAND", "AGENCY"].includes(u.role));
  return (
    <div className="ops16">
      <Heading title="Settings" subtitle={pretty(u.role) + " · " + u.email} />
      <div className={"settings16" + (tab === sections[11] ? " danger-mode" : "")}>
        <nav aria-label="Settings sections">
          {visible.map((s) => (
            <button key={s} aria-current={tab === s ? "page" : undefined} onClick={() => set(s)}>
              {s}
            </button>
          ))}
        </nav>
        <Section key={tab} tab={tab} data={result.data} refresh={result.refetch} />
      </div>
    </div>
  );
}
