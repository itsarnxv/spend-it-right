import DemoProduct from "../../components/DemoProduct";
import { formatPercent } from "../../services/format";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowDownRight, ArrowUpRight, ChevronRight, UsersRound } from "lucide-react";
import { Loading, Failure, Panel, pretty, count } from "../../components/ui";
import {
  Heading,
  date,
  Empty,
  SearchBox,
  Tools,
  useWindowRange,
} from "../../components/ui/Intelligence";
import { useAuth, api } from "../../services/session";
import { useQuery } from "@tanstack/react-query";

export type Topic = {
  topic_id: number;
  label: string;
  eligible: boolean;
  history: number[];
  forecast: number[];
  lower: number[];
  upper: number[];
  growth_delta: number;
  growth_rate: number;
  related_creators: { creator_id: string; creator_name: string; posts: number }[];
  related_brands: string[];
  related_products?: string[];
  brand_data_available: boolean;
};
type Catalog = {
  origin: string;
  model: string;
  data_source_type: "BENCHMARK_CSV" | "DEMO_SEED";
  interval_level: number;
  cadence_days: number;
  topics: Topic[];
};
const categories = ["All categories", "Gaming", "Technology", "Lifestyle", "Other"];
function category(label: string) {
  const groups = [
    /game|esports|rpg|speedrun|arcade|shooters|flight|controller|sandbox|simulator|level|builders|adventures|\bvr\b/i,
    /tech|robot|smart|camera|computer|keyboard|coding|phone|laptop|electronic|monitor|network|charger|gadget|app|digital|audio|3d|video|earbud|cable|battery|pcs|desk|reader/i,
    /life|care|journal|pottery|travel|fashion|fitness|decor|garden|workout|sleep|food|yoga|hike|coffee|meal|wardrobe|thrift|book|cycling|apartment|bread|running|plant/i,
  ];
  const i = groups.findIndex((r) => r.test(label));
  return categories[i === -1 ? 4 : i + 1];
}
const percent = (n: number) => (n > 0 ? "+" : "") + formatPercent(n, 1, 1);
const sum = (series: number[]) => series.reduce((a, b) => a + b, 0);
const short = (t: string) =>
  new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
export function buildSeries(t: Topic, origin: string) {
  const cut = t.history.length;
  return [...t.history, ...t.forecast].map((n, i) => ({
    week: new Date(Date.parse(origin) + (i - cut) * 7 * 86400000).toISOString().slice(0, 10),
    observed: i < cut ? n : null,
    forecast: i >= cut ? n : null,
    bridge: i === cut - 1 || i === cut ? n : null,
    interval: i >= cut ? [t.lower[i - cut], t.upper[i - cut]] : null,
    previous: t.history[i - 4] ?? null,
  }));
}
type Point = ReturnType<typeof buildSeries>[number];
function Tip({ row, compare }: { row?: Point; compare: boolean }) {
  if (!row) return null;
  return (
    <div className="tip12">
      <b>
        Week of {short(row.week)} {row.week.slice(0, 4)}
      </b>
      <p>
        {row.observed !== null
          ? "Observed · " + count(row.observed)
          : "Forecast · " + row.forecast?.toFixed(2)}
      </p>
      {row.interval && <p>80% interval · {row.interval.map((x) => x.toFixed(2)).join(" – ")}</p>}
      {row.previous != null && (
        <p>
          Change vs 4 weeks earlier ·{" "}
          {((row.observed ?? row.forecast!) - row.previous).toLocaleString("en-IN", {
            signDisplay: "exceptZero",
            maximumFractionDigits: 2,
          })}{" "}
          posts
        </p>
      )}
      {compare && row.previous != null && <p>4 weeks earlier · {row.previous}</p>}
    </div>
  );
}
export function ForecastChart({ topic, origin }: { topic: Topic; origin: string }) {
  const [compare, toggle] = useState(false);
  const all = buildSeries(topic, origin);
  const { controls, start, end } = useWindowRange(all.length, 16, 6);
  const rows = all.slice(start, end),
    boundary = all[topic.history.length].week;
  return (
    <>
      <div className="spread12 chart-controls">
        <div className="legend12">
          <span>
            <i />
            Observed
          </span>
          <span>
            <i className="future" />
            4-week forecast
          </span>
          <span>
            <i className="band" />
            80% interval
          </span>
          {compare && (
            <span>
              <i className="prior" />4 weeks earlier
            </span>
          )}
        </div>
        <Tools {...controls} />
      </div>
      <div
        className="plot12"
        role="group"
        aria-label="Weekly posts, observed and forecast with 80% interval"
      >
        <ResponsiveContainer
          width="100%"
          height="100%"
          initialDimension={{ width: 660, height: 284 }}
        >
          <ComposedChart data={rows} margin={{ top: 23, right: 21, bottom: 0, left: -25 }}>
            <CartesianGrid vertical={false} stroke="#000" strokeDasharray="4 4" />
            <XAxis
              dataKey="week"
              tickFormatter={short}
              tick={{ fontSize: 11, fill: "#000" }}
              tickMargin={11}
              axisLine={false}
              tickLine={false}
              minTickGap={21}
              height={38}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fontSize: 11, fill: "#000" }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              content={({ payload }) => <Tip row={payload?.[0]?.payload} compare={compare} />}
              cursor={{ stroke: "#000", strokeDasharray: "3 3" }}
            />
            <ReferenceLine
              x={boundary}
              stroke="#B18CFE"
              strokeDasharray="3 5"
              label={{ value: "Forecast", position: "top", fill: "#000", fontSize: 11 }}
            />
            <Area
              type="linear"
              className="forecast-interval"
              name="80% interval"
              dataKey="interval"
              stroke="none"
              fill="#8adacb"
              fillOpacity={0.38}
              isAnimationActive={false}
              activeDot={false}
            />
            {compare && (
              <Line
                type="linear"
                dataKey="previous"
                name="4 weeks earlier"
                stroke="#FF85E4"
                strokeWidth={1.9}
                dot={false}
                isAnimationActive={false}
              />
            )}
            <Line
              dataKey="observed"
              className="observed-line"
              type="linear"
              name="Observed"
              stroke="#000"
              strokeWidth={3}
              dot={{ r: 3, strokeWidth: 2, fill: "white" }}
              isAnimationActive={false}
            />
            <Line
              dataKey="bridge"
              type="linear"
              stroke="#B18CFE"
              strokeWidth={3}
              strokeDasharray="6 4"
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Line
              dataKey="forecast"
              className="forecast-line"
              type="linear"
              name="Forecast"
              stroke="#B18CFE"
              strokeWidth={3}
              strokeDasharray="6 4"
              dot={{ r: 3.4, fill: "white", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="spread12">
        <label className="check12">
          <input type="checkbox" checked={compare} onChange={(e) => toggle(e.target.checked)} />
          Compare with 4 weeks earlier
        </label>
        <small>Weeks starting in UTC</small>
      </div>
      <details className="values12">
        <summary>Weekly values</summary>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Week starting</th>
                <th>Observed</th>
                <th>Forecast</th>
                <th>80% interval</th>
                {compare && <th>4 weeks earlier</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.week}>
                  <td>{p.week}</td>
                  <td>{p.observed ?? "—"}</td>
                  <td>{p.forecast?.toFixed(2) ?? "—"}</td>
                  <td>{p.interval?.map((n) => n.toFixed(2)).join(" – ") ?? "—"}</td>
                  {compare && <td>{p.previous ?? "—"}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
function TrendDetail({ topic: t, data }: { topic: Topic; data: Catalog }) {
  const { user } = useAuth();
  const publicFeed = useQuery({
    queryKey: ["public-videos", user?.id],
    enabled: import.meta.env.VITE_DEMO_MODE === "true" && data.data_source_type === "DEMO_SEED",
    gcTime: 0,
    retry: false,
    queryFn: () =>
      api<{
        posts: { id: string; caption: string | null; media_format: string; published_at: string }[];
      }>("/intelligence/status"),
  });
  const videos = publicFeed.data?.posts.filter((p) => p.media_format === "PUBLIC_SNAPSHOT");
  const delta = t.growth_delta;
  return (
    <div className="bento-rows">
      <section className="panel11 forecast12">
        <div className="spread12">
          <div>
            <small>{category(t.label)} · Weekly posts</small>
            <h2>{pretty(t.label)}</h2>
          </div>
          <span className={"growth12 " + (delta < 0 ? "fall" : "")}>
            {delta < 0 ? <ArrowDownRight /> : <ArrowUpRight />}
            {percent(t.growth_rate)}
          </span>
        </div>
        <div className="stats12">
          <div>
            Last 4 weeks<strong>{count(sum(t.history.slice(-4)))}</strong>
          </div>
          <div>
            Next 4 weeks<strong>{sum(t.forecast).toFixed(1)}</strong>
          </div>
          <div>
            Predicted change
            <strong>
              {delta > 0 ? "+" : ""}
              {delta.toFixed(1)}
            </strong>
          </div>
        </div>
        {!t.eligible && (
          <p className="notice12">
            Below the 10-post eligibility threshold for the preceding 8 weeks.
          </p>
        )}
        <ForecastChart topic={t} origin={data.origin} />
      </section>
      <div className="bento-row bento-major">
        <Panel title="Related creators">
          <div className="bento-list related-list">
            {t.related_creators.length ? (
              t.related_creators.map((c) => (
                <div key={c.creator_id} className="record12">
                  <UsersRound size={16} />
                  <b>{c.creator_name}</b>
                  <span>{count(c.posts)} posts</span>
                </div>
              ))
            ) : (
              <Empty>No creator links in this snapshot.</Empty>
            )}
          </div>
        </Panel>
        <Panel title="Brands & products">
          <div className="bento-list brand-list">
            {t.brand_data_available && t.related_brands.length ? (
              t.related_brands.map((b) => (
                <p className="record12" key={b}>
                  {b}
                </p>
              ))
            ) : (
              <p className="sub">No linked brands in this source.</p>
            )}
            {t.related_products?.length ? (
              t.related_products.map((p) => (
                <div key={p}>
                  <DemoProduct name={p} />
                  <p>{p}</p>
                </div>
              ))
            ) : (
              <p className="sub">No product links supplied.</p>
            )}
          </div>
          {videos?.length ? (
            <section className="mt-4">
              <h3>Public YouTube snapshots</h3>
              <small>Separate from forecast inputs</small>
              {videos.slice(0, 3).map((v) => (
                <a
                  key={v.id}
                  className="record12 text-link"
                  href={"https://www.youtube.com/watch?v=" + encodeURIComponent(v.id)}
                  target="_blank"
                  rel="noreferrer"
                >
                  {v.published_at.slice(0, 10)} · {v.caption} ↗
                </a>
              ))}
            </section>
          ) : null}
          <dl className="topic-facts">
            <div>
              <dt>Category</dt>
              <dd>{category(t.label)}</dd>
            </div>
            <div>
              <dt>Source</dt>
              <dd>{data.data_source_type === "DEMO_SEED" ? "Demo Seed" : "Benchmark CSV"}</dd>
            </div>
            <div>
              <dt>Eligibility</dt>
              <dd>{t.eligible ? "Eligible" : "Below threshold"}</dd>
            </div>
          </dl>
        </Panel>
      </div>
    </div>
  );
}
export default function Explorer() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const admin = user!.role === "ADMIN";
  const source = admin && params.get("source") === "BENCHMARK_CSV" ? "BENCHMARK_CSV" : "DEMO_SEED";
  const [search, setSearch] = useState(""),
    [group, setGroup] = useState(categories[0]),
    [chosen, choose] = useState<number>();
  const q = useQuery({
    queryKey: ["trend-catalog", source, user!.id],
    retry: false,
    gcTime: 0,
    queryFn: async () => {
      const data = await api<Catalog>("/agents/trend-scout/trends/catalog?source=" + source);
      if (
        data.data_source_type !== source ||
        data.interval_level !== 0.8 ||
        data.cadence_days !== 7
      )
        throw new Error("Inconsistent snapshot");
      return data;
    },
  });
  const rows = (q.data?.topics ?? [])
    .filter(
      (t) =>
        t.label
          .toLowerCase()
          .replaceAll(" / ", " ")
          .includes(search.trim().toLowerCase().replaceAll(" / ", " ")) &&
        (group === categories[0] || category(t.label) === group),
    )
    .sort((a, b) => Number(b.eligible) - Number(a.eligible) || b.growth_rate - a.growth_rate);
  const active = rows.find((t) => t.topic_id === chosen) ?? rows[0];
  return (
    <div className="intel12">
      <Heading
        title="Trend Explorer"
        subtitle={
          q.data
            ? "Trend Scout · " + q.data.model + " · Forecast from " + date(q.data.origin)
            : "Trend Scout · Four-week topic forecasts"
        }
      >
        {admin && (
          <select
            aria-label="Forecast source"
            value={source}
            onChange={(e) => {
              setParams({ source: e.target.value });
              choose(undefined);
              setSearch("");
              setGroup(categories[0]);
            }}
          >
            <option value="DEMO_SEED">Demo Seed</option>
            <option value="BENCHMARK_CSV">Benchmark Mode</option>
          </select>
        )}
      </Heading>
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <Failure
          message="No valid forecast snapshot is available for this source."
          retry={q.refetch}
        />
      ) : (
        <div className="trends12 bento-row">
          <section className="panel11 topics12">
            <div className="spread12">
              <h2>Topics</h2>
              <span className="tag">{rows.length}</span>
            </div>
            <SearchBox value={search} onChange={setSearch} placeholder="Search topics" />
            <select aria-label="Category" value={group} onChange={(e) => setGroup(e.target.value)}>
              {categories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <small>Categories use keywords in topic labels.</small>
            <div className="topic-list">
              {rows.map((t) => (
                <button
                  key={t.topic_id}
                  aria-pressed={active === t}
                  onClick={() => choose(t.topic_id)}
                >
                  <b>{pretty(t.label)}</b>
                  <span className={t.growth_rate < 0 ? "fall" : ""}>{percent(t.growth_rate)}</span>
                  <ChevronRight size={15} />
                </button>
              ))}
            </div>
          </section>
          {active ? (
            <TrendDetail key={source + active.topic_id} topic={active} data={q.data} />
          ) : (
            <Empty>No matching topics. Try another category or search.</Empty>
          )}
        </div>
      )}
    </div>
  );
}
