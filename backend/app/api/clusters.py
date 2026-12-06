import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ClusterAuditLog, ClusterMembership, CommunityProblem, ProblemCluster
from ..schemas import (
    ClusterMerge,
    ClusterMembershipCreate,
    ClusterMembershipOut,
    ClusterOut,
    ClusterReview,
    PaginatedClusterOut,
)

router = APIRouter(prefix="/api/clusters", tags=["clusters"])


def require_admin(x_admin_key: str | None) -> str:
    admin_key = os.getenv("ADMIN_API_KEY", "")
    environment = os.getenv("APP_ENV", "development").strip().lower()
    if environment in {"production", "prod"} and not admin_key:
        raise HTTPException(status_code=503, detail="Administrative authentication is not configured")
    if admin_key and x_admin_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin key required")
    return "admin" if admin_key else "development-admin"


def cluster_summary(cluster: ProblemCluster, db: Session) -> dict:
    memberships = db.query(ClusterMembership).filter(
        ClusterMembership.cluster_id == cluster.id,
        ClusterMembership.review_status != "REMOVED",
    ).all()
    problem_ids = [membership.problem_id for membership in memberships]
    problems = db.query(CommunityProblem).filter(CommunityProblem.id.in_(problem_ids)).all() if problem_ids else []

    provinces = sorted({problem.province_name for problem in problems if problem.province_name})
    districts = sorted({problem.district_name for problem in problems if problem.district_name})
    themes = sorted({problem.sector for problem in problems if problem.sector})

    return {
        "id": cluster.id,
        "title": cluster.title,
        "core_problem": cluster.core_problem,
        "description": cluster.description,
        "category": cluster.category,
        "status": cluster.status,
        "verification_status": cluster.verification_status,
        "ai_generated_insights": cluster.ai_generated_insights,
        "created_at": cluster.created_at,
        "updated_at": cluster.updated_at,
        "member_count": len(problems),
        "provinces": provinces,
        "districts": districts,
        "common_themes": themes,
        "memberships": [
            {
                "id": membership.id,
                "problem_id": membership.problem_id,
                "similarity_score": membership.similarity_score,
                "match_reason": membership.match_reason,
                "review_status": membership.review_status,
                "created_at": membership.created_at,
            }
            for membership in memberships
        ],
    }


@router.get("", response_model=list[ClusterOut] | PaginatedClusterOut)
def list_clusters(
    province: str | None = None,
    district: str | None = None,
    category: str | None = None,
    status: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(ProblemCluster)
    if category:
        query = query.filter(ProblemCluster.category.ilike(f"%{category}%"))
    if status:
        query = query.filter(ProblemCluster.status == status)

    clusters = query.order_by(
        ProblemCluster.updated_at.desc(),
        ProblemCluster.id.asc(),
    ).all()
    summaries = [cluster_summary(cluster, db) for cluster in clusters]

    if province:
        summaries = [item for item in summaries if province.lower() in [name.lower() for name in item["provinces"]]]
    if district:
        summaries = [item for item in summaries if district.lower() in [name.lower() for name in item["districts"]]]
    if limit is not None or offset is not None:
        total = len(summaries)
        page_limit = limit if limit is not None else 100
        page_offset = offset if offset is not None else 0
        return PaginatedClusterOut(
            items=summaries[page_offset:page_offset + page_limit],
            total=total,
            limit=page_limit,
            offset=page_offset,
        )
    return summaries


@router.get("/{cluster_id}", response_model=ClusterOut)
def get_cluster(cluster_id: str, db: Session = Depends(get_db)):
    cluster = db.query(ProblemCluster).filter(ProblemCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")
    return cluster_summary(cluster, db)


@router.post("/{cluster_id}/membership", response_model=ClusterMembershipOut)
def add_membership(cluster_id: str, payload: ClusterMembershipCreate, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    require_admin(x_admin_key)
    cluster = db.query(ProblemCluster).filter(ProblemCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")
    problem = db.query(CommunityProblem).filter(CommunityProblem.id == payload.problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    existing = db.query(ClusterMembership).filter(
        ClusterMembership.cluster_id == cluster_id,
        ClusterMembership.problem_id == payload.problem_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Problem is already assigned to this cluster")

    membership = ClusterMembership(
        cluster_id=cluster_id,
        problem_id=payload.problem_id,
        similarity_score=payload.similarity_score,
        match_reason=payload.match_reason,
        review_status="PENDING_REVIEW",
    )
    db.add(membership)
    db.add(ClusterAuditLog(cluster_id=cluster.id, administrator="admin", action="MEMBERSHIP_ADDED", previous_status=None, new_status="PENDING_REVIEW", explanation=payload.match_reason))
    db.commit()
    db.refresh(membership)
    return membership


@router.patch("/{cluster_id}/review", response_model=ClusterOut)
def review_cluster(cluster_id: str, payload: ClusterReview, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    administrator = require_admin(x_admin_key)
    cluster = db.query(ProblemCluster).filter(ProblemCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")

    previous_status = cluster.status
    if payload.status:
        cluster.status = payload.status
    if payload.verification_status:
        cluster.verification_status = payload.verification_status
    db.add(ClusterAuditLog(
        cluster_id=cluster.id,
        administrator=administrator,
        action="CLUSTER_REVIEW",
        previous_status=previous_status,
        new_status=cluster.status,
        explanation=payload.explanation,
    ))
    db.commit()
    db.refresh(cluster)
    return cluster_summary(cluster, db)


@router.patch("/{cluster_id}/memberships/{membership_id}/{action}", response_model=ClusterMembershipOut)
def review_membership(cluster_id: str, membership_id: str, action: str, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    administrator = require_admin(x_admin_key)
    membership = db.query(ClusterMembership).filter(
        ClusterMembership.id == membership_id,
        ClusterMembership.cluster_id == cluster_id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Cluster membership not found")

    allowed = {"approve": "APPROVED", "reject": "REJECTED", "remove": "REMOVED"}
    if action not in allowed:
        raise HTTPException(status_code=422, detail="Invalid membership action")

    previous_status = membership.review_status
    membership.review_status = allowed[action]
    db.add(ClusterAuditLog(
        cluster_id=cluster_id,
        administrator=administrator,
        action=f"MEMBERSHIP_{action.upper()}",
        previous_status=previous_status,
        new_status=membership.review_status,
        explanation=None,
    ))
    db.commit()
    db.refresh(membership)
    return membership


@router.post("/{cluster_id}/merge", response_model=ClusterOut)
def merge_clusters(cluster_id: str, payload: ClusterMerge, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    administrator = require_admin(x_admin_key)
    source = db.query(ProblemCluster).filter(ProblemCluster.id == cluster_id).first()
    target = db.query(ProblemCluster).filter(ProblemCluster.id == payload.target_cluster_id).first()
    if not source or not target:
        raise HTTPException(status_code=404, detail="Source or target cluster not found")
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="A cluster cannot be merged with itself")

    source_memberships = db.query(ClusterMembership).filter(
        ClusterMembership.cluster_id == source.id,
        ClusterMembership.review_status != "REMOVED",
    ).all()
    for membership in source_memberships:
        duplicate = db.query(ClusterMembership).filter(
            ClusterMembership.cluster_id == target.id,
            ClusterMembership.problem_id == membership.problem_id,
        ).first()
        if duplicate:
            db.delete(membership)
        else:
            membership.cluster_id = target.id

    previous_status = source.status
    source.status = "ARCHIVED"
    source.verification_status = "MERGED"
    db.add(ClusterAuditLog(cluster_id=source.id, administrator=administrator, action="CLUSTER_MERGED", previous_status=previous_status, new_status="ARCHIVED", explanation=payload.explanation))
    db.add(ClusterAuditLog(cluster_id=target.id, administrator=administrator, action="CLUSTER_RECEIVED_MERGE", previous_status=target.status, new_status=target.status, explanation=payload.explanation))
    db.commit()
    return cluster_summary(target, db)


@router.post("/{cluster_id}/separate/{membership_id}", response_model=ClusterOut)
def separate_membership(cluster_id: str, membership_id: str, db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)):
    administrator = require_admin(x_admin_key)
    membership = db.query(ClusterMembership).filter(
        ClusterMembership.id == membership_id,
        ClusterMembership.cluster_id == cluster_id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Cluster membership not found")

    membership.review_status = "REMOVED"
    db.add(ClusterAuditLog(cluster_id=cluster_id, administrator=administrator, action="MEMBERSHIP_SEPARATED", previous_status="APPROVED", new_status="REMOVED", explanation="Administrator separated this report from the cluster"))
    db.commit()
    return cluster_summary(db.query(ProblemCluster).filter(ProblemCluster.id == cluster_id).first(), db)
