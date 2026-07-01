from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class SnapshotRequest(BaseModel):
    company: str = Field(..., min_length=1, max_length=500)
    email: EmailStr


class SnapshotSuccessResponse(BaseModel):
    risk_score: int
    score_reason: str
    status: str = "sent"
    calendly_url: str | None = None


class SnapshotThinResponse(BaseModel):
    status: str = "thin"
    message: str
    calendly_url: str | None = None


class SnapshotErrorResponse(BaseModel):
    error: str


class ResearchAward(BaseModel):
    agency: str = ""
    value: str | float | None = None
    contract_type: str | None = None
    date: str = ""
    source_url: str = ""


class ResearchJobPosting(BaseModel):
    title: str = ""
    source_url: str = ""


class ResearchTeaming(BaseModel):
    partner: str = ""
    source_url: str = ""


class ResearchDcaaMention(BaseModel):
    detail: str = ""
    source_url: str = ""


class ResearchResult(BaseModel):
    company_name: str = ""
    uei: str | None = None
    website: str | None = None
    linkedin: str | None = None
    recent_awards: list[ResearchAward] = Field(default_factory=list)
    employee_count_estimate: str | int | None = None
    employee_count_source: str | None = None
    pricing_or_cost_job_postings: list[ResearchJobPosting] = Field(default_factory=list)
    teaming_announcements: list[ResearchTeaming] = Field(default_factory=list)
    dcaa_or_accounting_mentions: list[ResearchDcaaMention] = Field(default_factory=list)
    notes: str = ""


class SnapshotFlag(BaseModel):
    title: str = ""
    explanation: str = ""


class SnapshotResult(BaseModel):
    risk_score: int = 0
    score_reason: str = ""
    flags: list[SnapshotFlag] = Field(default_factory=list)
    cta: str = ""
    low_confidence: bool = False


class LeadRecord(BaseModel):
    id: int
    company_input: str
    email: str
    zb_status: str | None = None
    research_json: dict[str, Any] | None = None
    snapshot_json: dict[str, Any] | None = None
    risk_score: int | None = None
    source: str = "snapshot_tool"
    created_at: datetime | None = None
    report_sent_at: datetime | None = None
    alerted_at: datetime | None = None
    booked_at: datetime | None = None
