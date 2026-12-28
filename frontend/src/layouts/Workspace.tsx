import { useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate, useSearchParams } from "react-router-dom";
import {
  LayoutDashboard,
  Bell,
  Menu,
  X,
  Radio,
  ChartNoAxesCombined,
  MonitorPlay,
  Network,
  Users,
  UserRound,
  Link2,
  IdCard,
  Store,
  PackagePlus,
  ShieldCheck,
  FlaskConical,
  Megaphone,
  Bot,
  Database,
  Settings,
  LogOut,
  ClipboardCheck,
  type LucideIcon,
} from "lucide-react";
import { screens, permitted, type Screen } from "../app/navigation/RoleGuard";
import { Logo, pretty, SourceBanner } from "../components/ui";
import { useAuth, explanation, type User } from "../services/session";
const icons: Record<number, LucideIcon> = {
  5: LayoutDashboard,
  6: Radio,
  7: ChartNoAxesCombined,
  8: MonitorPlay,
  9: Network,
  10: Users,
  11: UserRound,
  12: Link2,
  13: IdCard,
  14: Store,
  15: PackagePlus,
  16: ShieldCheck,
  18: FlaskConical,
  19: Megaphone,
  23: Bot,
  24: Database,
  25: Settings,
};
const labels: Record<number, string> = {
  5: "Overview",
  8: "Ad Intelligence",
  9: "Knowledge Graph",
  11: "My profile",
  12: "Social accounts",
  13: "My passport",
  14: "Marketplace",
  15: "Submit product",
  16: "TrustGate review",
  18: "Product testing",
  24: "Admin Operations",
  25: "Settings",
};
export function Navigation({ user, close }: { user: User; close?: () => void }) {
  const rows = screens.filter(
    (s) =>
      s.number >= 5 &&
      permitted(s, user.role) &&
      (!s.path.includes(":") || (user.role === "INFLUENCER" && [11, 13].includes(s.number))),
  );
  return (
    <nav aria-label="Workspace">
      {rows.map((s) => {
        const Icon = icons[s.number] ?? ClipboardCheck;
        return (
          <NavLink key={s.path} end onClick={close} to={s.path.replace(":id", user.id)}>
            <Icon size={18} />
            {labels[s.number] ?? s.name}
          </NavLink>
        );
      })}
    </nav>
  );
}
export function Workspace({ screen, children }: { screen: Screen; children: ReactNode }) {
  const drawer = useRef<HTMLDialogElement>(null);
  const { user: current, signOut } = useAuth();
  const user = current!;
  const [params] = useSearchParams();
  const go = useNavigate();
  const [error, setError] = useState("");
  const close = () => drawer.current?.close();
  async function logout() {
    try {
      await signOut();
      go("/login", { replace: true });
    } catch (err) {
      setError(explanation(err));
    }
  }
  const side = (
    <>
      <div className="side-brand">
        <Logo to="/dashboard" />
        <button aria-label="Close navigation" onClick={close}>
          <X />
        </button>
      </div>
      <span className="role-stamp">{pretty(user.role)}</span>
      <Navigation user={user} close={close} />
      <button className="signout" onClick={logout}>
        <LogOut size={18} />
        Sign out
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
  return (
    <div className="workspace">
      <aside>{side}</aside>
      <dialog
        ref={drawer}
        onClick={(e) => {
          if (e.target === drawer.current) close();
        }}
      >
        <div>{side}</div>
      </dialog>
      <div className="work-body">
        <header>
          <button aria-label="Open navigation" onClick={() => drawer.current?.showModal()}>
            <Menu />
          </button>
          <strong>{screen.number === 25 ? labels[25] : screen.name}</strong>
          {import.meta.env.VITE_DEMO_MODE === "true" && screen.number !== 7 ? (
            <SourceBanner source="DEMO_SEED" />
          ) : screen.number >= 23 ? (
            <span className="provenance">
              {screen.number === 23
                ? "Sources shown per agent"
                : screen.number === 24
                  ? "Admin only"
                  : "Personal account"}
            </span>
          ) : screen.number >= 19 && screen.number <= 22 ? (
            <span className="provenance">Live campaigns</span>
          ) : [15, 16, 18].includes(screen.number) ? (
            <span className="provenance">
              <ShieldCheck size={16} />
              TrustGate records
            </span>
          ) : screen.number === 8 ? (
            <span className="provenance">Public ad libraries</span>
          ) : (
            <SourceBanner
              source={
                screen.number === 7
                  ? user.role === "ADMIN" && params.get("source") === "BENCHMARK_CSV"
                    ? "BENCHMARK_CSV"
                    : "DEMO_SEED"
                  : "OAUTH_VERIFIED"
              }
            />
          )}
          <Link aria-label="Notifications" to="/dashboard#notifications">
            <Bell size={20} />
          </Link>
          <Link
            className="initial"
            to="/settings"
            aria-label={"Account settings for " + user.email}
          >
            {user.email.charAt(0).toUpperCase()}
          </Link>
        </header>
        <main key={screen.number}>{children}</main>
      </div>
    </div>
  );
}
