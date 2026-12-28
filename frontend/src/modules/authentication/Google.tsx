import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, useAuth, explanation } from "../../services/session";
import { Loading, Failure } from "../../components/ui";

type IdentityService = {
  initialize: (config: {
    client_id: string;
    nonce: string;
    callback: (payload: { credential: string }) => void;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: { theme: string; size: string; text: string },
  ) => void;
};
declare global {
  interface Window {
    google?: { accounts: { id: IdentityService } };
  }
}
const client = import.meta.env.VITE_GOOGLE_CLIENT_ID;
let library: Promise<void> | undefined;
function load() {
  if (!library) {
    library = new Promise<void>((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        library = undefined;
        reject(new Error());
      };
      document.head.append(script);
    });
  }
  return library;
}
export function GoogleButton({ link = false }: { link?: boolean }) {
  const { signIn } = useAuth();
  const host = useRef<HTMLDivElement>(null);
  const secret = useRef<HTMLInputElement>(null);
  const [attempt, retry] = useState(0);
  const [error, show] = useState("");
  const [ready, setReady] = useState(false);
  const [linked, setLinked] = useState(false);
  useEffect(() => {
    if (!client || !host.current || linked) return;
    const parent = host.current;
    let mounted = true;
    const start = async () => {
      setReady(false);
      try {
        await load();
        if (!mounted) return;
        const challenge = await api<{ nonce: string; client_id: string }>(
          "/auth/google/challenge",
          "POST",
        );
        if (!mounted) return;
        if (challenge.client_id !== client || !window.google) throw new Error();
        const service = window.google.accounts.id;
        service.initialize({
          client_id: client,
          nonce: challenge.nonce,
          callback: async ({ credential }) => {
            if (!mounted) return;
            try {
              if (link) {
                if (!secret.current?.value) {
                  show("Enter your current password before linking Google.");
                  return;
                }
                await api("/auth/google/link", "POST", {
                  password: secret.current.value,
                  credential,
                });
                setLinked(true);
              } else {
                const otp = parent
                  .closest("form")
                  ?.querySelector<HTMLInputElement>("[name=code]")?.value;
                await signIn({ credential, ...(otp ? { totp_code: otp } : {}) });
              }
            } catch {
              if (mounted)
                show(
                  link
                    ? "Check your password and make sure this Google account is not linked elsewhere."
                    : "Use a linked Google account and enter a two-factor code if enabled.",
                );
            }
          },
        });
        service.renderButton(parent, { theme: "outline", size: "large", text: "continue_with" });
        setReady(true);
      } catch {
        if (mounted) show("Google sign-in is currently unavailable.");
      }
    };
    void start();
    return () => {
      mounted = false;
      parent.replaceChildren();
    };
  }, [attempt, link, linked, signIn]);
  if (!client)
    return (
      <>
        <button className="btn outline-btn" disabled type="button">
          <b className="google">G</b>Continue with Google
        </button>
        <small>Google sign-in isn’t configured.</small>
      </>
    );
  if (linked) return <p role="status">Google sign-in is linked.</p>;
  return (
    <div className="google-login">
      {link && (
        <label>
          Confirm your password to link Google
          <input type="password" autoComplete="current-password" maxLength={128} ref={secret} />
        </label>
      )}
      <div ref={host} hidden={!!error} />
      {error ? (
        <p role="alert">
          {error}{" "}
          <button
            className="text-link"
            type="button"
            onClick={() => {
              show("");
              retry((n) => n + 1);
            }}
          >
            Try again
          </button>
        </p>
      ) : !ready ? (
        <small>Loading Google sign-in…</small>
      ) : (
        !link && <small>For existing accounts linked in Settings.</small>
      )}
    </div>
  );
}
export function GoogleSettings() {
  const { user } = useAuth();
  const q = useQuery({
    queryKey: ["google", user!.id],
    queryFn: () => api<{ linked: boolean }>("/auth/google/link"),
    enabled: !!client,
    retry: false,
    gcTime: 0,
  });
  const [error, show] = useState("");
  if (!client) return null;
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  async function unlink() {
    try {
      await api("/auth/google/link", "DELETE");
      await q.refetch();
    } catch (e) {
      show(explanation(e));
    }
  }
  return (
    <section className="google-settings">
      <h2>Google sign-in</h2>
      {q.data.linked ? (
        <button className="btn outline-btn" onClick={unlink}>
          Unlink Google
        </button>
      ) : (
        <GoogleButton link />
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
