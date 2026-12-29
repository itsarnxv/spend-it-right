import { Drawer as DrawerFrame } from "../../components/ui/Primitives";
import { formatINR } from "../../services/format";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { X, UserRound, ImageOff, LockKeyhole } from "lucide-react";
import { api, explanation, useAuth } from "../../services/session";
import { count, pretty } from "../../components/ui";

export const platforms: Record<string, string> = {
  INSTAGRAM: "Instagram",
  YOUTUBE: "YouTube",
  TIKTOK: "TikTok",
  FACEBOOK: "Facebook",
  LINKEDIN: "LinkedIn",
};
export const fmt = (n: number | null | undefined) => (n == null ? "—" : count(Math.round(n)));
export const rate = (n: number | null) => (n == null ? "Undisclosed" : formatINR(n));
export const creatorName = (id: string, name: string | null) =>
  name || "Creator · " + id.slice(0, 8);

export function Photo({ url, product = false }: { url: string | null; product?: boolean }) {
  const [error, fail] = useState("");
  const Icon = product ? ImageOff : UserRound;
  return (
    <span className={product ? "image13" : "avatar13"}>
      {url &&
      (url.startsWith("https://") ||
        (product &&
          import.meta.env.VITE_DEMO_MODE === "true" &&
          /^\/demo-products\/[a-z]+\.jpg$/.test(url))) &&
      url !== error ? (
        <img
          src={url}
          alt={product ? "Product" : "Creator"}
          referrerPolicy="no-referrer"
          loading="lazy"
          onError={() => fail(url)}
        />
      ) : (
        <>
          <Icon size={product ? 32 : 25} />
          {product && "Image unavailable"}
        </>
      )}
    </span>
  );
}
export function Drawer({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    if (el.showModal) el.showModal();
    else el.setAttribute("open", "");
    return () => el.close?.();
  }, []);
  return (
    <DrawerFrame aria-label={title} className="drawer13" ref={ref} onCancel={close}>
      <section>
        <div className="spread12">
          <h2>{title}</h2>
          <button aria-label="Close drawer" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </section>
    </DrawerFrame>
  );
}
export const scopes = ["PRIVATE_ANALYTICS", "AUDIENCE_DEMOGRAPHICS"] as const;
export type Scope = (typeof scopes)[number];
export function Locked({ id, scope }: { id: string; scope: Scope }) {
  const { user } = useAuth();
  const [message, set] = useState(""),
    [busy, pending] = useState(false);
  async function request() {
    pending(true);
    try {
      const res = await api<{ status: string }>(
        "/creators/" + id + "/consent-requests/" + scope,
        "POST",
      );
      set(
        res.status === "GRANTED"
          ? "Already granted. Refresh to see current access."
          : "Requested in the creator’s Consent Manager.",
      );
    } catch (e) {
      set(explanation(e));
    } finally {
      pending(false);
    }
  }
  return (
    <section className="locked13">
      <LockKeyhole size={19} />
      <b>{pretty(scope)} · Private</b>
      {user?.role === "BRAND" || user?.role === "AGENCY" ? (
        <button
          className="btn outline-btn"
          onClick={request}
          disabled={busy || message.startsWith("Requested")}
        >
          Request Creator Consent
        </button>
      ) : (
        <small>Only the owner and authorized organizations can access these insights.</small>
      )}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
