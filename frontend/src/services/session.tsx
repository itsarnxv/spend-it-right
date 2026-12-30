import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiOrigin } from "./origin";
export type Role = "BRAND" | "INFLUENCER" | "AGENCY" | "ADMIN";
export type User = { id: string; email: string; role: Role; language: string; timezone: string };
type Credentials =
  | { email: string; password: string; totp_code?: string }
  | { credential: string; totp_code?: string };
type Token = { access_token: string };
export class RequestError extends Error {
  constructor(
    public status: number,
    public detail?: string,
  ) {
    super(
      (
        {
          401: "Check your email, password and any two-factor code.",
          403: "Your account does not have access.",
          404: "This resource is unavailable.",
          409: "This request conflicts with an existing record.",
          422: "Please check the values you entered.",
          429: "Too many attempts. Try again in a minute.",
        } as Record<number, string>
      )[status] ?? "The service is unavailable. Please try again.",
    );
  }
}
export function explanation(e: unknown) {
  return e instanceof RequestError ? e.message : "Unable to reach the service. Please try again.";
}
let token: string | undefined;
let refreshing: Promise<void> | undefined;
let epoch = 0;
const sessionKey = "sir:session";
async function send<T>(
  path: string,
  method: string,
  body?: unknown,
  access?: string,
  signal?: AbortSignal,
): Promise<T> {
  const upload = body instanceof FormData;
  const res = await fetch(apiOrigin + "/api/v1" + path, {
    method,
    signal,
    credentials: apiOrigin ? "include" : "same-origin",
    cache: "no-store",
    headers: {
      ...(body === undefined || upload ? {} : { "Content-Type": "application/json" }),
      ...(access ? { Authorization: "Bearer " + access } : {}),
    },
    body: upload ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    if (upload && path.startsWith("/admin/benchmarks/ingest") && res.status === 422) {
      const invalid = await res.json();
      if (invalid.report?.valid === false) return invalid;
    }
    if (
      (path.startsWith("/settings") || path.startsWith("/admin/")) &&
      [403, 404, 409, 422].includes(res.status)
    ) {
      const data = await res.json().catch(() => null);
      if (typeof data?.detail === "string" && data.detail !== "Invalid request")
        throw new RequestError(res.status, data.detail);
    }
    if (path.startsWith("/campaigns") && [403, 404, 409, 422, 503].includes(res.status)) {
      const data = await res.json().catch(() => null);
      const message =
        data?.detail?.code === "InfeasibleBudgetError" ? data.detail.message : data?.detail;
      if (typeof message === "string" && message !== "Invalid request")
        throw new RequestError(res.status, message);
    }
    throw new RequestError(res.status);
  }
  if (res.headers.get("content-type")?.startsWith("text/event-stream")) return res as T;
  if (res.headers.get("content-type")?.startsWith("application/octet-stream"))
    return (await res.blob()) as T;
  return res.status === 204 ? (undefined as T) : res.json();
}
function renew() {
  if (!refreshing) {
    const generation = epoch;
    const task = async () => {
      const data = await send<Token>("/auth/refresh", "POST");
      if (epoch !== generation) throw new RequestError(401);
      token = data.access_token;
    };
    refreshing = (async () => {
      if (navigator.locks) await navigator.locks.request("sir-refresh", task);
      else await task();
    })().finally(() => {
      refreshing = undefined;
    });
  }
  return refreshing;
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const initial = token;
  try {
    return await send<T>(path, method, body, initial, signal);
  } catch (e) {
    if (!(e instanceof RequestError && e.status === 401 && initial)) throw e;
    try {
      if (initial === token) await renew();
      if (!token) throw new RequestError(401);
      return await send<T>(path, method, body, token, signal);
    } catch (error) {
      if (error instanceof RequestError && error.status === 401)
        window.dispatchEvent(new Event("sir-expired"));
      throw error;
    }
  }
}
export const authRequest = (path: string, body: unknown) =>
  send("/auth/" + path, "POST", body, token);
type Auth = {
  user: User | null;
  pending: boolean;
  failed: boolean;
  signIn: (body: Credentials) => Promise<User>;
  signOut: () => Promise<void>;
};
export const Session = createContext<Auth | undefined>(undefined);
export function useAuth() {
  const auth = useContext(Session);
  if (!auth) throw new Error("Missing session context");
  return auth;
}
export function SessionProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [pending, setPending] = useState(true);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let mounted = true;
    const clear = () => {
      ++epoch;
      token = undefined;
      cache.clear();
      setUser(null);
      localStorage.removeItem(sessionKey);
    };
    const change = (event: StorageEvent) => {
      if (event.key === sessionKey) window.location.reload();
    };
    window.addEventListener("storage", change);
    window.addEventListener("sir-expired", clear);
    const restore = async () => {
      try {
        if (!localStorage.getItem(sessionKey)) return;
        await renew();
        const identity = await api<User>("/users/me");
        if (mounted) setUser(identity);
      } catch (e) {
        if (mounted) {
          if (e instanceof RequestError && e.status === 401) clear();
          else setFailed(true);
        }
      } finally {
        if (mounted) setPending(false);
      }
    };
    void restore();
    return () => {
      mounted = false;
      window.removeEventListener("storage", change);
      window.removeEventListener("sir-expired", clear);
    };
  }, [cache]);
  async function signIn(body: Credentials) {
    const next = await send<Token>(
      "credential" in body ? "/auth/google/login" : "/auth/login",
      "POST",
      body,
    );
    ++epoch;
    token = next.access_token;
    const identity = await api<User>("/users/me");
    cache.clear();
    localStorage.setItem(sessionKey, String(Date.now()));
    setUser(identity);
    return identity;
  }
  async function signOut() {
    await api("/auth/logout", "POST");
    window.dispatchEvent(new Event("sir-expired"));
  }
  return (
    <Session.Provider value={{ user, pending, failed, signIn, signOut }}>
      {children}
    </Session.Provider>
  );
}
