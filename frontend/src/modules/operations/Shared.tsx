import { StatusPill } from "../../components/ui/Primitives";
import { pretty, readableMessage } from "../../services/format";
import { useState, type ReactNode } from "react";
import { date } from "../../components/ui/Intelligence";
import { explanation, RequestError } from "../../services/session";
import { Table } from "../campaigns/Shared";

export const stamp = (s?: string | null) => (s ? date(s, true) : "Unavailable");
export function Grid({
  columns,
  rows,
  empty = "No records yet.",
}: {
  columns: string[];
  rows: ReactNode[][];
  empty?: string;
}) {
  return rows.length ? (
    <Table headers={columns}>
      {rows.map((row, i) => (
        <tr key={i}>
          {row.map((v, j) => (
            <td key={j}>{v ?? "—"}</td>
          ))}
        </tr>
      ))}
    </Table>
  ) : (
    <p className="quiet16">{empty}</p>
  );
}
export function Badge({ value }: { value: string }) {
  const tone = [
    "READY",
    "VERIFIED",
    "ACTIVE",
    "CONFIGURED",
    "ok",
    "PUBLISHED",
    "In band",
    "SYNCED",
    "SAVED",
  ].includes(value)
    ? "green"
    : ["Outside band", "FAILED", "REJECTED", "unavailable", "UNAVAILABLE", "RESTRICTED"].includes(
          value,
        )
      ? "red"
      : "";
  return (
    <StatusPill
      tone={
        tone === "green"
          ? "pass"
          : tone === "red"
            ? "risk"
            : ["PENDING", "IN_REVIEW", "PARTIAL"].includes(value)
              ? "pending"
              : "neutral"
      }
      className="badge16"
    >
      {pretty(value)}
    </StatusPill>
  );
}
export { Tabs } from "../../components/ui/Primitives";
export function useAction() {
  const [busy, setBusy] = useState(false),
    [note, setNote] = useState(""),
    [error, setError] = useState(false);
  async function run(action: () => Promise<unknown>, message = "Changes saved.") {
    if (busy) return;
    setBusy(true);
    setError(false);
    setNote("");
    try {
      await action();
      setNote(message);
    } catch (e) {
      setError(true);
      setNote(e instanceof RequestError && e.detail ? readableMessage(e.detail) : explanation(e));
    } finally {
      setBusy(false);
    }
  }
  return {
    busy,
    run,
    notice: note ? (
      <p className={error ? "error16" : "success16"} role={error ? "alert" : "status"}>
        {note}
      </p>
    ) : null,
  };
}
export type Run = {
  platform: string;
  recorded_at: string;
  status: string;
  post_count: number | null;
  restriction: string | null;
};
export function Sync({ items }: { items: Run[] }) {
  return (
    <Grid
      columns={["Platform", "Recorded", "Status", "Posts", "Restriction"]}
      rows={items.map((r) => [
        pretty(r.platform),
        stamp(r.recorded_at),
        <Badge value={r.status} />,
        r.post_count,
        r.restriction && readableMessage(r.restriction),
      ])}
    />
  );
}
