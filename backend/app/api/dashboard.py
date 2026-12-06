from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ChallengeInterest, ClusterMembership, CommunityProblem, ProblemCluster, SolutionProposal

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def distribution(items: list[str]) -> list[dict]:
    return [{"label": label, "count": count} for label, count in Counter(items).most_common()]


@router.get("")
def dashboard(db: Session = Depends(get_db)):
    problems = db.query(CommunityProblem).all()
    genuine = [problem for problem in problems if not problem.is_demo]
    demo = [problem for problem in problems if problem.is_demo]
    provinces = [problem.province for problem in genuine if problem.province]
    districts = [problem.district for problem in genuine if problem.district]
    wards = [problem.ward_ref.name for problem in genuine if problem.ward_ref and problem.ward_ref.name]
    sectors = [problem.sector for problem in genuine if problem.sector]
    demo_provinces = [problem.province for problem in demo if problem.province]
    demo_sectors = [problem.sector for problem in demo if problem.sector]
    statuses = [problem.status for problem in genuine if problem.status]
    verification = [problem.verification_status for problem in genuine if problem.verification_status]
    genuine_membership_query = db.query(ClusterMembership).join(
        CommunityProblem,
        ClusterMembership.problem_id == CommunityProblem.id,
    ).filter(
        ClusterMembership.review_status != "REMOVED",
        CommunityProblem.is_demo == False,
    )
    genuine_cluster_ids = [
        row[0]
        for row in genuine_membership_query.with_entities(ClusterMembership.cluster_id).distinct().all()
    ]
    genuine_clusters = (
        db.query(ProblemCluster).filter(ProblemCluster.id.in_(genuine_cluster_ids)).all()
        if genuine_cluster_ids
        else []
    )
    return {
        "total_problems": len(problems),
        "genuine_problems": len(genuine),
        "demo_problems": len(demo),
        "pending_analysis": sum(1 for problem in genuine if problem.analysis_status == "PENDING_ANALYSIS"),
        "completed_analysis": sum(1 for problem in genuine if problem.analysis_status == "COMPLETED"),
        "total_proposals": db.query(SolutionProposal).join(
            CommunityProblem,
            SolutionProposal.problem_id == CommunityProblem.id,
        ).filter(CommunityProblem.is_demo == False).count(),
        "total_interests": db.query(ChallengeInterest).join(
            CommunityProblem,
            ChallengeInterest.problem_id == CommunityProblem.id,
        ).filter(CommunityProblem.is_demo == False).count(),
        "total_clusters": len(genuine_clusters),
        "verified_clusters": sum(1 for cluster in genuine_clusters if cluster.verification_status == "VERIFIED"),
        "pending_cluster_reviews": sum(1 for cluster in genuine_clusters if cluster.status == "PENDING_REVIEW"),
        "associated_cluster_submissions": genuine_membership_query.count(),
        "province_distribution": distribution(provinces),
        "district_distribution": distribution(districts),
        "ward_distribution": distribution(wards),
        "demo_province_distribution": distribution(demo_provinces),
        "cluster_category_distribution": distribution([cluster.category for cluster in genuine_clusters if cluster.category]),
        "sector_distribution": distribution(sectors),
        "demo_sector_distribution": distribution(demo_sectors),
        "status_distribution": distribution(statuses),
        "verification_distribution": distribution(verification),
    }
