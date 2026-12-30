# Product TrustGate and campaign partners

## Local setup

Run these commands from the configured project root. The migration keeps
the requested revision ID `003_trustgate_agency` and follows
`004_intelligence`. Alembic uses the parent relationship for ordering.
Use full revision IDs or `head` because two revisions start with 003.
Screen support uses `008_trust_workspace` after `007_creator_network`.

```powershell
docker compose up -d --wait postgres redis
docker compose build backend frontend
docker compose run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose up -d --wait backend frontend
```

Use the [interactive API reference](http://127.0.0.1:8000/docs) to submit
requests. All API paths below are relative to `/api/v1`. Use the access
token issued by login for the appropriate role. Provision administrators
through the existing CLI. No product data ships with the application.

## Submit a product

A BRAND submits its own product with `POST /products`. An AGENCY must
supply a client `brand_id` and the exact `campaign_id` from an active
engagement. If a brand omits the campaign reference, the service generates
one. The reference is scoped to the brand. Each product represents one
opportunity within that campaign. A planner approval is a separate action.
An ADMIN submitting for a brand must specify an existing `brand_id`.

Supply `name`, `category` and `description`. Optional details include
`manufacturer`, `seller_info`, `website_url`, `purchase_url` and
`sample_available`. Send `specifications_json` as a flat object with
named values and `advertised_claims_json` as a list of distinct statements.

The `evidence_documents` array accepts up to eight documents, each at most
2 MiB decoded. Each item requires a `doc_type` and the file bytes encoded
as `content_base64`. Use BUSINESS_ID, PRODUCT_DOC, CERTIFICATION,
LAB_REPORT or SPEC_SHEET. Never place private documents in source control.
The service computes SHA-256 over the uploaded bytes, rejects duplicates
within the submission and encrypts the payload using the existing AES key
with its unique storage key as associated data. Keep that key backed up
securely. A hash identifies submitted content and cannot prove authenticity.

Use `product_photos` for up to four base64 JPEG or PNG files of at most
2 MiB each. The server checks the signature and size. It never renders
or executes the original bytes. The optional `image_url` is a separate
public HTTPS marketplace image. Independent internal reviewers can download private photos and
unpaid review attachments at `GET /trustgate/{product_id}/attachments/{attachment_id}`.
Downloads use a generic binary attachment. Use an isolated viewer.
Production deployments still need malware scanning and retention controls.

The local pre-check compares claim words and quantities with submitted
specifications and short UTF-8 spec sheets. The text reader accepts at most
1,000 lines of up to 1,000 characters each. PDFs, images and unsupported
files require manual inspection. Text overlap cannot establish truth.
Missing evidence, repeated review texts, mismatches and issue counts are
review cues. No external reputation lookup, certification validation or
physical testing is performed automatically.

## Human review and disclosure

1. An independent ADMIN or internally provisioned AGENCY officer opens `GET /trustgate` and `GET /trustgate/{product_id}`.
   The dossier includes all seven checks, document IDs, private notes,
   issue reports and supporting review links. Download original bytes with
   `GET /trustgate/{product_id}/evidence/{document_id}`. Treat uploaded
   files and external links as untrusted. Downloads are audited.
2. Use `PATCH /trustgate/{product_id}/checks/{check_type}` with `status`,
   `reviewer_notes` and `evidence_refs_json` containing document IDs.
   Verification requires relevant evidence belonging to that product.
   BRAND_IDENTITY requires a business ID. PRODUCT_DOCS requires product
   documentation or a spec sheet. CERTIFICATION and INDEPENDENT_TESTING
   require a certificate and lab report respectively. For CLAIM_EVIDENCE,
   include the exact supported statements in `verified_claims`. The cited
   documents must support every selected claim.
3. Use `POST /trustgate/{product_id}/decision` with `decision` and
   `reviewer_notes`. VERIFIED_WITH_LIMITATIONS also requires a future
   timezone-aware `review_due_at`, verified brand identity and product
   documentation, and no FAILED or IN_REVIEW checks. REJECTED removes
   eligibility. Changing a check reopens human review and withdraws the
   prior approval. Expiry is evaluated on reads, so no scheduled sweep
   is required. The stored approval dates remain available after expiry.
4. Public API readers can request `GET /products/{product_id}/trust-passport`.
   Open `http://127.0.0.1:5173/products/{product_id}/trust-passport`
   in the browser with the actual product UUID. The page presents the
   seven check results, evidence IDs, verified and unverified claims,
   limitations and dates. Public readers cannot download documents or
   see private reviewer comments. There is no aggregate trust score.

### Information requests and history

An independent reviewer posts `check_type` and a shareable `message` to
`/trustgate/{product_id}/requests`. This opens the check for review
and withdraws any current approval. The owner or active campaign partner
can respond once at `POST /products/{product_id}/supplements` with
`request_id`, `message` and optional `evidence_documents`. A reply leaves
the check in review. Inspect supplements manually. The initial comparison
of claims to specifications remains frozen.

The dossier's `history` is newest first. Requests and responses are
visible to authorized sellers. Private review notes and actor IDs are
restricted to independent reviewers. Reviewer check, decision and request writes accept the latest
history ID as the `latest` query parameter. A 409 means the record may
have changed. Reload before deciding. Historical audit entries predating
this migration contain only the originally recorded action metadata.

## Creator actions

| Method and path | Purpose |
| --- | --- |
| GET `/marketplace/opportunities` | Discover currently approved promotions as an INFLUENCER |
| POST `/marketplace/opportunities/{product_id}/apply` | Apply once for this opportunity |
| POST `/marketplace/opportunities/{product_id}/samples` | Request one available sample |
| GET `/marketplace/samples` | View shipments within the caller's scope |
| POST `/marketplace/samples/{shipment_id}/receive` | Confirm delivery as the assigned creator |
| POST `/marketplace/products/{product_id}/truth-reviews` | Submit one unpaid review after receipt |
| POST `/marketplace/products/{product_id}/issues` | Report a problem privately using `description` |
| GET `/products/{product_id}/truth-reviews` | Read public unpaid reviews separately |
| GET `/marketplace/paid-posts?product_id={product_id}` | See disclosed publications within campaign scope, limited to the creator's own posts for influencers |

Send `sample_shipment_id`, `matches_specs`, `works_as_claimed`,
`strengths`, `weaknesses`, `would_recommend` and optional
`supporting_evidence_urls` and `evidence_files` (up to four private base64
attachments of at most 2 MiB each). The public review displays the written feedback
and answers. Creator identifiers, shipment details, uploads and supporting URLs
stay private. Keep personal information out of public text. The API and
database require `is_paid_promotion` to be false. Submission marks the
sample TESTED. Truth reviews never create paid posts. Receipt, feedback
and issue reporting remain available when promotion eligibility lapses.

## Agency and brand actions

An agency proposes an engagement with `POST /agency/engagements` using
`brand_id`, `campaign_id`, `commission_rate_pct` and optional
`negotiation_notes`. Both parties can view their own records with
`GET /agency/engagements`. Only the named brand may PATCH
`/agency/engagements/{id}` to ACTIVE or CLOSED. Closure ends delegation.

For a specific engagement, append the following paths to
`/agency/engagements/{id}`.

| Method and suffix | Who and what |
| --- | --- |
| GET `/applications` | Both parties see applicants for active client opportunities |
| POST `/shortlist/{application_id}` | The authorized agency shortlists a creator |
| POST `/commissions` | The brand records a unique `reference` and `eligible_amount_inr` |
| POST `/disputes` | Either party appends a dated `description` |

Commission entries calculate the agreed percentage rounded to the nearest
paise using decimal half-up rounding. The entries track brand-reported
amounts. They do not transfer funds or establish that money was paid.

For sample coordination the brand or authorized agency uses
`PATCH /agency/samples/{shipment_id}` to move REQUESTED to APPROVED and
then SHIPPED. Include `tracking_number` when shipping and optional
`testing_instructions`. The creator alone confirms RECEIVED.
