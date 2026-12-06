import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base


def uuid_string():
    return str(uuid.uuid4())


class TimestampMixin:
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=uuid_string)
    email = Column(String, unique=True, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, default="user", nullable=False)


class Country(Base, TimestampMixin):
    __tablename__ = "countries"
    id = Column(String, primary_key=True, default=uuid_string)
    name = Column(String, nullable=False, unique=True)
    code = Column(String, unique=True)
    active = Column(Boolean, default=True, nullable=False)
    source = Column(Text)


class Province(Base, TimestampMixin):
    __tablename__ = "provinces"
    id = Column(String, primary_key=True, default=uuid_string)
    country_id = Column(String, ForeignKey("countries.id"), nullable=False)
    name = Column(String, nullable=False)
    code = Column(String, unique=True)
    active = Column(Boolean, default=True, nullable=False)
    source = Column(Text)


class District(Base, TimestampMixin):
    __tablename__ = "districts"
    id = Column(String, primary_key=True, default=uuid_string)
    province_id = Column(String, ForeignKey("provinces.id"), nullable=False)
    name = Column(String, nullable=False)
    code = Column(String, unique=True)
    active = Column(Boolean, default=True, nullable=False)
    source = Column(Text)


class Ward(Base, TimestampMixin):
    __tablename__ = "wards"
    id = Column(String, primary_key=True, default=uuid_string)
    district_id = Column(String, ForeignKey("districts.id"), nullable=False)
    name = Column(String, nullable=False)
    code = Column(String, unique=True)
    active = Column(Boolean, default=True, nullable=False)
    source = Column(Text)


class Locality(Base, TimestampMixin):
    __tablename__ = "localities"
    id = Column(String, primary_key=True, default=uuid_string)
    ward_id = Column(String, ForeignKey("wards.id"), nullable=True)
    district_id = Column(String, ForeignKey("districts.id"), nullable=True)
    name = Column(String, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    source = Column(Text)


class CommunityProblem(Base, TimestampMixin):
    __tablename__ = "community_problems"
    id = Column(String, primary_key=True, default=uuid_string)
    country_id = Column(String, ForeignKey("countries.id"), index=True)
    country_ref = relationship("Country", foreign_keys=[country_id])
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    province = Column(String, nullable=False)
    district = Column(String, nullable=False)
    community = Column(String)
    province_id = Column(String, ForeignKey("provinces.id"), index=True)
    district_id = Column(String, ForeignKey("districts.id"), index=True)
    ward_id = Column(String, ForeignKey("wards.id"), index=True)
    locality_id = Column(String, ForeignKey("localities.id"))
    province_ref = relationship("Province", foreign_keys=[province_id])
    district_ref = relationship("District", foreign_keys=[district_id])
    ward_ref = relationship("Ward", foreign_keys=[ward_id])
    locality_ref = relationship("Locality", foreign_keys=[locality_id])

    @property
    def country_name(self):
        return self.country_ref.name if self.country_ref else "Zimbabwe"

    @property
    def province_name(self):
        return self.province_ref.name if self.province_ref else self.province

    @property
    def district_name(self):
        return self.district_ref.name if self.district_ref else self.district

    @property
    def ward_name(self):
        return self.ward_ref.name if self.ward_ref else None

    sector = Column(String, nullable=False)
    affected_population = Column(String)
    existing_attempts = Column(Text, nullable=False, default="")
    additional_context = Column(Text, nullable=False, default="")
    people_affected = Column(Integer)
    status = Column(String, default="PENDING_ANALYSIS", nullable=False)
    verification_status = Column(String, default="UNVERIFIED", nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    analysis_status = Column(String, default="PENDING_ANALYSIS", nullable=False)
    analysis_error = Column(Text)
    analysis_retry_status = Column(String, default="IDLE", nullable=False)
    analysis_retry_started_at = Column(DateTime)
    analysis_retry_attempt_count = Column(Integer, default=0, nullable=False)
    analysis_retry_window_started_at = Column(DateTime)

    analysis = relationship("ProblemAnalysis", back_populates="problem", uselist=False, cascade="all, delete-orphan")
    opportunities = relationship("InnovationOpportunity", back_populates="problem", cascade="all, delete-orphan")
    proposals = relationship("SolutionProposal", back_populates="problem", cascade="all, delete-orphan")
    interests = relationship("ChallengeInterest", back_populates="problem", cascade="all, delete-orphan")

    @property
    def province_name(self):
        return self.province_ref.name if self.province_ref else self.province

    @property
    def district_name(self):
        return self.district_ref.name if self.district_ref else self.district

    @property
    def ward_name(self):
        return self.ward_ref.name if self.ward_ref else None


class ProblemCluster(Base, TimestampMixin):
    __tablename__ = "problem_clusters"
    id = Column(String, primary_key=True, default=uuid_string)
    title = Column(String, nullable=False)
    core_problem = Column(Text, nullable=False)
    description = Column(Text, nullable=False, default="")
    category = Column(String, nullable=False)
    status = Column(String, nullable=False, default="PENDING_REVIEW", index=True)
    verification_status = Column(String, nullable=False, default="UNVERIFIED", index=True)
    ai_generated_insights = Column(Text, nullable=True)

    memberships = relationship("ClusterMembership", back_populates="cluster", cascade="all, delete-orphan")


class ClusterMembership(Base, TimestampMixin):
    __tablename__ = "cluster_memberships"
    __table_args__ = (UniqueConstraint("cluster_id", "problem_id", name="uq_cluster_problem_membership"),)

    id = Column(String, primary_key=True, default=uuid_string)
    cluster_id = Column(String, ForeignKey("problem_clusters.id"), nullable=False, index=True)
    problem_id = Column(String, ForeignKey("community_problems.id"), nullable=False, index=True)
    similarity_score = Column(Float, nullable=False, default=0.0)
    match_reason = Column(Text, nullable=False, default="")
    review_status = Column(String, nullable=False, default="PENDING_REVIEW", index=True)

    cluster = relationship("ProblemCluster", back_populates="memberships")
    problem = relationship("CommunityProblem")


class ClusterAuditLog(Base, TimestampMixin):
    __tablename__ = "cluster_audit_logs"
    id = Column(String, primary_key=True, default=uuid_string)
    cluster_id = Column(String, ForeignKey("problem_clusters.id"), nullable=False, index=True)
    administrator = Column(String, nullable=False, default="development-admin")
    action = Column(String, nullable=False)
    previous_status = Column(String, nullable=True)
    new_status = Column(String, nullable=True)
    explanation = Column(Text, nullable=True)


class ProblemAnalysis(Base, TimestampMixin):
    __tablename__ = "problem_analyses"
    id = Column(String, primary_key=True, default=uuid_string)
    problem_id = Column(String, ForeignKey("community_problems.id"), unique=True, nullable=False)
    classification = Column(String)
    summary = Column(Text)
    known_information = Column(Text)
    hypotheses = Column(Text)
    potential_impacts = Column(Text)
    missing_information = Column(Text)
    further_investigation = Column(Text)
    solution_brief = Column(Text)
    related_theme = Column(Text)
    raw_response = Column(Text)
    problem = relationship("CommunityProblem", back_populates="analysis")


class InnovationOpportunity(Base, TimestampMixin):
    __tablename__ = "innovation_opportunities"
    id = Column(String, primary_key=True, default=uuid_string)
    problem_id = Column(String, ForeignKey("community_problems.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text)
    approaches = Column(Text)
    skills = Column(Text)
    beneficiaries = Column(Text)
    considerations = Column(Text)
    limitations = Column(Text)
    risks = Column(Text)
    problem = relationship("CommunityProblem", back_populates="opportunities")


class SolutionProposal(Base, TimestampMixin):
    __tablename__ = "solution_proposals"
    id = Column(String, primary_key=True, default=uuid_string)
    problem_id = Column(String, ForeignKey("community_problems.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    problem_addressed = Column(Text)
    proposed_approach = Column(Text)
    technologies = Column(Text)
    skills_required = Column(Text)
    expected_beneficiaries = Column(Text)
    implementation_plan = Column(Text)
    potential_limitations = Column(Text)
    proposer_name = Column(String)
    proposer_email = Column(String)
    status = Column(String, default="SUBMITTED", nullable=False)
    problem = relationship("CommunityProblem", back_populates="proposals")


class ChallengeInterest(Base, TimestampMixin):
    __tablename__ = "challenge_interests"
    id = Column(String, primary_key=True, default=uuid_string)
    problem_id = Column(String, ForeignKey("community_problems.id"), nullable=False)
    person_name = Column(String)
    email = Column(String)
    organization = Column(String)
    message = Column(Text)
    problem = relationship("CommunityProblem", back_populates="interests")


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"
    id = Column(String, primary_key=True, default=uuid_string)
    actor = Column(String, nullable=False, default="system")
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=False)
    details = Column(Text)
