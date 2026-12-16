from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Role = Literal["broker", "policyholder"]


class DemoSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    business_name: Name
    email: EmailStr


class CustomerView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    business_name: str
    email: str


class PolicyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: UUID
    coverage_name: Name
    start_date: date
    end_date: date
    full_term_premium_cents: int = Field(strict=True, gt=0, le=2**63 - 1)

    @model_validator(mode="after")
    def valid_term(self):
        if self.end_date <= self.start_date:
            raise ValueError("Policy end must follow its start")
        return self


class CoverageView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    effective_date: date
    full_term_premium_cents: int


class PolicySummary(BaseModel):
    id: UUID
    policy_number: str
    customer: CustomerView
    start_date: date
    end_date: date
    cancelled_effective_date: date | None
    status: Literal["upcoming", "active", "cancelled", "expired"]
    balance_cents: int
    net_premium_cents: int
    net_paid_cents: int


class PolicyDetail(PolicySummary):
    coverages: list[CoverageView]


class StatementLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    posted_sequence: int
    created_at: datetime
    coverage_id: UUID | None
    policy_event_id: UUID | None
    payment_operation_id: UUID | None
    original_entry_id: UUID | None
    entry_type: str
    description: str
    amount_cents: int
    calculation: dict | None
    running_balance_cents: int
    quickbooks_sync_status: str | None = None
    quickbooks_reference: str | None = None


class Statement(BaseModel):
    quickbooks_customer_id: str | None = None
    policy_id: UUID
    balance_cents: int
    entries: list[StatementLine]


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    coverage_id: UUID | None
    created_at: datetime
    event_type: str
    effective_date: date
    details: dict
    actor: str
    reason: str | None


class PaymentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    amount_cents: int
    status: str
    created_at: datetime
    updated_at: datetime
    stripe_checkout_session_id: str | None
    stripe_payment_intent_id: str | None
    failed_attempts: list[dict]


class Endorsement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coverage_name: Name
    effective_date: date
    full_term_premium_cents: int = Field(strict=True, gt=0, le=2**63 - 1)
    preview_token: str | None = None


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    effective_date: date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    preview_token: str | None = None


class ChangePreview(BaseModel):
    preview_token: str
    calculation: dict
    pending_checkout: bool


class RefundView(PaymentView):
    stripe_refund_id: str | None
    original_payment_id: UUID
    retry_of_id: UUID | None
    failure_reason: str | None


class Cancellation(Correction):
    """Same date, reason and preview fields as an effective date correction."""
