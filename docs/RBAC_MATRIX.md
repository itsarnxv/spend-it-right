# Spend It Right screen permissions

| # | Screen | Route | BRAND | INFLUENCER | AGENCY | ADMIN | Scoping / Notes |
|---|---|---|---|---|---|---|---|
| 01 | Landing Page | `/` | Allow | Allow | Allow | Deny | Public entry page |
| 02 | Registration & Login | `/login`, `/register` | Allow | Allow | Allow | Login Only | Public Admin registration strictly forbidden (403) |
| 03 | Account Type Selection | `/onboarding/role` | Allow | Allow | Allow | Deny | Brand / Influencer / Agency only |
| 04 | Profile Setup & Onboarding | `/onboarding/profile` | Allow | Allow | Allow | Allow | Role-specific onboarding form |
| 05 | Main Overview Dashboard | `/dashboard` | Allow | Allow (Own) | Allow | Allow | Influencer sees personal metrics & opportunities only |
| 06 | Intelligence Center | `/intelligence` | Allow | Allow | Allow | Allow | Autonomous sync status & data feed |
| 07 | Trend Explorer | `/trends` | Allow | Allow | Allow | Allow | Trend Scout 4-week forecasts |
| 08 | Advertisement Intelligence | `/ad-intelligence` | Allow | Deny | Allow | Allow | Public ad library only (no fabricated private spend) |
| 09 | Marketing Knowledge Graph | `/knowledge-graph` | Allow | Deny | Allow | Allow | Interactive entity relationship graph |
| 10 | Creator Discovery | `/creators` | Allow | Deny | Allow | Allow | Multi-facet creator search & filter |
| 11 | Creator Profile | `/creators/:id` | Allow | Allow | Allow | Allow | Public profile & Creator Time Machine |
| 12 | Connect Social Accounts | `/connect-accounts` | Allow | Allow | Allow | Deny | OAuth connection cards & revoke controls |
| 13 | Creator Data Passport | `/creators/:id/passport` | Allow (Consented) | Allow (Own) | Allow (Consented) | Allow | Private analytics hidden without active creator consent |
| 14 | Creator Marketplace | `/marketplace` | Deny | Allow | Allow | Allow | Lists TrustGate-verified product campaigns only |
| 15 | Product Submission | `/products/submit` | Allow | Deny | Allow | Allow | Submit product specs, claims, docs & sample info |
| 16 | Product Verification Center | `/trustgate/review` | Read-Only (Own) | Deny | Read-Only (Clients) | Full Review | ONLY Admin can approve/reject TrustGate checks |
| 17 | Product Trust Passport | `/products/:id/trust-passport` | Allow | Allow | Allow | Allow | Itemized checks & limitations (no single composite score) |
| 18 | Product & Creator Testing | `/product-testing` | Allow | Allow | Allow | Allow | Sample tracking & Creator Truth Reviews (non-paid) |
| 19 | Campaign Studio | `/campaigns/new` | Allow | Deny | Allow | Allow | Requires TrustGate-verified product |
| 20 | AI Matching & Spending Planner | `/campaigns/:id/planner` | Allow | Deny | Allow | Allow | OR-Tools ILP planner + mandatory human approval gate |
| 21 | Campaign Execution & Monitoring | `/campaigns/:id/monitor` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own deliverables/links |
| 22 | Campaign Attribution & Final Report | `/campaigns/:id/report` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own attribution metrics |
| 23 | AI Command Center | `/ai-command-center` | Allow | Deny | Allow | Allow | 6-agent telemetry & benchmark evaluation reports |
| 24 | Admin & Data Operations | `/admin/operations` | Deny | Deny | Deny | Allow | Strict Admin-only operational console |
| 25 | Settings (12 Sections) | `/settings` | Allow (Brand) | Allow (Creator) | Allow (Agency) | Allow (Admin) | Role-adaptive sections (e.g., Team & Access for Brand/Agency only) |

Rules

- Every "Deny" cell must hide the route in navigation AND redirect unauthorized direct URL visits to a 403 page (plus enforce 403 on backing API endpoints).
- Every "(Own)", "(Clients)", or "(Consented)" cell must enforce object-level ownership/consent checks on the backend, not just role checks.

Edit this table first. Run `python -m backend.app.core.screens` to regenerate
the frontend snapshot. The parity test rejects stale copies.
