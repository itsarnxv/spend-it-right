import { useState, type ReactNode, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ArrowLeft, Eye, EyeOff, Mail, CheckCircle2 } from "lucide-react";
import { SocialCards, type Provider } from "../creator-network/SocialCards";
import { Heading } from "../../components/ui/Intelligence";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Logo, Loading, pretty } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import { api, authRequest, explanation, RequestError, useAuth } from "../../services/session";
import { roles } from "../Landing";
import { GoogleButton } from "./Google";
import { engineLink } from "../../app/navigation/engineLink";

export function Portal({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  const { user } = useAuth();
  return (
    <div className="portal">
      <header className="wrap">
        <Logo to={user ? "/dashboard" : "/"} />
        <Link to={user ? "/dashboard" : "/"}>
          <ArrowLeft size={16} />
          {user ? "Dashboard" : "Home"}
        </Link>
      </header>
      <main className={wide ? "role-box" : "form-box"}>{children}</main>
    </div>
  );
}
export function SelectRole() {
  const { user } = useAuth();
  const [selected, choose] = useState(user?.role ?? "");
  if (user) return <Navigate to="/onboarding/profile" replace />;
  return (
    <Portal wide>
      <h1>How will you use Spend It Right?</h1>
      <p className="sub">Choose the account that fits your work.</p>
      <div className="role-grid">
        {roles.map(({ name, role, copy, icon: Icon }) => (
          <button
            className={"role-card " + (role === selected ? "chosen" : "")}
            key={role}
            onClick={() => choose(role)}
            aria-pressed={selected === role}
          >
            <i>
              <Icon />
            </i>
            <h3>
              {name}
              {selected === role && <CheckCircle2 color="var(--navy)" />}
            </h3>
            <p>{copy}</p>
          </button>
        ))}
      </div>
      {selected ? (
        <Link className="btn primary" to={"/register?role=" + selected}>
          Continue as {roles.find((r) => r.role === selected)?.name}
          <ArrowRight size={18} />
        </Link>
      ) : (
        <button className="btn primary" disabled>
          Continue
          <ArrowRight size={18} />
        </button>
      )}
      <p>
        Already have an account? <Link to="/login">Sign In</Link>
      </p>
    </Portal>
  );
}
export function Account() {
  const { pathname } = useLocation();
  const signup = pathname === "/register",
    forgot = pathname === "/forgot-password";
  const [params] = useSearchParams();
  const selected = roles.find((r) => r.role === params.get("role"));
  const { signIn, user } = useAuth();
  const [busy, setBusy] = useState(false),
    [visible, toggle] = useState(false),
    [error, setError] = useState(""),
    [sent, setSent] = useState(false);
  if (user) {
    const destination = engineLink(pathname === "/login" ? params.get("engine") : null, user);
    return <Navigate to={signup ? "/onboarding/profile" : destination.to} replace />;
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget),
      email = String(data.get("email")).trim(),
      password = String(data.get("password")),
      totp = String(data.get("code") || "");
    setBusy(true);
    setError("");
    let registered = false;
    try {
      if (forgot) {
        await authRequest("forgot-password", { email });
        setSent(true);
        return;
      }
      if (signup) {
        await authRequest("register", { email, password, role: data.get("role") });
        registered = true;
      }
      await signIn({ email, password, ...(totp ? { totp_code: totp } : {}) });
    } catch (err) {
      setError(
        registered
          ? "Account created. Sign in to finish setup."
          : err instanceof RequestError && err.status === 409
            ? "That email is registered. Sign in instead."
            : explanation(err),
      );
    } finally {
      setBusy(false);
    }
  }
  if (sent)
    return (
      <Portal>
        <Mail color="var(--navy)" />
        <h1>Request received</h1>
        <p className="sub">
          If this account is eligible and email delivery is enabled, you may receive reset
          instructions.
        </p>
        <Link to="/login">Back to sign in</Link>
      </Portal>
    );
  return (
    <Portal>
      <h1>{forgot ? "Reset your password" : signup ? "Create your account" : "Welcome back"}</h1>
      <p className="sub">
        {forgot
          ? "Enter your account email to request reset instructions."
          : signup
            ? "Start your Spend It Right workspace."
            : "Sign in to your Spend It Right workspace."}
      </p>
      <form onSubmit={submit}>
        {signup && (
          <label>
            Account type
            <select name="role" required defaultValue={selected?.role ?? ""}>
              <option disabled value="">
                Select an account type
              </option>
              {roles.map((r) => (
                <option key={r.role} value={r.role}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Email address
          <input
            type="email"
            required
            name="email"
            autoComplete="email"
            placeholder="you@company.com"
          />
        </label>
        {!forgot && (
          <>
            <label>
              Password
              <div className="pw">
                <input
                  name="password"
                  required
                  minLength={signup ? 12 : 1}
                  maxLength={128}
                  autoComplete={signup ? "new-password" : "current-password"}
                  placeholder={signup ? "At least 12 characters" : "Enter your password"}
                  type={visible ? "text" : "password"}
                />
                <button
                  type="button"
                  aria-label={visible ? "Hide password" : "Show password"}
                  onClick={() => toggle(!visible)}
                >
                  {visible ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </label>
            {signup ? (
              <label className="check">
                <input type="checkbox" required />
                <span>
                  I agree to the{" "}
                  <Link to="/terms" target="_blank">
                    Terms
                  </Link>{" "}
                  and{" "}
                  <Link to="/privacy" target="_blank">
                    Privacy Policy
                  </Link>
                  .
                </span>
              </label>
            ) : (
              <>
                <details>
                  <summary>Use a two-factor code</summary>
                  <label>
                    Authenticator code
                    <input
                      name="code"
                      autoComplete="one-time-code"
                      inputMode="numeric"
                      pattern="[0-9]{6}"
                      maxLength={6}
                    />
                  </label>
                </details>
                <Link className="forgot" to="/forgot-password">
                  Forgot password?
                </Link>
              </>
            )}
          </>
        )}
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <button className="btn primary" disabled={busy}>
          {busy ? "Please wait…" : forgot ? "Request reset" : signup ? "Create account" : "Sign In"}
          <ArrowRight size={17} />
        </button>
        {!forgot && (!signup || !import.meta.env.VITE_GOOGLE_CLIENT_ID) && <GoogleButton />}
      </form>
      {!forgot && (
        <p className="staff-note">
          Company verification staff &amp; administrators sign in using internally provisioned
          credentials.
        </p>
      )}
      <p>
        {signup ? "Already registered? " : forgot ? "" : "New here? "}
        <Link to={signup || forgot ? "/login" : "/onboarding/role"}>
          {signup || forgot ? "Back to sign in" : "Create an account"}
        </Link>
      </p>
    </Portal>
  );
}
type Fields = Record<string, string | string[] | boolean | number | null>;
const csv = (s: string) =>
  s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
export function Profile() {
  const { user } = useAuth();
  const role = user!.role;
  const go = useNavigate();
  const data = useQuery({
    queryKey: ["profile", user!.id],
    queryFn: () => api<Fields>("/users/me/profile"),
    retry: false,
  });
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const changes: Record<string, unknown> = {};
    for (const [k, value] of new FormData(e.currentTarget)) {
      const text = String(value).trim();
      if (text)
        changes[k] = ["languages", "services"].includes(k)
          ? csv(text)
          : k === "commission_default" || k === "post_rate_inr"
            ? Number(text)
            : text;
    }
    if (role === "INFLUENCER")
      changes.publish_rate = new FormData(e.currentTarget).has("publish_rate");
    setBusy(true);
    setError("");
    try {
      await api(role === "ADMIN" ? "/users/me/settings" : "/users/me/onboarding", "PATCH", changes);
      go(role === "ADMIN" ? "/dashboard" : "/connect-accounts");
    } catch (err) {
      setError(explanation(err));
    } finally {
      setBusy(false);
    }
  }
  function field(key: string, label: string, placeholder: string, type = "text", required = true) {
    const value = data.data?.[key];
    return (
      <label>
        {label}
        <input
          required={required}
          type={type}
          name={key}
          maxLength={type === "url" ? 2048 : 120}
          {...(type === "number" ? { min: 0, max: 100, step: 0.01 } : {})}
          defaultValue={Array.isArray(value) ? value.join(", ") : String(value ?? "")}
          placeholder={placeholder}
        />
      </label>
    );
  }
  return (
    <Portal>
      <h1>Set up your {role === "INFLUENCER" ? "creator" : role.toLowerCase()} profile</h1>
      <p className="sub">{user!.email}</p>
      {data.isPending ? (
        <Loading />
      ) : data.isError ? (
        <PageFailure error={data.error} retry={data.refetch} />
      ) : (
        <form onSubmit={save}>
          {role === "BRAND" && (
            <>
              {field("company", "Company", "Company name")}
              {field("industry", "Industry", "Industry or sector")}
              {field("website", "Website (optional)", "https://", "url", false)}
            </>
          )}
          {role === "INFLUENCER" && (
            <>
              {field("niche", "Niche", "Your content specialty")}
              {field("location", "Location", "City or region")}
              {field("languages", "Languages (comma-separated codes)", "en, hi")}
              <details>
                <summary>Public profile and pricing</summary>
                {field("display_name", "Display name", "Name shown on your profile", "text", false)}
                {field("photo_url", "Profile photo URL", "https://", "url", false)}
                {field("bio", "Bio", "About your content", "text", false)}
                {field("audience_fit", "Audience fit", "Describe your audience", "text", false)}
                {field("availability", "Availability", "When can you collaborate?", "text", false)}
                <label>
                  Rate per post (₹)
                  <input
                    name="post_rate_inr"
                    type="number"
                    min="1"
                    max="1000000000"
                    defaultValue={String(data.data.post_rate_inr ?? "")}
                  />
                </label>
                <label className="check">
                  <input
                    name="publish_rate"
                    type="checkbox"
                    defaultChecked={!!data.data.publish_rate}
                  />
                  Publish this rate with my profile
                </label>
              </details>
              <label>
                Profile visibility
                <select name="visibility" defaultValue={String(data.data.visibility ?? "PRIVATE")}>
                  <option value="PRIVATE">Private</option>
                  <option value="PUBLIC">Public</option>
                </select>
              </label>
            </>
          )}
          {role === "AGENCY" && (
            <>
              {field("services", "Services (comma-separated)", "Creator management, strategy")}
              {field("commission_default", "Default commission (%)", "0–100", "number")}
            </>
          )}
          {role === "ADMIN" && (
            <>
              {field("timezone", "Time zone", "Asia/Kolkata")}
              {field("language", "Language code", "en")}
            </>
          )}
          {error && (
            <p role="alert" className="form-error">
              {error}
            </p>
          )}
          <button className="btn primary" disabled={busy}>
            {busy ? "Saving…" : "Save and continue"}
            <ArrowRight size={18} />
          </button>
        </form>
      )}
    </Portal>
  );
}

export type Connected = {
  has_credentials?: boolean;
  id: string;
  platform: string;
  sync_status: string;
  revoked_at: string | null;
  display_name: string | null;
  scopes: string[];
  last_synced_at: string | null;
};
export function Connections() {
  const { user } = useAuth();
  const creator = user!.role === "INFLUENCER";
  const [params] = useSearchParams();
  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: () => api<Provider[]>("/social/providers"),
    retry: false,
  });
  const accounts = useQuery({
    queryKey: ["accounts", user!.id],
    queryFn: () => api<Connected[]>("/social/accounts"),
    refetchInterval: 15000,
    gcTime: 0,
    retry: false,
  });
  const [busy, setBusy] = useState(false),
    [message, show] = useState("");
  async function act(platform: string, id?: string, sync = false) {
    if (id && !sync && !window.confirm("Disconnect this account and delete its stored tokens?"))
      return;
    setBusy(true);
    show("");
    try {
      if (id && sync) {
        const res = await api<{ status: string }>("/social/accounts/" + id + "/sync", "POST");
        show(
          res.status === "QUEUED"
            ? "Sync queued. Account status refreshes automatically."
            : "A sync is pending or ran recently.",
        );
      } else if (id) {
        const res = await api<{ provider_revocation: string }>("/social/accounts/" + id, "DELETE");
        show(
          res.provider_revocation === "CONFIRMED"
            ? "Account disconnected."
            : "Disconnected locally. Check access in your provider settings.",
        );
        await accounts.refetch();
      } else {
        const result = await api<{ authorization_url?: string; status: string }>(
          "/social/" + platform.toLowerCase() + "/connect?browser=true",
          "POST",
        );
        if (result.status === "READY" && result.authorization_url?.startsWith("https://"))
          window.location.assign(result.authorization_url);
        else show(pretty(result.status));
      }
    } catch (e) {
      show(explanation(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="intel12 network13">
      <Heading
        title="Connect social accounts"
        subtitle={
          creator
            ? "Authorize read-only access to your accounts. You can disconnect at any time."
            : "Link accounts your organization owns. Creator analytics require separate consent."
        }
      />
      {params.get("result") === "PROFESSIONAL_REQUIRED" && (
        <p role="alert">Switch to an Instagram Creator or Business account to connect.</p>
      )}
      {params.has("result") &&
        !["CONNECTED", "PROFESSIONAL_REQUIRED"].includes(params.get("result")!) && (
          <p role="alert">
            Authorization was not completed. Check the provider permissions and try again.
          </p>
        )}
      {message && (
        <p className="notice12" role="status">
          {message}
        </p>
      )}
      {providers.isLoading || accounts.isLoading ? (
        <Loading />
      ) : providers.isError || accounts.isError ? (
        <PageFailure
          error={providers.error ?? accounts.error}
          retry={() => {
            void providers.refetch();
            void accounts.refetch();
          }}
        />
      ) : (
        <SocialCards
          providers={providers.data ?? []}
          accounts={accounts.data ?? []}
          busy={busy}
          act={act}
        />
      )}
      <Link className="btn primary" to="/dashboard">
        Continue to dashboard
        <ArrowRight size={17} />
      </Link>
    </div>
  );
}
