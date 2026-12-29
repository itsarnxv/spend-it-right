import { Checkbox, Input, Select, Textarea } from "../../components/ui/Primitives";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { api } from "../../services/session";
import { Panel, pretty, Failure, Loading } from "../../components/ui";
import { Heading, useResource } from "../../components/ui/Intelligence";
import { platforms } from "../creator-network/Shared";
import { Chips, ErrorBox, Journey, money, type Campaign } from "./Shared";

type Product = { product_id: string; name: string; status: string };
export default function Studio() {
  const [offset, page] = useState(0),
    [product, select] = useState("");
  const products = useResource<Product[]>("/trustgate?limit=51&offset=" + offset, true, 30000);
  const campaigns = useResource<Campaign[]>("/campaigns");
  const [topics, setTopics] = useState<string[]>([]),
    [avoid, setAvoid] = useState<string[]>([]),
    [locations, setLocations] = useState<string[]>([]);
  const [budget, setBudget] = useState(""),
    [error, warn] = useState("");
  const [start, setStart] = useState(""),
    [end, setEnd] = useState("");
  const go = useNavigate();
  const active = products.data?.find(
    (p) => p.product_id === product && p.status === "VERIFIED_WITH_LIMITATIONS",
  );
  const save = useMutation({
    mutationFn: (data: unknown) => api<Campaign>("/campaigns", "POST", data),
    onSuccess: (c) => go("/campaigns/" + c.id + "/planner"),
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    warn("");
    if (!active || products.isError) return warn("Choose a currently verified product.");
    const f = new FormData(e.currentTarget);
    if (!topics.length || !f.getAll("platform").length)
      return warn("Choose at least one topic and one platform.");
    save.mutate({
      product_id: active.product_id,
      name: f.get("name"),
      brief: f.get("brief"),
      objective: f.get("objective"),
      target_audience_json: { description: f.get("audience") },
      topics_json: topics,
      things_to_avoid_json: avoid,
      target_locations_json: locations,
      budget_inr: Number(budget),
      pricing_mode: f.get("pricing"),
      platforms_json: f.getAll("platform"),
      start_date: start,
      end_date: end,
      target_creators: Number(f.get("target")),
    });
  }
  return (
    <div className="tg14 camp15">
      <Heading
        title="Campaign Studio"
        subtitle="Define the brief and budget before matching creators."
      />
      <Journey
        stage={active ? 2 : product ? 1 : 0}
        blocker={
          products.isSuccess && !active
            ? "Creator selection is locked until you select a TrustGate-verified product."
            : undefined
        }
      />
      <form className="bento-row studio-fields" onSubmit={submit}>
        <Panel title="Campaign brief">
          <fieldset disabled={save.isPending} className="stack14">
            <div className="pair14">
              <label>
                Campaign name
                <Input name="name" required maxLength={150} pattern=".*\S.*" />
              </label>
              <label>
                Marketing objective
                <Select name="objective">
                  <option value="MAXIMIZE_PERFORMANCE">Maximize expected views</option>
                  <option value="BRIEF_ALIGNED">Prioritize brief alignment</option>
                </Select>
              </label>
            </div>
            {products.isError ? (
              <Failure retry={products.refetch} />
            ) : products.isPending ? (
              <Loading />
            ) : (
              <>
                <label>
                  Verified product
                  <Select required value={product} onChange={(e) => select(e.target.value)}>
                    <option value="">Choose a verified product</option>
                    {products.data.slice(0, 50).map((p) => (
                      <option
                        key={p.product_id}
                        value={p.product_id}
                        disabled={p.status !== "VERIFIED_WITH_LIMITATIONS"}
                      >
                        {p.name} · {pretty(p.status)}
                      </option>
                    ))}
                  </Select>
                </label>
                {(offset > 0 || products.data.length > 50) && (
                  <div className="actions14">
                    {[-50, 50].map((n) => (
                      <button
                        type="button"
                        className="link14"
                        key={n}
                        disabled={n < 0 ? !offset : products.data.length <= 50}
                        onClick={() => {
                          page(offset + n);
                          select("");
                        }}
                      >
                        {n < 0 ? "Previous products" : "More products"}
                      </button>
                    ))}
                  </div>
                )}
              </>
            )}
            <div className="spread12">
              <span className="sub">
                {active
                  ? "Verified with limitations"
                  : "Only currently approved products can be promoted."}
              </span>
              <Link to="/trustgate/review" className="link14">
                <ShieldCheck size={16} />
                Open TrustGate
              </Link>
            </div>
            <label>
              Creative brief
              <Textarea
                required
                name="brief"
                maxLength={4000}
                placeholder="What should creators communicate?"
              />
            </label>
            <label>
              Target audience
              <Input name="audience" required maxLength={150} />
            </label>
            <div className="pair14">
              <Chips label="Topics" values={topics} set={setTopics} max={30} />
              <Chips label="Things to avoid" values={avoid} set={setAvoid} />
            </div>
          </fieldset>
        </Panel>
        <Panel title="Distribution & budget">
          <fieldset disabled={save.isPending} className="stack14">
            <fieldset>
              <legend>Platforms</legend>
              <div className="actions14">
                {Object.entries(platforms).map(([key, name]) => (
                  <label className="check" key={key}>
                    <Checkbox value={key} name="platform" />
                    {name}
                  </label>
                ))}
              </div>
            </fieldset>
            <Chips label="Target locations" values={locations} set={setLocations} />
            <div className="pair14">
              <label>
                Budget (INR)
                <Input
                  required
                  type="number"
                  min="1"
                  max={1e12}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
              <label>
                Pricing mode
                <Select name="pricing">
                  <option value="COMPETITION_RATE_CARD">Standard Rate Card</option>
                  <option value="MARKETPLACE_CUSTOM">Marketplace Custom</option>
                </Select>
              </label>
              <label>
                Start date (UTC)
                <Input
                  type="date"
                  required
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                />
              </label>
              <label>
                End date (UTC)
                <Input
                  type="date"
                  required
                  min={start}
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                />
              </label>
              <label>
                Target creators (minimum)
                <Input name="target" type="number" defaultValue={4} min={4} max={500} required />
              </label>
              <div className="note14">
                {end && start && end >= start
                  ? 1 + (Date.parse(end) - Date.parse(start)) / 86400000 + " days"
                  : "Choose dates"}{" "}
                · {budget ? money(budget) : "Budget pending"}
              </div>
            </div>
            {error && <p role="alert">{error}</p>}
            <ErrorBox error={save.error} />
            <button className="btn primary" disabled={!active || products.isError}>
              Create draft & open planner
              <ArrowRight size={16} />
            </button>
          </fieldset>
        </Panel>
      </form>
      <div className="bento-row">
        <Panel title="Your campaigns">
          <div className="bento-list">
            {campaigns.isError ? (
              <Failure retry={campaigns.refetch} />
            ) : campaigns.isPending ? (
              <Loading />
            ) : !campaigns.data.length ? (
              <p className="sub">Saved drafts and live campaigns will appear here.</p>
            ) : (
              campaigns.data.map((c) => (
                <Link
                  key={c.id}
                  className="line-item"
                  to={
                    "/campaigns/" +
                    c.id +
                    (c.status === "COMPLETED" &&
                    !(import.meta.env.VITE_DEMO_MODE === "true" && !c.activated_at)
                      ? "/report"
                      : c.status === "ACTIVE"
                        ? "/monitor"
                        : "/planner")
                  }
                >
                  <b>{c.name}</b>
                  <span className="tag">{pretty(c.status)}</span>
                </Link>
              ))
            )}
          </div>
        </Panel>
        <Panel title="Before launch">
          <p>
            {import.meta.env.VITE_DEMO_MODE === "true"
              ? "Demo forecasts use synthetic creator histories. Brand approval locks the rehearsal plan without activating spend."
              : "Matching uses consented applicants and validated live forecasts. Only the owning brand can approve and activate a campaign."}
          </p>
          <p className="note14">
            The product needs an HTTPS purchase link or website for conversion tracking.
          </p>
        </Panel>
      </div>
    </div>
  );
}
