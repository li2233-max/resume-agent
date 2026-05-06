from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from .errors import ErrorPayload


class AnalyzeRequest(BaseModel):
    jd_text: str = Field(min_length=1, description="raw JD text")
    resume_text: Optional[str] = Field(default=None, description="raw resume text")


class DimensionScores(BaseModel):
    skills: Optional[int] = Field(default=None, ge=0, le=100)
    experience: Optional[int] = Field(default=None, ge=0, le=100)
    relevance: Optional[int] = Field(default=None, ge=0, le=100)
    education: Optional[int] = Field(default=None, ge=0, le=100)


class WorkflowPhase(BaseModel):
    key: str
    name: str
    status: str
    steps: List[str] = Field(default_factory=list)
    summary: Optional[str] = None
    error: Optional[str] = None
    failure_type: Optional[str] = None
    retry_count: int = 0
    routed_to: Optional[str] = None


class AnalyzeResponse(BaseModel):
    record_id: Optional[int] = None
    candidate_summary: Optional[str] = None
    overall_score: Optional[int] = Field(default=None, ge=0, le=100)
    dimension_scores: DimensionScores = Field(default_factory=DimensionScores)
    highlights: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    interview_questions: List[str] = Field(default_factory=list)
    status: str = Field(default="stub", description="R1 baseline status")
    model_used: bool = False
    model_provider: Optional[str] = None
    fallback_reason: Optional[str] = None
    failure_type: Optional[str] = None
    retry_count: int = 0
    routed_to: Optional[str] = None
    workflow_name: Optional[str] = None
    workflow_steps: List[str] = Field(default_factory=list)
    workflow_phases: List[WorkflowPhase] = Field(default_factory=list)
    review_status: str = "pending_review"
    reviewer: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_at: Optional[str] = None
    trace_id: str


class APIResponse(BaseModel):
    success: bool
    data: Optional[AnalyzeResponse] = None
    error: Optional[ErrorPayload] = None


class HealthResponse(BaseModel):
    status: str
    service: str
    env: str
    timestamp: datetime


class HistoryItem(BaseModel):
    id: int
    candidate_name: Optional[str] = None
    role_title: Optional[str] = None
    overall_score: Optional[int] = Field(default=None, ge=0, le=100)
    status: str
    review_status: str = "pending_review"
    reviewer: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_at: Optional[str] = None
    trace_id: Optional[str] = None
    created_at: str


class HistoryResponse(BaseModel):
    items: List[HistoryItem]


class ReviewUpdateRequest(BaseModel):
    review_status: str
    reviewer: Optional[str] = None
    review_note: Optional[str] = None


class BatchResumeInput(BaseModel):
    candidate_name: Optional[str] = None
    resume_text: str = Field(min_length=1, description="raw resume text")


class BatchAnalyzeRequest(BaseModel):
    jd_text: str = Field(min_length=1, description="raw JD text")
    resumes: List[BatchResumeInput] = Field(min_length=1, max_length=20)


class BatchItem(BaseModel):
    id: int
    batch_id: str
    item_index: int
    candidate_name: Optional[str] = None
    record_id: Optional[int] = None
    trace_id: Optional[str] = None
    overall_score: Optional[int] = Field(default=None, ge=0, le=100)
    review_status: str = "pending_review"
    status: str
    error_message: Optional[str] = None
    created_at: str
    updated_at: str


class BatchJob(BaseModel):
    batch_id: str
    status: str
    total_count: int
    completed_count: int
    failed_count: int
    created_at: str
    updated_at: str


class BatchAnalyzeResponse(BaseModel):
    job: BatchJob
    items: List[BatchItem]


class WorkflowRunState(BaseModel):
    trace_id: str
    source_trace_id: Optional[str] = None
    status: str
    current_node: Optional[str] = None
    current_phase: Optional[str] = None
    checkpoint: str
    retry_count: int = 0
    last_error: Optional[str] = None
    created_at: str
    updated_at: str


class WorkflowRunStateResponse(BaseModel):
    run: WorkflowRunState


class JDTemplateItem(BaseModel):
    id: str
    name: str
    title: str
    jd_text: str
    tags: List[str] = Field(default_factory=list)
    description: Optional[str] = None


class JDTemplateResponse(BaseModel):
    items: List[JDTemplateItem]


class ResumeParseRequest(BaseModel):
    resume_text: str = Field(min_length=1, description="raw resume text")


class ResumeData(BaseModel):
    name: Optional[str] = None
    education: List[str] = Field(default_factory=list)
    years_of_experience: Optional[int] = None
    skills: List[str] = Field(default_factory=list)
    work_experience: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)


class ResumeParseResponse(BaseModel):
    data: ResumeData
    source_type: str = Field(description="text | txt | docx | pdf")


class ResumeParseApiResponse(BaseModel):
    success: bool
    data: Optional[ResumeParseResponse] = None
    error: Optional[ErrorPayload] = None


class JDParseRequest(BaseModel):
    jd_text: str = Field(min_length=1, description="raw jd text")


class JDData(BaseModel):
    title: Optional[str] = None
    must_have: List[str] = Field(default_factory=list)
    nice_to_have: List[str] = Field(default_factory=list)
    experience_requirement: Optional[str] = None
    education_requirement: Optional[str] = None
    role_type: Optional[str] = None


class JDParseResponse(BaseModel):
    data: JDData


class JDParseApiResponse(BaseModel):
    success: bool
    data: Optional[JDParseResponse] = None
    error: Optional[ErrorPayload] = None
