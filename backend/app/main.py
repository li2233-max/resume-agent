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
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
    BatchItem,
    BatchJob,
    AnalyzeRequest,
    AnalyzeResponse,
    HealthResponse,
    HistoryItem,
    HistoryResponse,
    JDParseApiResponse,
    JDParseRequest,
    JDParseResponse,
    JDTemplateResponse,
    ReviewUpdateRequest,
    ResumeParseApiResponse,
    ResumeParseRequest,
    ResumeParseResponse,
    WorkflowRunState,
    WorkflowRunStateResponse,
)
from .jd_parser import parse_jd_text
from .resume_parser import extract_text_from_file, parse_resume_text
from .workflow import run_analysis_workflow

app = FastAPI(title=settings.app_name, version="0.1.0")

REVIEW_STATUSES = {"pending_review", "approved", "rejected", "needs_edit"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _run_analysis(*, jd_text: str, resume_text: str, trace_id: str) -> AnalyzeResponse:
    return run_analysis_workflow(jd_text=jd_text, resume_text=resume_text, trace_id=trace_id)


def _save_analysis_record(jd_text: str, resume_text: str, request_payload: str, response: AnalyzeResponse) -> int:
    candidate_name = _safe_candidate_name(resume_text)
    role_title = _safe_role_title(jd_text)
    response.review_status = "pending_review"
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
                trace_id,
                review_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                response.review_status,
            ),
        )
        record_id = cursor.lastrowid
        response.record_id = record_id
        conn.execute(
            """
            UPDATE analysis_records
            SET response_payload = ?, status = ?
            WHERE id = ?
            """,
            (response.model_dump_json(), response.status, record_id),
        )
        conn.commit()
    return int(record_id)


def _save_workflow_run(
    *,
    request_payload: str,
    response: AnalyzeResponse,
    source_trace_id: str | None = None,
) -> None:
    current_node = response.workflow_steps[-1] if response.workflow_steps else None
    current_phase = response.workflow_phases[-1].key if response.workflow_phases else None
    checkpoint = "finalized" if response.status in {"scored_model", "scored_fallback", "scored"} else "unknown"
    snapshot = {
        "workflow_name": response.workflow_name,
        "workflow_steps": response.workflow_steps,
        "workflow_phases": [phase.model_dump() for phase in response.workflow_phases],
        "status": response.status,
        "overall_score": response.overall_score,
        "failure_type": response.failure_type,
        "routed_to": response.routed_to,
    }
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO workflow_runs (
                trace_id,
                source_trace_id,
                status,
                current_node,
                current_phase,
                checkpoint,
                retry_count,
                last_error,
                request_payload,
                response_payload,
                state_snapshot,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                response.trace_id,
                source_trace_id,
                response.status,
                current_node,
                current_phase,
                checkpoint,
                response.retry_count,
                response.fallback_reason,
                request_payload,
                response.model_dump_json(),
                json.dumps(snapshot, ensure_ascii=False),
            ),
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


def _create_batch_job(batch_id: str, jd_text: str, total_count: int) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO batch_jobs (batch_id, jd_text, status, total_count, completed_count, failed_count)
            VALUES (?, ?, ?, ?, 0, 0)
            """,
            (batch_id, jd_text, "running", total_count),
        )
        conn.commit()


def _save_batch_item(
    *,
    batch_id: str,
    item_index: int,
    candidate_name: str | None,
    record_id: int | None,
    trace_id: str | None,
    overall_score: int | None,
    review_status: str,
    status: str,
    error_message: str | None = None,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO batch_items (
                batch_id, item_index, candidate_name, record_id, trace_id,
                overall_score, review_status, status, error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                item_index,
                candidate_name,
                record_id,
                trace_id,
                overall_score,
                review_status,
                status,
                error_message,
            ),
        )
        conn.commit()


def _finalize_batch_job(batch_id: str) -> None:
    with get_connection() as conn:
        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_count,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count
            FROM batch_items
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()
        completed_count = int(counts["completed_count"] or 0)
        failed_count = int(counts["failed_count"] or 0)
        total_count = int(counts["total_count"] or 0)
        status = "completed" if failed_count == 0 else "completed_with_errors"
        if completed_count == 0 and failed_count > 0:
            status = "failed"
        conn.execute(
            """
            UPDATE batch_jobs
            SET status = ?, total_count = ?, completed_count = ?, failed_count = ?, updated_at = CURRENT_TIMESTAMP
            WHERE batch_id = ?
            """,
            (status, total_count, completed_count, failed_count, batch_id),
        )
        conn.commit()


def _get_batch_response(batch_id: str, sort_by: str = "score_desc", review_status: str | None = None) -> BatchAnalyzeResponse:
    allowed_sorts = {
        "score_desc": "overall_score DESC, item_index ASC",
        "score_asc": "overall_score ASC, item_index ASC",
        "created_desc": "item_index DESC",
        "created_asc": "item_index ASC",
    }
    if sort_by not in allowed_sorts:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="sort_by is invalid",
                details={"allowed": sorted(allowed_sorts), "sort_by": sort_by},
            ).model_dump(),
        )

    with get_connection() as conn:
        job_row = conn.execute(
            """
            SELECT batch_id, status, total_count, completed_count, failed_count, created_at, updated_at
            FROM batch_jobs
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()
        if not job_row:
            raise HTTPException(
                status_code=404,
                detail=ErrorPayload(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="batch job not found",
                    details={"batch_id": batch_id},
                ).model_dump(),
            )

        params: list[Any] = [batch_id]
        where = "WHERE batch_id = ?"
        if review_status:
            where += " AND review_status = ?"
            params.append(review_status)
        rows = conn.execute(
            f"""
            SELECT id, batch_id, item_index, candidate_name, record_id, trace_id,
                   overall_score, review_status, status, error_message, created_at, updated_at
            FROM batch_items
            {where}
            ORDER BY {allowed_sorts[sort_by]}
            """,
            params,
        ).fetchall()

    return BatchAnalyzeResponse(
        job=BatchJob(
            batch_id=job_row["batch_id"],
            status=job_row["status"],
            total_count=job_row["total_count"],
            completed_count=job_row["completed_count"],
            failed_count=job_row["failed_count"],
            created_at=job_row["created_at"],
            updated_at=job_row["updated_at"],
        ),
        items=[
            BatchItem(
                id=row["id"],
                batch_id=row["batch_id"],
                item_index=row["item_index"],
                candidate_name=row["candidate_name"],
                record_id=row["record_id"],
                trace_id=row["trace_id"],
                overall_score=row["overall_score"],
                review_status=row["review_status"] or "pending_review",
                status=row["status"],
                error_message=row["error_message"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ],
    )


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
    _save_workflow_run(request_payload=payload.model_dump_json(), response=data)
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
    _save_workflow_run(request_payload=request_payload, response=data)
    return APIResponse(success=True, data=data)


@app.post("/api/v1/batches", response_model=BatchAnalyzeResponse)
def create_batch(payload: BatchAnalyzeRequest) -> BatchAnalyzeResponse:
    batch_id = str(uuid.uuid4())
    _create_batch_job(batch_id, payload.jd_text, len(payload.resumes))

    for index, item in enumerate(payload.resumes, start=1):
        trace_id = str(uuid.uuid4())
        request_payload = AnalyzeRequest(jd_text=payload.jd_text, resume_text=item.resume_text).model_dump_json()
        try:
            data = _run_analysis(jd_text=payload.jd_text, resume_text=item.resume_text, trace_id=trace_id)
            record_id = _save_analysis_record(payload.jd_text, item.resume_text, request_payload, data)
            _save_workflow_run(request_payload=request_payload, response=data)
            candidate_name = item.candidate_name or _safe_candidate_name(item.resume_text)
            _save_batch_item(
                batch_id=batch_id,
                item_index=index,
                candidate_name=candidate_name,
                record_id=record_id,
                trace_id=data.trace_id,
                overall_score=data.overall_score,
                review_status=data.review_status,
                status="completed",
            )
        except Exception as exc:
            _save_batch_item(
                batch_id=batch_id,
                item_index=index,
                candidate_name=item.candidate_name,
                record_id=None,
                trace_id=trace_id,
                overall_score=None,
                review_status="pending_review",
                status="failed",
                error_message=str(exc),
            )

    _finalize_batch_job(batch_id)
    return _get_batch_response(batch_id)


@app.get("/api/v1/batches/{batch_id}", response_model=BatchAnalyzeResponse)
def batch_detail(
    batch_id: str,
    sort_by: str = "score_desc",
    review_status: str | None = None,
) -> BatchAnalyzeResponse:
    if review_status and review_status not in REVIEW_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="review_status is invalid",
                details={"allowed": sorted(REVIEW_STATUSES), "review_status": review_status},
            ).model_dump(),
        )
    return _get_batch_response(batch_id=batch_id, sort_by=sort_by, review_status=review_status)


@app.get("/api/v1/runs/{trace_id}", response_model=WorkflowRunStateResponse)
def workflow_run_state(trace_id: str) -> WorkflowRunStateResponse:
    row = _get_workflow_run_row(trace_id)
    return WorkflowRunStateResponse(run=_workflow_run_from_row(row))


@app.post("/api/v1/runs/{trace_id}/rerun", response_model=APIResponse)
def rerun_workflow(trace_id: str) -> APIResponse:
    row = _get_workflow_run_row(trace_id)
    request_payload = row["request_payload"]
    payload = AnalyzeRequest.model_validate(json.loads(request_payload))
    if not payload.resume_text or not payload.resume_text.strip():
        raise HTTPException(
            status_code=409,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="stored request cannot be rerun without resume_text",
                details={"trace_id": trace_id},
            ).model_dump(),
        )

    new_trace_id = str(uuid.uuid4())
    data = _run_analysis(jd_text=payload.jd_text, resume_text=payload.resume_text, trace_id=new_trace_id)
    _save_analysis_record(payload.jd_text, payload.resume_text, request_payload, data)
    _save_workflow_run(request_payload=request_payload, response=data, source_trace_id=trace_id)
    return APIResponse(success=True, data=data)


def _get_workflow_run_row(trace_id: str):
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT trace_id, source_trace_id, status, current_node, current_phase, checkpoint,
                   retry_count, last_error, created_at, updated_at, request_payload
            FROM workflow_runs
            WHERE trace_id = ?
            """,
            (trace_id,),
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="workflow run not found",
                details={"trace_id": trace_id},
            ).model_dump(),
        )
    return row


def _workflow_run_from_row(row) -> WorkflowRunState:
    return WorkflowRunState(
        trace_id=row["trace_id"],
        source_trace_id=row["source_trace_id"],
        status=row["status"],
        current_node=row["current_node"],
        current_phase=row["current_phase"],
        checkpoint=row["checkpoint"],
        retry_count=row["retry_count"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _apply_review_fields(data: AnalyzeResponse, row) -> AnalyzeResponse:
    data.record_id = row["id"]
    data.review_status = row["review_status"] or "pending_review"
    data.reviewer = row["reviewer"]
    data.review_note = row["review_note"]
    data.reviewed_at = row["reviewed_at"]
    return data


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
            SELECT id, candidate_name, role_title, overall_score, status, review_status,
                   reviewer, review_note, reviewed_at, trace_id, created_at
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
            review_status=row["review_status"] or "pending_review",
            reviewer=row["reviewer"],
            review_note=row["review_note"],
            reviewed_at=row["reviewed_at"],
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
            SELECT id, response_payload, review_status, reviewer, review_note, reviewed_at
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

    data = _apply_review_fields(AnalyzeResponse.model_validate(json.loads(payload)), row)
    return APIResponse(success=True, data=data)


@app.patch("/api/v1/history/{record_id}/review", response_model=APIResponse)
def update_history_review(record_id: int, payload: ReviewUpdateRequest) -> APIResponse:
    if record_id <= 0:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="record_id must be positive",
                details={"record_id": record_id},
            ).model_dump(),
        )

    review_status = payload.review_status.strip()
    if review_status not in REVIEW_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=ErrorPayload(
                code=ErrorCode.VALIDATION_ERROR,
                message="review_status is invalid",
                details={"allowed": sorted(REVIEW_STATUSES), "review_status": payload.review_status},
            ).model_dump(),
        )

    reviewer = payload.reviewer.strip() if payload.reviewer and payload.reviewer.strip() else "HR Reviewer"
    review_note = payload.review_note.strip() if payload.review_note and payload.review_note.strip() else None
    reviewed_at = datetime.now(timezone.utc).isoformat()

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
        if not row["response_payload"]:
            raise HTTPException(
                status_code=409,
                detail=ErrorPayload(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="history record has no response payload",
                    details={"record_id": record_id},
                ).model_dump(),
            )

        data = AnalyzeResponse.model_validate(json.loads(row["response_payload"]))
        data.record_id = record_id
        data.review_status = review_status
        data.reviewer = reviewer
        data.review_note = review_note
        data.reviewed_at = reviewed_at
        conn.execute(
            """
            UPDATE analysis_records
            SET review_status = ?, reviewer = ?, review_note = ?, reviewed_at = ?, response_payload = ?
            WHERE id = ?
            """,
            (review_status, reviewer, review_note, reviewed_at, data.model_dump_json(), record_id),
        )
        conn.execute(
            """
            UPDATE batch_items
            SET review_status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE record_id = ?
            """,
            (review_status, record_id),
        )
        conn.commit()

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
