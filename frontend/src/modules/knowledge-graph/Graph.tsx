import { formatDate } from "../../services/format";
import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Expand, RefreshCw, X } from "lucide-react";
import { Loading, Failure, pretty } from "../../components/ui";
import { Heading, Empty, SearchBox, Tools, useResource } from "../../components/ui/Intelligence";
import { api } from "../../services/session";

const types = {
  Creator: ["Influencer", "#8CEEFF"],
  Brand: ["Brand", "#B18CFE"],
  Product: ["Product", "#FFE14D"],
  Content: ["Social post", "#FFFFFF"],
  Advertisement: ["Ad", "#FF6B6B"],
  Campaign: ["Campaign", "#FF85E4"],
  Trend: ["Topic", "#7BF1A8"],
  Conversion: ["Conversion", "#FFE14D"],
  Audience: ["Audience", "#F4F4F5"],
} as const;
const relations = [
  "PUBLISHED",
  "DISCUSSES_TREND",
  "MENTIONS_BRAND",
  "PROMOTES_PRODUCT",
  "RIPPLED_FROM",
  "SHARES_TOPIC_WITH",
  "COMPETES_WITH",
  "CONVERTED_FROM",
];
type Entity = {
  id: string;
  kind: keyof typeof types;
  label: string;
  properties: Record<string, unknown>;
};
type Edge = {
  source: string;
  target: string;
  kind: string;
  properties: Record<string, unknown>;
  evidence_source: string | null;
  confidence: number | null;
};
export type GraphData = { nodes: Entity[]; edges: Edge[]; truncated: boolean };
const edgeKey = (e: Edge) => JSON.stringify([e.source, e.kind, e.target, e.properties.campaign_id]);
function merge(a: GraphData, b: GraphData) {
  return {
    nodes: [...new Map([...a.nodes, ...b.nodes].map((n) => [n.id, n])).values()],
    edges: [...new Map([...a.edges, ...b.edges].map((e) => [edgeKey(e), e])).values()],
    truncated: a.truncated || b.truncated,
  };
}
function Badge({ kind }: { kind: Entity["kind"] }) {
  return (
    <span className="kind12">
      <i style={{ background: types[kind][1] }} />
      {types[kind][0]}
    </span>
  );
}
type PickNode = (id: string) => void;
function label(n: Entity) {
  if (/^[0-9a-f-]{24,}$/i.test(n.label)) {
    return (
      (n.kind === "Content" ? "Post" : n.kind === "Creator" ? "Creator" : types[n.kind][0]) +
      " · " +
      n.label.slice(0, 6)
    );
  }
  return n.label;
}
// Keep hubs central and reserve enough horizontal room for short labels.
function positions(nodes: Entity[], edges: Edge[]) {
  const neighbors = new Map(nodes.map((n) => [n.id, new Set<string>()]));
  for (const e of edges) {
    neighbors.get(e.source)!.add(e.target);
    neighbors.get(e.target)!.add(e.source);
  }
  const order = [...nodes].sort((a, b) => neighbors.get(b.id)!.size - neighbors.get(a.id)!.size);
  const layout = new Map([[order[0].id, { x: 0, y: 0 }]]);
  const angle = new Map<string, number>();
  function closest(n: Entity) {
    for (const id of neighbors.get(n.id)!) if (angle.has(id)) return angle.get(id)!;
    return 2 * Math.PI;
  }
  for (let start = 1, ring = 1; start < order.length; ring++) {
    const layer = order.slice(start, start + 6 * ring).sort((a, b) => closest(a) - closest(b));
    layer.forEach((n, i) => {
      const a = (2 * Math.PI * i) / layer.length;
      layout.set(n.id, { x: ring * 148 * Math.cos(a), y: ring * 97 * Math.sin(a) });
      angle.set(n.id, a);
    });
    start += layer.length;
  }
  return layout;
}
function Network({ nodes, edges, pick }: { nodes: Entity[]; edges: Edge[]; pick: PickNode }) {
  const host = useRef<HTMLDivElement>(null);
  const ref = useRef<cytoscape.Core>();
  useEffect(() => {
    const container = host.current!;
    if (!container.clientWidth) return;
    const layout = positions(nodes, edges);
    const cy = cytoscape({
      container,
      elements: [
        ...nodes.map((n) => ({
          position: layout.get(n.id),
          data: {
            id: n.id,
            label: label(n).length > 16 ? label(n).slice(0, 14) + "…" : label(n),
            color: types[n.kind][1],
          },
        })),
        ...edges.map((e) => ({ data: { source: e.source, target: e.target, kind: e.kind } })),
      ],
      layout: {
        name: "preset",
        animate: false,
        padding: 45,
      },
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            width: 32,
            height: 32,
            "border-color": "black",
            "border-width": 2,
            label: "data(label)",
            "font-size": 12,
            "min-zoomed-font-size": 8,
            "font-family": "Space Mono",
            "font-weight": 700,
            "text-margin-y": 6,
            "text-valign": "bottom",
            color: "#000",
            "text-background-color": "#fff",
            "text-background-opacity": 0.9,
            "text-background-padding": "2px",
          },
        },
        { selector: "node:selected", style: { "border-color": "#000", "border-width": 4 } },
        {
          selector: "edge",
          style: {
            width: 1.6,
            "line-color": "#000",
            "target-arrow-color": "#000",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        {
          selector: 'edge[kind="RIPPLED_FROM"]',
          style: {
            "line-color": "#000",
            "line-style": "dashed",
            width: 3,
            "target-arrow-color": "#000",
          },
        },
      ],
      minZoom: 0.05,
      maxZoom: 4,
    });
    cy.on("tap", "node", (event) => pick(event.target.id()));
    ref.current = cy;
    const resize = new ResizeObserver(() => {
      cy.resize();
      cy.fit(undefined, 45);
    });
    resize.observe(container);
    return () => {
      resize.disconnect();
      cy.destroy();
      ref.current = undefined;
    };
  }, [nodes, edges, pick]);
  function zoom(dir: number) {
    const cy = ref.current;
    if (cy)
      cy.stop().animate(
        {
          zoom: {
            level: Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * 1.35 ** dir)),
            renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
          },
        },
        { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 160 },
      );
  }
  const pan = (dir: number) => ref.current?.panBy({ x: -70 * dir, y: 0 });
  const reset = () =>
    ref.current
      ?.stop()
      .animate(
        { fit: { eles: ref.current.elements(), padding: 45 } },
        { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 200 },
      );
  return (
    <div className="network12">
      <div className="spread12">
        <small>Drag to pan · Scroll to zoom · Dashed black arrows show ripples</small>
        <Tools pan={pan} zoom={zoom} reset={reset} />
      </div>
      <div
        ref={host}
        className="canvas12"
        tabIndex={0}
        role="group"
        aria-label="Relationship graph. Use arrow keys to pan, plus and minus to zoom, Home to reset. Select a node in the adjacent list to inspect it."
        onKeyDown={(e) => {
          const actions: Record<string, () => void> = {
            ArrowLeft: () => pan(-1),
            ArrowRight: () => pan(1),
            ArrowUp: () => ref.current?.panBy({ x: 0, y: 70 }),
            ArrowDown: () => ref.current?.panBy({ x: 0, y: -70 }),
            Home: reset,
            "+": () => zoom(1),
            "=": () => zoom(1),
            "-": () => zoom(-1),
          };
          if (Object.hasOwn(actions, e.key)) {
            e.preventDefault();
            actions[e.key]();
          }
        }}
      />
    </div>
  );
}
function Inspector({
  node,
  edges,
  index,
  pick,
  expand,
}: {
  node: Entity;
  edges: Edge[];
  index: Map<string, Entity>;
  pick: PickNode;
  expand: (id: string) => Promise<number>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false),
    [note, setNote] = useState("");
  useEffect(() => {
    const el = ref.current!;
    if (el.showModal) el.showModal();
    else el.setAttribute("open", "");
    return () => el.close?.();
  }, []);
  async function load() {
    setBusy(true);
    try {
      const n = await expand(node.id);
      setNote(n ? n + " new nodes loaded." : "No additional visible neighbors returned.");
    } catch {
      setNote("Couldn’t expand this node. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  const links = edges.filter((e) => e.source === node.id || e.target === node.id);
  const out = links.filter((e) => e.source === node.id).length;
  return (
    <dialog
      ref={ref}
      className="inspector12"
      aria-label="Relationship inspector"
      onCancel={() => pick("")}
      onKeyDown={(e) => {
        if (e.key === "Escape") pick("");
      }}
    >
      <section>
        <div className="spread12">
          <Badge kind={node.kind} />
          <button aria-label="Close inspector" onClick={() => pick("")}>
            <X size={19} />
          </button>
        </div>
        <h2>{node.label}</h2>
        <div className="stats12">
          <div>
            Connections<strong>{links.length}</strong>
          </div>
          <div>
            Incoming<strong>{links.length - out}</strong>
          </div>
          <div>
            Outgoing<strong>{out}</strong>
          </div>
        </div>
        {Object.entries(node.properties).map(
          ([k, v]) =>
            [
              "platform",
              "published_at",
              "media_format",
              "purchases",
              "attribution_type",
              "data_source_label",
            ].includes(k) && (
              <p key={k} className="record12">
                <b>{pretty(k)}</b>
                {v == null
                  ? "—"
                  : k === "published_at"
                    ? formatDate(String(v), true)
                    : typeof v === "number"
                      ? v.toLocaleString("en-IN")
                      : pretty(String(v))}
              </p>
            ),
        )}
        <button className="btn primary" disabled={busy} onClick={load}>
          <Expand size={17} />
          {busy ? "Loading…" : "Expand neighbors"}
        </button>
        <p role="status">{note}</p>
        <h3>Visible relationships</h3>
        {links.length ? (
          links.map((e) => {
            const outgoing = e.source === node.id,
              other = index.get(outgoing ? e.target : e.source)!;
            return (
              <button className="neighbor12" key={edgeKey(e)} onClick={() => pick(other.id)}>
                <span>
                  {outgoing ? <ArrowUpRight size={16} /> : <ArrowDownLeft size={16} />}{" "}
                  {pretty(e.kind)} · {outgoing ? "To" : "From"}
                </span>
                <b>{other.label}</b>
                <Badge kind={other.kind} />
                {e.evidence_source && (
                  <small>
                    Evidence · {pretty(e.evidence_source)}
                    {e.confidence != null
                      ? " · " + Math.round(e.confidence * 100) + "% confidence"
                      : ""}
                  </small>
                )}
              </button>
            );
          })
        ) : (
          <Empty>No relationships visible under these filters.</Empty>
        )}
      </section>
    </dialog>
  );
}
export function GraphExplorer({ initial }: { initial: GraphData }) {
  const [data, set] = useState(initial),
    [focus, pick] = useState(""),
    [hidden, hide] = useState<string[]>([]),
    [search, find] = useState("");
  const [ripples, onlyRipples] = useState(false);
  const toggle = (key: string) =>
    hide((h) => (h.includes(key) ? h.filter((s) => s !== key) : [...h, key]));
  const { nodes, edges, index, degree } = useMemo(() => {
    const allowed = data.nodes.filter((n) => !hidden.includes(n.kind));
    const index = new Map(allowed.map((n) => [n.id, n]));
    const edges = data.edges.filter(
      (e) =>
        index.has(e.source) &&
        index.has(e.target) &&
        (ripples ? e.kind === "RIPPLED_FROM" : !hidden.includes(e.kind)),
    );
    const degree = new Map<string, number>();
    for (const e of edges)
      for (const id of [e.source, e.target]) degree.set(id, (degree.get(id) ?? 0) + 1);
    const nodes = allowed.filter(
      (n) => degree.has(n.id) || (!ripples && !hidden.some((h) => relations.includes(h))),
    );
    return { nodes, edges, index, degree };
  }, [hidden, ripples, data]);
  const selected = index.get(focus);
  const matches = nodes.filter((n) =>
    (n.label + " " + types[n.kind][0]).toLowerCase().includes(search.trim().toLowerCase()),
  );
  async function expand(id: string) {
    const next = await api<GraphData>(
      "/graph/explore?depth=1&limit=150&node_id=" + encodeURIComponent(id),
    );
    const merged = merge(data, next);
    set(merged);
    return merged.nodes.length - data.nodes.length;
  }
  const [narrow, setNarrow] = useState(
    () => window.matchMedia?.("(max-width: 760px)").matches ?? true,
  );
  useEffect(() => {
    const query = window.matchMedia?.("(max-width: 760px)");
    const update = () => setNarrow(query.matches);
    query?.addEventListener("change", update);
    return () => query?.removeEventListener("change", update);
  }, []);
  if (!data.nodes.length)
    return (
      <Empty>
        No visible relationships collected yet.{" "}
        <a className="text-link" href="/intelligence">
          Check collection status
        </a>
      </Empty>
    );
  return (
    <section className="panel11 graph12">
      <div className="spread12">
        <h2>
          {nodes.length} nodes · {edges.length} relationships
        </h2>
        <label className="check12">
          <input
            type="checkbox"
            checked={ripples}
            onChange={(e) => onlyRipples(e.target.checked)}
          />
          Ripple chains only
        </label>
        <button
          className="clear12"
          onClick={() => {
            onlyRipples(false);
            hide([]);
            find("");
          }}
        >
          Clear filters
        </button>
      </div>
      <div className="chips12" aria-label="Entity filters">
        {(Object.keys(types) as Entity["kind"][]).map((k) => (
          <button key={k} aria-pressed={!hidden.includes(k)} onClick={() => toggle(k)}>
            <Badge kind={k} />
          </button>
        ))}
      </div>
      <details>
        <summary>Relationship filters</summary>
        <div className="chips12">
          {relations.map((k) => (
            <button
              key={k}
              disabled={ripples}
              aria-pressed={ripples ? k === "RIPPLED_FROM" : !hidden.includes(k)}
              onClick={() => toggle(k)}
            >
              {pretty(k)}
            </button>
          ))}
        </div>
      </details>
      {data.truncated && <small>Partial graph · Expand a node to load its neighbors.</small>}
      {nodes.length ? (
        <div className="diagram12">
          {!narrow && <Network nodes={nodes} edges={edges} pick={pick} />}
          <div className="directory12">
            <SearchBox value={search} onChange={find} placeholder="Find a node" />
            <div className="nodes12">
              {matches.length ? (
                matches.map((n) => (
                  <button key={n.id} onClick={() => pick(n.id)}>
                    <Badge kind={n.kind} />
                    <b title={n.label}>{label(n)}</b>
                    <small>
                      {degree.get(n.id) ?? 0} {degree.get(n.id) === 1 ? "link" : "links"}
                    </small>
                  </button>
                ))
              ) : (
                <Empty>No matching nodes.</Empty>
              )}
            </div>
          </div>
        </div>
      ) : (
        <Empty>No nodes match these filters.</Empty>
      )}
      {selected && (
        <Inspector
          key={focus}
          node={selected}
          edges={edges}
          index={index}
          pick={pick}
          expand={expand}
        />
      )}
    </section>
  );
}
export default function Graph() {
  const q = useResource<GraphData>("/graph/explore?limit=100");
  return (
    <div className="intel12">
      <Heading
        title="Marketing Knowledge Graph"
        subtitle="Select a node in the graph or list to inspect its relationships."
      >
        <button className="btn outline-btn" disabled={q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </Heading>
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <Failure retry={q.refetch} />
      ) : (
        <GraphExplorer key={q.dataUpdatedAt} initial={q.data} />
      )}
    </div>
  );
}
