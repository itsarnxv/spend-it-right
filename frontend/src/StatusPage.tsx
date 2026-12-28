import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  BookOpen,
  Braces,
  Check,
  Clock3,
  Database,
  Layers3,
  LoaderCircle,
  Monitor,
  RefreshCw,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { endpoint, fetchHealth } from "./services/health";

const badges = {
  ok: ["Operational", "bg-mint text-black"],
  unavailable: ["Unavailable", "bg-coral text-black"],
  unknown: ["Unknown", "bg-chalk text-black"],
  checking: ["Checking", "bg-pop text-black"],
} as const;

type ServiceProps = {
  icon: LucideIcon;
  name: string;
  description: string;
  state: keyof typeof badges;
};

function Service({ icon: Icon, name, description, state }: ServiceProps) {
  const [label, color] = badges[state];
  return (
    <li className="flex items-center gap-3 px-4 py-5 sm:gap-4 sm:px-6">
      <span className="bg-white p-2.5 text-black">
        <Icon size={21} aria-hidden />
      </span>
      <div className="flex-1">
        <h3 className="font-bold">{name}</h3>
        <p className="mt-0.5 text-[13px] font-medium text-black">{description}</p>
      </div>
      <span
        className={`flex items-center gap-2 px-3 py-1.5 text-xs font-mono uppercase border-2 border-black nb-shadow-sm ${color}`}
      >
        <span className="h-1.5 w-1.5 bg-current" />
        {label}
      </span>
    </li>
  );
}

export function StatusPage() {
  const query = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
    refetchInterval: 30_000,
    networkMode: "always",
  });
  // Discard cached successes when the latest request failed.
  const health = query.isError ? undefined : query.data;
  const healthy = health?.status === "healthy";
  const missing = query.isPending ? "checking" : "unknown";
  const checked = Math.max(query.dataUpdatedAt, query.errorUpdatedAt);
  const summary = query.isPending
    ? "Checking services"
    : query.isError
      ? "API check failed"
      : healthy
        ? "All systems operational"
        : "Service disruption";

  return (
    <>
      <header className="border-b-2 border-black bg-white">
        <div className="mx-auto flex h-[74px] max-w-6xl items-center justify-between px-5 sm:px-10">
          <div className="brand">
            <img src="/mark.svg" width="36" height="36" alt="" />
            Spend It Right
          </div>
          <div className="flex items-center gap-6 text-sm font-semibold">
            <span className="hidden items-center gap-2 border-r border-black pr-6 text-black sm:flex">
              <Monitor size={16} /> Local development
            </span>
            <a
              className="flex items-center gap-2 hover:text-black"
              href="/docs"
              target="_blank"
              rel="noreferrer"
            >
              <BookOpen size={16} className="hidden sm:block" /> API docs <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[950px] px-5 py-9 sm:px-10 sm:py-14">
        <div className="mb-6 flex items-center justify-between gap-2">
          <h1 className="text-[26px] font-extrabold tracking-[-0.04em] sm:text-4xl">
            System status
          </h1>
          <button
            className="flex items-center gap-2 btn primary px-3 py-2.5 text-sm font-bold text-black disabled:opacity-75 sm:px-4"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            <RefreshCw size={16} className={query.isFetching ? "motion-safe:animate-spin" : ""} />
            Refresh
          </button>
        </div>
        <section
          role="status"
          className="summary bg-electric nb-shadow-md relative isolate flex min-h-48 flex-col items-start justify-center overflow-hidden border border-black px-6 py-6 sm:px-9"
        >
          <img
            className="absolute inset-y-0 right-0 -z-10 hidden h-full md:block"
            src="/servers.svg"
            alt=""
          />
          {query.isPending ? (
            <LoaderCircle className="text-black motion-safe:animate-spin" size={36} />
          ) : healthy ? (
            <span className="bg-mint p-2 text-black">
              <Check strokeWidth={3} size={21} />
            </span>
          ) : (
            <TriangleAlert size={36} className="text-black" />
          )}
          <h2 className="mt-3 text-2xl font-extrabold tracking-tight sm:text-[28px]">{summary}</h2>
          <p className="mt-2 text-sm font-medium text-black">
            {checked
              ? `Last checked at ${new Date(checked).toLocaleTimeString()}`
              : "Connecting to the health endpoint…"}
          </p>
        </section>
        <section className="mt-9" aria-labelledby="services">
          <div className="mb-4 flex items-center justify-between gap-2">
            <h2 id="services" className="text-lg font-extrabold tracking-tight sm:text-xl">
              Service checks
            </h2>
            <span className="flex items-center gap-1.5 text-xs font-medium text-black sm:text-sm">
              <Clock3 size={15} /> Refreshes every 30s
            </span>
          </div>
          <ul className="divide-y divide-black border-2 border-black bg-white nb-shadow-md">
            <Service
              name="Backend API"
              description="FastAPI"
              icon={Braces}
              state={health ? "ok" : query.isError ? "unavailable" : "checking"}
            />
            <Service
              name="PostgreSQL"
              description="Database"
              icon={Database}
              state={health?.postgres ?? missing}
            />
            <Service
              name="Redis"
              description="Cache and queue"
              icon={Layers3}
              state={health?.redis ?? missing}
            />
          </ul>
        </section>
        <a
          href={endpoint}
          target="_blank"
          rel="noreferrer"
          className="mt-5 inline-flex items-center gap-2 text-[13px] font-semibold text-black hover:text-black"
        >
          <span className="text-xs font-extrabold text-black">GET</span>
          <code>{endpoint}</code>
          <ArrowUpRight size={14} />
        </a>
      </main>
    </>
  );
}
