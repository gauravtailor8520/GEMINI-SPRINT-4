"""Input and Output Pydantic schemas for FinPilot AI specialist agents."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class AgentQueryInput(BaseModel):
    """Standard validated input for conversational and analytical specialist agents."""

    query: str = Field(min_length=2, max_length=4000)
    period_start: Optional[str] = Field(default=None, description="Optional YYYY-MM-DD")
    period_end: Optional[str] = Field(default=None, description="Optional YYYY-MM-DD")
    counterparty: Optional[str] = Field(default=None, max_length=128)
    invoice_number: Optional[str] = Field(default=None, max_length=64)
    previous_interaction_id: Optional[str] = None


class DocumentExtractionInput(BaseModel):
    """Input schema for Document Intelligence extraction."""

    document_type: Literal[
        "invoice",
        "receipt",
        "bank_statement",
        "credit_note",
        "debit_note",
        "purchase_order",
        "financial_statement",
        "financial_report",
        "contract",
        "tax_record",
    ]
    instructions: str = Field(
        default="Extract structured financial fields accurately without guessing missing values.",
        max_length=8000,
    )


class ScenarioInput(BaseModel):
    """Input schema for Scenario Simulation & Forecasting agents."""

    query: str = Field(min_length=2, max_length=4000)
    revenue_growth_pct: Optional[float] = Field(default=None, ge=-100.0, le=500.0)
    expense_change_pct: Optional[float] = Field(default=None, ge=-100.0, le=500.0)
    horizon_months: int = Field(default=6, ge=1, le=36)


class FinancialInsightOutput(BaseModel):
    """Structured analytical output returned by reasoning & advisory agents."""

    headline: str
    summary: str
    key_metrics: dict[str, str] = Field(default_factory=dict)
    findings: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "high"


class AccountingClassificationOutput(BaseModel):
    """Structured accounting & tax classification output."""

    suggested_category: str
    account_code: str
    tax_treatment: str
    rationale: str
    requires_human_review: bool = False


class InvestigationOutput(BaseModel):
    """Structured output for Reconciliation, Fraud, Risk, and Transaction Investigators."""

    severity: Literal["low", "medium", "high", "critical"]
    summary: str
    discrepancies_or_anomalies: list[str] = Field(default_factory=list)
    affected_references: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    approval_request_created: bool = False


class ExtractedDocumentData(BaseModel):
    """Structured output extracted from invoices, receipts, statements, or contracts."""

    document_type: str
    vendor_or_issuer: Optional[str] = None
    customer_name: Optional[str] = None
    document_number: Optional[str] = None
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    gstin_or_tax_id: Optional[str] = None
    tax_rate_pct: Optional[str] = None
    currency: str = "USD"
    subtotal: Optional[str] = None
    tax_amount: Optional[str] = None
    total_amount: Optional[str] = None
    line_items: list[dict[str, str]] = Field(default_factory=list)
    page_references: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    summary: str


class WorkflowPlanOutput(BaseModel):
    """Structured plan output for Workflow Automation & Month-End Closing."""

    workflow_name: str
    status: str
    steps: list[str] = Field(default_factory=list)
    approvals_triggered: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
