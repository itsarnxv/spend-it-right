import { readableMessage } from "../../services/format";
import { useMemo, useState } from "react";
import { sankey, sankeyLeft, sankeyLinkHorizontal, type SankeyGraph } from "d3-sankey";
import { Link } from "react-router-dom";
import { Drawer } from "../creator-network/Shared";
import { Panel, pretty } from "../../components/ui";
import { Table, creator, money, num, pct, Stats } from "./Shared";

type Row = {
  creator_id: string;
  followers: number;
  posts: number;
  allocation: number;
  price_per_post: number;
  usual_views: number;
  first_low: number;
  first_high: number;
  low_estimate: number;
  median_estimate: number;
  high_estimate: number;
  flags: string[];
  reasons: string[];
  trust_risk_score: number;
  topic_growth: number;
  brief_fit_score: number;
};
export type Infeasible = { budget: number; message: string };
type Change = {
  budget: number;
  median_estimate: number;
  spend: number;
  added: string[];
  removed: string[];
  changed_posts: Record<string, number>;
};
export type Decision = {
  budget: number;
  revision?: string;
  restricted: boolean;
  names: Record<string, string>;
  total_spend: number;
  unspent_reserve: number;
  median_estimate: number;
  allocations: Row[];
  risks: string[];
  sensitivity: (Change | Infeasible)[];
  rejected_alternatives: {
    creator_id: string;
    reason: string;
    first_post_cost: number | null;
    median: number;
  }[];
};
type FlowNode = { name: string; detail: string; color: string; id?: string };
type FlowLink = { color: string; id?: string };
const tiers = ["Under 10K", "10K – 49,999", "50K – 249,999", "250K – 999,999", "1M and above"];
const colors = ["#B18CFE", "#8CEEFF", "#FFE14D", "#FF85E4", "#7BF1A8"];
const tier = (n: number) => [10000, 50000, 250000, 1000000].filter((t) => n >= t).length;
function layout(d: Decision) {
  const h = Math.max(245, 66 * (d.allocations.length + 1));
  const graph: SankeyGraph<FlowNode, FlowLink> = { nodes: [], links: [] };
  function node(name: string, detail: string, color: string, id?: string) {
    return graph.nodes.push({ name, detail, color, id }) - 1;
  }
  function connect(source: number, target: number, value: number, color: string, id?: string) {
    graph.links.push({ source, target, value, color, id });
  }
  const total = node("Total budget", money(d.budget), "#000");
  tiers.forEach((label, i) => {
    const rows = d.allocations.filter((a) => tier(a.followers) === i);
    if (!rows.length) return;
    const cost = rows.reduce((sum, r) => sum + r.allocation, 0),
      color = colors[i];
    const group = node(label, money(cost), color);
    connect(total, group, cost, color);
    for (const r of rows) {
      const id = r.creator_id;
      const person = node(creator(id, d.names), money(r.allocation), color, id);
      const range = node(
        num(r.low_estimate) + " – " + num(r.high_estimate),
        "views · " + r.posts + " post" + (r.posts > 1 ? "s" : ""),
        color,
        id,
      );
      connect(group, person, r.allocation, color, id);
      connect(person, range, r.allocation, color, id);
    }
  });
  if (d.unspent_reserve)
    connect(
      total,
      node("Unspent reserve", money(d.unspent_reserve), "#F4F4F5"),
      d.unspent_reserve,
      "#F4F4F5",
    );
  const compute = sankey<FlowNode, FlowLink>()
    .nodeWidth(9)
    .nodePadding(44)
    .nodeAlign(sankeyLeft)
    .extent([
      [6, 46],
      [699, h + 46],
    ]);
  return { ...compute(graph), height: h + 70 };
}
function Flow({ data, select }: { data: Decision; select: (r: Row) => void }) {
  const graph = useMemo(() => layout(data), [data]);
  const path = sankeyLinkHorizontal<FlowNode, FlowLink>();
  const [active, highlight] = useState("");
  return (
    <Panel title="Budget allocation">
      <p className="sub">
        Flow width represents rupees. Select a creator to inspect their evidence. View ranges
        include post fatigue.
      </p>
      <div className="scroll15 flow15" tabIndex={0}>
        <svg
          viewBox={"0 0 956 " + graph.height}
          aria-label="INR allocation from budget through follower tiers to creators and their expected views"
        >
          {["BUDGET", "FOLLOWERS", "CREATORS", "EXPECTED RANGE"].map((s, i) => (
            <text key={s} x={6 + i * 228} y={20} fill="#000" fontSize={11} letterSpacing={1}>
              {s}
            </text>
          ))}
          {graph.links.map((l, i) => (
            <path
              key={i}
              d={path(l) ?? ""}
              fill="none"
              stroke="black"
              strokeWidth={Math.max(1, l.width ?? 0) + 2}
              strokeOpacity={active && l.id && l.id !== active ? 0.15 : 1}
            />
          ))}
          {graph.links.map((l, i) => (
            <path
              key={i}
              d={path(l) ?? ""}
              fill="none"
              stroke={l.color}
              strokeOpacity={active && l.id ? (l.id === active ? 1 : 0.15) : 1}
              strokeWidth={Math.max(1, l.width ?? 0)}
            >
              <title>{money(l.value)}</title>
            </path>
          ))}
          {graph.nodes.map((n, i) => {
            const item = data.allocations.find((a) => a.creator_id === n.id);
            const role = item
              ? {
                  role: "button",
                  tabIndex: 0,
                  onClick: () => select(item),
                  onKeyDown: (e: React.KeyboardEvent) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      select(item);
                    }
                  },
                  onFocus: () => highlight(item.creator_id),
                  onBlur: () => highlight(""),
                  onMouseEnter: () => highlight(item.creator_id),
                  onMouseLeave: () => highlight(""),
                }
              : {};
            return (
              <g key={i} {...role} transform={"translate(" + n.x0 + "," + n.y0 + ")"}>
                <title>{n.name + " · " + n.detail}</title>
                <rect width={9} height={Math.max(2, n.y1! - n.y0!)} fill={n.color} stroke="black" />
                <g transform={"translate(17," + (n.y1! - n.y0!) / 2 + ")"}>
                  <text y={-3}>{n.name.length > 26 ? n.name.slice(0, 24) + "…" : n.name}</text>
                  <text y={14} fill="#000">
                    {n.detail}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>
      </div>
    </Panel>
  );
}

export function Allocation({ data: d }: { data: Decision }) {
  const [chosen, pick] = useState<string>();
  const [reviewing, review] = useState(false);
  const row = d.allocations.find((r) => r.creator_id === chosen);
  return (
    <>
      <Stats
        items={[
          ["Allocated", money(d.total_spend)],
          ["Unspent reserve", money(d.unspent_reserve)],
          ["Creators", d.allocations.length],
          ["Median views", num(d.median_estimate)],
        ]}
      />
      {d.restricted ? (
        <p className="note14">
          Private forecast evidence requires current analytics grants for the full candidate pool
          and a stored recommendation. Only allocation totals are available.
        </p>
      ) : (
        <Flow data={d} select={(r) => pick(r.creator_id)} />
      )}
      <Panel title="Selected creators">
        <Table
          headers={[
            "Creator",
            "Posts",
            "Allocated",
            ...(d.restricted
              ? []
              : [
                  "Usual views",
                  "80% range · first post",
                  "Topic growth",
                  "Trust risk",
                  "Evidence",
                ]),
          ]}
        >
          {d.allocations.map((r) => (
            <tr key={r.creator_id}>
              <td>
                <b>{creator(r.creator_id, d.names)}</b>
                {!d.restricted && <small>{num(r.followers)} followers</small>}
              </td>
              <td>{r.posts}</td>
              <td>{money(r.allocation)}</td>
              {!d.restricted && (
                <>
                  <td>{num(r.usual_views)}</td>
                  <td>
                    {num(r.first_low)} – {num(r.first_high)}
                  </td>
                  <td>
                    <span className={r.topic_growth >= 0 ? "good15" : "warn15"}>
                      {r.topic_growth > 0 ? "+" : ""}
                      {pct(r.topic_growth)}
                    </span>
                  </td>
                  <td>
                    <span className={r.trust_risk_score >= 0.25 ? "warn15" : "good15"}>
                      {r.trust_risk_score >= 0.25 ? "Caution" : "Trusted"} ·{" "}
                      {pct(r.trust_risk_score)}
                    </span>
                  </td>
                  <td>
                    <button className="link14" onClick={() => pick(r.creator_id)}>
                      Why selected
                    </button>
                  </td>
                </>
              )}
            </tr>
          ))}
        </Table>
      </Panel>
      {row && !d.restricted && (
        <Drawer title={creator(row.creator_id, d.names)} close={() => pick(undefined)}>
          <h3>Why selected</h3>
          {row.reasons.map((s) => (
            <p className="record12" key={s}>
              {readableMessage(s)}
            </p>
          ))}
          <p>
            {money(row.price_per_post)} per post · {pct(row.brief_fit_score)} brief fit
          </p>
          {row.flags.map((f) => (
            <p className="warn15" key={f}>
              {pretty(f)}
            </p>
          ))}
          {d.names[row.creator_id] && (
            <Link className="text-link" to={"/creators/" + row.creator_id}>
              View profile
            </Link>
          )}
        </Drawer>
      )}
      {!d.restricted && (
        <>
          <div className="bento-row">
            <Panel title="Rejected alternatives">
              {d.rejected_alternatives.length ? (
                <>
                  <button type="button" className="btn outline-btn" onClick={() => review(true)}>
                    Review alternatives ({d.rejected_alternatives.length})
                  </button>
                  <p className="sub">
                    {creator(d.rejected_alternatives[0].creator_id, d.names)} ·{" "}
                    {readableMessage(d.rejected_alternatives[0].reason)}
                  </p>
                  {reviewing && (
                    <Drawer title="Rejected alternatives" close={() => review(false)}>
                      {d.rejected_alternatives.map((a) => (
                        <article className="item15" key={a.creator_id}>
                          <b>{creator(a.creator_id, d.names)}</b>
                          <small>
                            {money(a.first_post_cost)} · {num(a.median)} median views
                          </small>
                          <p>{readableMessage(a.reason)}</p>
                        </article>
                      ))}
                    </Drawer>
                  )}
                </>
              ) : (
                <p className="sub">No other eligible candidates in this pool.</p>
              )}
            </Panel>
            <Panel title="Risks & uncertainties">
              <div className="bento-list">
                {d.risks.map((s) => (
                  <p className="item15" key={s}>
                    {readableMessage(s)}
                  </p>
                ))}
              </div>
            </Panel>
          </div>
          <Panel title="What could change this recommendation?">
            <div className="bento-list sensitivity-grid">
              {d.sensitivity.map((s) => (
                <div key={s.budget} className="item15">
                  <b>{money(s.budget)} budget</b>
                  {"message" in s ? (
                    <p>{readableMessage(s.message)}</p>
                  ) : (
                    <>
                      <p>
                        {money(s.spend)} allocated · {num(s.median_estimate)} median views
                      </p>
                      <small>
                        {s.added.length} added · {s.removed.length} removed ·{" "}
                        {Object.keys(s.changed_posts).length} post counts changed
                      </small>
                    </>
                  )}
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}
    </>
  );
}
