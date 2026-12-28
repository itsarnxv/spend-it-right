import { Button, Card } from "./Primitives";
export * from "./Primitives";
import { Link } from "react-router-dom";
import { RefreshCw, ShieldCheck, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
export function Logo({ to = "/" }: { to?: string }) {
  return (
    <Link className="brand" to={to}>
      <img src="/mark.svg" width="37" height="37" alt="" />
      Spend It Right.
    </Link>
  );
}
export function Loading() {
  return (
    <div role="status" className="loading11">
      <span className="sr-only">Loading</span>
      <i />
      <i />
      <i />
    </div>
  );
}
export function Failure({
  retry,
  message = "Couldn’t load this information.",
}: {
  retry: () => void;
  message?: string;
}) {
  return (
    <div role="alert" className="empty">
      <TriangleAlert />
      {message}
      <Button variant="white" className="outline-btn" onClick={retry}>
        <RefreshCw size={16} />
        Try again
      </Button>
    </div>
  );
}
export function SourceBanner({
  source,
}: {
  source: "OAUTH_VERIFIED" | "DEMO_SEED" | "BENCHMARK_CSV";
}) {
  return (
    <span className={"provenance " + source}>
      <ShieldCheck size={16} />
      {source !== "DEMO_SEED" && (
        <span>{source === "OAUTH_VERIFIED" ? "OAuth Verified" : "Benchmark CSV"}</span>
      )}
      <span className={source === "DEMO_SEED" ? undefined : "sr-only"}>
        {
          {
            OAUTH_VERIFIED: "Live Authorized",
            DEMO_SEED: "Demo Seed",
            BENCHMARK_CSV: "Benchmark Mode",
          }[source]
        }
      </span>
    </span>
  );
}
export function Panel({
  title,
  children,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <Card className={"panel11 " + (wide ? "wide" : "")}>
      <h2>{title}</h2>
      {children}
    </Card>
  );
}
export { pretty } from "../../services/format";
export const count = (n: number) => n.toLocaleString("en-IN");
