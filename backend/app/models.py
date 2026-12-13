import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=new_uuid)
    username = Column(String(64), unique=True, nullable=False)
    password_hash = Column(String(256), nullable=True)
    name = Column(String(120), nullable=False)
    role = Column(String(16), nullable=False)  # AGENT, L1_MGR, L2_MGR, EXEC
    pincodes = Column(JSON, nullable=False, default=list)
    dpd_buckets = Column(JSON, nullable=False, default=list)
    region_city = Column(String(80), nullable=True)
    region_state = Column(String(80), nullable=True)
    performance_score = Column(Float, nullable=False, default=80.0)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Case(Base):
    __tablename__ = "cases"

    id = Column(String(36), primary_key=True, default=new_uuid)
    portfolio_id = Column(String(40), nullable=False, default="NBFC_RETAIL_IN")
    account_no = Column(String(64), unique=True, nullable=False, index=True)
    borrower_name = Column(String(160), nullable=False)
    phone_encrypted = Column(Text, nullable=False)
    city = Column(String(80), nullable=False)
    state = Column(String(80), nullable=False)
    pincode = Column(String(10), nullable=False, index=True)
    loan_type = Column(String(60), nullable=False, default="Personal Loan")
    dpd = Column(Integer, nullable=False)
    dpd_bucket = Column(String(20), nullable=False)
    missed_emis = Column(Integer, nullable=False, default=1)
    emi_amount = Column(Float, nullable=False)
    overdue_amount = Column(Float, nullable=False)
    risk_score = Column(Float, nullable=False, default=0.0)
    risk_tier = Column(String(16), nullable=False, default="MEDIUM")
    risk_reasons = Column(JSON, nullable=False, default=list)
    next_best_action = Column(String(160), nullable=False, default="Review account")
    is_default = Column(Boolean, nullable=False, default=False)
    channel = Column(String(32), nullable=False)  # FIELD_AGENT | DIGITAL_SELF_CURE
    assigned_agent_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(24), nullable=False, default="OPEN")
    dispute_reason = Column(Text, nullable=True)
    dispute_owner_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    sentiment_label = Column(String(16), nullable=False, default="NEUTRAL")
    sentiment_score = Column(Float, nullable=False, default=0.0)
    retention_expires_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: utc_now() + timedelta(days=2555),
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    assigned_agent = relationship("User", foreign_keys=[assigned_agent_id])
    dispute_owner = relationship("User", foreign_keys=[dispute_owner_id])
    field_logs = relationship("FieldLog", back_populates="case", cascade="all, delete-orphan")
    promises = relationship("PromiseToPay", back_populates="case", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="case", cascade="all, delete-orphan")
    nudges = relationship("Nudge", back_populates="case", cascade="all, delete-orphan")


class FieldLog(Base):
    __tablename__ = "field_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    client_event_uuid = Column(String(64), unique=True, nullable=False, index=True)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    visit_type = Column(String(24), nullable=False)  # FIELD_VISIT | PHONE_CALL | NOTE_ONLY
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)
    checked_in_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    note_text = Column(Text, nullable=True)
    note_language = Column(String(24), nullable=False, default="en")
    sentiment_label = Column(String(16), nullable=True)
    sentiment_score = Column(Float, nullable=True)
    synced_from_offline = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    case = relationship("Case", back_populates="field_logs")
    agent = relationship("User")


class PromiseToPay(Base):
    __tablename__ = "promises_to_pay"

    id = Column(String(36), primary_key=True, default=new_uuid)
    client_event_uuid = Column(String(64), unique=True, nullable=False, index=True)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    promised_amount = Column(Float, nullable=False)
    promised_date = Column(Date, nullable=False)
    status = Column(String(16), nullable=False, default="PENDING")  # PENDING | KEPT | BROKEN
    escalated_to_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    escalation_level = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    case = relationship("Case", back_populates="promises")
    agent = relationship("User", foreign_keys=[agent_id])
    escalated_to = relationship("User", foreign_keys=[escalated_to_id])


class Payment(Base):
    __tablename__ = "payments"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    gateway_txn_id = Column(String(100), unique=True, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    method = Column(String(24), nullable=False)  # UPI | CASH_FIELD | PAYMENT_LINK | CARD
    status = Column(String(16), nullable=False, default="INITIATED")  # INITIATED | CONFIRMED | FAILED
    receipt_no = Column(String(64), unique=True, nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    case = relationship("Case", back_populates="payments")


class Nudge(Base):
    __tablename__ = "nudges"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(16), nullable=False)  # SMS | WHATSAPP | EMAIL
    payment_link = Column(Text, nullable=False)
    message_body = Column(Text, nullable=False)
    status = Column(String(16), nullable=False)  # SENT | BLOCKED
    sent_at = Column(DateTime(timezone=True), nullable=True)
    blocked_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    case = relationship("Case", back_populates="nudges")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    actor_role = Column(String(16), nullable=False)
    action = Column(String(64), nullable=False, index=True)
    old_state = Column(JSON, nullable=True)
    new_state = Column(JSON, nullable=True)
    prev_hash = Column(String(64), nullable=True)
    row_hash = Column(String(64), nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)


class LearningEvent(Base):
    __tablename__ = "learning_events"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True)
    outcome_type = Column(String(32), nullable=False)
    previous_weights = Column(JSON, nullable=False)
    new_weights = Column(JSON, nullable=False)
    delta_summary = Column(Text, nullable=False)
    manager_reviewed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class SystemConfig(Base):
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, default=1)
    default_emi_threshold = Column(Integer, nullable=False, default=3)
    quiet_start_hour = Column(Integer, nullable=False, default=19)  # 7 PM
    quiet_end_hour = Column(Integer, nullable=False, default=8)     # 8 AM
    max_nudges_per_week = Column(Integer, nullable=False, default=3)
    risk_weights = Column(
        JSON,
        nullable=False,
        default=lambda: {
            "dpd": 0.35,
            "missed_emis": 0.25,
            "overdue_amount": 0.20,
            "broken_ptps": 0.15,
            "negative_sentiment": 0.05,
        },
    )
    data_retention_days = Column(Integer, nullable=False, default=2555)
    simulated_hour_override = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
