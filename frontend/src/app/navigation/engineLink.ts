import type { User } from "../../services/session";

// Resolve only known destinations, including when returning from sign-in.
export function engineLink(engine: string | null, user: User | null) {
  if (!user) return { to: "/login?engine=" + engine, label: "Launch agent" };
  const creator = user.role === "INFLUENCER";
  switch (engine) {
    case "scout":
      return { to: "/trends", label: "Launch agent" };
    case "intel":
      return {
        to: creator ? "/creators/" + user.id + "/passport" : "/creators",
        label: "Launch agent",
      };
    case "audit":
      return creator
        ? { to: "/intelligence", label: "Open intelligence" }
        : { to: "/ai-command-center?engine=audit", label: "Launch agent" };
    case "plan":
      return creator
        ? { to: "/marketplace", label: "View marketplace" }
        : { to: "/campaigns/new", label: "Launch agent" };
    default:
      return { to: "/dashboard", label: "Open dashboard" };
  }
}
