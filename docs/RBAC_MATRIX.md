# Spend It Right screen permissions

| # | Screen | Route | BRAND | INFLUENCER | AGENCY | ADMIN | Scoping / Notes |
|---|---|---|---|---|---|---|---|
| 01 | Landing Page | `/` | Allow | Allow | Allow | Deny | Public entry page |
| 02 | Registration & Login | `/login`, `/register` | Allow | Allow | Login Only | Login Only | Public signup accepts Brand and Creator only (403 for internal roles) |
| 03 | Account Type Selection | `/onboarding/role` | Allow | Allow | Deny | Deny | Brand and Creator only |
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
| 16 | Product Verification Center | `/trustgate/review` | Read-Only (Own) | Deny | Full Review | Full Review | Provisioned staff only. No review of own submissions or organization |
| 17 | Product Trust Passport | `/products/:id/trust-passport` | Allow | Allow | Allow | Allow | Itemized checks & limitations (no single composite score) |
| 18 | Product & Creator Testing | `/product-testing` | Allow | Allow | Allow | Allow | Sample tracking & Creator Truth Reviews (non-paid) |
| 19 | Campaign Studio | `/campaigns/new` | Allow | Deny | Allow | Allow | Requires TrustGate-verified product |
| 20 | AI Matching & Spending Planner | `/campaigns/:id/planner` | Allow | Deny | Allow | Allow | OR-Tools ILP planner + mandatory human approval gate |
| 21 | Campaign Execution & Monitoring | `/campaigns/:id/monitor` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own deliverables/links |
| 22 | Campaign Attribution & Final Report | `/campaigns/:id/report` | Allow (Own) | Allow (Own) | Allow (Clients) | Allow | Influencer sees only their own attribution metrics |
| 23 | AI Command Center | `/ai-command-center` | Allow | Deny | Allow | Allow | 6-agent telemetry & benchmark evaluation reports |
| 24 | Admin & Data Operations | `/admin/operations` | Deny | Deny | Deny | Allow | Strict Admin-only operational console |
| 25 | Settings (12 Sections) | `/settings` | Allow (Brand) | Allow (Creator) | Allow (Agency) | Allow (Admin) | Role-adaptive sections (e.g., Team & Access for Brand/Agency only) |

## Internal verification

AGENCY is an **Internal Company Verification & Campaign Officer**. Only an ADMIN may create a verifier through Screen 24. Public signup and account type selection allow BRAND and INFLUENCER. The role editor cannot promote an account to either internal role. Legacy agency accounts retain client-scoped access without review privileges.

Screen 16 requires an active ADMIN or an AGENCY profile marked as internally provisioned. Reviewers cannot verify their own submissions, products belonging to their brand or an accepted brand team, or products for which they supplied evidence. These restrictions apply to private downloads, checks, information requests and decisions. Client campaign access still requires delegation. Decision history preserves the actor ID, role at the time and timestamp for new events.

## Rules

- Every "Deny" cell must hide the route in navigation AND redirect unauthorized direct URL visits to a 403 page (plus enforce 403 on backing API endpoints).
- Every "(Own)", "(Clients)", or "(Consented)" cell must enforce object-level ownership/consent checks on the backend, not just role checks.

Edit this table first. Run `python -m backend.app.core.screens` to regenerate
the frontend snapshot. The parity test rejects stale copies.
