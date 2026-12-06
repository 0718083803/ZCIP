import os
import sys
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, engine, init_db, get_db
from backend.app import database as database_module
from backend.app.main import app
from backend.app import main as main_module
from backend.app.schemas import AIAnalysisSchema
from backend.app.services.caimex import CaimexMissingKeyError, CaimexServiceError, CaimexClient, parse_ai_response
from backend.app.services import geography as geography_module
from backend.app.services.geography import import_geography
from backend.app.services.clustering import similarity, suggest_problem_clusters
from backend.app.database import SessionLocal
from backend.app.models import (
    ClusterAuditLog,
    ClusterMembership,
    CommunityProblem,
    Country,
    District,
    ProblemCluster,
    Province,
    Ward,
)


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(dbapi_connection, _connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    test_session = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(database_module, "engine", test_engine)
    monkeypatch.setattr(database_module, "SessionLocal", test_session)
    monkeypatch.setattr(main_module, "SessionLocal", test_session)
    monkeypatch.setattr(geography_module, "SessionLocal", test_session)
    monkeypatch.setattr(sys.modules[__name__], "SessionLocal", test_session)

    init_db()

    def seed_test_geography():
        db = test_session()
        try:
            country = Country(name="Zimbabwe", code="ZW", active=True)
            db.add(country)
            db.flush()
            province_names = [
                "Bulawayo",
                "Harare",
                "Manicaland",
                "Mashonaland Central",
                "Mashonaland East",
                "Mashonaland West",
                "Masvingo",
                "Matabeleland North",
                "Matabeleland South",
                "Midlands",
            ]
            for index, name in enumerate(province_names):
                province = Province(country_id=country.id, name=name, code=f"T{index}", active=True)
                db.add(province)
                db.flush()
                district = District(province_id=province.id, name=f"{name} Test District", code=f"TD{index}", active=True)
                db.add(district)
                db.flush()
                db.add(Ward(district_id=district.id, name=f"{name} Test Ward", code=f"TW{index}", active=True))
            db.commit()
            return {"provinces": len(province_names)}
        finally:
            db.close()

    monkeypatch.setattr(main_module, "import_geography", seed_test_geography)
    yield test_session
    test_engine.dispose()


@pytest.fixture()
def client():
    init_db()
    with TestClient(app) as test_client:
        yield test_client


def test_health_healthy_and_degraded(client, monkeypatch):
    healthy = client.get("/health")
    assert healthy.status_code == 200
    assert healthy.json()["database"] == "connected"

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("controlled database failure")

        def close(self):
            pass

    monkeypatch.setattr(main_module, "SessionLocal", BrokenSession)
    degraded = client.get("/health")
    assert degraded.status_code == 503
    assert degraded.json()["database"] == "unavailable"


def test_cors_preflight_allows_deployed_frontend(client):
    response = client.options(
        "/api/problems",
        headers={
            "Origin": "https://zcip.sandebrandon13.workers.dev",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-admin-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://zcip.sandebrandon13.workers.dev"
    assert "POST" in response.headers["access-control-allow-methods"]
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "content-type" in allowed_headers
    assert "x-admin-key" in allowed_headers


def test_cors_allows_get_from_deployed_frontend(client):
    response = client.get(
        "/health",
        headers={"Origin": "https://zcip.sandebrandon13.workers.dev"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://zcip.sandebrandon13.workers.dev"


def test_cors_rejects_unapproved_origin(client):
    response = client.options(
        "/api/problems",
        headers={
            "Origin": "https://unapproved.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def valid_problem():
    return {
        "title": "Clean water interruptions",
        "description": "A community well does not operate reliably during the dry season.",
        "country": "Zimbabwe",
        "province": "Mashonaland Central",
        "district": "Mashonaland Central Test District",
        "community": "Test community",
        "sector": "Water",
        "affected_population": "Rural households",
        "existing_attempts": "Residents share maintenance costs.",
        "additional_context": "Interruption frequency varies by week.",
        "people_affected": 300,
    }


def test_problem_validation(client):
    response = client.post("/api/problems", json={"title": "x"})
    assert response.status_code == 422


def test_persistence_and_filtering(client, monkeypatch):
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Service reliability",
        summary="Test analysis",
        known_information=["Dry-season interruptions"],
        opportunities=[],
        solution_brief="Investigate the supply system.",
        related_theme=["water"],
    ))
    created = client.post("/api/problems", json=valid_problem())
    assert created.status_code == 201
    problem_id = created.json()["id"]

    detail = client.get(f"/api/problems/{problem_id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Clean water interruptions"

    filtered = client.get("/api/problems", params={"province": "Mashonaland Central", "sector": "Water"})
    assert filtered.status_code == 200
    assert any(item["id"] == problem_id for item in filtered.json())


def test_dashboard_real_counts(client):
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["total_problems"] >= 3
    assert body["demo_problems"] >= 3
    assert isinstance(body["province_distribution"], list)


def test_ai_response_parsing():
    text = '```json\n{"classification":"Water","summary":"Summary","known_information":[],"hypotheses":[],"potential_impacts":[],"missing_information":[],"further_investigation":[],"opportunities":[],"solution_brief":"Brief","related_theme":["water"]}\n```'
    parsed = parse_ai_response(text)
    assert parsed.classification == "Water"


def test_challenge_brief_uses_persisted_analysis(client, monkeypatch):
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Water",
        summary="Water interruptions affect reliable access.",
        hypotheses=["Maintenance may be inconsistent"],
        missing_information=["How often outages occur"],
        further_investigation=["Which households are most affected?"],
        opportunities=[{
            "title": "Community maintenance planning",
            "description": "Explore practical maintenance support.",
            "limitations": ["Results depend on local participation"],
        }],
        solution_brief="Investigate first.",
        related_theme=["water"],
    ))
    submitted = client.post("/api/problems", json=valid_problem())
    problem_id = submitted.json()["id"]

    response = client.get(f"/api/problems/{problem_id}/challenge-brief")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "AVAILABLE"
    assert body["problem_summary"] == "Water interruptions affect reliable access."
    assert body["possible_contributing_factors"] == ["Maintenance may be inconsistent"]
    assert body["innovation_directions"] == ["Community maintenance planning"]
    assert "Which households are most affected?" in body["investigation_questions"]


def test_challenge_brief_states(client, monkeypatch):
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: (_ for _ in ()).throw(CaimexMissingKeyError("missing")))
    submitted = client.post("/api/problems", json=valid_problem())
    unavailable = client.get(f"/api/problems/{submitted.json()['id']}/challenge-brief")
    assert unavailable.status_code == 200
    assert unavailable.json()["status"] == "PROVIDER_UNAVAILABLE"

    db = SessionLocal()
    try:
        unanalysed = CommunityProblem(
            title="Unanalysed", description="A submitted challenge", province="Harare",
            district="Harare Test District", sector="Public services",
            status="PENDING_ANALYSIS", analysis_status="PENDING_ANALYSIS",
        )
        db.add(unanalysed)
        db.commit()
        db.refresh(unanalysed)
        unanalysed_id = unanalysed.id
    finally:
        db.close()

    response = client.get(f"/api/problems/{unanalysed_id}/challenge-brief")
    assert response.status_code == 200
    assert response.json()["status"] == "NOT_ANALYSED"
    assert client.get("/api/problems/missing/challenge-brief").status_code == 404


def test_missing_key_error(monkeypatch):
    monkeypatch.delenv("CAIMEX_API_KEY", raising=False)
    with pytest.raises(CaimexMissingKeyError):
        CaimexClient().analyze(valid_problem())


def test_malformed_ai_response_handling():
    with pytest.raises(CaimexServiceError, match="invalid JSON"):
        parse_ai_response("{not valid json")


def test_ai_response_defaults_optional_fields():
    parsed = parse_ai_response({"classification": "Water", "summary": "Reported challenge."})
    assert parsed.hypotheses == []
    assert parsed.opportunities == []
    assert parsed.missing_information == []


def test_invalid_structured_ai_response_is_rejected():
    with pytest.raises(CaimexServiceError, match="analysis schema"):
        parse_ai_response({"classification": "Water", "opportunities": [{"title": ""}]})


def test_caimex_timeout_handling(monkeypatch):
    class TimeoutClient:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, *_args, **_kwargs):
            raise httpx.ReadTimeout("controlled timeout")

    monkeypatch.setenv("CAIMEX_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "Client", TimeoutClient)

    with pytest.raises(CaimexServiceError, match="timed out"):
        CaimexClient().analyze(valid_problem())


def test_caimex_openai_compatible_request_and_response(monkeypatch):
    captured = {}

    class StubClient:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, url, headers, json):
            captured.update(url=url, headers=headers, body=json)
            return httpx.Response(200, json={
                "choices": [{
                    "message": {
                        "content": (
                            '{"classification":"Water","summary":"A reported water challenge.",'
                            '"hypotheses":["Maintenance may be inconsistent"],'
                            '"opportunities":[{"title":"Explore maintenance planning"}]}'
                        ),
                    },
                }],
            })

    monkeypatch.setenv("CAIMEX_API_KEY", "test-key")
    monkeypatch.setenv("CAIMEX_BASE_URL", "https://api.caimex.ai/v1")
    monkeypatch.setenv("CAIMEX_MODEL", "caimex/auto")
    monkeypatch.setattr(httpx, "Client", StubClient)

    result = CaimexClient().analyze(valid_problem())

    assert result.summary == "A reported water challenge."
    assert result.hypotheses == ["Maintenance may be inconsistent"]
    assert captured["url"] == "https://api.caimex.ai/v1/chat/completions"
    assert captured["body"]["model"] == "caimex/auto"
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert captured["headers"]["Authorization"] == "Bearer test-key"


def test_caimex_rejects_invalid_credentials_safely(monkeypatch):
    class UnauthorizedClient:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, *_args, **_kwargs):
            return httpx.Response(401, json={"error": "invalid API key"})

    monkeypatch.setenv("CAIMEX_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "Client", UnauthorizedClient)

    with pytest.raises(CaimexServiceError, match="rejected the API credentials"):
        CaimexClient().analyze(valid_problem())


def test_failed_retry_preserves_successful_analysis(client, monkeypatch):
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Water",
        summary="Original successful analysis",
        known_information=["Preserved fact"],
        opportunities=[{"title": "Preserved opportunity", "description": "Preserved"}],
        solution_brief="Preserved solution",
        related_theme=["water"],
    ))
    submitted = client.post("/api/problems", json=valid_problem())
    assert submitted.status_code == 201

    db = SessionLocal()
    try:
        problem = db.query(CommunityProblem).filter(CommunityProblem.id == submitted.json()["id"]).one()
        problem.analysis_status = "PENDING_ANALYSIS"
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(
        CaimexClient,
        "analyze",
        lambda self, problem: (_ for _ in ()).throw(CaimexServiceError("controlled retry failure")),
    )
    retried = client.post(f"/api/problems/{submitted.json()['id']}/retry-analysis")

    assert retried.status_code == 200
    assert retried.json()["analysis_status"] == "PENDING_ANALYSIS"
    assert retried.json()["analysis"]["summary"] == "Original successful analysis"


def test_retry_requires_admin_key_when_configured(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")

    response = client.post("/api/problems/not-found/retry-analysis")

    assert response.status_code == 403


def test_retry_rejects_second_in_progress_call(client):
    submitted = client.post("/api/problems", json=valid_problem())
    assert submitted.status_code == 201
    problem_id = submitted.json()["id"]

    db = SessionLocal()
    try:
        problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).one()
        problem.analysis_retry_status = "IN_PROGRESS"
        problem.analysis_retry_started_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()

    response = client.post(f"/api/problems/{problem_id}/retry-analysis")

    assert response.status_code == 409


def test_retry_rate_limit(client):
    submitted = client.post("/api/problems", json=valid_problem())
    assert submitted.status_code == 201
    problem_id = submitted.json()["id"]

    db = SessionLocal()
    try:
        problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).one()
        problem.analysis_retry_status = "FAILED"
        problem.analysis_retry_attempt_count = 3
        problem.analysis_retry_window_started_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()

    response = client.post(f"/api/problems/{problem_id}/retry-analysis")

    assert response.status_code == 429


def test_caimex_failure_preserves_submitted_problem(client, monkeypatch):
    monkeypatch.setattr(
        CaimexClient,
        "analyze",
        lambda self, problem: (_ for _ in ()).throw(CaimexServiceError("controlled provider failure")),
    )

    response = client.post("/api/problems", json=valid_problem())

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "SUBMITTED"
    assert body["analysis_status"] == "PENDING_ANALYSIS"
    assert body["analysis_error"]
    assert client.get(f"/api/problems/{body['id']}").status_code == 200


def test_invalid_country_and_location_ids_are_rejected(client):
    invalid_country = valid_problem()
    invalid_country["country"] = "Zambia"
    assert client.post("/api/problems", json=invalid_country).status_code == 422

    invalid_province = valid_problem()
    invalid_province["province_id"] = "fabricated-province"
    assert client.post("/api/problems", json=invalid_province).status_code == 422

    invalid_district = valid_problem()
    invalid_district["district_id"] = "fabricated-district"
    assert client.post("/api/problems", json=invalid_district).status_code == 422

    invalid_ward = valid_problem()
    invalid_ward["ward_id"] = "fabricated-ward"
    assert client.post("/api/problems", json=invalid_ward).status_code == 422


def test_retry_analysis_updates_preserved_submission(client, monkeypatch):
    monkeypatch.setattr(
        CaimexClient,
        "analyze",
        lambda self, problem: (_ for _ in ()).throw(CaimexMissingKeyError("CAIMEX_API_KEY is not configured")),
    )
    submitted = client.post("/api/problems", json=valid_problem())
    assert submitted.status_code == 201

    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Water",
        summary="Controlled successful retry",
        known_information=["The submitted description is preserved"],
        opportunities=[],
        solution_brief="Investigate the reported interruption.",
        related_theme=["water"],
    ))
    retried = client.post(f"/api/problems/{submitted.json()['id']}/retry-analysis")

    assert retried.status_code == 200
    assert retried.json()["analysis_status"] == "COMPLETED"
    assert retried.json()["status"] == "AWAITING_VERIFICATION"
    assert retried.json()["analysis"]["summary"] == "Controlled successful retry"


def test_location_api_invalid_ids(client):
    assert client.get("/api/locations/districts", params={"province_id":"missing"}).status_code == 404
    assert client.get("/api/locations/wards", params={"district_id":"missing"}).status_code == 404


def test_valid_geography_submission_and_compatibility(client, monkeypatch):
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Test", summary="Test", known_information=[], opportunities=[], solution_brief="Test", related_theme=[]
    ))

    provinces = client.get("/api/locations/provinces").json()
    province = next(p for p in provinces if p["name"] == "Mashonaland Central")
    districts = client.get("/api/locations/districts", params={"province_id": province["id"]}).json()
    district = districts[0]
    wards = client.get("/api/locations/wards", params={"district_id": district["id"]}).json()

    payload = valid_problem()
    payload.update({
        "province": province["name"],
        "district": district["name"],
        "province_id": province["id"],
        "district_id": district["id"],
        "ward_id": wards[0]["id"] if wards else None,
        "community": "Test locality",
    })
    created = client.post("/api/problems", json=payload)
    assert created.status_code == 201
    body = created.json()
    assert body["province_id"] == province["id"]
    assert body["district_id"] == district["id"]

    legacy = client.post("/api/problems", json=valid_problem())
    assert legacy.status_code == 201
    assert legacy.json()["province_name"] == "Mashonaland Central"
    assert legacy.json()["province_id"] is not None


def test_importer_is_idempotent():
    first = import_geography()
    second = import_geography()
    assert first["provinces"] == 10
    assert first["districts"] == 91
    assert first["wards_imported_or_available"] == 1961
    assert second["provinces"] == 10
    assert second["districts"] == 91
    assert second["wards_imported_or_available"] == 1961


def test_geography_relationship_validation(client):
    provinces = client.get("/api/locations/provinces").json()
    assert len(provinces) == 10

    mashonaland_central = next(p for p in provinces if p["name"] == "Mashonaland Central")
    districts = client.get("/api/locations/districts", params={"province_id": mashonaland_central["id"]}).json()
    assert districts

    harare = next(p for p in provinces if p["name"] == "Harare")
    harare_districts = client.get("/api/locations/districts", params={"province_id": harare["id"]}).json()

    mismatched_district = districts[0]
    payload = valid_problem()
    payload.update({"province_id": harare["id"], "district_id": mismatched_district["id"]})

    response = client.post("/api/problems", json=payload)
    assert response.status_code == 422


def test_mismatched_district_and_ward_validation(client):
    provinces = client.get("/api/locations/provinces").json()
    mashonaland = next(p for p in provinces if p["name"] == "Mashonaland Central")
    harare = next(p for p in provinces if p["name"] == "Harare")
    mashonaland_districts = client.get("/api/locations/districts", params={"province_id": mashonaland["id"]}).json()
    harare_districts = client.get("/api/locations/districts", params={"province_id": harare["id"]}).json()
    mashonaland_district = mashonaland_districts[0]
    harare_wards = client.get("/api/locations/wards", params={"district_id": harare_districts[0]["id"]}).json()

    payload = valid_problem()
    payload.update({
        "province": mashonaland["name"],
        "district": mashonaland_district["name"],
        "province_id": mashonaland["id"],
        "district_id": mashonaland_district["id"],
        "ward_id": harare_wards[0]["id"] if harare_wards else "missing",
    })
    response = client.post("/api/problems", json=payload)
    assert response.status_code == 422


def test_similarity_accepts_cross_province_and_rejects_unrelated():
    bindura = CommunityProblem(title="Farmers cannot access reliable agricultural information", description="Smallholder farmers need timely planting guidance", sector="Agriculture", province="Mashonaland Central", district="Bindura")
    mazowe = CommunityProblem(title="Limited agricultural extension guidance", description="Farmers need reliable guidance for crop planting and extension advice", sector="Agriculture", province="Mashonaland Central", district="Mazowe")
    water = CommunityProblem(title="Shared borehole is broken", description="The borehole pump has stopped and residents need water", sector="Water and sanitation", province="Masvingo", district="Masvingo")

    related = similarity(bindura, mazowe)
    unrelated = similarity(bindura, water)
    assert related.score > unrelated.score
    assert related.score >= 0.35
    assert unrelated.score < 0.35


def test_cluster_suggestion_duplicate_membership_and_review(client):
    db = SessionLocal()
    try:
        first = CommunityProblem(title="Reliable agricultural information", description="Farmers need timely planting and crop guidance", province="Mashonaland Central", district="Bindura", sector="Agriculture", status="PENDING_ANALYSIS", verification_status="UNVERIFIED")
        second = CommunityProblem(title="Agricultural extension guidance", description="Farmers need reliable crop planting information and extension guidance", province="Mashonaland Central", district="Mazowe", sector="Agriculture", status="PENDING_ANALYSIS", verification_status="UNVERIFIED")
        db.add_all([first, second])
        db.commit()
        db.refresh(first)
        db.refresh(second)

        result = suggest_problem_clusters(db, second)
        db.commit()
        assert result["suggested"] is True
        cluster_id = result["cluster_id"]
        memberships = db.query(ClusterMembership).filter(ClusterMembership.cluster_id == cluster_id).all()
        assert len({membership.problem_id for membership in memberships}) >= 1

        duplicate = suggest_problem_clusters(db, second)
        db.commit()
        assert duplicate["suggested"] is True
        assert db.query(ClusterMembership).filter(ClusterMembership.cluster_id == cluster_id, ClusterMembership.problem_id == second.id).count() == 1

        reviewed = client.patch(f"/api/clusters/{cluster_id}/review", json={"status":"VERIFIED","verification_status":"VERIFIED","explanation":"Human verification test"})
        assert reviewed.status_code == 200

        detail = client.get(f"/api/clusters/{cluster_id}")
        assert detail.status_code == 200
        assert detail.json()["member_count"] >= 1
    finally:
        db.close()


def test_cluster_merge_prevents_duplicate_memberships(client):
    db = SessionLocal()
    try:
        p1 = CommunityProblem(title="Farmer advisory gap", description="Farmers need better advisory information", province="Mashonaland Central", district="Bindura", sector="Agriculture", status="PENDING_ANALYSIS", verification_status="UNVERIFIED")
        p2 = CommunityProblem(title="Crop advisory gap", description="Farmers need crop advisory guidance", province="Manicaland", district="Mutare", sector="Agriculture", status="PENDING_ANALYSIS", verification_status="UNVERIFIED")
        db.add_all([p1, p2])
        db.commit()
        db.refresh(p1)
        db.refresh(p2)

        c1 = ProblemCluster(title="Cluster A", core_problem="Agricultural advisory", category="Agriculture")
        c2 = ProblemCluster(title="Cluster B", core_problem="Crop advisory", category="Agriculture")
        db.add_all([c1, c2])
        db.flush()
        db.add_all([
            ClusterMembership(cluster_id=c1.id, problem_id=p1.id, similarity_score=0.8, match_reason="Test", review_status="APPROVED"),
            ClusterMembership(cluster_id=c2.id, problem_id=p1.id, similarity_score=0.8, match_reason="Test", review_status="APPROVED"),
        ])
        db.commit()
        source_id = c1.id
        target_id = c2.id
        problem_id = p1.id
    finally:
        db.close()

    merged = client.post(f"/api/clusters/{source_id}/merge", json={"target_cluster_id":target_id,"explanation":"Confirmed same problem"})
    assert merged.status_code == 200

    db = SessionLocal()
    try:
        assert db.query(ClusterMembership).filter(ClusterMembership.cluster_id == target_id, ClusterMembership.problem_id == problem_id).count() == 1
        assert db.query(ProblemCluster).filter(ProblemCluster.id == source_id).first().status == "ARCHIVED"
    finally:
        db.close()


def test_dashboard_includes_cluster_metrics(client):
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert "total_clusters" in body
    assert "verified_clusters" in body
    assert "pending_cluster_reviews" in body
    assert "associated_cluster_submissions" in body


def test_interest_proposal_and_status(client):
    problems = client.get("/api/problems").json()
    target = next(item for item in problems if item["is_demo"])

    interest = client.post(f"/api/problems/{target['id']}/interest", json={"person_name":"Test Innovator","message":"I can collaborate"})
    assert interest.status_code == 200

    proposal = client.post(f"/api/problems/{target['id']}/proposal", json={
        "title":"Low-bandwidth advisory pilot",
        "description":"A practical pilot for local agricultural information delivery.",
        "problem_addressed":"Timely agricultural advice",
        "proposed_approach":"Seasonal SMS and voice messages",
        "technologies":"SMS, USSD, offline-first web",
        "skills_required":"Software, agriculture extension",
        "expected_beneficiaries":"Smallholder farmers",
        "implementation_plan":"Pilot, evaluate, expand",
        "potential_limitations":"Network and device access",
    })
    assert proposal.status_code == 200

    reviewed = client.patch(f"/api/problems/{target['id']}/status", json={"status":"VERIFIED","verification_status":"VERIFIED"})
    assert reviewed.status_code == 200


def test_controlled_similarity_cases_and_limitations():
    close_a = CommunityProblem(
        title="Reliable agricultural extension guidance",
        description="Farmers need reliable agricultural extension guidance for maize planting and crop advice",
        sector="Agriculture",
        province="Mashonaland Central",
        district="Bindura",
    )
    close_b = CommunityProblem(
        title="Agricultural extension guidance for farmers",
        description="Farmers require reliable agricultural guidance for maize planting and crop advice",
        sector="Agriculture",
        province="Manicaland",
        district="Mutare",
    )
    unrelated_same_province = CommunityProblem(
        title="Shared borehole is broken",
        description="The borehole pump has stopped and residents need water",
        sector="Water",
        province="Mashonaland Central",
        district="Bindura",
    )
    keyword_collision = CommunityProblem(
        title="Household pest control",
        description="Cockroaches and rats infest kitchens",
        sector="Agriculture",
        province="Harare",
        district="Harare",
    )
    crop_pests = CommunityProblem(
        title="Crop pest control",
        description="Smallholder farmers are losing maize to insects",
        sector="Agriculture",
        province="Harare",
        district="Harare",
    )
    reworded_a = CommunityProblem(
        title="Safe drinking water access",
        description="Households cannot obtain potable water",
        sector="Water",
        province="Harare",
        district="Harare",
    )
    reworded_b = CommunityProblem(
        title="Clean water for the community",
        description="Villagers need dependable clean water supply",
        sector="Water",
        province="Masvingo",
        district="Masvingo",
    )
    short_a = CommunityProblem(title="Broken borehole", description="Need water", sector="Water", province="Harare", district="Harare")
    short_b = CommunityProblem(title="Water", description="Help", sector="Water", province="Harare", district="Harare")

    close = similarity(close_a, close_b)
    unrelated = similarity(close_a, unrelated_same_province)
    keywords = similarity(crop_pests, keyword_collision)
    reworded = similarity(reworded_a, reworded_b)
    short = similarity(short_a, short_b)

    assert close.score >= 0.55
    assert unrelated.score < 0.35
    assert keywords.score < 0.35
    assert reworded.score < 0.35
    assert short.score < 0.35
    assert "Different challenge categories" in unrelated.reasons
    assert "baseline token" not in " ".join(close.reasons).lower()


def test_membership_constraints_and_cluster_deletion_preserve_problems():
    db = SessionLocal()
    try:
        problem = CommunityProblem(
            title="Database integrity sample",
            description="Preserved problem used to verify cluster database constraints",
            province="Harare",
            district="Harare",
            sector="Test",
            status="PENDING_ANALYSIS",
            verification_status="UNVERIFIED",
        )
        cluster = ProblemCluster(title="Integrity cluster", core_problem="Integrity sample", category="Test")
        db.add_all([problem, cluster])
        db.flush()
        membership = ClusterMembership(
            cluster_id=cluster.id,
            problem_id=problem.id,
            similarity_score=0.5,
            match_reason="Integrity test",
        )
        db.add(membership)
        db.commit()

        duplicate = ClusterMembership(
            cluster_id=cluster.id,
            problem_id=problem.id,
            similarity_score=0.6,
            match_reason="Duplicate test",
        )
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        invalid = ClusterMembership(
            cluster_id="missing-cluster",
            problem_id=problem.id,
            similarity_score=0.5,
            match_reason="Invalid reference",
        )
        db.add(invalid)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        db.delete(db.query(ProblemCluster).filter(ProblemCluster.id == cluster.id).one())
        db.commit()
        assert db.query(CommunityProblem).filter(CommunityProblem.id == problem.id).first() is not None
    finally:
        db.close()


def test_partial_clustering_failure_rolls_back_cluster_mutations(client, monkeypatch):
    def partial_failure(db, problem):
        cluster = ProblemCluster(title="Partial cluster", core_problem=problem.title, category=problem.sector)
        db.add(cluster)
        db.flush()
        db.add(ClusterMembership(cluster_id=cluster.id, problem_id=problem.id, similarity_score=0.9, match_reason="controlled partial mutation", review_status="PENDING_REVIEW"))
        db.flush()
        raise RuntimeError("controlled failure after partial clustering")

    monkeypatch.setattr("backend.app.api.problems.suggest_problem_clusters", partial_failure)

    response = client.post("/api/problems", json=valid_problem())

    assert response.status_code == 201
    db = SessionLocal()
    try:
        assert db.query(CommunityProblem).filter(CommunityProblem.id == response.json()["id"]).one() is not None
        assert db.query(ProblemCluster).filter(ProblemCluster.title == "Partial cluster").count() == 0
        assert db.query(ClusterMembership).count() == 0
    finally:
        db.close()


def test_submission_clustering_failure_preserves_original(client, monkeypatch):
    monkeypatch.setattr(
        "backend.app.api.problems.suggest_problem_clusters",
        lambda db, problem: (_ for _ in ()).throw(RuntimeError("controlled clustering failure")),
    )
    monkeypatch.setattr(CaimexClient, "analyze", lambda self, problem: AIAnalysisSchema(
        classification="Test",
        summary="Test",
        known_information=[],
        opportunities=[],
        solution_brief="Test",
        related_theme=[],
    ))

    payload = valid_problem()
    payload["title"] = "Submission survives clustering failure"
    payload["description"] = "A community submission that remains persisted if clustering raises"
    response = client.post("/api/problems", json=payload)
    assert response.status_code == 201

    db = SessionLocal()
    try:
        assert db.query(CommunityProblem).filter(CommunityProblem.id == response.json()["id"]).first() is not None
    finally:
        db.close()


def test_cluster_review_membership_api_and_private_notes(client):
    db = SessionLocal()
    try:
        problem = CommunityProblem(
            title="Review API sample",
            description="A report used to verify cluster review operations",
            province="Harare",
            district="Harare",
            sector="Education",
            status="PENDING_ANALYSIS",
            verification_status="UNVERIFIED",
        )
        cluster = ProblemCluster(title="Review sample", core_problem="Education issue", category="Education")
        db.add_all([problem, cluster])
        db.flush()
        membership = ClusterMembership(
            cluster_id=cluster.id,
            problem_id=problem.id,
            similarity_score=0.6,
            match_reason="Controlled review match",
        )
        added_problem = CommunityProblem(
            title="Direct membership sample",
            description="A report added directly to a cluster",
            province="Harare",
            district="Harare",
            sector="Education",
            status="PENDING_ANALYSIS",
            verification_status="UNVERIFIED",
        )
        db.add_all([membership, added_problem])
        db.commit()
        cluster_id = cluster.id
        membership_id = membership.id
        added_problem_id = added_problem.id
    finally:
        db.close()

    review = client.patch(
        f"/api/clusters/{cluster_id}/review",
        json={"status": "VERIFIED", "verification_status": "VERIFIED", "explanation": "PRIVATE_ADMIN_NOTE"},
    )
    assert review.status_code == 200
    assert "PRIVATE_ADMIN_NOTE" not in review.text

    public_detail = client.get(f"/api/clusters/{cluster_id}")
    assert public_detail.status_code == 200
    assert "PRIVATE_ADMIN_NOTE" not in public_detail.text

    approve = client.patch(f"/api/clusters/{cluster_id}/memberships/{membership_id}/approve")
    assert approve.status_code == 200
    assert approve.json()["review_status"] == "APPROVED"

    reject = client.patch(f"/api/clusters/{cluster_id}/memberships/{membership_id}/reject")
    assert reject.status_code == 200
    assert reject.json()["review_status"] == "REJECTED"

    added = client.post(
        f"/api/clusters/{cluster_id}/membership",
        json={"problem_id": added_problem_id, "similarity_score": 0.7, "match_reason": "Direct add test"},
    )
    assert added.status_code == 200
    duplicate = client.post(
        f"/api/clusters/{cluster_id}/membership",
        json={"problem_id": added_problem_id, "similarity_score": 0.7, "match_reason": "Duplicate test"},
    )
    assert duplicate.status_code == 409

    separate = client.post(f"/api/clusters/{cluster_id}/separate/{membership_id}")
    assert separate.status_code == 200

    db = SessionLocal()
    try:
        assert db.query(ClusterAuditLog).filter(
            ClusterAuditLog.cluster_id == cluster_id,
            ClusterAuditLog.explanation == "PRIVATE_ADMIN_NOTE",
        ).count() == 1
    finally:
        db.close()


def test_cluster_api_edge_cases_and_openapi(client):
    assert client.get("/api/clusters/missing-cluster").status_code == 404

    duplicate_target = client.post("/api/clusters/missing-cluster/membership", json={"problem_id": "missing-problem"})
    assert duplicate_target.status_code == 404

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/api/clusters" in paths
    assert "/api/clusters/{cluster_id}/merge" in paths
    assert "/api/clusters/{cluster_id}/membership" in paths


def test_dashboard_excludes_demo_from_genuine_distributions(client):
    db = SessionLocal()
    try:
        genuine = CommunityProblem(
            title="Genuine community borehole problem",
            description="A genuine community reports an interrupted borehole supply",
            province="Harare",
            district="Harare",
            sector="Water",
            is_demo=False,
            status="PENDING_ANALYSIS",
            verification_status="UNVERIFIED",
        )
        db.add(genuine)
        db.commit()
    finally:
        db.close()

    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["total_problems"] == body["genuine_problems"] + body["demo_problems"]
    assert body["genuine_problems"] >= 1
    assert body["province_distribution"] == [{"label": "Harare", "count": 1}]
    assert body["sector_distribution"] == [{"label": "Water", "count": 1}]
    assert "Lusaka" not in [item["label"] for item in body["province_distribution"]]
    assert "Education" not in [item["label"] for item in body["sector_distribution"]]
    assert any(item["label"] == "Lusaka" for item in body["demo_province_distribution"])
    assert any(item["label"] == "Education" for item in body["demo_sector_distribution"])


def test_problem_pagination_preserves_filters_and_empty_pages(client):
    db = SessionLocal()
    try:
        db.add_all([
            CommunityProblem(title="Pagination Alpha", description="Alpha problem description", province="Harare", district="Harare", sector="Water", is_demo=False),
            CommunityProblem(title="Pagination Beta", description="Beta problem description", province="Harare", district="Harare", sector="Water", is_demo=False),
            CommunityProblem(title="Pagination Gamma", description="Gamma problem description", province="Masvingo", district="Masvingo", sector="Health", is_demo=False),
        ])
        db.commit()
    finally:
        db.close()

    paginated = client.get("/api/problems", params={"limit": 1, "offset": 1, "province": "Harare"})
    assert paginated.status_code == 200
    body = paginated.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert body["offset"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["province"] == "Harare"

    empty = client.get("/api/problems", params={"limit": 10, "offset": 1000})
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["total"] >= 3

    legacy = client.get("/api/problems", params={"sector": "Water"})
    assert legacy.status_code == 200
    assert isinstance(legacy.json(), list)

    too_large = client.get("/api/problems", params={"limit": 101})
    assert too_large.status_code == 422


def test_cluster_pagination_and_public_response_contract(client):
    db = SessionLocal()
    try:
        clusters = [
            ProblemCluster(title="Cluster One", core_problem="One", description="Public cluster one", category="Water", status="PENDING_REVIEW"),
            ProblemCluster(title="Cluster Two", core_problem="Two", description="Public cluster two", category="Agriculture", status="VERIFIED"),
        ]
        db.add_all(clusters)
        db.commit()
        cluster_ids = [cluster.id for cluster in clusters]
    finally:
        db.close()

    paginated = client.get("/api/clusters", params={"limit": 1, "offset": 0, "category": "Water"})
    assert paginated.status_code == 200
    body = paginated.json()
    assert body["total"] == 1
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert len(body["items"]) == 1
    assert set(body["items"][0]).issuperset({
        "id", "title", "core_problem", "description", "category",
        "status", "verification_status", "created_at", "updated_at",
        "member_count", "provinces", "districts", "common_themes", "memberships",
    })
    assert "ai_generated_insights" not in body["items"][0]

    detail = client.get(f"/api/clusters/{cluster_ids[0]}")
    assert detail.status_code == 200
    assert "ai_generated_insights" not in detail.json()

    legacy = client.get("/api/clusters")
    assert legacy.status_code == 200
    assert isinstance(legacy.json(), list)


def test_cluster_review_rejects_invalid_statuses(client):
    db = SessionLocal()
    try:
        cluster = ProblemCluster(title="Lifecycle test", core_problem="Test", category="Water", status="PENDING_REVIEW", verification_status="UNVERIFIED")
        db.add(cluster)
        db.commit()
        db.refresh(cluster)

        response = client.patch(f"/api/clusters/{cluster.id}/review", json={"status":"NOT_A_STATUS"})
        assert response.status_code == 422

        valid = client.patch(f"/api/clusters/{cluster.id}/review", json={"status":"VERIFIED","verification_status":"VERIFIED"})
        assert valid.status_code == 200
    finally:
        db.close()


def test_repeat_migration_preserves_records_and_backfills_safe_country(client):
    db = SessionLocal()
    try:
        country = db.query(Country).filter(Country.code == "ZW").one()
        province = db.query(Province).filter(Province.country_id == country.id).first()
        district = db.query(District).filter(District.province_id == province.id).first()

        problem = CommunityProblem(
            title="Migration compatibility test",
            description="Preserve this existing submission during repeated initialization",
            province=province.name,
            district=district.name,
            sector="Water",
            province_id=province.id,
            district_id=district.id,
        )
        db.add(problem)
        db.commit()
        db.refresh(problem)
        problem_id = problem.id

        init_db()
        init_db()

        db.expire_all()
        preserved = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).one()
        assert preserved.country_id == country.id
        assert db.execute(__import__("sqlalchemy").text("PRAGMA foreign_key_check")).fetchall() == []
    finally:
        db.close()


def test_cluster_administration_security_in_development_and_production(client, monkeypatch):
    db = SessionLocal()
    try:
        problem = CommunityProblem(title="Security sample", description="Security sample problem", province="Harare", district="Harare", sector="Water")
        cluster = ProblemCluster(title="Security cluster", core_problem="Security", category="Water")
        db.add_all([problem, cluster])
        db.commit()
        problem_id = problem.id
        cluster_id = cluster.id
    finally:
        db.close()

    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    development_add = client.post(
        f"/api/clusters/{cluster_id}/membership",
        json={"problem_id": problem_id, "match_reason": "Development authentication test"},
    )
    assert development_add.status_code == 200

    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")
    monkeypatch.setenv("APP_ENV", "production")
    unauthorized = client.post(
        f"/api/clusters/{cluster_id}/membership",
        json={"problem_id": "another-problem", "match_reason": "Unauthorized"},
    )
    assert unauthorized.status_code == 403

    unauthorized_review = client.patch(
        f"/api/clusters/{cluster_id}/review",
        json={"status": "VERIFIED", "explanation": "PRIVATE"},
    )
    assert unauthorized_review.status_code == 403

    configured = client.post(
        f"/api/clusters/{cluster_id}/membership",
        headers={"x-admin-key": "test-admin-secret"},
        json={"problem_id": "another-problem", "match_reason": "Invalid ID"},
    )
    assert configured.status_code == 404

    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    unconfigured = client.patch(
        f"/api/clusters/{cluster_id}/review",
        json={"status": "VERIFIED", "explanation": "PRIVATE"},
    )
    assert unconfigured.status_code == 503
