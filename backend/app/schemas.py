from datetime import date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


class UserOut(BaseModel):
    id: str
    username: str
    name: str
    role: str
    pincodes: List[str]
    dpd_buckets: List[str]
    region_city: Optional[str] = None
    region_state: Optional[str] = None
    performance_score: float
    active: bool

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email_or_username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CaseCreate(BaseModel):
    account_no: str
    borrower_name: str
    phone: str
    city: str
    state: str
    pincode: str
    loan_type: str = "Personal Loan"
    dpd: int = Field(ge=0)
    missed_emis: int = Field(ge=0, default=1)
    emi_amount: float = Field(gt=0)
    overdue_amount: float = Field(gt=0)
    portfolio_id: str = "NBFC_RETAIL_IN"


class CaseSummaryOut(BaseModel):
    id: str
    portfolio_id: str
    account_no: str
    borrower_name: str
    phone_masked: str
    city: str
    state: str
    pincode: str
    loan_type: str
    dpd: int
    dpd_bucket: str
    missed_emis: int
    emi_amount: float
    overdue_amount: float
    risk_score: float
    risk_tier: str
    risk_reasons: List[str]
    next_best_action: str
    is_default: bool
    channel: str
    assigned_agent_id: Optional[str] = None
    assigned_agent_name: Optional[str] = None
    status: str
    dispute_reason: Optional[str] = None
    dispute_owner_id: Optional[str] = None
    sentiment_label: str
    sentiment_score: float
    updated_at: datetime


class FieldLogOut(BaseModel):
    id: str
    client_event_uuid: str
    case_id: str
    agent_id: str
    agent_name: Optional[str] = None
    visit_type: str
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    checked_in_at: datetime
    note_text: Optional[str] = None
    note_language: str
    sentiment_label: Optional[str] = None
    sentiment_score: Optional[float] = None
    synced_from_offline: bool


class PromiseOut(BaseModel):
    id: str
    client_event_uuid: str
    case_id: str
    agent_id: Optional[str] = None
    promised_amount: float
    promised_date: date
    status: str
    escalated_to_id: Optional[str] = None
    escalation_level: int
    created_at: datetime


class PaymentOut(BaseModel):
    id: str
    case_id: str
    gateway_txn_id: str
    amount: float
    method: str
    status: str
    receipt_no: Optional[str] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime


class NudgeOut(BaseModel):
    id: str
    case_id: str
    channel: str
    payment_link: str
    message_body: str
    status: str
    sent_at: Optional[datetime] = None
    blocked_reason: Optional[str] = None
    created_at: datetime


class AuditLogOut(BaseModel):
    id: str
    case_id: Optional[str] = None
    actor_id: Optional[str] = None
    actor_role: str
    action: str
    old_state: Optional[Any] = None
    new_state: Optional[Any] = None
    timestamp: datetime


class CaseDetailOut(CaseSummaryOut):
    field_logs: List[FieldLogOut] = []
    promises: List[PromiseOut] = []
    payments: List[PaymentOut] = []
    nudges: List[NudgeOut] = []
    audit_logs: List[AuditLogOut] = []


class ReassignRequest(BaseModel):
    agent_id: str
    reason: Optional[str] = "Workload rebalance"


class DisputeRequest(BaseModel):
    reason: str
    route_to_user_id: Optional[str] = None


class CheckInRequest(BaseModel):
    client_event_uuid: str
    case_id: str
    visit_type: str = "FIELD_VISIT"
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    checked_in_at: Optional[datetime] = None
    note_text: Optional[str] = None
    note_language: str = "en"
    synced_from_offline: bool = False


class PromiseCreateRequest(BaseModel):
    client_event_uuid: str
    case_id: str
    promised_amount: float = Field(gt=0)
    promised_date: date

    @field_validator("promised_date")
    @classmethod
    def promised_date_not_in_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("promised_date cannot be in the past")
        return v


class OfflineSyncItem(BaseModel):
    kind: str  # "CHECK_IN" | "PTP"
    payload: dict


class OfflineSyncBatchRequest(BaseModel):
    items: List[OfflineSyncItem]


class NudgeSendRequest(BaseModel):
    case_id: str
    channel: str = "WHATSAPP"  # SMS | WHATSAPP | EMAIL
    custom_message: Optional[str] = None


class PaymentInitiateRequest(BaseModel):
    case_id: str
    amount: float = Field(gt=0)
    method: str = "PAYMENT_LINK"  # UPI | CASH_FIELD | PAYMENT_LINK | CARD


class PaymentWebhookRequest(BaseModel):
    gateway_txn_id: str
    status: str = "CONFIRMED"  # CONFIRMED | FAILED


class SystemConfigUpdate(BaseModel):
    default_emi_threshold: Optional[int] = Field(default=None, ge=1, le=12)
    quiet_start_hour: Optional[int] = Field(default=None, ge=0, le=23)
    quiet_end_hour: Optional[int] = Field(default=None, ge=0, le=23)
    max_nudges_per_week: Optional[int] = Field(default=None, ge=1, le=20)
    simulated_hour_override: Optional[int] = Field(default=None, ge=-1, le=23)
    data_retention_days: Optional[int] = Field(default=None, ge=30, le=3650)
