"""Pydantic v2 domain models for invoices, settings, and deterministic engine results."""

from datetime import date
import math
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from engine.constants import DAYS_NO_AGREEMENT, DAYS_STATUTORY, DEFAULT_BANK_RATE


class Invoice(BaseModel):
    """Validated invoice input record."""

    invoice_no: str
    buyer_name: str
    buyer_gstin: Optional[str] = None
    buyer_email: Optional[str] = None
    buyer_whatsapp: Optional[str] = None
    invoice_date: date
    acceptance_date: Optional[date] = None
    acceptance_assumed: bool = False
    amount: float
    written_agreement: bool = False
    agreed_credit_days: Optional[int] = None
    credit_days_capped: bool = False
    paid_amount: float = 0.0
    payment_date: Optional[date] = None
    buyer_unresponsive: bool = False

    @field_validator("invoice_no")
    @classmethod
    def validate_invoice_no(cls, value: str) -> str:
        """Ensure invoice number is a non-empty string."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("invoice_no cannot be empty")
        return cleaned

    @field_validator("buyer_name")
    @classmethod
    def normalize_buyer_name(cls, value: str) -> str:
        """Strip, collapse whitespace, and title-case buyer_name for grouping."""
        cleaned = " ".join(value.strip().split()).title()
        if not cleaned:
            raise ValueError("buyer_name cannot be empty")
        return cleaned

    @field_validator("buyer_gstin")
    @classmethod
    def validate_gstin(cls, value: Optional[str]) -> Optional[str]:
        """Validate optional GSTIN as 15 alphanumeric characters."""
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if len(cleaned) != 15 or not cleaned.isalnum():
            raise ValueError("buyer_gstin must be 15 alphanumeric characters")
        return cleaned

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: float) -> float:
        """Ensure invoice amount is finite and strictly positive."""
        if not math.isfinite(value) or value <= 0:
            raise ValueError("amount must be greater than 0")
        return float(value)

    @field_validator("paid_amount")
    @classmethod
    def validate_paid_amount(cls, value: float) -> float:
        """Ensure paid_amount is finite and non-negative."""
        if not math.isfinite(value) or value < 0:
            raise ValueError("paid_amount must be >= 0")
        return float(value)

    @model_validator(mode="after")
    def enforce_invoice_rules(self) -> "Invoice":
        """Apply cross-field validation and statutory defaults."""
        if self.paid_amount > self.amount:
            raise ValueError("paid_amount cannot exceed amount")

        if self.paid_amount > 0 and self.payment_date is None:
            raise ValueError("payment_date is required when paid_amount > 0")

        if self.payment_date is not None and self.payment_date < self.invoice_date:
            raise ValueError("payment_date cannot be before invoice_date")

        if self.acceptance_date is None:
            self.acceptance_date = self.invoice_date
            self.acceptance_assumed = True

        if not self.written_agreement:
            self.agreed_credit_days = DAYS_NO_AGREEMENT
            self.credit_days_capped = False
        else:
            if self.agreed_credit_days is None:
                self.agreed_credit_days = DAYS_STATUTORY
            elif self.agreed_credit_days < 0:
                raise ValueError("agreed_credit_days must be >= 0")
            elif self.agreed_credit_days > DAYS_STATUTORY:
                self.agreed_credit_days = DAYS_STATUTORY
                self.credit_days_capped = True

        return self


class Settings(BaseModel):
    """Session-level calculation parameters and supplier profile."""

    as_of_date: date = Field(default_factory=date.today)
    bank_rate: float = DEFAULT_BANK_RATE
    supplier_name: str = "Patil Precision Works"
    supplier_classification: Literal["Micro", "Small", "Medium"] = "Small"
    supplier_is_trader: bool = False
    udyam_registered: bool = True
    udyam_no: Optional[str] = "UDYAM-MH-00-0000000"

    @field_validator("bank_rate")
    @classmethod
    def validate_bank_rate(cls, value: float) -> float:
        """Ensure bank_rate is a valid decimal rate between 0 and 1."""
        if not math.isfinite(value) or value < 0.0 or value > 1.0:
            raise ValueError("bank_rate must be between 0.0 and 1.0")
        return float(value)

    @field_validator("supplier_name")
    @classmethod
    def validate_supplier_name(cls, value: str) -> str:
        """Normalize supplier name."""
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("supplier_name cannot be empty")
        return cleaned


class ExposureResult(BaseModel):
    """Section 43B(h) tax-deduction exposure status for a single invoice."""

    exposed: bool
    amount: float
    fy_label: str
    fy_end_date: date
    reasons: list[str] = Field(default_factory=list)


class InvoiceResult(BaseModel):
    """Engine output for one invoice as of Settings.as_of_date."""

    invoice: Invoice
    acceptance_date: date
    acceptance_assumed: bool
    statutory_due_date: date
    agreed_due_date: date
    overdue_days: int
    effective_paid_amount: float
    outstanding: float
    interest_accrued: float
    interest_schedule: list[dict[str, Any]] = Field(default_factory=list)
    exposure: ExposureResult
    stage: int
    stage_label: str
    stage_tone: str
    reasons: list[str] = Field(default_factory=list)


class BuyerResult(BaseModel):
    """Aggregated recovery status, priority score, and action for one buyer."""

    buyer_name: str
    buyer_gstin: Optional[str] = None
    buyer_email: Optional[str] = None
    buyer_whatsapp: Optional[str] = None
    outstanding: float
    overdue_outstanding: float = 0.0
    oldest_overdue_days: int
    interest_total: float
    exposure_active: bool
    exposure_amount: float = 0.0
    exposure_fy_labels: list[str] = Field(default_factory=list)
    priority_score: float = 0.0
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    highest_stage: int = 0
    highest_stage_label: str = "Not due"
    effective_stage: int = 0
    action_title: str = ""
    action_detail: str = ""
    recommended_action: str = ""
    reasons: list[str] = Field(default_factory=list)
    invoices: list[InvoiceResult] = Field(default_factory=list)


class EngineResult(BaseModel):
    """Full deterministic output across all buyers and invoices."""

    totals: dict[str, Any]
    buyers: list[BuyerResult]
    as_of_date: date
    bank_rate: float
    warnings: list[str] = Field(default_factory=list)
