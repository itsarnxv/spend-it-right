import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@fontsource-variable/space-grotesk";
import "@fontsource-variable/inter";
import "@fontsource/space-mono/700.css";
import "./styles/index.css";
import "./styles/foundation.css";
import "./styles/workspace.css";
import { SessionProvider } from "./services/session";
import { App } from "./app/routes/App";
import { ErrorBoundary } from "./app/routes/ErrorBoundary";

const queryClient = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <ErrorBoundary>
          <SessionProvider>
            <App />
          </SessionProvider>
        </ErrorBoundary>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
