"""models.py - PostgreSQL schema (SQLAlchemy).

Tenant isolation: every health table carries user_id, and child rows reference their parent with a
composite (id, user_id) foreign key, so the database itself rejects a row that mixes two users.
"""

import uuid

from sqlalchemy import (
    ARRAY, BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey,
    ForeignKeyConstraint, Identity, Index, Integer, SmallInteger, String, Text, Time,
    UniqueConstraint, Uuid, func, text as sql,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship

TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


def _pk():
    return mapped_column(BigInteger, Identity(), primary_key=True)


def _user_fk(**kw):
    return mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kw)


def _created():
    return mapped_column(TS, nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id = _pk()
    email = mapped_column(String(254), nullable=False, unique=True)
    password_hash = mapped_column(Text, nullable=False)
    full_name = mapped_column(String(120), nullable=False, server_default="")
    role = mapped_column(String(16), nullable=False, server_default="patient")
    is_active = mapped_column(Boolean, nullable=False, server_default=sql("true"))
    email_verified_at = mapped_column(TS)
    timezone = mapped_column(String(64), nullable=False, server_default="Asia/Baghdad")
    language = mapped_column(String(2), nullable=False, server_default="en")
    token_version = mapped_column(Integer, nullable=False, server_default="0")
    created_at = _created()
    __table_args__ = (
        CheckConstraint("role IN ('patient','clinician','admin')", name="ck_users_role"),
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        CheckConstraint("language IN ('en','ar')", name="ck_users_language"),
    )


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = _user_fk(index=True)
    family_id = mapped_column(Uuid, nullable=False, index=True)
    token_hash = mapped_column(String(64), nullable=False, unique=True)
    user_agent = mapped_column(String(200))
    created_at = _created()
    expires_at = mapped_column(TS, nullable=False)
    rotated_at = mapped_column(TS)
    revoked_at = mapped_column(TS)


class OneTimeToken(Base):
    __tablename__ = "one_time_tokens"
    id = _pk()
    user_id = _user_fk(index=True)
    purpose = mapped_column(String(20), nullable=False)
    token_hash = mapped_column(String(64), nullable=False, unique=True)
    created_at = _created()
    expires_at = mapped_column(TS, nullable=False)
    used_at = mapped_column(TS)


class Drug(Base):
    __tablename__ = "drugs"
    id = _pk()
    rxcui = mapped_column(String(32), nullable=False, unique=True)
    name = mapped_column(Text, nullable=False)
    tty = mapped_column(String(16))
    uses = mapped_column(Text)
    warnings = mapped_column(Text)
    interactions = mapped_column(Text)
    info_source = mapped_column(String(32))
    info_fetched_at = mapped_column(TS)


Index("ix_drugs_lower_name", func.lower(Drug.name).label("lname"),
      postgresql_ops={"lname": "text_pattern_ops"})


class PatientProfile(Base):
    __tablename__ = "patient_profiles"
    user_id = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    age = mapped_column(SmallInteger)
    sex = mapped_column(String(1))
    weight_kg = mapped_column(Float)
    conditions = mapped_column(Text)
    allergies = mapped_column(Text)
    other_meds = mapped_column(Text)
    ai_consent = mapped_column(Boolean, nullable=False, server_default=sql("false"))
    updated_at = mapped_column(TS, nullable=False, server_default=func.now())


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    user_id = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    whatsapp_number = mapped_column(String(20), index=True)
    whatsapp_verified_at = mapped_column(TS)
    whatsapp_consent_at = mapped_column(TS)
    whatsapp_consent_version = mapped_column(String(20))
    whatsapp_enabled = mapped_column(Boolean, nullable=False, server_default=sql("false"))
    email_enabled = mapped_column(Boolean, nullable=False, server_default=sql("false"))
    followup_minutes = mapped_column(SmallInteger, nullable=False, server_default="0")
    otp_number = mapped_column(String(20))
    otp_hash = mapped_column(String(64))
    otp_expires_at = mapped_column(TS)
    otp_attempts = mapped_column(SmallInteger, nullable=False, server_default="0")
    updated_at = mapped_column(TS, nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint(
            "NOT whatsapp_enabled OR (whatsapp_number IS NOT NULL AND whatsapp_verified_at IS NOT NULL "
            "AND whatsapp_consent_at IS NOT NULL)", name="ck_whatsapp_needs_consent"),
        CheckConstraint("followup_minutes BETWEEN 0 AND 25", name="ck_followup_minutes"),
    )


class Medicine(Base):
    __tablename__ = "medicines"
    id = _pk()
    user_id = _user_fk()
    name = mapped_column(String(200), nullable=False)
    dose = mapped_column(String(120), nullable=False)
    instructions = mapped_column(String(1000), nullable=False, server_default="")
    quantity = mapped_column(Integer, nullable=False)
    low_threshold = mapped_column(Integer, nullable=False, server_default="5")
    start_date = mapped_column(Date, nullable=False)
    end_date = mapped_column(Date)
    drug_id = mapped_column(BigInteger, ForeignKey("drugs.id", ondelete="SET NULL"))
    planned_until = mapped_column(TS)
    review_status = mapped_column(String(12), nullable=False, server_default="queued")
    review_attempts = mapped_column(SmallInteger, nullable=False, server_default="0")
    review_next_at = mapped_column(TS, nullable=False, server_default=func.now())
    created_at = _created()
    updated_at = mapped_column(TS, nullable=False, server_default=func.now())
    schedules = relationship("Schedule", lazy="selectin", order_by="Schedule.time_of_day",
                             cascade="all, delete-orphan", passive_deletes=True)
    review = relationship("AIReview", lazy="selectin", uselist=False, viewonly=True)
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_medicines_id_user"),
        CheckConstraint("quantity >= 0 AND low_threshold >= 0", name="ck_medicines_quantity"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_medicines_dates"),
        CheckConstraint("review_status IN ('queued','working','done','failed')", name="ck_review_status"),
        Index("ix_medicines_user_name", "user_id", "name"),
        Index("ix_medicines_planned", "planned_until"),
        Index("ix_medicines_review_queue", "review_next_at",
              postgresql_where=sql("review_status IN ('queued','working')")),
    )


def _medicine_fk():
    return ForeignKeyConstraint(["medicine_id", "user_id"], ["medicines.id", "medicines.user_id"],
                                ondelete="CASCADE")


class Schedule(Base):
    __tablename__ = "schedules"
    id = _pk()
    user_id = mapped_column(BigInteger, nullable=False)
    medicine_id = mapped_column(BigInteger, nullable=False)
    time_of_day = mapped_column(Time, nullable=False)
    frequency = mapped_column(String(10), nullable=False, server_default="daily")
    days_of_week = mapped_column(ARRAY(SmallInteger))       # 0 = Monday ... 6 = Sunday
    interval_days = mapped_column(SmallInteger)
    __table_args__ = (
        _medicine_fk(),
        Index("ix_schedules_medicine", "medicine_id"),
        CheckConstraint(
            "(frequency = 'daily') OR "
            "(frequency = 'weekly' AND cardinality(days_of_week) BETWEEN 1 AND 7) OR "
            "(frequency = 'interval' AND interval_days BETWEEN 2 AND 90)", name="ck_schedules_frequency"),
    )


class DoseEvent(Base):
    """One planned dose. The unique key makes planning idempotent across restarts and workers."""
    __tablename__ = "dose_events"
    id = _pk()
    user_id = mapped_column(BigInteger, nullable=False)
    medicine_id = mapped_column(BigInteger, nullable=False)
    due_at = mapped_column(TS, nullable=False)
    status = mapped_column(String(10), nullable=False, server_default="pending")
    snoozed_until = mapped_column(TS)
    responded_at = mapped_column(TS)
    enqueued_at = mapped_column(TS)
    followup_at = mapped_column(TS)
    __table_args__ = (
        _medicine_fk(),
        UniqueConstraint("medicine_id", "due_at", name="uq_dose_events_medicine_due"),
        UniqueConstraint("id", "user_id", name="uq_dose_events_id_user"),
        CheckConstraint("status IN ('pending','taken','missed','skipped')", name="ck_dose_status"),
        Index("ix_dose_events_user_due", "user_id", "due_at"),
        Index("ix_dose_events_pending_due", "due_at", postgresql_where=sql("status = 'pending'")),
        Index("ix_dose_events_to_enqueue", "due_at",
              postgresql_where=sql("status = 'pending' AND enqueued_at IS NULL")),
        Index("ix_dose_events_followup", "followup_at",
              postgresql_where=sql("status = 'pending' AND followup_at IS NOT NULL")),
    )


class Reminder(Base):
    """Persistent delivery queue and notification log."""
    __tablename__ = "reminders"
    id = _pk()
    user_id = mapped_column(BigInteger, nullable=False)
    dose_event_id = mapped_column(BigInteger, nullable=False)
    channel = mapped_column(String(10), nullable=False)
    kind = mapped_column(String(10), nullable=False, server_default="due")
    idempotency_key = mapped_column(String(120), nullable=False, unique=True)
    status = mapped_column(String(10), nullable=False, server_default="queued")
    attempts = mapped_column(SmallInteger, nullable=False, server_default="0")
    send_after = mapped_column(TS, nullable=False)
    locked_until = mapped_column(TS)
    provider_message_id = mapped_column(String(200), unique=True)
    provider_response = mapped_column(JSONB)
    error_code = mapped_column(String(60))
    created_at = _created()
    sent_at = mapped_column(TS)
    delivered_at = mapped_column(TS)
    read_at = mapped_column(TS)
    __table_args__ = (
        ForeignKeyConstraint(["dose_event_id", "user_id"], ["dose_events.id", "dose_events.user_id"],
                             ondelete="CASCADE"),
        CheckConstraint("status IN ('queued','sending','sent','delivered','read','failed','expired',"
                        "'cancelled','unknown')", name="ck_reminder_status"),
        Index("ix_reminders_queue", "send_after", postgresql_where=sql("status = 'queued'")),
        Index("ix_reminders_sending", "locked_until", postgresql_where=sql("status = 'sending'")),
        Index("ix_reminders_user_created", "user_id", "created_at"),
        Index("ix_reminders_event", "dose_event_id"),
    )


class Notice(Base):
    """In-app information messages (low stock)."""
    __tablename__ = "notices"
    id = _pk()
    user_id = mapped_column(BigInteger, nullable=False)
    medicine_id = mapped_column(BigInteger, nullable=False)
    kind = mapped_column(String(20), nullable=False)
    title = mapped_column(String(120), nullable=False)
    text = mapped_column(Text, nullable=False)
    created_at = _created()
    dismissed_at = mapped_column(TS)
    __table_args__ = (
        _medicine_fk(),
        Index("uq_notices_open", "medicine_id", "kind", unique=True,
              postgresql_where=sql("dismissed_at IS NULL")),
        Index("ix_notices_user", "user_id"),
    )


class AIReview(Base):
    __tablename__ = "ai_reviews"
    medicine_id = mapped_column(BigInteger, primary_key=True)
    user_id = mapped_column(BigInteger, nullable=False)
    usage_text = mapped_column(Text)
    benefits = mapped_column(Text)
    warnings = mapped_column(JSONB, nullable=False, server_default="[]")
    advice = mapped_column(Text)
    severity = mapped_column(String(10), nullable=False, server_default="info")
    source = mapped_column(String(40))
    reviewed_at = mapped_column(TS, nullable=False, server_default=func.now())
    __table_args__ = (_medicine_fk(),)


class Conversation(Base):
    __tablename__ = "conversations"
    id = _pk()
    user_id = _user_fk()
    title = mapped_column(String(120), nullable=False, server_default="")
    created_at = _created()
    updated_at = mapped_column(TS, nullable=False, server_default=func.now())
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_conversations_id_user"),
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = _pk()
    user_id = mapped_column(BigInteger, nullable=False)
    conversation_id = mapped_column(BigInteger, nullable=False)
    role = mapped_column(String(10), nullable=False)
    text = mapped_column(Text, nullable=False)
    meta = mapped_column(JSONB)
    created_at = _created()
    __table_args__ = (
        ForeignKeyConstraint(["conversation_id", "user_id"], ["conversations.id", "conversations.user_id"],
                             ondelete="CASCADE"),
        CheckConstraint("role IN ('user','assistant')", name="ck_chat_role"),
        Index("ix_chat_messages_conversation", "conversation_id", "id"),
    )


class CareLink(Base):
    """A patient's explicit, revocable permission for one clinician to read their adherence."""
    __tablename__ = "care_links"
    id = _pk()
    patient_id = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    clinician_email = mapped_column(String(254), nullable=False, index=True)
    created_at = _created()
    __table_args__ = (UniqueConstraint("patient_id", "clinician_email", name="uq_care_links"),)


class Device(Base):
    """A home alarm (ESP32). It signs in with its own key; only the hash is stored."""
    __tablename__ = "devices"
    id = _pk()
    user_id = _user_fk(index=True)
    name = mapped_column(String(40), nullable=False)
    key_hash = mapped_column(String(64), nullable=False, unique=True)
    last_seen_at = mapped_column(TS)
    created_at = _created()


class PushSubscription(Base):
    """A browser that receives notifications. Its address works like a password, so no answer ever contains it."""
    __tablename__ = "push_subscriptions"
    id = _pk()
    user_id = _user_fk(index=True)
    endpoint = mapped_column(Text, nullable=False, unique=True)
    p256dh = mapped_column(String(100), nullable=False)
    auth = mapped_column(String(40), nullable=False)
    created_at = _created()


class EmailJob(Base):
    __tablename__ = "email_jobs"
    id = _pk()
    recipient = mapped_column(String(254), nullable=False)
    subject = mapped_column(String(200), nullable=False)
    body = mapped_column(Text)                 # cleared once sent: it can hold one-time links
    status = mapped_column(String(10), nullable=False, server_default="queued")
    attempts = mapped_column(SmallInteger, nullable=False, server_default="0")
    send_after = mapped_column(TS, nullable=False, server_default=func.now())
    locked_until = mapped_column(TS)
    last_error = mapped_column(String(100))
    created_at = _created()
    sent_at = mapped_column(TS)
    __table_args__ = (
        Index("ix_email_jobs_queue", "send_after", postgresql_where=sql("status IN ('queued','sending')")),
    )


class RateLimit(Base):
    __tablename__ = "rate_limits"
    key = mapped_column(String(160), primary_key=True)
    window_start = mapped_column(TS, primary_key=True)
    count = mapped_column(Integer, nullable=False)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    worker_id = mapped_column(String(100), primary_key=True)
    beat_at = mapped_column(TS, nullable=False)
