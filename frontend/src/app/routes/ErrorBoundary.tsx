import { Component, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { RequestError } from "../../services/session";
import { CanyonError } from "../../components/ui/404";

type Props = { children: ReactNode; locationKey: string };

function errorCode(error: unknown) {
  if (error instanceof RequestError) return error.status;
  return navigator.onLine === false ? 503 : 500;
}

class Boundary extends Component<Props, { code: number | null }> {
  state: { code: number | null } = { code: null };

  static getDerivedStateFromError(error: unknown) {
    return { code: errorCode(error) };
  }

  private onError = (event: ErrorEvent) => {
    if (event instanceof ErrorEvent) this.setState({ code: errorCode(event.error) });
  };

  private onRejection = (event: PromiseRejectionEvent) => {
    if (event.reason?.name !== "AbortError") this.setState({ code: errorCode(event.reason) });
  };

  componentDidMount() {
    window.addEventListener("error", this.onError);
    window.addEventListener("unhandledrejection", this.onRejection);
  }

  componentDidUpdate(previous: Props) {
    if (previous.locationKey !== this.props.locationKey && this.state.code !== null)
      this.setState({ code: null });
  }

  componentWillUnmount() {
    window.removeEventListener("error", this.onError);
    window.removeEventListener("unhandledrejection", this.onRejection);
  }

  render() {
    return this.state.code === null ? (
      this.props.children
    ) : (
      <CanyonError code={this.state.code} retry={() => window.location.reload()} />
    );
  }
}

export function ErrorBoundary({ children }: { children: ReactNode }) {
  const location = useLocation();
  return <Boundary locationKey={location.key}>{children}</Boundary>;
}
