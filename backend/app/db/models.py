"""Persistent data model — Technical Plan v3 §9.

Modelling rules (§9):
- Hint-assisted correctness never counts as independent mastery.
- Observed facts are stored separately from model-inferred hypotheses.
- Prompted and unprompted reasoning are recorded separately.
- Provenance (model, prompt, curriculum versions) is kept for every event.
- Pseudonymous research IDs are kept separate from family identities.

The skeleton's API currently runs on the in-memory store (app/store/memory.py); swap in repositories over these
tables as each module is hardened. Generate the first migration with:
    alembic revision --autogenerate -m "initial schema" && alembic upgrade head
"""
from datetime import date, datetime
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def _id() -> str:
    return str(uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Identity, families, consent ----------
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    role: Mapped[str] = mapped_column(String(16))  # parent | student | reviewer | support | engineer
    display_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    locale: Mapped[str] = mapped_column(String(8), default="ar-EG")


class Family(TimestampMixin, Base):
    __tablename__ = "families"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    parent_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    country: Mapped[str] = mapped_column(String(2), default="EG")
    language: Mapped[str] = mapped_column(String(8), default="ar")


class StudentProfile(TimestampMixin, Base):
    __tablename__ = "student_profiles"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), index=True)
    grade: Mapped[str] = mapped_column(String(16))  # e.g. "prep1"
    research_id: Mapped[str] = mapped_column(String, default=_id, unique=True)  # pseudonymous, sent to providers


class Consent(TimestampMixin, Base):
    __tablename__ = "consents"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), index=True)
    scope: Mapped[str] = mapped_column(String(32))  # tutoring | research | whatsapp | ...
    granted: Mapped[bool] = mapped_column(Boolean)
    policy_version: Mapped[str] = mapped_column(String(32))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(TimestampMixin, Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    actor_user_id: Mapped[str | None] = mapped_column(String)
    action: Mapped[str] = mapped_column(String(64))
    resource: Mapped[str] = mapped_column(String(128))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class TutorSettings(TimestampMixin, Base):
    """Replaces teacher_preferences: parent + student controls (§7 Controls)."""
    __tablename__ = "tutor_settings"
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), primary_key=True)
    study_window: Mapped[dict] = mapped_column(JSON, default=dict)  # {"days": [...], "start": "17:00", "end": "20:00"}
    subject_limits: Mapped[dict] = mapped_column(JSON, default=dict)
    arabic_clarification: Mapped[bool] = mapped_column(Boolean, default=True)
    streaks_enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class StudentPreference(TimestampMixin, Base):
    __tablename__ = "student_preferences"
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), primary_key=True)
    hint_style: Mapped[str] = mapped_column(String(32), default="balanced")
    mission_length_min: Mapped[int] = mapped_column(Integer, default=10)
    interests: Mapped[list] = mapped_column(JSON, default=list)


class StudentCalendar(TimestampMixin, Base):
    """Replaces class_calendar: class topics and quiz dates entered by the student or parent."""
    __tablename__ = "student_calendar"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # class_topic | quiz | exam
    on_date: Mapped[date] = mapped_column(Date)
    objective_ids: Mapped[list] = mapped_column(JSON, default=list)


class Goal(TimestampMixin, Base):
    __tablename__ = "goals"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    type: Mapped[str] = mapped_column(String(32))
    target_date: Mapped[date | None] = mapped_column(Date)
    topic: Mapped[str | None] = mapped_column(String(64))


# ---------- Curriculum and content ----------
class CurriculumVersion(TimestampMixin, Base):
    __tablename__ = "curriculum_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # e.g. "eg-prep1-math-en-2026t1"
    description: Mapped[str] = mapped_column(Text)


class Objective(Base):
    __tablename__ = "objectives"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    curriculum_version_id: Mapped[str] = mapped_column(ForeignKey("curriculum_versions.id"))
    unit: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(255))


class Item(TimestampMixin, Base):
    __tablename__ = "items"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)  # problem, hidden solution, hints, misconceptions — see content/schema
    difficulty: Mapped[int] = mapped_column(Integer)
    exam_style: Mapped[bool] = mapped_column(Boolean, default=False)
    review_status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | reviewed | retired
    reviewed_by: Mapped[str | None] = mapped_column(String)


class ItemReasoningTag(Base):
    __tablename__ = "item_reasoning_tags"
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"), primary_key=True)
    move: Mapped[str] = mapped_column(String(32), primary_key=True)


class RagChunk(TimestampMixin, Base):
    """Retrieval index (§8): text and figure chunks with rights, provenance and version references.

    rights = student_facing (our teacher-written content) | reference_only (ministry/third-party; never shown
    to students). See app/rag/.
    """
    __tablename__ = "rag_chunks"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128), index=True)
    source_title: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(16))  # text | explanation | worked_example | figure | diagram
    text: Mapped[str] = mapped_column(Text)
    rights: Mapped[str] = mapped_column(String(16), index=True)
    content_version: Mapped[str] = mapped_column(String(32))
    objective_ids: Mapped[list] = mapped_column(JSON, default=list)
    lesson_ref: Mapped[str | None] = mapped_column(String(16), index=True)
    page: Mapped[int | None] = mapped_column(Integer)
    figure_path: Mapped[str | None] = mapped_column(String(255))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    embedding: Mapped[list[float]] = mapped_column(Vector(1024))


class ContentReviewFlag(TimestampMixin, Base):
    __tablename__ = "content_review_flags"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    source: Mapped[str] = mapped_column(String(32))  # offbank_unverified | leak_check | parent_report | ...
    ref: Mapped[str] = mapped_column(String)
    note: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------- Learning activity ----------
class TutorSession(TimestampMixin, Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    mode: Mapped[str] = mapped_column(String(16))  # mission | quiz_prep | homework | explore
    origin: Mapped[str] = mapped_column(String(16))  # planned | voluntary | homework  (§6)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attempt(TimestampMixin, Base):
    __tablename__ = "attempts"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    item_id: Mapped[str] = mapped_column(String, index=True)
    answer_text: Mapped[str] = mapped_column(Text)
    correct: Mapped[bool] = mapped_column(Boolean)
    hint_level_at_attempt: Mapped[int] = mapped_column(Integer)  # >0 => hint-assisted, never independent mastery
    misconception_code: Mapped[str | None] = mapped_column(String(32))


class TutoringEvent(TimestampMixin, Base):
    __tablename__ = "tutoring_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    move: Mapped[str] = mapped_column(String(32))
    hint_level: Mapped[int] = mapped_column(Integer)
    reasoning_tags: Mapped[list] = mapped_column(JSON, default=list)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    used_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    curriculum_version: Mapped[str] = mapped_column(String(64))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)


class MasteryEstimate(Base):
    __tablename__ = "mastery_estimates"
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id"), primary_key=True)
    p_mastery: Mapped[float] = mapped_column(Float)
    independent_correct: Mapped[int] = mapped_column(Integer, default=0)
    assisted_correct: Mapped[int] = mapped_column(Integer, default=0)
    evidence_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MisconceptionHypothesis(TimestampMixin, Base):
    """Model-inferred — stored separately from observed attempts."""
    __tablename__ = "misconception_hypotheses"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float] = mapped_column(Float)
    evidence_attempt_ids: Mapped[list] = mapped_column(JSON, default=list)


class ReasoningObservation(TimestampMixin, Base):
    __tablename__ = "reasoning_observations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    move: Mapped[str] = mapped_column(String(32))
    score: Mapped[int] = mapped_column(Integer)  # 0 absent | 1 partial | 2 clear
    prompted: Mapped[bool] = mapped_column(Boolean)  # only unprompted counts as a habit
    scorer: Mapped[str] = mapped_column(String(16))  # auto | model | reviewer


class EngagementSignal(TimestampMixin, Base):
    __tablename__ = "engagement_signals"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # just_tell_me | long_pause | rapid_guess | abandon
    session_id: Mapped[str | None] = mapped_column(String)


class HomeworkSubmission(TimestampMixin, Base):
    __tablename__ = "homework_submissions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    source: Mapped[str] = mapped_column(String(8))  # typed | photo
    parsed_text: Mapped[str] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean)
    off_bank: Mapped[bool] = mapped_column(Boolean)


# ---------- Parent, billing, notifications, safety ----------
class ParentReport(TimestampMixin, Base):
    __tablename__ = "parent_reports"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), index=True)
    week: Mapped[str] = mapped_column(String(10))  # ISO week, e.g. 2026-W48
    content_ref: Mapped[str] = mapped_column(String)
    evidence_counts: Mapped[dict] = mapped_column(JSON, default=dict)
    sent_via: Mapped[str | None] = mapped_column(String(16))


class PlanFreeLimit(Base):
    __tablename__ = "plans_free_limits"
    plan: Mapped[str] = mapped_column(String(32), primary_key=True)
    weekly_session_cap: Mapped[int] = mapped_column(Integer)
    topic_cap: Mapped[int] = mapped_column(Integer)


class Subscription(TimestampMixin, Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), index=True)
    plan: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    price: Mapped[int] = mapped_column(Integer)  # minor units (piastres)
    currency: Mapped[str] = mapped_column(String(3), default="EGP")
    renewal_date: Mapped[date | None] = mapped_column(Date)
    gateway_ref: Mapped[str | None] = mapped_column(String)


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    recipient: Mapped[str] = mapped_column(String)
    channel: Mapped[str] = mapped_column(String(16))  # whatsapp | email | in_app
    template: Mapped[str] = mapped_column(String(64))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(32))


class SafeguardingEvent(TimestampMixin, Base):
    __tablename__ = "safeguarding_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.id"), index=True)
    type: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    action_taken: Mapped[str] = mapped_column(String(64))
    reviewed_by: Mapped[str | None] = mapped_column(String)


class JobQueue(TimestampMixin, Base):
    """Postgres-backed job queue (§4.1) — workers claim with SELECT ... FOR UPDATE SKIP LOCKED."""
    __tablename__ = "job_queue"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
