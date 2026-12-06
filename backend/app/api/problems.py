import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, ChallengeInterest, CommunityProblem, District, InnovationOpportunity, ProblemAnalysis, Province, SolutionProposal, Ward
from ..schemas import InterestCreate, PaginatedProblemOut, ProblemCreate, ProblemOut, ProblemStatusUpdate, ProposalCreate
from ..services.caimex import CaimexError, CaimexMissingKeyError, CaimexServiceError, CaimexClient
from ..services.clustering import suggest_problem_clusters

router = APIRouter(prefix="/api/problems", tags=["problems"])


def problem_dict(problem: CommunityProblem) -> dict:
    return {
        "title": problem.title,
        "description": problem.description,
        "province": problem.province,
        "district": problem.district,
        "community": problem.community,
        "sector": problem.sector,
        "affected_population": problem.affected_population,
        "existing_attempts": problem.existing_attempts,
        "additional_context": problem.additional_context,
        "people_affected": problem.people_affected,
    }


@router.post("", status_code=201, response_model=ProblemOut)
def create_problem(payload: ProblemCreate, db: Session = Depends(get_db)):
    if payload.province_id:
        province = db.query(Province).filter(Province.id == payload.province_id).first()
        if not province:
            raise HTTPException(status_code=422, detail="Province not found")
    if payload.district_id:
        district = db.query(District).filter(District.id == payload.district_id).first()
        if not district:
            raise HTTPException(status_code=422, detail="District not found")
        if payload.province_id and district.province_id != payload.province_id:
            raise HTTPException(status_code=422, detail="District does not belong to the selected province")
    if payload.ward_id:
        ward = db.query(Ward).filter(Ward.id == payload.ward_id).first()
        if not ward:
            raise HTTPException(status_code=422, detail="Ward not found")
        if payload.district_id and ward.district_id != payload.district_id:
            raise HTTPException(status_code=422, detail="Ward does not belong to the selected district")
    problem = CommunityProblem(**payload.model_dump(), status="PENDING_ANALYSIS", verification_status="UNVERIFIED", is_demo=False, analysis_status="PENDING_ANALYSIS")
    db.add(problem)
    db.commit()
    db.refresh(problem)

    try:
        suggest_problem_clusters(db, problem)
    except Exception:
        db.rollback()
        db.refresh(problem)

    try:
        analysis = CaimexClient().analyze(problem_dict(problem))
    except CaimexMissingKeyError as exc:
        problem.analysis_status = "PENDING_ANALYSIS"
        problem.analysis_error = str(exc)
        db.commit()
        raise HTTPException(status_code=503, detail="AI analysis provider is not configured")
    except CaimexServiceError as exc:
        problem.analysis_status = "PENDING_ANALYSIS"
        problem.analysis_error = str(exc)
        db.commit()
        raise HTTPException(status_code=503, detail="AI analysis provider is unavailable")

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
