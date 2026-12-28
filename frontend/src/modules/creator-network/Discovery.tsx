import { formatPercent, formatINR } from "../../services/format";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ArrowUpDown, Columns2, SlidersHorizontal, Search } from "lucide-react";
import { Empty, Heading, useResource } from "../../components/ui/Intelligence";
import { Loading, Failure, pretty } from "../../components/ui";
import { Drawer, Photo, creatorName, fmt, rate, platforms } from "./Shared";

export type Creator = {
  id: string;
  name: string | null;
  photo_url: string | null;
  niche: string | null;
  location: string | null;
  languages: string[];
  platforms: string[] | null;
  followers: number | null;
  avg_views: number | null;
  engagement_rate?: number | null;
  consistency: string | null;
  audience_fit: string | null;
  availability: string | null;
  rate_inr: number | null;
  passport_access: boolean;
};
const selects: Record<string, Record<string, string>> = {
  platform: platforms,
  follower_tier: {
    NANO: "Under 10K",
    MICRO: "10K – 49,999",
    MID: "50K – 249,999",
    MACRO: "250K – 999,999",
    MEGA: "1M+",
  },
  pricing_tier: {
    UNDER_12000: "Under " + formatINR(12000),
    "12000_39999": formatINR(12000) + " – " + formatINR(39999),
    "40000_119999": formatINR(40000) + " – " + formatINR(119999),
    "120000_PLUS": formatINR(120000) + "+",
  },
  consistency: { CONSISTENT: "Consistent", GROWING: "Growing", VOLATILE: "Volatile" },
};
const labels: Record<string, string> = {
  niche: "Niche",
  platform: "Platform",
  follower_tier: "Follower tier",
  min_engagement: "Min engagement (%)",
  location: "Location",
  language: "Language code",
  min_avg_views: "Min average views",
  pricing_tier: "Pricing tier",
  consistency: "Consistency",
  audience_fit: "Audience fit",
};
function metrics(c: Creator) {
  return {
    Followers: fmt(c.followers),
    "Avg views": fmt(c.avg_views),
    Engagement: c.engagement_rate != null ? formatPercent(c.engagement_rate / 100, 2, 2) : "—",
    "Per post": rate(c.rate_inr),
    Consistency: c.consistency ? pretty(c.consistency) : "—",
    Platforms: c.platforms?.map((p) => platforms[p]).join(", ") || "—",
    "Audience fit": c.audience_fit || "—",
    Languages: c.languages.join(", ") || "—",
    Availability: c.availability || "—",
  };
}
function Compare({ rows }: { rows: Creator[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Creator</th>
            {rows.map((c) => (
              <th key={c.id}>{creatorName(c.id, c.name)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.keys(metrics(rows[0])).map((key) => (
            <tr key={key}>
              <th>{key}</th>
              {rows.map((c) => (
                <td key={c.id}>{metrics(c)[key as keyof ReturnType<typeof metrics>]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export default function Discovery() {
  const [filters, set] = useState(""),
    [offset, page] = useState(0),
    [sort, order] = useState("name"),
    [direction, reverse] = useState("asc"),
    [chosen, select] = useState<string[]>([]),
    [open, show] = useState(false);
  function apply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [k, v] of new FormData(e.currentTarget)) {
      const s = String(v).trim();
      if (s) params.set(k, s);
    }
    set(params.toString());
    page(0);
    select([]);
  }
  const params = new URLSearchParams(filters);
  params.set("sort", sort);
  params.set("direction", direction);
  params.set("limit", "13");
  params.set("offset", String(offset));
  const q = useResource<Creator[]>("/creators?" + params, true, 30000);
  const rows = q.data?.slice(0, 12) ?? [],
    selected = rows.filter((c) => chosen.includes(c.id));
  return (
    <div className="intel12 network13">
      <Heading
        title="Creator Discovery"
        subtitle="Find public profiles and compare up to three creators on this page."
      >
        <button
          className="btn primary"
          disabled={selected.length < 2 || q.isError}
          onClick={() => show(true)}
        >
          <Columns2 size={17} />
          Compare ({selected.length})
        </button>
      </Heading>
      <form
        className="panel11 filter13"
        onSubmit={apply}
        onReset={() => {
          set("");
          select([]);
          page(0);
        }}
      >
        <div className="actions13">
          <label className="find12">
            <Search size={18} />
            <input
              name="q"
              aria-label="Search creators"
              placeholder="Search names, bios or niches"
              maxLength={120}
              type="search"
            />
          </label>
          <button className="btn primary">
            <SlidersHorizontal size={15} />
            Apply filters
          </button>
          <button type="reset" className="clear12">
            Clear
          </button>
        </div>
        <div className="facets13">
          {Object.entries(labels).map(([key, label]) => (
            <label key={key}>
              {label}
              {selects[key] ? (
                <select name={key}>
                  <option value="">All</option>
                  {Object.entries(selects[key]).map(([v, text]) => (
                    <option key={v} value={v}>
                      {text}
                    </option>
                  ))}
                </select>
              ) : key.startsWith("min_") ? (
                <input
                  type="number"
                  name={key}
                  min={0}
                  step={key === "min_engagement" ? "any" : 1}
                  placeholder="Any"
                />
              ) : (
                <input
                  name={key}
                  maxLength={120}
                  placeholder={
                    key === "language"
                      ? "e.g. hi"
                      : key === "audience_fit"
                        ? "Creator description"
                        : "Any"
                  }
                />
              )}
            </label>
          ))}
        </div>
        <small>
          Followers use the largest linked account. Views and consistency use public YouTube videos.
          Engagement requires analytics consent. Audience fit is creator-declared.
        </small>
        <details className="values12">
          <summary>How performance filters work</summary>
          <p>
            Growing means the latest five videos averaged at least 20% more views than the five
            before them, with a positive prior average. Otherwise, a profile with five or more
            videos is consistent when its view standard deviation is at most half its average, and
            volatile above that threshold.
          </p>
          <p>
            Engagement divides total likes and comments by total views on authorized YouTube videos
            with all three counts and positive views. Missing values appear as a dash.
          </p>
        </details>
      </form>
      <div className="spread12 results13">
        <h2>Creator results</h2>
        <div className="actions13">
          <select
            aria-label="Sort by"
            value={sort}
            onChange={(e) => {
              order(e.target.value);
              page(0);
              select([]);
            }}
          >
            {Object.entries({
              name: "Name",
              followers: "Followers",
              avg_views: "Average views",
              engagement_rate: "Engagement",
              rate_inr: "Rate per post",
            }).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <button
            className="btn outline-btn"
            onClick={() => {
              reverse(direction === "asc" ? "desc" : "asc");
              page(0);
              select([]);
            }}
          >
            <ArrowUpDown size={16} />
            {direction === "asc" ? "Ascending" : "Descending"}
          </button>
        </div>
      </div>
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <Failure retry={q.refetch} />
      ) : (
        <>
          {!rows.length ? (
            <div className="panel11">
              <Empty>
                {filters
                  ? "No public profiles match these filters."
                  : "No public creator profiles yet."}
              </Empty>
            </div>
          ) : (
            <div className="cards13">
              {rows.map((c) => {
                const path = "/creators/" + c.id,
                  checked = chosen.includes(c.id);
                return (
                  <article key={c.id} className="panel11 person13">
                    <div className="identity13">
                      <Photo url={c.photo_url} />
                      <div>
                        <h2>
                          <Link to={path}>{creatorName(c.id, c.name)}</Link>
                        </h2>
                        <small>
                          {[c.niche, c.location].filter(Boolean).join(" · ") || "Creator"}
                        </small>
                      </div>
                    </div>
                    <div className="actions13">
                      {c.platforms?.map((p) => (
                        <span key={p} className="tag">
                          {platforms[p]}
                        </span>
                      ))}
                      {c.consistency && <span className="state12">{pretty(c.consistency)}</span>}
                    </div>
                    <dl>
                      {Object.entries(metrics(c))
                        .slice(0, 4)
                        .map(([k, v]) => (
                          <div key={k}>
                            <dt>{k}</dt>
                            <dd>{v}</dd>
                          </div>
                        ))}
                    </dl>
                    <label className="check12">
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={!checked && chosen.length >= 3}
                        onChange={() =>
                          select(checked ? chosen.filter((x) => x !== c.id) : [...chosen, c.id])
                        }
                      />
                      Compare
                    </label>
                    <div className="actions13">
                      <Link className="btn outline-btn" to={path}>
                        Profile
                      </Link>
                      <Link
                        className="clear12"
                        to={path + (c.passport_access ? "/passport" : "#access")}
                      >
                        {c.passport_access ? "Data Passport" : "Request passport access"}
                      </Link>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
          {(offset > 0 || rows.length === 12) && (
            <div className="spread12 pages12">
              {[-1, 1].map((d) => (
                <button
                  key={d}
                  className="btn outline-btn"
                  disabled={d < 0 ? !offset : q.data.length <= 12}
                  onClick={() => {
                    page(offset + 12 * d);
                    select([]);
                  }}
                >
                  {d < 0 ? "Previous" : "Next"}
                </button>
              ))}
            </div>
          )}
          {open && selected.length >= 2 && (
            <Drawer title="Creator comparison" close={() => show(false)}>
              <Compare rows={selected} />
            </Drawer>
          )}
        </>
      )}
    </div>
  );
}
