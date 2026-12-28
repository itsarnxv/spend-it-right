import { useEffect, lazy, Suspense } from "react";
import { Routes, Route, Link, useLocation } from "react-router-dom";
import { RoleGuard, screens, type Screen } from "../navigation/RoleGuard";
import { Workspace } from "../../layouts/Workspace";
import { FloatingAgentWindow } from "../../components/copilot/FloatingAgentWindow";
import { useAuth } from "../../services/session";
import {
  Account,
  SelectRole,
  Portal,
  Profile,
  Connections,
} from "../../modules/authentication/Account";
import { Landing } from "../../modules/Landing";
import { Dashboard } from "../../modules/dashboard/Dashboard";
import { StatusPage } from "../../StatusPage";
import { TrustPassport } from "../../TrustPassport";
import { Loading, Panel } from "../../components/ui";
import Canyon404, { CanyonError } from "../../components/ui/404";
import "../../styles/intelligence.css";
import "../../styles/creators.css";
import "../../styles/trustgate.css";
import "../../styles/campaigns.css";
import "../../styles/operations.css";
import "../../styles/institutional.css";
import "../../styles/bento.css";
const Command = lazy(() => import("../../modules/operations/Command"));
const Operations = lazy(() => import("../../modules/operations/Admin"));
const Settings = lazy(() => import("../../modules/operations/Settings"));
const Studio = lazy(() => import("../../modules/campaigns/Studio"));
const Planner = lazy(() => import("../../modules/campaigns/Planner"));
const Monitor = lazy(() => import("../../modules/campaigns/Monitor"));
const Report = lazy(() => import("../../modules/campaigns/Report"));
const Submission = lazy(() => import("../../modules/trustgate/Submission"));
const ReviewCenter = lazy(() => import("../../modules/trustgate/ReviewCenter"));
const Testing = lazy(() => import("../../modules/trustgate/Testing"));
const Discovery = lazy(() => import("../../modules/creator-network/Discovery"));
const CreatorPage = lazy(() => import("../../modules/creator-network/Profile"));
const Passport = lazy(() => import("../../modules/creator-network/Passport"));
const Marketplace = lazy(() => import("../../modules/creator-network/Marketplace"));
const Center = lazy(() => import("../../modules/intelligence-center/Center"));
const Explorer = lazy(() => import("../../modules/trend-explorer/Explorer"));
const Ads = lazy(() => import("../../modules/advertisement-intelligence/Ads"));
const Graph = lazy(() => import("../../modules/knowledge-graph/Graph"));
function Page({ screen: s }: { screen: Screen }) {
  const { user } = useAuth();
  const location = useLocation();
  const content = () => {
    switch (s.number) {
      case 1:
        return <Landing />;
      case 2:
        return <Account />;
      case 3:
        return <SelectRole />;
      case 4:
        return <Profile />;
      case 17:
        return <TrustPassport />;
      case 5:
        return <Dashboard />;
      case 6:
        return <Center />;
      case 7:
        return <Explorer />;
      case 8:
        return <Ads />;
      case 9:
        return <Graph />;
      case 10:
        return <Discovery />;
      case 11:
        return <CreatorPage />;
      case 12:
        return <Connections />;
      case 13:
        return <Passport />;
      case 14:
        return <Marketplace />;
      case 15:
        return <Submission />;
      case 16:
        return <ReviewCenter />;
      case 18:
        return <Testing />;
      case 19:
        return <Studio />;
      case 20:
        return <Planner />;
      case 21:
        return <Monitor />;
      case 22:
        return <Report />;
      case 23:
        return <Command />;
      case 24:
        return <Operations />;
      case 25:
        return <Settings />;
      default:
        return (
          <Panel title={s.name}>
            <p className="sub">This workspace is planned for a later release.</p>
            <Link className="text-link" to="/dashboard">
              Return to overview
            </Link>
          </Panel>
        );
    }
  };
  return (
    <RoleGuard screen={s}>
      {s.number < 5 || s.number === 17 ? (
        content()
      ) : (
        <Workspace screen={s}>
          <Suspense fallback={<Loading />}>{content()}</Suspense>
        </Workspace>
      )}
      {s.number >= 5 && user && (
        <FloatingAgentWindow
          key={user.id + ":" + user.role + ":" + location.pathname + location.search}
          screen={s}
          user={user}
        />
      )}
    </RoleGuard>
  );
}
function Notice({ title, text }: { title: string; text: string }) {
  const { user } = useAuth();
  return (
    <Portal>
      <h1>{title}</h1>
      <p className="sub">{text}</p>
      <Link to={user ? "/dashboard" : "/"}>{user ? "Return to dashboard" : "Back home"}</Link>
    </Portal>
  );
}
export function App() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    document.title =
      (screens.find((s) => s.path === pathname)?.name ?? "Workspace") + " · Spend It Right";
    if (!hash) window.scrollTo(0, 0);
    else document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [pathname, hash]);
  return (
    <Routes>
      {screens.map((s) => (
        <Route key={s.path} path={s.path} element={<Page key={s.path} screen={s} />} />
      ))}
      <Route path="/forgot-password" element={<Account key="forgot" />} />
      <Route path="/status" element={<StatusPage />} />
      {[401, 403, 429, 500, 503].map((code) => (
        <Route key={code} path={`/${code}`} element={<CanyonError code={code} />} />
      ))}
      <Route
        path="/terms"
        element={
          <Notice
            title="Terms"
            text="Use only accounts and materials you are authorized to share. Review product evidence, campaign allocations and advertising disclosures before approving them. Forecasts are estimates."
          />
        }
      />
      <Route
        path="/privacy"
        element={
          <Notice
            title="Privacy Policy"
            text="We store account details, session records and connected platform data. Creators can revoke organization access and disconnect their accounts. Disconnecting removes saved tokens. Previously synced records may remain."
          />
        }
      />
      <Route
        path="/contact"
        element={
          <Notice
            title="Contact"
            text={
              import.meta.env.VITE_SUPPORT_EMAIL ||
              "Contact the administrator of your Spend It Right workspace for account or integration support."
            }
          />
        }
      />
      <Route path="*" element={<Canyon404 errorCode="404" />} />
    </Routes>
  );
}
