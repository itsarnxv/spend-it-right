"""Real API and PostgreSQL tests. All records are isolated in the disposable test DB."""

import asyncio
import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.config import Settings
from backend.app.models import Role
from backend.app.models.trustgate import CreatorTruthReview, Product, ProductEvidenceDocument
from backend.app.schemas.auth import NewAccount
from backend.app.schemas.trustgate import Submission, TruthReview
from backend.app.services.authentication.accounts import create_user
from backend.scripts.create_admin import provision

BASE = "/api/v1"
MARKET = "/marketplace/opportunities"


async def legacy_agency(keys):
    # Simulate an existing self-registered agency without provisioning provenance.
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await create_user(db, keys["email"], keys["password"], Role.AGENCY)
    finally:
        await engine.dispose()


def account(client, role):
    keys = dict(email=f"{uuid4().hex}@example.com", password=secrets.token_urlsafe(24))
    if role == "ADMIN":
        asyncio.run(provision(NewAccount(**keys)))
    elif role == "AGENCY":
        asyncio.run(legacy_agency(keys))
    else:
        assert client.post(BASE + "/auth/register", json={**keys, "role": role}).status_code == 201
    response = client.post(BASE + "/auth/login", json=keys)
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def api(client):
    roles = {r: account(client, r) for r in ("BRAND", "AGENCY", "INFLUENCER", "ADMIN")}

    def request(role, path, body=None, code=200, method=None):
        if isinstance(role, dict):
            headers = role
        else:
            headers = roles.get(role, {})
        response = client.request(
            method or ("POST" if body is not None else "GET"),
            BASE + path,
            headers=headers,
            json=body,
        )
        assert response.status_code == code, (path, response.status_code, response.text[:200])
        return response.json()

    return request


def submission(**kwargs):
    return dict(
        name="Fixture",
        category="Test",
        description="Test only",
        specifications_json={"capacity": "10 ml"},
        advertised_claims_json=["10 ml", "20 ml"],
        sample_available=True,
        evidence_documents=[
            dict(doc_type=k, content_base64=base64.b64encode(k.encode()).decode())
            for k in ("BUSINESS_ID", "SPEC_SHEET")
        ],
        **kwargs,
    )


def verdict(days=30):
    return dict(
        decision="VERIFIED_WITH_LIMITATIONS",
        reviewer_notes="Fixture decision",
        review_due_at=(datetime.now(UTC) + timedelta(days=days)).isoformat(),
    )


def review(doc, *claims):
    return dict(
        status="VERIFIED",
        reviewer_notes="Private reviewer notes",
        evidence_refs_json=[doc["id"]],
        verified_claims=list(claims),
    )


def approve(api, submitted, role="ADMIN"):
    gate = "/trustgate/" + submitted["id"]
    business, spec = submitted["evidence_documents"]
    for check, payload in [
        ("BRAND_IDENTITY", review(business)),
        ("PRODUCT_DOCS", review(spec)),
        ("CLAIM_EVIDENCE", review(spec, "10 ml")),
    ]:
        api(role, gate + "/checks/" + check, payload, method="PATCH")
    api(role, gate + "/decision", verdict(-1), 422)
    api(role, gate + "/decision", verdict())


@pytest.mark.integration
def test_internal_officer_provision_and_review(api, client):
    endpoint = "/admin/provision-agency"
    body = dict(
        email=f"{uuid4().hex}@example.com",
        full_name="Internal Verifier",
        employee_department="Testing",
        temporary_password=secrets.token_urlsafe(18) + "Aa7!",
    )
    api(None, endpoint, body, 401)
    for r in ("BRAND", "INFLUENCER", "AGENCY"):
        api(r, endpoint, body, 403)
        api(r, "/admin/agencies", code=403)
    weak = api("ADMIN", endpoint, {**body, "temporary_password": "onlylowercaseletters"}, 422)
    assert "onlylowercaseletters" not in str(weak)
    officer = api("ADMIN", endpoint, body, 201)
    assert officer["active"] and officer["role"] == "AGENCY"
    assert "password" not in str(officer) and body["temporary_password"] not in str(officer)
    assert officer in api("ADMIN", "/admin/agencies")
    api("ADMIN", endpoint, body, 409)
    admin_id = api("ADMIN", "/users/me")["id"]
    logs = api("ADMIN", "/admin/operations")["logs"]
    assert any(
        row["actor_id"] == admin_id
        and row["resource_id"] == officer["id"]
        and row["action"] == "admin.provisioned_agency"
        for row in logs
    )
    token = api(None, "/auth/login", dict(email=body["email"], password=body["temporary_password"]))
    staff = {"Authorization": "Bearer " + token["access_token"]}
    api(staff, endpoint, body, 403)
    item = api("BRAND", "/products", submission(), 201)
    pid = item["id"]
    gate = "/trustgate/" + pid
    api(staff, "/screens/16?object_id=" + pid)
    assert pid in str(api(staff, "/trustgate"))
    assert api(staff, gate)["can_review"]
    assert (
        client.get(
            BASE + gate + "/evidence/" + item["evidence_documents"][0]["id"], headers=staff
        ).content
        == b"BUSINESS_ID"
    )
    api(
        staff,
        gate + "/requests",
        dict(check_type="PRODUCT_DOCS", message="Please submit more details"),
    )
    approve(api, item, staff)
    event = api(staff, gate)["history"][0]
    assert event["action"] == "trustgate.VERIFIED_WITH_LIMITATIONS"
    assert (
        event["actor_id"] == officer["id"]
        and event["actor_role"] == "AGENCY"
        and event["created_at"]
    )
    assert "actor_id" not in str(api("BRAND", gate))
    # Accepted membership of the submitting organization now blocks staff review.
    invite = api("BRAND", "/settings/team", dict(email=body["email"], access="VIEWER"), 201)
    assert (
        client.post(BASE + "/settings/team/" + invite["id"] + "/accept", headers=staff).status_code
        == 204
    )
    assert_conflict(api, staff, item)


def assert_conflict(api, reviewer, item):
    gate = "/trustgate/" + item["id"]
    dossier = api(reviewer, gate)
    assert dossier["review_conflict"] and not dossier["can_review"]
    assert "evidence_documents" not in dossier
    doc = item["evidence_documents"][0]
    api(reviewer, gate + "/evidence/" + doc["id"], code=403)
    api(reviewer, gate + "/checks/BRAND_IDENTITY", review(doc), 403, "PATCH")
    api(
        reviewer,
        gate + "/requests",
        dict(check_type="PRODUCT_DOCS", message="Need more details"),
        403,
    )
    api(reviewer, gate + "/decision?latest=" + str(uuid4()), verdict(), 403)
    denied = api(reviewer, gate + "/decision", verdict(), 403)
    assert (
        denied["detail"] == "Conflict of interest: cannot verify your own organization's product."
    )
    assert api(reviewer, gate)["history"] == dossier["history"]


@pytest.mark.integration
def test_submitter_cannot_authorize_own_product(api):
    brand = api("BRAND", "/users/me")["id"]
    item = api("ADMIN", "/products", submission(brand_id=brand), 201)
    assert_conflict(api, "ADMIN", item)
    staff = api(
        "ADMIN",
        "/admin/provision-agency",
        dict(
            email=f"{uuid4().hex}@example.com",
            full_name="Officer",
            temporary_password=(password := secrets.token_urlsafe(18) + "Aa7!"),
        ),
        201,
    )
    token = api(None, "/auth/login", dict(email=staff["email"], password=password))
    officer = {"Authorization": "Bearer " + token["access_token"]}
    terms = dict(brand_id=brand, campaign_id=uuid4().hex)
    link = api(officer, "/agency/engagements", {**terms, "commission_rate_pct": "12.50"}, 201)
    api("BRAND", "/agency/engagements/" + link["id"], {"status": "ACTIVE"}, method="PATCH")
    item = api(officer, "/products", submission(**terms), 201)
    assert_conflict(api, officer, item)
    approve(api, item)


def test_strict_inputs():
    with pytest.raises(ValidationError):
        Submission(**submission(status="VERIFIED_WITH_LIMITATIONS"))
    with pytest.raises(ValidationError):
        TruthReview(
            sample_shipment_id=uuid4(),
            matches_specs=True,
            works_as_claimed=True,
            strengths="test",
            weaknesses="test",
            would_recommend=True,
            is_paid_promotion=True,
        )


@pytest.mark.integration
def test_admin_and_passport(api, client):
    item = api("BRAND", "/products", submission(), 201)
    assert item["status"] == "AI_PRECHECKED"
    pid = item["id"]
    passport = f"/products/{pid}/trust-passport"
    gate = f"/trustgate/{pid}"
    business, spec = item["evidence_documents"]
    assert business["sha256_hash"] == hashlib.sha256(b"BUSINESS_ID").hexdigest()
    assert pid not in str(api("INFLUENCER", MARKET))
    api("INFLUENCER", f"{MARKET}/{pid}/apply", {}, 404)
    api("INFLUENCER", f"{MARKET}/{pid}/samples", {}, 404)
    report = api("ADMIN", gate)
    checks = {r["check_type"]: r for r in report["checks"]}
    assert len(checks) == 7 and all(r["status"] == "NOT_STARTED" for r in checks.values())
    assert "Missing CERTIFICATION" in checks["CERTIFICATION"]["ai_analysis_summary"]
    assert "numbers 2" in checks["CLAIM_EVIDENCE"]["ai_analysis_summary"]
    api("ADMIN", gate + "/decision", verdict(), 409)
    for role in ("BRAND", "AGENCY", "INFLUENCER"):
        api(role, gate + "/checks/BRAND_IDENTITY", review(business), 403, "PATCH")
        api(role, gate + "/decision", verdict(), 403)
        api(role, gate + "/evidence/" + business["id"], code=403)
    headers = account(client, "ADMIN")
    assert (
        client.get(BASE + gate + "/evidence/" + business["id"], headers=headers).content
        == b"BUSINESS_ID"
    )
    api("ADMIN", gate + "/checks/INDEPENDENT_TESTING", review(spec), 422, "PATCH")
    api("ADMIN", gate + "/checks/CLAIM_EVIDENCE", review(spec, "untested"), 422, "PATCH")
    foreign = api("BRAND", "/products", submission(), 201)
    api(
        "ADMIN",
        gate + "/checks/BRAND_IDENTITY",
        review(foreign["evidence_documents"][0]),
        422,
        "PATCH",
    )
    approve(api, item)
    public = api(None, passport)
    assert len(public["checks"]) == 7
    assert public["verified_claims"] == [{"claim": "10 ml", "evidence_refs": [spec["id"]]}]
    assert public["unverified_claims"] == ["20 ml"]
    assert public["verified_at"] and public["review_due_at"]
    assert "laboratory" in str(public["verification_limitations"])
    for key in ("score", "reviewer_notes", "storage_key", "uploaded_by", "encrypted_file"):
        assert key not in str(public)
    assert pid in str(api("INFLUENCER", MARKET))
    api(
        "ADMIN",
        gate + "/checks/PRODUCT_DOCS",
        dict(status="IN_REVIEW", reviewer_notes="reopen"),
        method="PATCH",
    )
    assert pid not in str(api("INFLUENCER", MARKET))
    api("ADMIN", gate + "/decision", dict(decision="REJECTED", reviewer_notes="unresolved"))
    assert api(None, passport)["verified_claims"] == []
    assert pid not in str(api("INFLUENCER", MARKET))


@pytest.mark.integration
def test_marketplace_decline(api):
    item = api(
        "BRAND",
        "/products",
        submission(
            compensation="Product only",
            application_deadline=(datetime.now(UTC) + timedelta(days=4)).isoformat(),
        ),
        201,
    )
    approve(api, item)
    pid = item["id"]
    assert any(
        p["product_id"] == pid and p["compensation"] == "Product only"
        for p in api("INFLUENCER", MARKET)
    )
    api("AGENCY", f"{MARKET}/{pid}/decline", {}, 403)
    api("INFLUENCER", f"{MARKET}/{pid}/decline", {})
    assert pid not in str(api("INFLUENCER", MARKET))
    assert pid in str(api("AGENCY", MARKET))
    api("INFLUENCER", f"{MARKET}/{pid}/apply", {}, 409)
    api("INFLUENCER", f"{MARKET}/{pid}/samples", {}, 409)
    assert pid not in str(api("INFLUENCER", MARKET))


@pytest.mark.integration
def test_expired_and_database_reviewer_guard(api, migrated_url):
    item = api("BRAND", "/products", submission(), 201)
    pid = item["id"]
    brand_id = api("BRAND", "/users/me")["id"]
    approve(api, item)

    async def expire():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                query = update(Product).where(Product.id == UUID(pid))
                with pytest.raises(IntegrityError):
                    await db.execute(query.values(reviewer_id=UUID(brand_id)))
                await db.rollback()
                now = datetime.now(UTC)
                await db.execute(
                    query.values(
                        verified_at=now - timedelta(days=2), review_due_at=now - timedelta(days=1)
                    )
                )
                await db.commit()
                ciphertext = await db.scalar(
                    select(ProductEvidenceDocument.encrypted_file).where(
                        ProductEvidenceDocument.product_id == UUID(pid)
                    )
                )
                assert ciphertext and b"BUSINESS_ID" not in ciphertext
        finally:
            await engine.dispose()

    asyncio.run(expire())
    assert api(None, f"/products/{pid}/trust-passport")["status"] == "EXPIRED"
    assert pid not in str(api("INFLUENCER", MARKET))
    api("INFLUENCER", f"{MARKET}/{pid}/apply", {}, 404)


@pytest.mark.integration
def test_history_and_private_files(api, client, migrated_url):
    photo = base64.b64encode(b"\x89PNG\r\n\x1a\ntest").decode()
    api("BRAND", "/products", submission(product_photos=["dGVzdA=="]), 422)
    item = api("BRAND", "/products", submission(product_photos=[photo]), 201)
    pid = item["id"]
    gate = "/trustgate/" + pid
    approve(api, item)
    data = api("ADMIN", gate)
    assert data["history"][0]["details"]["reviewer_notes"] == "Fixture decision"
    path = gate + "/attachments/" + data["attachments"][0]["id"]
    assert client.get(BASE + path, headers=account(client, "ADMIN")).content == base64.b64decode(
        photo
    )
    request = {"check_type": "CERTIFICATION", "message": "Supply current certificate"}
    for role in ("BRAND", "AGENCY", "INFLUENCER"):
        api(role, path, code=403)
        api(role, gate + "/requests", request, 403)
    route = gate + "/requests?latest=" + data["history"][0]["id"]
    api("ADMIN", route, request)
    api("ADMIN", route, request, 409)
    assert pid not in str(api("INFLUENCER", MARKET))
    owner = api("BRAND", gate)
    assert "Fixture decision" not in str(owner) and "actor_id" not in str(owner)
    assert owner["history"][0]["details"] == request
    public = api(None, f"/products/{pid}/trust-passport")
    assert "history" not in public and "attachments" not in public and public["references"]
    reply = dict(
        request_id=owner["history"][0]["id"],
        message="See attached",
        evidence_documents=[dict(doc_type="CERTIFICATION", content_base64="dGVzdA==")],
    )
    route = f"/products/{pid}/supplements"
    api("AGENCY", route, reply, 403)
    api("BRAND", route, reply)
    api("BRAND", route, reply, 409)
    assert len(api("ADMIN", gate)["evidence_documents"]) == 3

    async def immutable():
        from backend.app.models.trustgate import TrustEvent

        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                with pytest.raises(DBAPIError, match="append-only"):
                    await db.execute(
                        update(TrustEvent)
                        .where(TrustEvent.product_id == UUID(pid))
                        .values(action="invalid")
                    )
        finally:
            await engine.dispose()

    asyncio.run(immutable())


@pytest.mark.integration
def test_partner_sample_and_unpaid_truth(api, client, migrated_url):
    brand = api("BRAND", "/users/me")["id"]
    terms = dict(brand_id=brand, campaign_id=uuid4().hex)
    engagements = "/agency/engagements"
    detail = api("AGENCY", engagements, {**terms, "commission_rate_pct": "12.50"}, 201)
    url = engagements + "/" + detail["id"]
    api("AGENCY", "/products", submission(**terms), 403)
    api("AGENCY", url, {"status": "ACTIVE"}, 403, "PATCH")
    stranger = account(client, "BRAND")
    assert client.patch(BASE + url, json={"status": "ACTIVE"}, headers=stranger).status_code == 404
    api("BRAND", url, {"status": "ACTIVE"}, method="PATCH")
    api("AGENCY", "/products", submission(brand_id=brand, campaign_id="other"), 403)
    item = api("AGENCY", "/products", submission(**terms), 201)
    approve(api, item)
    pid = item["id"]
    api("AGENCY", "/screens/16?object_id=" + pid)
    api("BRAND", "/screens/16?object_id=" + pid)
    api("AGENCY", "/trustgate/" + pid)
    opportunity = f"{MARKET}/{pid}"
    app = api("INFLUENCER", opportunity + "/apply", {}, 201)
    api("AGENCY", url + "/shortlist/" + app["application_id"], {})
    assert api("BRAND", url + "/applications")[0]["shortlisted"]
    sample = api("INFLUENCER", opportunity + "/samples", {}, 201)
    sid = sample["id"]
    for role in ("AGENCY", "ADMIN", "BRAND", "INFLUENCER"):
        assert any(
            row["id"] == sid and row["product_name"] == "Fixture"
            for row in api(role, "/marketplace/samples")
        )
        assert api(role, "/marketplace/paid-posts?product_id=" + pid) == []
    path = f"/marketplace/products/{pid}/truth-reviews"
    truth = dict(
        sample_shipment_id=sid,
        matches_specs=False,
        works_as_claimed=False,
        strengths="test strength",
        evidence_files=["dGVzdA=="],
        weaknesses="test weakness",
        would_recommend=False,
    )
    receive = f"/marketplace/samples/{sid}/receive"
    api("INFLUENCER", receive, {}, 409)
    ship = "/agency/samples/" + sid
    api("AGENCY", ship, {"status": "APPROVED"}, method="PATCH")
    api("AGENCY", ship, {"status": "SHIPPED", "tracking_number": "test"}, method="PATCH")
    api("INFLUENCER", path, truth, 409)

    async def unconfirmed():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                db.add(
                    CreatorTruthReview(
                        product_id=UUID(pid),
                        creator_id=UUID(sample["creator_id"]),
                        sample_shipment_id=UUID(sid),
                        matches_specs=True,
                        works_as_claimed=True,
                        would_recommend=False,
                        strengths="fixture",
                        weaknesses="fixture",
                        supporting_evidence_urls=[],
                    )
                )
                with pytest.raises(IntegrityError, match="Receipt required"):
                    await db.flush()
        finally:
            await engine.dispose()

    asyncio.run(unconfirmed())
    other = account(client, "INFLUENCER")
    assert client.post(BASE + receive, headers=other).status_code == 404
    api("INFLUENCER", receive, {})
    assert client.post(BASE + path, headers=other, json=truth).status_code == 404
    api("INFLUENCER", path, {**truth, "is_paid_promotion": True}, 422)
    result = api("INFLUENCER", path, truth, 201)
    assert result["is_paid_promotion"] is False and result["sample_status"] == "TESTED"
    api("INFLUENCER", path, truth, 409)
    public = api(None, f"/products/{pid}/truth-reviews")
    assert len(public) == 1 and not public[0]["is_paid_promotion"] and "creator_id" not in public[0]
    api("INFLUENCER", f"/marketplace/products/{pid}/issues", {"description": "test issue"}, 201)
    report = api("ADMIN", f"/trustgate/{pid}")
    assert report["issues"][0]["description"] == "test issue"
    assert report["attachments"][0]["review_id"] == result["id"]
    assert "attachments" not in str(public) and "dGVzdA==" not in str(public)
    assert "1 reported mismatches" in str(report["checks"])
    line = {"eligible_amount_inr": "100.00", "reference": "fixture"}
    assert api("BRAND", url + "/commissions", line, 201)["commission_inr"] == "12.50"
    api("BRAND", url + "/commissions", line, 409)
    api("AGENCY", url + "/disputes", {"description": "test dispute"}, 201)
    assert api("BRAND", engagements)[0]["dispute_logs_json"]
    api("BRAND", url, {"status": "CLOSED"}, method="PATCH")
    api("AGENCY", "/screens/16?object_id=" + pid, code=403)
    api("AGENCY", "/trustgate/" + pid, code=403)
    api("AGENCY", "/products", submission(**terms), 403)

    async def enforce_unpaid():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                with pytest.raises(IntegrityError, match="unpaid_truth_only"):
                    await db.execute(
                        update(CreatorTruthReview)
                        .where(CreatorTruthReview.id == UUID(result["id"]))
                        .values(is_paid_promotion=True)
                    )
        finally:
            await engine.dispose()

    asyncio.run(enforce_unpaid())


@pytest.mark.integration
def test_uploaded_text_precheck_never_completes_a_lab_check(api):
    body = submission()
    body["evidence_documents"][1]["content_base64"] = base64.b64encode(b"capacity 20 ml").decode()
    body["evidence_documents"].append({"doc_type": "LAB_REPORT", "content_base64": "dGVzdA=="})
    item = api("BRAND", "/products", body, 201)
    detail = api("ADMIN", "/trustgate/" + item["id"])
    checks = {c["check_type"]: c for c in detail["checks"]}
    assert "Text overlap" in checks["CLAIM_EVIDENCE"]["ai_analysis_summary"]
    assert checks["INDEPENDENT_TESTING"]["status"] == "NOT_STARTED"
    assert item["id"] not in str(api("INFLUENCER", MARKET))
    body["evidence_documents"][1]["content_base64"] = "!!!!"
    api("BRAND", "/products", body, 422)
