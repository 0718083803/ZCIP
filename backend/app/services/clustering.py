import os
import re
import json
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import ClusterMembership, CommunityProblem, ProblemCluster, ProblemAnalysis

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "by", "for", "from", "in",
    "is", "it", "of", "on", "our", "that", "the", "their", "this", "to", "we", "with",
}


@dataclass
class SimilarityResult:
    score: float
    reasons: list[str]


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {word for word in words if len(word) > 2 and word not in STOP_WORDS}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def similarity(problem_a: CommunityProblem, problem_b: CommunityProblem) -> SimilarityResult:
    text_a = f"{problem_a.title} {problem_a.description} {problem_a.additional_context or ''}"
    text_b = f"{problem_b.title} {problem_b.description} {problem_b.additional_context or ''}"
    tokens_a = _tokens(text_a)
    tokens_b = _tokens(text_b)

    text_score = _jaccard(tokens_a, tokens_b)
    title_score = _jaccard(_tokens(problem_a.title), _tokens(problem_b.title))

    category_match = (problem_a.sector or "").strip().lower() == (problem_b.sector or "").strip().lower()

    themes_a = set()
    themes_b = set()
    analyses = (problem_a.analysis, problem_b.analysis)
    for theme_index, analysis in enumerate(analyses):
        target = themes_a if theme_index == 0 else themes_b
        if not analysis:
            continue
        try:
            related = json.loads(analysis.related_theme or "[]")
            if isinstance(related, list):
                target.update(_tokens(" ".join(str(value) for value in related)))
        except (TypeError, json.JSONDecodeError):
            pass

    theme_score = _jaccard(themes_a, themes_b)

    score = (text_score * 0.45) + (title_score * 0.15) + (theme_score * 0.15)
    reasons = []

    if category_match:
        score += 0.20
        reasons.append("Matching challenge category")
    else:
        score -= 0.10
        reasons.append("Different challenge categories")

    if problem_a.province_id and problem_a.province_id == problem_b.province_id:
        score += 0.03
        reasons.append("Reported in the same province")
    if problem_a.district_id and problem_a.district_id == problem_b.district_id:
        score += 0.02
        reasons.append("Reported in the same district")

    if text_score >= 0.12:
        reasons.append("Similar reported problem language")
    if title_score >= 0.12:
        reasons.append("Similar challenge titles")
    if theme_score >= 0.12:
        reasons.append("Overlapping thematic keywords")

    score = max(0.0, min(1.0, round(score, 4)))
    if not reasons:
        reasons.append("Baseline text similarity only")
    return SimilarityResult(score=score, reasons=reasons)


def add_membership(db: Session, cluster_id: str, problem_id: str, score: float, reasons: list[str]) -> ClusterMembership | None:
    existing = db.query(ClusterMembership).filter(
        ClusterMembership.cluster_id == cluster_id,
        ClusterMembership.problem_id == problem_id,
    ).first()
    if existing:
        return existing

    membership = ClusterMembership(
        cluster_id=cluster_id,
        problem_id=problem_id,
        similarity_score=score,
        match_reason="; ".join(reasons),
        review_status="PENDING_REVIEW",
    )
    db.add(membership)
    db.flush()
    return membership


def suggest_problem_clusters(db: Session, problem: CommunityProblem) -> dict:
    low_threshold = float(os.getenv("CLUSTER_LOW_THRESHOLD", "0.35"))
    high_threshold = float(os.getenv("CLUSTER_HIGH_THRESHOLD", "0.55"))

    existing_problems = db.query(CommunityProblem).filter(CommunityProblem.id != problem.id).all()
    matches = []
    for existing in existing_problems:
        result = similarity(problem, existing)
        if result.score >= low_threshold:
            matches.append((existing, result))

    matches.sort(key=lambda item: item[1].score, reverse=True)

    if matches:
        best_problem, best_result = matches[0]

        cluster = None
        cluster_membership = db.query(ClusterMembership).filter(
            ClusterMembership.problem_id == best_problem.id,
            ClusterMembership.review_status != "REMOVED",
        ).first()
        if cluster_membership:
            cluster = db.query(ProblemCluster).filter(ProblemCluster.id == cluster_membership.cluster_id).first()

        if cluster:
            add_membership(db, cluster.id, problem.id, best_result.score, best_result.reasons)
            db.commit()
            return {"suggested": True, "cluster_id": cluster.id, "score": best_result.score, "confidence": "high" if best_result.score >= high_threshold else "low"}

        if best_result.score >= high_threshold:
            cluster = ProblemCluster(
                title=f"Recurring {problem.sector or 'community'} challenge",
                core_problem=problem.title,
                description=f"Potentially recurring reports involving: {problem.title}",
                category=problem.sector or "Other",
                status="PENDING_REVIEW",
                verification_status="UNVERIFIED",
                ai_generated_insights=json.dumps({
                    "method": "baseline token and category similarity",
                    "match_count": len(matches),
                    "highest_score": best_result.score,
                    "hypotheses": [],
                    "reliability_note": "Human review required. This is a similarity suggestion, not a verified finding.",
                }),
            )
            db.add(cluster)
            db.flush()
            add_membership(db, cluster.id, best_problem.id, best_result.score, [*best_result.reasons, "Existing report used to seed the suggested cluster"])
            add_membership(db, cluster.id, problem.id, best_result.score, best_result.reasons)
            db.commit()
            return {"suggested": True, "cluster_id": cluster.id, "score": best_result.score, "confidence": "high" if best_result.score >= high_threshold else "low"}

    db.commit()
    return {"suggested": False, "cluster_id": None, "score": matches[0][1].score if matches else 0.0, "confidence": "low"}
