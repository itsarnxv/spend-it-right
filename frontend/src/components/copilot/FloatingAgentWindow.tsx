import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useLocation, useParams } from "react-router-dom";
import { ArrowUpRight, Bot, Minus, Square, Trash2 } from "lucide-react";
import type { Screen } from "../../app/navigation/RoleGuard";
import { api, type User, explanation } from "../../services/session";
import "./copilot.css";

type Turn = { role: "assistant" | "user"; content: string; incomplete?: boolean };
type Status = { configured: boolean; model: string; role: User["role"] };

function prompts(n: number, role: User["role"]) {
  const common: Record<number, string> = {
    6: "Check sync health issues",
    7: "Summarize the top growing topics",
    12: "How do I reconnect an account?",
    13: "Explain this Data Passport",
    16: "Summarize pending TrustGate checks",
    17: "Which checks are incomplete?",
    18: "How do I unlock Truth Reviews?",
    20: "Explain this plan’s constraints",
    21: "What should I check before publication?",
    22: "How is tracked revenue different from estimates?",
    25: "How can I secure my account?",
  };
  const choices =
    role === "INFLUENCER"
      ? [
          "Who can see my private analytics?",
          "How do I unlock Truth Reviews?",
          "How do I use my Data Passport?",
        ]
      : role === "ADMIN"
        ? [
            "What needs human approval?",
            "How do I review a product?",
            "How do I check sync health?",
          ]
        : [
            "What are the campaign budget rules?",
            "Why might a creator be flagged?",
            "How do I verify a product?",
          ];
  return [...new Set([common[n] || "Explain this page", ...choices])].slice(0, 3);
}

// Format a small markdown subset as React text. Model output cannot insert HTML or links.
function inline(line: string) {
  return line.split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60|₹[\d,.]+)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**"))
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("\x60") && part.endsWith("\x60"))
      return <code key={i}>{part.slice(1, -1)}</code>;
    if (part.startsWith("₹")) return <code key={i}>{part}</code>;
    return part;
  });
}
function Answer({ text }: { text: string }) {
  return text.split("\n").map((line, i) =>
    /^\s*[-*] /.test(line) ? (
      <div key={i} className="cp-bullet">
        {inline(line.replace(/^\s*[-*] /, ""))}
      </div>
    ) : (
      <div key={i}>{inline(line)}</div>
    ),
  );
}

async function readStream(response: Response, write: (value: string) => void) {
  const reader = response.body?.getReader();
  if (!reader) throw new Error("No stream");
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || "";
      if (done && buffer) lines.push(buffer);
      for (const line of lines) {
        if (!line.startsWith("data:")) continue;
        const item = JSON.parse(line.slice(5));
        if (item.type === "done") return;
        if (item.type === "error" && typeof item.message === "string")
          return item.message as string;
        if (item.type === "delta" && typeof item.text === "string") write(item.text);
      }
      if (done) return "The stream ended early. Please try again.";
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}

export function FloatingAgentWindow({ screen, user }: { screen: Screen; user: User }) {
  const { pathname, search } = useLocation();
  const { id } = useParams();
  const params = new URLSearchParams(search);
  const benchmark =
    screen.number === 7 && user.role === "ADMIN" && params.get("source") === "BENCHMARK_CSV";
  const route = pathname.replace(/\/$/, "") + (benchmark ? "?source=BENCHMARK_CSV" : "");
  const entity = id || (screen.number === 16 ? params.get("product") : null);
  const status = useQuery({
    queryKey: ["copilot-status", user.id, user.role],
    queryFn: () => api<Status>("/copilot/status"),
    staleTime: 60000,
    retry: false,
  });
  const ready = status.data?.configured === true && status.data.role === user.role;
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const feed = useRef<HTMLDivElement>(null);
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [],
  );
  useEffect(() => {
    if (!open) {
      if (restoreFocus.current) trigger.current?.focus();
      return;
    }
    restoreFocus.current = true;
    input.current?.focus();
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open]);
  useEffect(() => {
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [open, turns, error]);
  function stop() {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setError("Response stopped.");
  }
  function clear() {
    stop();
    setDraft("");
    setTurns([]);
    setError("");
    input.current?.focus();
  }
  async function submit(text: string) {
    const message = text.trim();
    if (!message || active.current || !ready) return;
    const controller = new AbortController();
    active.current = controller;
    setError("");
    setBusy(true);
    setDraft("");
    const history = turns
      .filter((t) => !t.incomplete && t.content)
      .slice(-8)
      .map(({ role, content }) => ({ role, content: content.slice(0, 4000) }));
    const next: Turn[] = [...turns, { role: "user", content: message }];
    let answer = "";
    setTurns([...next, { role: "assistant", content: "", incomplete: true }]);
    try {
      const res = await api<Response>(
        "/copilot/stream",
        "POST",
        { message, history, current_route: route, entity_id: entity },
        controller.signal,
      );
      const problem = await readStream(res, (delta) => {
        if (active.current !== controller) return;
        answer += delta;
        setTurns([...next, { role: "assistant", content: answer, incomplete: true }]);
      });
      if (active.current !== controller) return;
      if (problem) setError(problem);
      else setTurns([...next, { role: "assistant", content: answer }]);
    } catch (e) {
      if (active.current === controller) setError(explanation(e));
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }
  if (!open)
    return (
      <button
        className="cp-trigger"
        ref={trigger}
        aria-label="AI Copilot"
        aria-expanded={false}
        onClick={() => {
          setOpen(true);
          if (!ready) void status.refetch();
        }}
      >
        <Bot size={22} /> AI Copilot {ready && <i aria-hidden="true" />}
      </button>
    );
  const page =
    screen.number === 25 ? "Settings" : screen.number === 20 ? "Spending Planner" : screen.name;
  return (
    <section className="cp-window" role="dialog" aria-label="AI Copilot">
      <header>
        <div className="cp-title">
          <Bot size={21} />
          <strong>Spend It Right // Copilot</strong>
          <button aria-label="Clear chat" title="Clear chat" onClick={clear}>
            <Trash2 size={16} />
          </button>
          <button
            aria-label="Minimize Copilot"
            title="Minimize (Esc)"
            onClick={() => setOpen(false)}
          >
            <Minus size={19} />
          </button>
        </div>
        <div className="cp-meta">
          <span>{page}</span>
          <b>
            {ready && <i />}
            {busy
              ? "Streaming..."
              : ready
                ? "Real-time"
                : status.isFetching
                  ? "Checking"
                  : "Offline"}
          </b>
        </div>
      </header>
      <div className="cp-feed" ref={feed} role="log" aria-label="Conversation" aria-live="polite">
        {!turns.length && (
          <div className="cp-welcome">
            <h2>What can I help with?</h2>
            <p>
              {ready
                ? "Ask about this page or choose a question."
                : status.isFetching
                  ? "Checking availability…"
                  : status.isError
                    ? "Unable to check Copilot status."
                    : "Copilot is not configured. Contact your administrator."}
            </p>
            {ready
              ? prompts(screen.number, user.role).map((p) => (
                  <button key={p} onClick={() => void submit(p)}>
                    {p}
                    <ArrowUpRight size={16} />
                  </button>
                ))
              : !status.isFetching && <button onClick={() => void status.refetch()}>Retry</button>}
          </div>
        )}
        {turns.map((t, i) => {
          const streaming = busy && i === turns.length - 1;
          if (!streaming && !t.content) return null;
          return (
            <div className={"cp-turn cp-" + t.role} key={i}>
              <small>{t.role === "user" ? "You" : "Copilot"}</small>
              <div>
                {t.role === "assistant" ? <Answer text={t.content} /> : t.content}
                {streaming && <span className="cp-cursor" />}
                {t.incomplete && !streaming && <small>Interrupted</small>}
              </div>
            </div>
          );
        })}
        {error && <div role="alert">{error}</div>}
      </div>
      <footer>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void submit(draft);
          }}
        >
          <textarea
            ref={input}
            aria-label="Message Copilot"
            placeholder="Ask Copilot…"
            maxLength={2000}
            value={draft}
            rows={2}
            disabled={!ready}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void submit(draft);
              }
            }}
          />
          {busy ? (
            <button key="stop" type="button" onClick={stop}>
              <Square size={12} fill="currentColor" />
              Stop
            </button>
          ) : (
            <button key="send" disabled={!ready || !draft.trim()}>
              Send <ArrowUpRight size={16} />
            </button>
          )}
        </form>
        <p>Explains live platform data · ML &amp; OR-Tools compute all numbers.</p>
        <small>Messages and page summaries go to Groq. Don’t share secrets.</small>
      </footer>
    </section>
  );
}
