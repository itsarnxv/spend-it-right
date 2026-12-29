import {
  ExternalLink,
  RefreshCw,
  Unplug,
  Instagram,
  Youtube,
  Music2,
  Facebook,
  Linkedin,
  type LucideIcon,
} from "lucide-react";
import { pretty } from "../../components/ui";
import { date } from "../../components/ui/Intelligence";
import type { Connected } from "../authentication/Account";
import { platforms } from "./Shared";
export type Provider = {
  platform: string;
  status: string;
  capabilities: string[];
  required_scopes: string[];
};
const notes: Record<string, string> = {
  INSTAGRAM: "Requires a Professional account (Creator or Business).",
  YOUTUBE: "Channel owner access for public video statistics and read-only analytics.",
  TIKTOK: "Display API · Authorized profile and public video metadata only. No private analytics.",
  FACEBOOK: "Public profile only. Page and ad analytics are unavailable.",
  LINKEDIN: "Identity and profile only. Remove access in LinkedIn settings after disconnecting.",
};
const icons: Record<string, LucideIcon> = {
  INSTAGRAM: Instagram,
  YOUTUBE: Youtube,
  TIKTOK: Music2,
  FACEBOOK: Facebook,
  LINKEDIN: Linkedin,
};
export function SocialCards({
  providers,
  accounts,
  busy,
  act,
}: {
  providers: Provider[];
  accounts: Connected[];
  busy: boolean;
  act: (platform: string, id?: string, sync?: boolean) => void;
}) {
  return (
    <div className="cards13">
      {providers.map((p) => {
        const key = p.platform,
          ready = p.status === "READY";
        const all = accounts.filter((a) => a.platform === key),
          active = all.filter(
            (a) =>
              !a.revoked_at &&
              a.sync_status !== "DISCONNECTED" &&
              (a.has_credentials !== false ||
                (import.meta.env.VITE_DEMO_MODE === "true" && a.scopes.includes("demo_only"))),
          );
        const Icon = icons[key];
        const last = all
          .map((a) => a.last_synced_at)
          .filter((s): s is string => !!s)
          .sort()
          .at(-1);
        return (
          <section className="panel11 connector13" key={key}>
            <div className="spread12">
              <div className="identity13">
                <i className={"platform13 " + key}>
                  <Icon size={23} />
                </i>
                <h2>{platforms[key]}</h2>
              </div>
              <span className={"state12 " + (active.length ? "ACTIVE" : "")}>
                {active.some((a) => a.scopes.includes("demo_only"))
                  ? "Demo sync"
                  : active.length
                    ? "Connected"
                    : "Disconnected"}
              </span>
            </div>
            <p>{notes[key]}</p>
            <dl>
              <dt>Provider</dt>
              <dd>{pretty(p.status)}</dd>
              <dt>Analytics scope</dt>
              <dd>{p.capabilities.map(pretty).join(", ")}</dd>
            </dl>
            {active.length === 0 && (
              <>
                <dl>
                  <dt>Authorization</dt>
                  <dd>Not authorized</dd>
                  <dt>Last sync</dt>
                  <dd>{last ? date(last, true) : "No recorded sync"}</dd>
                  <dt>Granted permissions</dt>
                  <dd>None</dd>
                </dl>
                <button className="btn primary" onClick={() => act(key)} disabled={busy || !ready}>
                  {all.length ? "Reconnect" : "Connect"}
                  <ExternalLink size={15} />
                </button>
              </>
            )}
            {active.map((a) => (
              <div key={a.id} className="account13">
                <strong>{a.display_name || platforms[key]}</strong>
                <dl>
                  <dt>Authorization</dt>
                  <dd>
                    {a.scopes.includes("demo_only")
                      ? "Simulated · no OAuth access"
                      : a.sync_status === "REAUTH_REQUIRED"
                        ? "Reconnect required"
                        : a.sync_status === "RESTRICTED"
                          ? "Restricted"
                          : ready
                            ? "Access granted"
                            : "Provider unavailable"}
                  </dd>
                  <dt>Sync status</dt>
                  <dd>{pretty(a.sync_status)}</dd>
                  <dt>Last sync</dt>
                  <dd>{a.last_synced_at ? date(a.last_synced_at, true) : "Awaiting sync"}</dd>
                </dl>
                <b>Granted permissions</b>
                <ul>
                  {a.scopes
                    .filter((s) => s !== "read_insights")
                    .map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                </ul>
                <div className="actions13">
                  <button
                    disabled={
                      busy ||
                      !ready ||
                      a.scopes.includes("demo_only") ||
                      a.sync_status === "REAUTH_REQUIRED"
                    }
                    onClick={() => act(key, a.id, true)}
                    className="btn primary"
                  >
                    <RefreshCw size={14} />
                    Sync Now
                  </button>
                  <button
                    disabled={busy || !ready}
                    onClick={() => act(key)}
                    className="btn outline-btn"
                  >
                    Reconnect
                  </button>
                  <button disabled={busy} onClick={() => act(key, a.id)} className="danger13">
                    <Unplug size={14} /> Disconnect
                  </button>
                </div>
              </div>
            ))}
            {active.length > 0 && (
              <button className="clear12" disabled={busy || !ready} onClick={() => act(key)}>
                Connect another account
              </button>
            )}
          </section>
        );
      })}
    </div>
  );
}
