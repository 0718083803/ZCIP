import json
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, ChallengeInterest, CommunityProblem, Country, District, InnovationOpportunity, Locality, ProblemAnalysis, Province, SolutionProposal, Ward
from ..schemas import ChallengeBriefOut, InterestCreate, PaginatedProblemOut, ProblemCreate, ProblemOut, ProblemStatusUpdate, ProposalCreate
from ..services.caimex import CaimexError, CaimexMissingKeyError, CaimexServiceError, CaimexClient
from ..services.clustering import suggest_problem_clusters

router = APIRouter(prefix="/api/problems", tags=["problems"])


def require_retry_admin(x_admin_key: str | None) -> None:
    admin_key = os.getenv("ADMIN_API_KEY", "")
    environment = os.getenv("APP_ENV", "development").strip().lower()
    if environment in {"production", "prod"} and not admin_key:
        raise HTTPException(status_code=503, detail="Administrative authentication is not configured")
    if admin_key and x_admin_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin key required")


def problem_dict(problem: CommunityProblem) -> dict:
    return {
        "title": problem.title,
        "description": problem.description,
        "country": problem.country_ref.name if problem.country_ref else "Zimbabwe",
        "province": problem.province_ref.name if problem.province_ref else problem.province,
        "district": problem.district_ref.name if problem.district_ref else problem.district,
        "ward": problem.ward_ref.name if problem.ward_ref else None,
        "locality": problem.locality_ref.name if problem.locality_ref else problem.community,
        "community": problem.community,
        "sector": problem.sector,
        "affected_population": problem.affected_population,
        "existing_attempts": problem.existing_attempts,
        "additional_context": problem.additional_context,
        "people_affected": problem.people_affected,
    }


def stored_json_list(value):
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


@router.get("/{problem_id}/challenge-brief", response_model=ChallengeBriefOut)
def get_challenge_brief(problem_id: str, db: Session = Depends(get_db)):
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    if problem.analysis:
        summary = problem.analysis.summary or ""
        factors = stored_json_list(problem.analysis.hypotheses)
        further_investigation = stored_json_list(problem.analysis.further_investigation)
        missing_information = stored_json_list(problem.analysis.missing_information)
        directions = [item.title for item in problem.opportunities[:3] if item.title]
        questions = []
        for item in further_investigation + missing_information:
            if item and item not in questions:
                questions.append(item)
        limitations = []
        for item in problem.opportunities:
            for limitation in stored_json_list(item.limitations):
                if limitation and limitation not in limitations:
                    limitations.append(limitation)
        for item in missing_information:
            if item and item not in limitations:
                limitations.append(item)

        status_value = "AVAILABLE" if summary and (factors or directions or questions) else "INCOMPLETE"
        return ChallengeBriefOut(
            status=status_value,
            problem_summary=summary,
            possible_contributing_factors=factors[:8],
            innovation_directions=directions,
            investigation_questions=questions[:12],
            limitations=limitations[:12],
        )

    if problem.analysis_error:
        return ChallengeBriefOut(status="PROVIDER_UNAVAILABLE")
    return ChallengeBriefOut(status="NOT_ANALYSED")


@router.post("", status_code=201, response_model=ProblemOut)
def create_problem(payload: ProblemCreate, db: Session = Depends(get_db)):
    country = db.query(Country).filter(Country.code == "ZW").first()
    if not country:
        country = db.query(Country).filter(Country.name.ilike("Zimbabwe")).first()
    if not country:
        raise HTTPException(status_code=503, detail="Zimbabwe geography is not initialized")
    if payload.country_id and payload.country_id != country.id:
        raise HTTPException(status_code=422, detail="Country must be Zimbabwe")
    if payload.country.strip().lower() not in {"zimbabwe", "zw"}:
        raise HTTPException(status_code=422, detail="Country must be Zimbabwe")

    province = None
    if payload.province_id:
        province = db.query(Province).filter(Province.id == payload.province_id, Province.country_id == country.id, Province.active == True).first()
        if not province:
            raise HTTPException(status_code=422, detail="Province not found")
        if province.name.strip().lower() != payload.province.strip().lower():
            raise HTTPException(status_code=422, detail="Province name does not match the selected province")
    else:
        province = db.query(Province).filter(Province.name.ilike(payload.province.strip()), Province.country_id == country.id, Province.active == True).first()
        if not province:
            raise HTTPException(status_code=422, detail="Province not found")

    district = None
    if payload.district_id:
        district = db.query(District).filter(District.id == payload.district_id, District.province_id == province.id, District.active == True).first()
        if not district:
            raise HTTPException(status_code=422, detail="District not found or does not belong to the selected province")
        if district.name.strip().lower() != payload.district.strip().lower():
            raise HTTPException(status_code=422, detail="District name does not match the selected district")
    else:
        district = db.query(District).filter(District.name.ilike(payload.district.strip()), District.province_id == province.id, District.active == True).first()
        if not district:
            raise HTTPException(status_code=422, detail="District not found or does not belong to the selected province")

    ward = None
    if payload.ward_id:
        ward = db.query(Ward).filter(Ward.id == payload.ward_id, Ward.district_id == district.id, Ward.active == True).first()
        if not ward:
            raise HTTPException(status_code=422, detail="Ward not found or does not belong to the selected district")

    locality = None
    if payload.locality_id:
        locality = db.query(Locality).filter(Locality.id == payload.locality_id, Locality.active == True).first()
        if not locality:
            raise HTTPException(status_code=422, detail="Locality not found")
        if locality.ward_id:
            if not ward or locality.ward_id != ward.id:
                raise HTTPException(status_code=422, detail="Locality does not belong to the selected ward")
        if locality.district_id and locality.district_id != district.id:
            raise HTTPException(status_code=422, detail="Locality does not belong to the selected district")

    problem_data = payload.model_dump()
    problem_data.pop("country", None)
    problem_data.pop("country_id", None)
    problem_data.update({
        "country_id": country.id,
        "province_id": province.id,
        "district_id": district.id,
        "ward_id": ward.id if ward else None,
        "locality_id": locality.id if locality else None,
        "province": province.name,
        "district": district.name,
    })
    problem = CommunityProblem(**problem_data, status="PENDING_ANALYSIS", verification_status="UNVERIFIED", is_demo=False, analysis_status="PENDING_ANALYSIS")
    db.add(problem)
    db.commit()
    db.refresh(problem)

    try:
        with db.begin_nested():
            suggest_problem_clusters(db, problem)
        db.commit()
        db.refresh(problem)
    except Exception:
        db.rollback()
        db.refresh(problem)

    try:
        analysis = CaimexClient().analyze(problem_dict(problem))
    except (CaimexMissingKeyError, CaimexServiceError) as exc:
        problem.analysis_status = "PENDING_ANALYSIS"
        problem.status = "SUBMITTED"
        problem.analysis_error = str(exc)
        db.commit()
        db.refresh(problem)
        return problem

    problem_analysis = ProblemAnalysis(
        problem_id=problem.id,
        classification=analysis.classification,
        summary=analysis.summary,
        known_information=json.dumps(analysis.known_information, ensure_ascii=False),
        hypotheses=json.dumps(analysis.hypotheses, ensure_ascii=False),
        potential_impacts=json.dumps(analysis.potential_impacts, ensure_ascii=False),
        missing_information=json.dumps(analysis.missing_information, ensure_ascii=False),
        further_investigation=json.dumps(analysis.further_investigation, ensure_ascii=False),
        solution_brief=analysis.solution_brief,
        related_theme=json.dumps(analysis.related_theme, ensure_ascii=False),
        raw_response=analysis.model_dump_json(),
    )
    db.add(problem_analysis)
    for item in analysis.opportunities:
        db.add(InnovationOpportunity(
            problem_id=problem.id,
            title=item.title,
            description=item.description,
            approaches=json.dumps(item.approaches, ensure_ascii=False),
            skills=json.dumps(item.skills, ensure_ascii=False),
            beneficiaries=json.dumps(item.beneficiaries, ensure_ascii=False),
            considerations=json.dumps(item.considerations, ensure_ascii=False),
            limitations=json.dumps(item.limitations, ensure_ascii=False),
            risks=json.dumps(item.risks, ensure_ascii=False),
        ))
    problem.status = "AWAITING_VERIFICATION"
    problem.analysis_status = "COMPLETED"
    problem.analysis_error = None
    db.commit()
    db.refresh(problem)
    return problem


@router.post("/{problem_id}/retry-analysis", response_model=ProblemOut)
def retry_problem_analysis(problem_id: str, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    require_retry_admin(x_admin_key)

    now = datetime.now(timezone.utc)
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    if problem.analysis_status == "COMPLETED" and problem.analysis:
        return problem

    if problem.analysis_retry_status == "IN_PROGRESS":
        started = problem.analysis_retry_started_at
        if started and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if not started or now - started < timedelta(minutes=15):
            raise HTTPException(status_code=409, detail="Analysis retry is already in progress")

    window_started = problem.analysis_retry_window_started_at
    if window_started and window_started.tzinfo is None:
        window_started = window_started.replace(tzinfo=timezone.utc)
    if not window_started or now - window_started >= timedelta(minutes=5):
        window_started = now
        attempt_count = 1
    else:
        attempt_count = (problem.analysis_retry_attempt_count or 0) + 1
    if attempt_count > 3:
        raise HTTPException(status_code=429, detail="Analysis retry rate limit exceeded")

    claimed = db.execute(
        update(CommunityProblem)
        .where(CommunityProblem.id == problem_id)
        .where(or_(
            CommunityProblem.analysis_retry_status != "IN_PROGRESS",
            CommunityProblem.analysis_retry_started_at.is_(None),
            CommunityProblem.analysis_retry_started_at < now - timedelta(minutes=15),
        ))
        .values(
            analysis_retry_status="IN_PROGRESS",
            analysis_retry_started_at=now,
            analysis_retry_window_started_at=window_started,
            analysis_retry_attempt_count=attempt_count,
        )
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Analysis retry is already in progress")
    db.commit()

    try:
        analysis = CaimexClient().analyze(problem_dict(problem))
    except (CaimexMissingKeyError, CaimexServiceError):
        problem.analysis_status = "PENDING_ANALYSIS"
        problem.analysis_retry_status = "FAILED"
        problem.analysis_error = "AI analysis retry is pending; the provider is unavailable"
        db.commit()
        db.refresh(problem)
        return problem

    try:
        with db.begin_nested():
            if problem.analysis:
                db.delete(problem.analysis)
            for opportunity in list(problem.opportunities):
                db.delete(opportunity)
            db.flush()

            problem_analysis = ProblemAnalysis(
                problem_id=problem.id,
                classification=analysis.classification,
                summary=analysis.summary,
                known_information=json.dumps(analysis.known_information, ensure_ascii=False),
                hypotheses=json.dumps(analysis.hypotheses, ensure_ascii=False),
                potential_impacts=json.dumps(analysis.potential_impacts, ensure_ascii=False),
                missing_information=json.dumps(analysis.missing_information, ensure_ascii=False),
                further_investigation=json.dumps(analysis.further_investigation, ensure_ascii=False),
                solution_brief=analysis.solution_brief,
                related_theme=json.dumps(analysis.related_theme, ensure_ascii=False),
                raw_response=analysis.model_dump_json(),
            )
            db.add(problem_analysis)
            for item in analysis.opportunities:
                db.add(InnovationOpportunity(
                    problem_id=problem.id,
                    title=item.title,
                    description=item.description,
                    approaches=json.dumps(item.approaches, ensure_ascii=False),
                    skills=json.dumps(item.skills, ensure_ascii=False),
                    beneficiaries=json.dumps(item.beneficiaries, ensure_ascii=False),
                    considerations=json.dumps(item.considerations, ensure_ascii=False),
                    limitations=json.dumps(item.limitations, ensure_ascii=False),
                    risks=json.dumps(item.risks, ensure_ascii=False),
                ))
            problem.status = "AWAITING_VERIFICATION"
            problem.analysis_status = "COMPLETED"
            problem.analysis_retry_status = "COMPLETED"
            problem.analysis_error = None
            db.flush()
        db.commit()
        db.refresh(problem)
        return problem
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Analysis result could not be stored")


@router.get("", response_model=list[ProblemOut] | PaginatedProblemOut)
def list_problems(
    search: str | None = None,
    province: str | None = None,
    district: str | None = None,
    province_id: str | None = None,
    district_id: str | None = None,
    sector: str | None = None,
    ward: str | None = None,
    verification: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(CommunityProblem)
    if search:
        pattern = f"%{search}%"
        query = query.filter(or_(CommunityProblem.title.ilike(pattern), CommunityProblem.description.ilike(pattern)))
    if province:
        query = query.filter(CommunityProblem.province.ilike(f"%{province}%"))
    if province_id:
        query = query.filter(CommunityProblem.province_id == province_id)
    if district:
        query = query.filter(CommunityProblem.district.ilike(f"%{district}%"))
    if district_id:
        query = query.filter(CommunityProblem.district_id == district_id)
    if ward:
        query = query.filter(CommunityProblem.ward_id == ward)
    if sector:
        query = query.filter(CommunityProblem.sector.ilike(f"%{sector}%"))
    if verification:
        query = query.filter(CommunityProblem.verification_status == verification)
    if status_filter:
        query = query.filter(CommunityProblem.status == status_filter)
    if limit is not None or offset is not None:
        total = query.count()
        page_limit = limit if limit is not None else 100
        page_offset = offset if offset is not None else 0
        items = query.order_by(
            CommunityProblem.created_at.desc(),
            CommunityProblem.id.asc(),
        ).offset(page_offset).limit(page_limit).all()
        return PaginatedProblemOut(items=items, total=total, limit=page_limit, offset=page_offset)
    return query.order_by(
        CommunityProblem.created_at.desc(),
        CommunityProblem.id.asc(),
    ).all()


@router.get("/{problem_id}", response_model=ProblemOut)
def get_problem(problem_id: str, db: Session = Depends(get_db)):
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem


@router.patch("/{problem_id}/status", response_model=ProblemOut)
def update_status(problem_id: str, payload: ProblemStatusUpdate, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    admin_key = os.getenv("ADMIN_API_KEY", "")
    environment = os.getenv("APP_ENV", "development").strip().lower()
    if environment in {"production", "prod"} and not admin_key:
        raise HTTPException(status_code=503, detail="Administrative authentication is not configured")
    if admin_key and x_admin_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin key required")

    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    if payload.status:
        problem.status = payload.status
    if payload.verification_status:
        problem.verification_status = payload.verification_status
    db.add(AuditLog(actor="admin" if admin_key else "mvp-admin", action="STATUS_UPDATE", entity_type="CommunityProblem", entity_id=problem.id, details=payload.model_dump_json()))
    db.commit()
    db.refresh(problem)
    return problem


@router.post("/{problem_id}/interest")
def express_interest(problem_id: str, payload: InterestCreate, db: Session = Depends(get_db)):
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    interest = ChallengeInterest(problem_id=problem.id, **payload.model_dump())
    db.add(interest)
    db.commit()
    db.refresh(interest)
    return interest


@router.post("/{problem_id}/proposal")
def submit_proposal(problem_id: str, payload: ProposalCreate, db: Session = Depends(get_db)):
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    proposal = SolutionProposal(problem_id=problem.id, **payload.model_dump())
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal
