const rupees = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

const names: Record<string, string> = {
  VERIFIED_WITH_LIMITATIONS: "Verified (Limitations Apply)",
  ABNORMAL_SPIKE: "Unusual Performance Spike",
  AVOID_LIST_CONFLICT: "Conflict with the avoid list",
  RECENT_TOPIC_SHIFT: "Recent Topic Shift",
  COMPETITION_RATE_CARD: "Standard Rate Card",
  MARKETPLACE_CUSTOM: "Marketplace Custom",
  TRACKED_DIRECT: "Tracked Direct",
  MODEL_ESTIMATED: "Model Estimate",
  AI_PRECHECKED: "AI pre-check complete",
  DEMO_SEED: "Demo Seed",
  BENCHMARK_CSV: "Benchmark CSV",
  OAUTH_VERIFIED: "Live Authorized",
  PUBLIC_AD_LIBRARY: "Public Ad Library",
  FINAL_TEST: "Final test",
  TUNING: "Tuning",
  TRAIN: "Training",
  SPIKE_5X_2WK: "Fivefold spike over two weeks",
  DELETE_ONE_THIRD: "One third of history removed",
  TOPIC_SWAP_LAST_5: "Topic swap on last five posts",
  NOT_CONFIGURED: "Not Configured",
  YOUTUBE: "YouTube",
  TIKTOK: "TikTok",
  LINKEDIN: "LinkedIn",
  INSTAGRAM: "Instagram",
  POSTGRESQL: "PostgreSQL",
  NEO4J: "Neo4j",
  OK: "OK",
  API: "API",
  AI: "AI",
  ID: "ID",
};

export function pretty(value: string) {
  const key = value.toUpperCase();
  if (Object.hasOwn(names, key)) return names[key];
  if (!value.includes("_") && /[a-z]/.test(value) && /[A-Z]/.test(value)) return value;
  return value
    .split(/[_.]+/)
    .map((word) =>
      Object.hasOwn(names, word.toUpperCase())
        ? names[word.toUpperCase()]
        : word.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase()),
    )
    .join(" ");
}
export function readableMessage(message: string) {
  return message
    .replace(/\bINR\s+([\d,]+(?:\.\d+)?)/g, (_, v: string) => formatINR(v.replaceAll(",", "")))
    .replace(/\b(?:[A-Z][A-Z\d]*(_[A-Z\d]+)+|TUNING)\b/g, pretty);
}
export function formatDate(iso: string | null | undefined, withTime = false) {
  if (!iso || !Number.isFinite(Date.parse(iso))) return "—";
  return new Date(iso).toLocaleString("en-GB", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", timeZoneName: "short" } : {}),
  });
}
export function formatPercent(ratio: number, digits = 1, minimum = 0) {
  return ratio.toLocaleString("en-IN", {
    style: "percent",
    maximumFractionDigits: digits,
    minimumFractionDigits: minimum,
  });
}
export function profileValue(key: string, value: unknown): string {
  if (value == null) return "—";
  if (Array.isArray(value)) return value.map((v) => profileValue(key, v)).join(", ") || "—";
  if (typeof value === "object")
    return (
      Object.entries(value)
        .map(
          ([k, v]) => pretty(k) + " · " + profileValue(key === "custom_rates" ? "rate_inr" : k, v),
        )
        .join(" / ") || "—"
    );
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (key.endsWith("_inr")) return formatINR(String(value));
  if (key.endsWith("_pct")) return formatPercent(Number(value) / 100, 2);
  if (key.endsWith("_at")) return formatDate(String(value), true);
  if (["visibility", "status", "role"].includes(key)) return pretty(String(value));
  return String(value);
}
export function formatINR(n: number | string | null | undefined) {
  if (n == null || String(n).trim() === "" || !Number.isFinite(Number(n))) return "—";
  const value = Number(n);
  return (value < 0 ? "−" : "") + "₹" + rupees.format(Math.abs(value));
}
