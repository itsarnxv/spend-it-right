import { demoPhoto } from "../../components/DemoProduct";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ExternalLink, ImageIcon, Info } from "lucide-react";
import { Loading, Failure, pretty } from "../../components/ui";
import {
  Heading,
  date,
  useResource,
  Empty,
  SearchBox,
  Tools,
  useWindowRange,
} from "../../components/ui/Intelligence";

export type PublicAd = {
  advertiser_name: string;
  brand_id: string | null;
  platform: string;
  ad_external_id: string;
  creative_url: string | null;
  ad_copy: string | null;
  product_category: string | null;
  cta_text: string | null;
  landing_page_url: string | null;
  first_seen_at: string;
  last_seen_at: string;
  data_source_label: "PUBLIC_SNAPSHOT" | "META_AD_LIBRARY";
  private_spend_available: false;
};
type Activity = Pick<PublicAd, "advertiser_name" | "platform" | "private_spend_available"> & {
  observed_ads: number;
  first_seen_last_7_days: number;
  first_seen_previous_7_days: number;
};
export function Disclosure() {
  return (
    <div className="notice12 disclosure12" role="note">
      <Info size={18} />
      Public ad libraries do not expose private advertiser spend, impressions, or conversion
      figures.
    </div>
  );
}
function Comparison({ data }: { data: Activity[] }) {
  const { start, end, controls } = useWindowRange(data.length, 6, 2);
  const rows = data
    .slice(data.length - end, data.length - start)
    .map((a) => ({ ...a, name: a.advertiser_name + " · " + pretty(a.platform) }));
  return (
    <>
      <div className="spread12 chart-controls">
        <div className="legend12">
          <span>
            <i className="bar12" />
            Last 7 days
          </span>
          <span>
            <i className="bar12 past" />
            Previous 7 days
          </span>
        </div>
        <Tools
          {...controls}
          atStart={controls.atEnd}
          atEnd={controls.atStart}
          pan={(dir) => controls.pan(-dir)}
        />
      </div>
      <div
        className="plot12 competition12"
        style={{ height: Math.max(135, rows.length * 50 + 36) }}
        role="group"
        aria-label="Newly observed ads per advertiser"
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ right: 18 }}>
            <CartesianGrid horizontal={false} strokeDasharray="4 4" />
            <XAxis
              type="number"
              allowDecimals={false}
              tick={{ fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="name"
              tickFormatter={(s: string) => (s.length > 19 ? s.slice(0, 17) + "…" : s)}
              width={128}
              tick={{ fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip cursor={{ fill: "#F4F4F5" }} />
            <Bar
              dataKey="first_seen_last_7_days"
              name="Last 7 days"
              fill="#B18CFE"
              stroke="#000"
              maxBarSize={14}
            />
            <Bar
              dataKey="first_seen_previous_7_days"
              name="Previous 7 days"
              fill="#8CEEFF"
              stroke="#000"
              maxBarSize={14}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="values12">
        <summary>Activity counts</summary>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Advertiser · platform</th>
                <th>Last 7 days</th>
                <th>Previous 7 days</th>
                <th>All observations</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.name}>
                  <td>{a.name}</td>
                  <td>{a.first_seen_last_7_days}</td>
                  <td>{a.first_seen_previous_7_days}</td>
                  <td>{a.observed_ads}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
function publicUrl(value: string | null) {
  if (!value) return null;
  try {
    const u = new URL(value);
    return u.protocol === "https:" && !u.username && !u.password ? u : null;
  } catch {
    return null;
  }
}
export function AdCard({ ad: a }: { ad: PublicAd }) {
  const photo = demoPhoto(a.ad_copy?.replace("[DEMO_SEED] ", ""));
  const url = publicUrl(a.creative_url),
    link = publicUrl(a.landing_page_url);
  const [failed, setFailed] = useState(false);
  const image = url && /\.(?:jpe?g|webp|png|gif|avif)$/i.test(url.pathname) && !failed;
  return (
    <article className="panel11 ad12">
      <div className="spread12">
        <h2>{a.advertiser_name}</h2>
        <span className="tag">{pretty(a.platform)}</span>
      </div>
      <small>
        {a.brand_id ? "Brand · " + a.brand_id : "Brand unavailable"} ·{" "}
        {a.product_category || "Uncategorized"}
      </small>
      <div className="preview12">
        {photo && !failed ? (
          <img src={photo} alt="Illustrative demo creative" onError={() => setFailed(true)} />
        ) : image ? (
          <img
            src={url.href}
            alt={"Creative from " + a.advertiser_name}
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setFailed(true)}
          />
        ) : (
          <ImageIcon size={30} />
        )}
        {url ? (
          <a href={url.href} target="_blank" rel="noreferrer">
            Open creative <ExternalLink size={14} />
          </a>
        ) : photo && !failed ? (
          "Demo creative"
        ) : (
          "Preview unavailable"
        )}
      </div>
      <p>{a.ad_copy || "No ad copy supplied."}</p>
      {link ? (
        <a href={link.href} target="_blank" rel="noreferrer" className="text-link">
          {a.cta_text || "Visit landing page"} <ExternalLink size={15} />
        </a>
      ) : (
        a.cta_text && <b>{a.cta_text}</b>
      )}
      <footer>
        <div>
          First seen <b>{date(a.first_seen_at)}</b>
        </div>
        <div>
          Last seen <b>{date(a.last_seen_at)}</b>
        </div>
      </footer>
      <small>{photo ? "Demo Seed · simulated ad" : pretty(a.data_source_label)}</small>
    </article>
  );
}
export default function Ads() {
  const [search, find] = useState(""),
    [platform, select] = useState(""),
    [category, filter] = useState(""),
    [offset, page] = useState(0);
  const params = new URLSearchParams({
    search: search.trim(),
    platform,
    category,
    limit: "13",
    offset: String(offset),
    latest_first: "true",
  });
  const ads = useResource<PublicAd[]>("/ads?" + params);
  const filters = useResource<{ platforms: string[]; categories: string[] }>("/ads/filters");
  const chart = useResource<Activity[]>("/ads/competitor-comparison?limit=250");
  return (
    <div className="intel12">
      <Heading
        title="Advertisement Intelligence"
        subtitle="Public creatives and advertiser activity across platforms."
      />
      <Disclosure />
      <section className="panel11">
        <h2>Competitor activity</h2>
        <small>
          Ads first observed in each period · Up to 250 advertiser and platform pairs by total
          observations, independent of library filters
        </small>
        {chart.isPending ? (
          <Loading />
        ) : chart.isError ? (
          <Failure retry={chart.refetch} />
        ) : chart.data.length ? (
          <Comparison data={chart.data} />
        ) : (
          <Empty>No public observations to compare.</Empty>
        )}
      </section>
      <div className="spread12 library12">
        <h2>Ad library</h2>
        <SearchBox
          value={search}
          onChange={(s) => {
            find(s);
            page(0);
          }}
          placeholder="Search advertisers, brands or copy"
        />
        <select
          aria-label="Platform"
          value={platform}
          onChange={(e) => {
            select(e.target.value);
            page(0);
          }}
        >
          <option value="">All platforms</option>
          {filters.data?.platforms.map((p) => (
            <option value={p} key={p}>
              {pretty(p)}
            </option>
          ))}
        </select>
        <select
          aria-label="Product category"
          value={category}
          onChange={(e) => {
            filter(e.target.value);
            page(0);
          }}
        >
          <option value="">All categories</option>
          {filters.data?.categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </div>
      {filters.isError && <Failure retry={filters.refetch} message="Filter options unavailable." />}
      {ads.isPending ? (
        <Loading />
      ) : ads.isError ? (
        <Failure retry={ads.refetch} />
      ) : (
        <>
          {ads.data.length ? (
            <div className="cards12">
              {ads.data.slice(0, 12).map((a) => (
                <AdCard key={a.platform + ":" + a.ad_external_id} ad={a} />
              ))}
            </div>
          ) : (
            <Empty>No public ads found for this selection.</Empty>
          )}
          {(offset > 0 || ads.data.length > 12) && (
            <div className="spread12 pages12">
              <button
                className="btn outline-btn"
                disabled={!offset}
                onClick={() => page(offset - 12)}
              >
                Previous
              </button>
              Page {offset / 12 + 1}
              <button
                className="btn outline-btn"
                disabled={ads.data.length <= 12}
                onClick={() => page(offset + 12)}
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
