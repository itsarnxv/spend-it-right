import DemoProduct, { demoPhoto } from "../../components/DemoProduct";
import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, ArrowLeft, Plus, X, LockKeyhole, PackageCheck } from "lucide-react";
import { api, useAuth } from "../../services/session";
import { Heading, useResource } from "../../components/ui/Intelligence";
import { Loading, Failure, Panel } from "../../components/ui";
import { Steps, Files, Problem, documents, encode, types, type Upload } from "./Shared";

type Client = { id: string; brand_id: string; campaign_id: string; status: string };
const labels = ["Product details", "Specs & claims", "Evidence", "Confirm"];
function Reply({ id, request }: { id: string; request: string }) {
  const q = useResource<{
    name: string;
    history: { id: string; action: string; details: { message: string } }[];
  }>("/trustgate/" + encodeURIComponent(id));
  const [files, set] = useState<Upload[]>([]);
  const go = useNavigate();
  const mutation = useMutation({
    mutationFn: async (message: string) =>
      api("/products/" + encodeURIComponent(id) + "/supplements", "POST", {
        request_id: request,
        message,
        evidence_documents: await documents(files),
      }),
    onSuccess: () => go("/trustgate/review?product=" + encodeURIComponent(id)),
  });
  if (q.isPending) return <Loading />;
  if (q.isError) return <Failure retry={q.refetch} />;
  const entry = q.data.history.find(
    (e) => e.id === request && e.action === "information.requested",
  );
  return (
    <div className="tg14">
      <Heading title="Supply requested information" subtitle={q.data.name} />
      <Panel title="Reviewer request">
        {entry ? (
          <form
            className="stack14"
            onSubmit={(e) => {
              e.preventDefault();
              mutation.mutate(String(new FormData(e.currentTarget).get("reply")));
            }}
          >
            <p>{entry.details.message}</p>
            <label>
              Response
              <textarea required name="reply" maxLength={4000} />
            </label>
            <Files mode="documents" items={files} set={set} />
            <Problem error={mutation.error} />
            <button disabled={mutation.isPending} className="btn primary">
              Send response
            </button>
          </form>
        ) : (
          <p>Request unavailable.</p>
        )}
      </Panel>
    </div>
  );
}

export default function Submission() {
  const [params] = useSearchParams();
  const product = params.get("product"),
    request = params.get("request");
  return product && request ? <Reply id={product} request={request} /> : <ProductForm />;
}
function ProductForm() {
  const role = useAuth().user!.role,
    go = useNavigate();
  const clients = useResource<Client[]>("/agency/engagements", role === "AGENCY");
  const submissions = useResource<{ product_id: string; name: string }[]>(
    "/trustgate",
    import.meta.env.VITE_DEMO_MODE === "true",
  );
  const examples = submissions.data?.filter((item) => demoPhoto(item.name));
  const active = clients.data?.filter((c) => c.status === "ACTIVE") ?? [];
  const [step, move] = useState(0),
    [error, warn] = useState("");
  const [values, update] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<Upload[]>([]),
    [files, setFiles] = useState<Upload[]>([]);
  const [specs, setSpecs] = useState<string[][]>([]),
    [claims, setClaims] = useState<string[]>([]);
  const [sample, toggle] = useState(false);
  const client = active.find((c) => c.id === values.engagement);
  const save = useMutation({
    mutationFn: async () => {
      const core = Object.fromEntries(
        Object.entries(values)
          .map(([k, v]) => [k, v.trim()])
          .filter(([k, v]) => k !== "engagement" && v),
      );
      return api<{ id: string }>("/products", "POST", {
        ...core,
        ...(client ? { brand_id: client.brand_id, campaign_id: client.campaign_id } : {}),
        sample_available: sample,
        specifications_json: Object.fromEntries(specs.map((pair) => pair.map((v) => v.trim()))),
        advertised_claims_json: claims.map((c) => c.trim()),
        product_photos: await Promise.all(photos.map(encode)),
        evidence_documents: await documents(files),
      });
    },
    onSuccess: (r) => go("/trustgate/review?product=" + r.id),
  });
  function field(name: string, label: string, required = false, kind = "text", limit = 150) {
    const props = {
      name,
      required,
      value: values[name] ?? "",
      maxLength: limit,
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        update({ ...values, [name]: e.target.value }),
    };
    return (
      <label>
        {label}
        {required ? " *" : ""}
        {kind === "area" ? (
          <textarea {...props} />
        ) : (
          <input
            type={kind}
            {...props}
            pattern={
              kind === "url"
                ? name === "image_url"
                  ? "https://.+"
                  : "https?://.+"
                : required
                  ? ".*\\S.*"
                  : undefined
            }
          />
        )}
      </label>
    );
  }
  function change(n: number) {
    warn("");
    move(n);
    window.scrollTo(0, 0);
  }
  function next(e: FormEvent) {
    e.preventDefault();
    if (!step) {
      if (role === "AGENCY" && !client) return warn("Select an active campaign agreement.");
      if (
        role === "ADMIN" &&
        !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(values.brand_id?.trim())
      )
        return warn("Enter the owning brand’s UUID.");
      if (!values.description?.trim()) return warn("Describe the product.");
    }
    if (step === 1) {
      const keys = specs.map(([k]) => k.trim().toLowerCase());
      if ([...specs.flat(), ...claims].some((s) => !s.trim()))
        return warn("Complete the blank entries or remove them.");
      if (
        new Set(keys).size !== keys.length ||
        new Set(claims.map((c) => c.trim().toLowerCase())).size !== claims.length
      )
        return warn("Each specification and claim must be unique.");
    }
    if (step < 3) change(step + 1);
    else save.mutate();
  }
  return (
    <div className="tg14">
      <Heading
        title="Submit a product"
        subtitle="Prepare a product record for human verification."
      />
      <Steps labels={labels} index={step} />
      <form className="bento-rows" onSubmit={next}>
        <Panel title={labels[step]}>
          <fieldset className="stack14" disabled={save.isPending} key={step}>
            {step === 0 && (
              <>
                <p className="sub">Fields marked * are required.</p>
                <DemoProduct name={values.name} />
                {role === "ADMIN" && field("brand_id", "Owning brand ID", true)}
                {role === "AGENCY" &&
                  (clients.isError ? (
                    <Failure retry={clients.refetch} />
                  ) : (
                    <label>
                      Authorized campaign *
                      <select
                        required
                        value={values.engagement ?? ""}
                        onChange={(e) => update({ ...values, engagement: e.target.value })}
                      >
                        <option value="">
                          {clients.isPending
                            ? "Loading…"
                            : active.length
                              ? "Choose a client campaign"
                              : "No active client agreements"}
                        </option>
                        {active.map((c) => (
                          <option value={c.id} key={c.id}>
                            {c.campaign_id} · {c.brand_id}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                <div className="pair14">
                  {field("name", "Product name", true)}
                  {field("category", "Category", true)}
                </div>
                {field("description", "Product description", true, "area", 4000)}
                <div className="pair14">
                  {field("manufacturer", "Manufacturer")}
                  {field("seller_info", "Seller details", false, "text", 4000)}
                </div>
                <div className="pair14">
                  {field("website_url", "Website", false, "url", 2083)}
                  {field("purchase_url", "Purchase link", false, "url", 2083)}
                </div>
                {field("image_url", "Public marketplace image (HTTPS)", false, "url", 2083)}
                <Files mode="photos" items={photos} set={setPhotos} />
                <label className="check">
                  <input
                    type="checkbox"
                    checked={sample}
                    onChange={(e) => toggle(e.target.checked)}
                  />
                  Samples available for independent creator testing
                </label>
              </>
            )}
            {step === 1 && (
              <>
                <p className="sub">
                  Enter one measurable property per row. Include units where applicable.
                </p>
                {specs.map((pair, i) => (
                  <div className="row14" key={i}>
                    {pair.map((value, j) => (
                      <label key={j}>
                        {j ? "Value and unit" : "Specification"}
                        <input
                          required
                          maxLength={j ? 500 : 150}
                          value={value}
                          onChange={(e) =>
                            setSpecs(
                              specs.map((p, n) =>
                                i === n ? p.map((v, m) => (m === j ? e.target.value : v)) : p,
                              ),
                            )
                          }
                        />
                      </label>
                    ))}
                    <button
                      type="button"
                      aria-label="Remove specification"
                      onClick={() => setSpecs(specs.filter((_, n) => n !== i))}
                    >
                      <X size={18} />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  className="btn outline-btn"
                  disabled={specs.length >= 100}
                  onClick={() => setSpecs([...specs, ["", ""]])}
                >
                  <Plus size={16} />
                  Add specification
                </button>
                <h3>Advertising claims</h3>
                <p className="sub">List each claim exactly as it will appear in advertising.</p>
                {claims.map((c, i) => (
                  <div className="row14" key={i}>
                    <label>
                      Claim {i + 1}
                      <input
                        required
                        maxLength={500}
                        value={c}
                        onChange={(e) =>
                          setClaims(claims.map((v, n) => (n === i ? e.target.value : v)))
                        }
                      />
                    </label>
                    <button
                      type="button"
                      aria-label="Remove claim"
                      onClick={() => setClaims(claims.filter((_, n) => i !== n))}
                    >
                      <X size={18} />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  className="btn outline-btn"
                  disabled={claims.length >= 50}
                  onClick={() => setClaims([...claims, ""])}
                >
                  <Plus size={16} />
                  Add claim
                </button>
              </>
            )}
            {step === 2 && (
              <>
                <p>
                  Approval requires business ID and product documentation or a specification sheet.
                  Attach certifications and lab reports for any relevant claims.
                </p>
                <Files mode="documents" items={files} set={setFiles} />
                <p className="sub">
                  Text specification sheets support automated comparison. A reviewer must read scans
                  and PDFs.
                </p>
              </>
            )}
            {step === 3 && (
              <>
                <h3>
                  {values.name} · {values.category}
                </h3>
                <p>{values.description}</p>
                {[
                  values.manufacturer,
                  values.seller_info,
                  values.website_url,
                  values.purchase_url,
                  values.image_url,
                  values.brand_id,
                  client?.campaign_id,
                ]
                  .filter(Boolean)
                  .map((v, i) => (
                    <p key={i}>{v}</p>
                  ))}
                {specs.map(([k, v]) => (
                  <div className="line-item" key={k}>
                    <b>{k}</b>
                    {v}
                  </div>
                ))}
                {claims.map((c, i) => (
                  <p key={c}>
                    Claim {i + 1} · {c}
                  </p>
                ))}
                <p>{sample ? "Samples available" : "No samples offered"}</p>
                {[...photos, ...files].map((f, i) => (
                  <p key={i}>
                    {i < photos.length ? "Photo" : types[f.kind]} · {f.file.name}
                  </p>
                ))}
                <label className="check">
                  <input type="checkbox" required />
                  I’m authorized to submit these materials for review.
                </label>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <Problem error={save.error} />
            <div className="actions14">
              {step > 0 && (
                <button type="button" className="btn outline-btn" onClick={() => change(step - 1)}>
                  <ArrowLeft size={16} />
                  Back
                </button>
              )}
              <button className="btn primary" disabled={role === "AGENCY" && !client}>
                {step < 3 ? "Continue" : save.isPending ? "Submitting…" : "Submit for review"}
                <ArrowRight size={16} />
              </button>
            </div>
          </fieldset>
        </Panel>
        <aside className="stack14">
          <Panel title="Submission summary">
            <div className="summary-strip">
              <div className="summary14">
                <PackageCheck />
                <b>{values.name || "New product"}</b>
                <span>{values.category || "Category pending"}</span>
              </div>
              <div className="spec-cells">
                {Object.entries({
                  Photos: photos,
                  Specifications: specs,
                  Claims: claims,
                  Documents: files,
                }).map(([label, a]) => (
                  <div className="line-item" key={label}>
                    {label}
                    <b>{a.length}</b>
                  </div>
                ))}
              </div>
              <p className="note14">
                <LockKeyhole size={17} />
                Uploaded photos and documents are private to reviewers. The public passport shows
                claims and cited reference IDs.
              </p>
            </div>
            <Link to="/trustgate/review" className="text-link">
              View submissions
            </Link>
          </Panel>
          {examples?.length ? (
            <Panel title="Demo submissions">
              <div className="grid grid-cols-2 gap-3">
                {examples.map(({ product_id, name }) => (
                  <Link
                    key={product_id}
                    to={"/trustgate/review?product=" + encodeURIComponent(product_id)}
                    className="min-w-0 text-xs font-bold hover:underline"
                  >
                    <img
                      className="mb-2 aspect-video w-full border-2 border-black object-cover"
                      src={demoPhoto(name)}
                      alt=""
                      onError={(event) => (event.currentTarget.hidden = true)}
                    />
                    {name}
                  </Link>
                ))}
              </div>
              <small>Illustrative photos only. Open a product to review its checks.</small>
            </Panel>
          ) : null}
        </aside>
      </form>
    </div>
  );
}
