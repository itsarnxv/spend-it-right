import { apiOrigin } from "./origin";

type Check = "ok" | "unavailable";
export type Health = {
  status: "healthy" | "degraded";
  postgres: Check;
  redis: Check;
};

export const endpoint = apiOrigin + "/api/v1/health";

function isCheck(value: unknown): value is Check {
  return value === "ok" || value === "unavailable";
}

function isHealth(value: unknown, code: number): value is Health {
  if (
    !value ||
    typeof value !== "object" ||
    !("status" in value && "postgres" in value && "redis" in value) ||
    !isCheck(value.postgres) ||
    !isCheck(value.redis)
  )
    return false;
  return value.postgres === "ok" && value.redis === "ok"
    ? code === 200 && value.status === "healthy"
    : code === 503 && value.status === "degraded";
}

export async function fetchHealth({ signal }: { signal: AbortSignal }): Promise<Health> {
  const response = await fetch(endpoint, {
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(6000)]),
  });
  const value: unknown = await response.json();
  if (!isHealth(value, response.status)) throw new Error("Invalid health response");
  return value;
}
