from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator
import json


class OpportunitySchema(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    approaches: list[str] = Field(default_factory=list, max_length=5)
    skills: list[str] = Field(default_factory=list, max_length=8)
    beneficiaries: list[str] = Field(default_factory=list, max_length=8)
    considerations: list[str] = Field(default_factory=list, max_length=8)
    limitations: list[str] = Field(default_factory=list, max_length=8)
    risks: list[str] = Field(default_factory=list, max_length=8)


class AIAnalysisSchema(BaseModel):
    classification: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=2000)
    known_information: list[str] = Field(default_factory=list, max_length=12)
    hypotheses: list[str] = Field(default_factory=list, max_length=8)
    potential_impacts: list[str] = Field(default_factory=list, max_length=8)
    missing_information: list[str] = Field(default_factory=list, max_length=12)
    further_investigation: list[str] = Field(default_factory=list, max_length=12)
    opportunities: list[OpportunitySchema] = Field(default_factory=list, max_length=3)
    solution_brief: str = Field(default="", max_length=3000)
    related_theme: list[str] = Field(default_factory=list, max_length=10)


class ProblemCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    country: str = Field(default="Zimbabwe", min_length=2, max_length=100)
    country_id: Optional[str] = None
    province: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    community: Optional[str] = None
    province_id: Optional[str] = None
    district_id: Optional[str] = None
    ward_id: Optional[str] = None
    locality_id: Optional[str] = None
    sector: str = Field(min_length=2, max_length=100)
    affected_population: Optional[str] = None
    existing_attempts: str = ""
    additional_context: str = ""
    people_affected: Optional[int] = Field(default=None, ge=0)


class ProblemStatusUpdate(BaseModel):
    status: Optional[Literal["SUBMITTED", "PENDING_ANALYSIS", "AI_ANALYSED", "AWAITING_VERIFICATION", "VERIFIED", "REJECTED"]] = None
    verification_status: Optional[Literal["UNVERIFIED", "AWAITING_VERIFICATION", "VERIFIED", "REJECTED"]] = None


class InterestCreate(BaseModel):
    person_name: Optional[str] = None
    email: Optional[str] = None
    organization: Optional[str] = None
    message: Optional[str] = None


class ProposalCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    problem_addressed: str = ""
    proposed_approach: str = ""
    technologies: str = ""
    skills_required: str = ""
    expected_beneficiaries: str = ""
    implementation_plan: str = ""
    potential_limitations: str = ""
    proposer_name: Optional[str] = None
    proposer_email: Optional[str] = None


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: Optional[str] = None
    approaches: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    beneficiaries: list[str] = Field(default_factory=list)
    considerations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

    @field_validator("approaches", "skills", "beneficiaries", "considerations", "limitations", "risks", mode="before")
    @classmethod
    def decode_json_list(cls, value):
        if value is None:
            return []
        if isinstance(value, list):
            return value
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, json.JSONDecodeError):
            return []


class ChallengeBriefOut(BaseModel):
    status: Literal["AVAILABLE", "INCOMPLETE", "NOT_ANALYSED", "PROVIDER_UNAVAILABLE"]
    problem_summary: str = ""
    possible_contributing_factors: list[str] = Field(default_factory=list, max_length=8)
    innovation_directions: list[str] = Field(default_factory=list, max_length=3)
    investigation_questions: list[str] = Field(default_factory=list, max_length=12)
    limitations: list[str] = Field(default_factory=list, max_length=12)


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    classification: Optional[str] = None
    summary: Optional[str] = None
    known_information: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    potential_impacts: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    further_investigation: list[str] = Field(default_factory=list)
    solution_brief: Optional[str] = None
    related_theme: list[str] = Field(default_factory=list)

    @field_validator("known_information", "hypotheses", "potential_impacts", "missing_information", "further_investigation", "related_theme", mode="before")
    @classmethod
    def decode_json_list(cls, value):
        if value is None:
            return []
        if isinstance(value, list):
            return value
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, json.JSONDecodeError):
            return []


class ProblemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    country_id: Optional[str] = None
    country_name: Optional[str] = None
    title: str
    description: str
    province: str
    district: str
    province_name: Optional[str] = None
    district_name: Optional[str] = None
    ward_name: Optional[str] = None
    community: Optional[str] = None
    province_id: Optional[str] = None
    district_id: Optional[str] = None
    ward_id: Optional[str] = None
    locality_id: Optional[str] = None
    sector: str
    affected_population: Optional[str] = None
    existing_attempts: str
    additional_context: str
    people_affected: Optional[int] = None
    status: str
    verification_status: str
    is_demo: bool
    analysis_status: str
    analysis_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    analysis: Optional[AnalysisOut] = None
    opportunities: list[OpportunityOut] = Field(default_factory=list)


class ClusterMembershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    problem_id: str
    similarity_score: float
    match_reason: str
    review_status: str
    created_at: datetime


class ClusterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    core_problem: str
    description: str
    category: str
    status: str
    verification_status: str
    created_at: datetime
    updated_at: datetime
    memberships: list[ClusterMembershipOut] = Field(default_factory=list)
    member_count: int = 0
    provinces: list[str] = Field(default_factory=list)
    districts: list[str] = Field(default_factory=list)
    common_themes: list[str] = Field(default_factory=list)


class PaginatedProblemOut(BaseModel):
    items: list[ProblemOut]
    total: int
    limit: int
    offset: int


class PaginatedClusterOut(BaseModel):
    items: list[ClusterOut]
    total: int
    limit: int
    offset: int


CLUSTER_STATUSES = Literal["PENDING_REVIEW", "VERIFIED", "REJECTED", "ARCHIVED"]
CLUSTER_VERIFICATION_STATUSES = Literal["UNVERIFIED", "AWAITING_VERIFICATION", "VERIFIED", "REJECTED"]


class ClusterMembershipCreate(BaseModel):
    problem_id: str = Field(min_length=1)
    similarity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    match_reason: str = ""


class ClusterReview(BaseModel):
    status: Optional[CLUSTER_STATUSES] = None
    verification_status: Optional[CLUSTER_VERIFICATION_STATUSES] = None
    explanation: Optional[str] = None


class ClusterMerge(BaseModel):
    target_cluster_id: str = Field(min_length=1)
    explanation: Optional[str] = None


class InteractionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    title: Optional[str] = None
    description: Optional[str] = None
    person_name: Optional[str] = None
    email: Optional[str] = None
    organization: Optional[str] = None
    message: Optional[str] = None
    created_at: datetime
