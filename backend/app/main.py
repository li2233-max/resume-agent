from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .db import get_connection, init_database
from .errors import ErrorCode, ErrorPayload
from .jd_templates import list_jd_templates
from .models import (
    APIResponse,
    AnalyzeRequest,
    AnalyzeResponse,
    HealthResponse,
    HistoryItem,
    HistoryResponse,
    JDParseApiResponse,
    JDParseRequest,
    JDParseResponse,
    JDTemplateResponse,
    ResumeParseApiResponse,
    ResumeParseRequest,
    ResumeParseResponse,
)
from .jd_parser import parse_jd_text
from .model_enhancer import enhance_report_with_model
from .report_generator import generate_report
from .resume_parser import extract_text_from_file, parse_resume_text
from .scoring import score_candidate

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _run_analysis(*, jd_text: str, resume_text: str, trace_id: str) -> AnalyzeResponse:
    resume_data = parse_resume_text(resume_text)
    jd_data = parse_jd_text(jd_text)
    scoring = score_candidate(jd=jd_data, resume=resume_data)
    report = generate_report(jd=jd_data, resume=resume_data, score=scoring)
    enhanced = enhance_report_with_model(
        jd=jd_data,
        resume=resume_data,
        score=scoring,
        base_report=report,
    )
    if enhanced.model_used:
        status = "scored_model"
    elif settings.model_enhanced:
        status = "scored_fallback"
    else:
        status = "scored"
    return AnalyzeResponse(
        candidate_summary=enhanced.report.candidate_summary,
        overall_score=scoring.overall,
        dimension_scores=scoring.as_dimension_scores(),
        highlights=enhanced.report.highlights,
        risks=enhanced.report.risks,
        interview_questions=enhanced.report.interview_questions,
        status=status,
        model_used=enhanced.model_used,
        model_provider=enhanced.model_provider,
        fallback_reason=enhanced.fallback_reason,
        trace_id=trace_id,
    )


def _save_analysis_record(jd_text: str, resume_text: str, request_payload: str, response: AnalyzeResponse) -> None:
    candidate_name = _safe_candidate_name(resume_text)
    role_title = _safe_role_title(jd_text)
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO analysis_records (
                jd_text,
                resume_text,
                request_payload,
                status,
                candidate_name,
                role_title,
                overall_score,
                trace_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                jd_text,
                resume_text,
                request_payload,
                "processing",
                candidate_name,
                role_title,
                response.overall_score,
                response.trace_id,
            ),
        )
        record_id = cursor.lastrowid
        conn.execute(
            """
            UPDATE analysis_records
            SET response_payload = ?, status = ?
            WHERE id = ?
            """,
            (response.model_dump_json(), response.status, record_id),
        )
        conn.commit()


def _safe_candidate_name(resume_text: str) -> str | None:
    try:
        return parse_resume_text(resume_text).name
    except Exception:
        return None


def _safe_role_title(jd_text: str) -> str | None:
    try:
        return parse_jd_text(jd_text).title
    except Exception:
        return None


@app.on_event("startup")
def startup_event() -> None:
    init_database()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        env=settings.app_env,
        timestamp=datetime.now(timezone.utc),
    )


@app.post("/api/v1/analyze", response_model=APIResponse)
def analyze(payload: AnalyzeRequest) -> APIResponse:
    trace_id = str(uuid.uuid4())
    if not payload.resume_text or not payload.resume_text.strip():
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="resume_text is required for /api/v1/analyze",
            ).model_dump(),
        )
    data = _run_analysis(jd_text=payload.jd_text, resume_text=payload.resume_text, trace_id=trace_id)
    _save_analysis_record(payload.jd_text, payload.resume_text, payload.model_dump_json(), data)
    return APIResponse(success=True, data=data)


@app.post("/api/v1/analyze-file", response_model=APIResponse)
async def analyze_file(jd_text: str = Form(...), file: UploadFile = File(...)) -> APIResponse:
    if not jd_text.strip():
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="jd_text is required",
            ).model_dump(),
        )
    if not file.filename:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="filename is required",
            ).model_dump(),
        )
    content = await file.read()
    max_size = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="file too large",
                details={"max_upload_size_mb": settings.max_upload_size_mb},
            ).model_dump(),
        )
    try:
        resume_text, _ = extract_text_from_file(file.filename, content)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message=str(exc),
                details={"filename": file.filename},
            ).model_dump(),
        ) from exc

    trace_id = str(uuid.uuid4())
    data = _run_analysis(jd_text=jd_text, resume_text=resume_text, trace_id=trace_id)
    request_payload = AnalyzeRequest(jd_text=jd_text, resume_text=resume_text).model_dump_json()
    _save_analysis_record(jd_text, resume_text, request_payload, data)
    return APIResponse(success=True, data=data)


@app.get("/api/v1/history", response_model=HistoryResponse)
def history(limit: int = 20) -> HistoryResponse:
    if limit <= 0 or limit > 100:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="limit must be in range 1-100",
                details={"limit": limit},
            ).model_dump(),
        )

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, candidate_name, role_title, overall_score, status, trace_id, created_at
            FROM analysis_records
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    items = [
        HistoryItem(
            id=row["id"],
            candidate_name=row["candidate_name"],
            role_title=row["role_title"],
            overall_score=row["overall_score"],
            status=row["status"],
            trace_id=row["trace_id"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
    return HistoryResponse(items=items)


@app.get("/api/v1/history/{record_id}", response_model=APIResponse)
def history_detail(record_id: int) -> APIResponse:
    if record_id <= 0:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="record_id must be positive",
                details={"record_id": record_id},
            ).model_dump(),
        )

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, response_payload
            FROM analysis_records
            WHERE id = ?
            """,
            (record_id,),
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="history record not found",
                details={"record_id": record_id},
            ).model_dump(),
        )

    payload = row["response_payload"]
    if not payload:
        raise HTTPException(
            status_code=409,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="history record has no response payload",
                details={"record_id": record_id},
            ).model_dump(),
        )

    data = AnalyzeResponse.model_validate(json.loads(payload))
    return APIResponse(success=True, data=data)


@app.get("/api/v1/jd/templates", response_model=JDTemplateResponse)
def jd_templates() -> JDTemplateResponse:
    return JDTemplateResponse(items=list_jd_templates())


@app.post("/api/v1/jd/parse", response_model=JDParseApiResponse)
def parse_jd(payload: JDParseRequest) -> JDParseApiResponse:
    data = parse_jd_text(payload.jd_text)
    return JDParseApiResponse(success=True, data=JDParseResponse(data=data))


@app.post("/api/v1/resume/parse", response_model=ResumeParseApiResponse)
def parse_resume_from_text(payload: ResumeParseRequest) -> ResumeParseApiResponse:
    data = parse_resume_text(payload.resume_text)
    return ResumeParseApiResponse(
        success=True,
        data=ResumeParseResponse(data=data, source_type="text"),
    )


@app.post("/api/v1/resume/parse-file", response_model=ResumeParseApiResponse)
async def parse_resume_from_file(file: UploadFile = File(...)) -> ResumeParseApiResponse:
    if not file.filename:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="filename is required",
            ).model_dump(),
        )

    content = await file.read()
    max_size = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="file too large",
                details={"max_upload_size_mb": settings.max_upload_size_mb},
            ).model_dump(),
        )

    try:
        extracted_text, source_type = extract_text_from_file(file.filename, content)
        data = parse_resume_text(extracted_text)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message=str(exc),
                details={"filename": file.filename},
            ).model_dump(),
        ) from exc

    return ResumeParseApiResponse(
        success=True,
        data=ResumeParseResponse(data=data, source_type=source_type),
    )


@app.exception_handler(Exception)
def unhandled_exception_handler(_, exc: Exception) -> Any:
    error = ErrorPayload(
        code=ErrorCode.INTERNAL_ERROR,
        message="unexpected internal error",
        details={"exception": str(exc)},
    )
    return JSONResponse(status_code=500, content={"success": False, "error": error.model_dump()})
