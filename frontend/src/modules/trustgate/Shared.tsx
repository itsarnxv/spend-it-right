import { useState } from "react";
import { FileUp, X, Check, CircleDashed, AlertTriangle, Clock3 } from "lucide-react";
import { pretty } from "../../components/ui";
import { explanation, RequestError } from "../../services/session";

export const checks: Record<string, string> = {
  BRAND_IDENTITY: "Brand Identity",
  PRODUCT_DOCS: "Product Documentation",
  CLAIM_EVIDENCE: "Claim Verification",
  CERTIFICATION: "Certification Validation",
  REVIEW_PATTERN: "Review Analysis",
  PUBLIC_REPUTATION: "Reputation Check",
  INDEPENDENT_TESTING: "Independent Quality Testing",
};
export const types: Record<string, string> = {
  BUSINESS_ID: "Business ID",
  PRODUCT_DOC: "Product document",
  SPEC_SHEET: "Specification sheet",
  CERTIFICATION: "Certification",
  LAB_REPORT: "Lab report",
};
export function State({ value }: { value: string }) {
  const done = ["VERIFIED", "VERIFIED_WITH_LIMITATIONS", "TESTED"].includes(value);
  const bad = ["FAILED", "EXPIRED", "REJECTED", "UNVERIFIED"].includes(value);
  const pending = ["IN_REVIEW", "HUMAN_REVIEW", "AI_PRECHECKED"].includes(value);
  const Icon = done ? Check : bad ? AlertTriangle : pending ? Clock3 : CircleDashed;
  return (
    <span className={"state14 " + (done ? "done" : bad ? "bad" : pending ? "pending" : "")}>
      <Icon size={14} />
      {value === "AI_PRECHECKED" ? "AI pre-check complete" : pretty(value)}
    </span>
  );
}
export function Steps({ labels, index }: { labels: string[]; index: number }) {
  return (
    <ol className="steps14">
      {labels.map((label, i) => (
        <li
          key={label}
          aria-current={i === index ? "step" : undefined}
          className={i < index ? "past" : ""}
        >
          <span>{i < index ? <Check size={15} /> : i + 1}</span>
          {label}
        </li>
      ))}
    </ol>
  );
}
export type Upload = { file: File; kind: string };
export function encode({ file }: Upload): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("File unreadable"));
    reader.readAsDataURL(file);
  });
}
export function documents(files: Upload[]) {
  return Promise.all(
    files.map(async (f) => ({ doc_type: f.kind, content_base64: await encode(f) })),
  );
}
export function Files({
  items,
  set,
  mode,
}: {
  items: Upload[];
  set: (x: Upload[]) => void;
  mode: "photos" | "documents" | "review";
}) {
  const [error, show] = useState("");
  const [kind, choose] = useState("BUSINESS_ID");
  const docs = mode === "documents",
    photo = mode === "photos",
    max = docs ? 8 : 4;
  return (
    <div className="files14">
      {docs && (
        <label>
          Document type
          <select value={kind} onChange={(e) => choose(e.target.value)}>
            {Object.entries(types).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="upload14">
        <FileUp size={22} />
        <b>{docs ? "Attach documents" : photo ? "Add product photos" : "Upload review evidence"}</b>
        <small>
          {photo ? "JPEG or PNG" : "PDF, text, JPEG or PNG"} · Up to {max} files, 2 MiB each
        </small>
        <input
          type="file"
          multiple
          accept={photo ? "image/png,image/jpeg" : ".pdf,.txt,.jpg,.jpeg,.png"}
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = "";
            const all = [...items, ...files.map((file) => ({ file, kind }))];
            if (all.length > max) return show("Choose up to " + max + " files.");
            if (files.some((f) => !f.size || f.size > 2097152))
              return show("Choose non-empty files up to 2 MiB each.");
            if (photo && files.some((f) => !["image/png", "image/jpeg"].includes(f.type)))
              return show("Choose PNG or JPEG images.");
            if (
              new Set(all.map(({ file: f }) => f.name + ":" + f.size + ":" + f.lastModified)).size <
              all.length
            )
              return show("A file is already attached.");
            show("");
            set(all);
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      {items.map(({ file, kind }, i) => (
        <div className="line-item" key={i}>
          <span>
            {docs && types[kind] + " · "}
            {file.name}
          </span>
          <button
            type="button"
            aria-label={"Remove " + file.name}
            onClick={() => {
              set(items.filter((_, n) => n !== i));
              show("");
            }}
          >
            <X size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
export function Problem({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert">
      {error instanceof RequestError && error.status === 422
        ? "Check your entries and remove any duplicate files."
        : error instanceof RequestError && error.status === 409
          ? "This action is unavailable in the current status. Refresh and check the latest record."
          : explanation(error)}
    </p>
  );
}
