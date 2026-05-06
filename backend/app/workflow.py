from __future__ import annotations

from functools import lru_cache
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from .config import settings
from .jd_parser import parse_jd_text
from .model_enhancer import EnhanceResult, enhance_report_with_model
from .models import AnalyzeResponse, JDData, ResumeData, WorkflowPhase
from .report_generator import ReportResult, generate_report
from .resume_parser import parse_resume_text
from .scoring import ScoreResult, score_candidate

WORKFLOW_NAME = "langgraph_resume_screening"


class WorkflowState(TypedDict, total=False):
    raw_jd_text: str
    raw_resume_text: str
    trace_id: str
    workflow_steps: Annotated[list[str], operator.add]
    resume_data: ResumeData
    jd_data: JDData
    score_result: ScoreResult
    report_result: ReportResult
    enhanced_result: EnhanceResult
    status: str
    response: AnalyzeResponse


def run_analysis_workflow(*, jd_text: str, resume_text: str, trace_id: str) -> AnalyzeResponse:
    result = _compiled_graph().invoke(
        {
            "raw_jd_text": jd_text,
            "raw_resume_text": resume_text,
            "trace_id": trace_id,
            "workflow_steps": [],
        }
    )
    return result["response"]


def _parse_resume(state: WorkflowState) -> WorkflowState:
    return {
        "resume_data": parse_resume_text(state["raw_resume_text"]),
        "workflow_steps": ["parse_resume"],
    }


def _parse_jd(state: WorkflowState) -> WorkflowState:
    return {
        "jd_data": parse_jd_text(state["raw_jd_text"]),
        "workflow_steps": ["parse_jd"],
    }


def _score_candidate(state: WorkflowState) -> WorkflowState:
    return {
        "score_result": score_candidate(jd=state["jd_data"], resume=state["resume_data"]),
        "workflow_steps": ["score_candidate"],
    }


def _generate_report(state: WorkflowState) -> WorkflowState:
    return {
        "report_result": generate_report(
            jd=state["jd_data"],
            resume=state["resume_data"],
            score=state["score_result"],
        ),
        "workflow_steps": ["generate_report"],
    }


def _enhance_with_model(state: WorkflowState) -> WorkflowState:
    enhanced = enhance_report_with_model(
        jd=state["jd_data"],
        resume=state["resume_data"],
        score=state["score_result"],
        base_report=state["report_result"],
    )
    return {
        "enhanced_result": enhanced,
        "workflow_steps": ["enhance_with_model"],
    }


def _route_after_enhance(state: WorkflowState) -> str:
    enhanced = state["enhanced_result"]
    if enhanced.model_used:
        return "finalize_response"
    if settings.model_enhanced:
        return "fallback_to_rules"
    return "finalize_response"


def _fallback_to_rules(state: WorkflowState) -> WorkflowState:
    return {
        "status": "scored_fallback",
        "workflow_steps": ["fallback_to_rules"],
    }


def _finalize_response(state: WorkflowState) -> WorkflowState:
    enhanced = state["enhanced_result"]
    score = state["score_result"]

    if enhanced.model_used:
        status = "scored_model"
    elif state.get("status") == "scored_fallback":
        status = "scored_fallback"
    else:
        status = "scored"

    steps = [*state.get("workflow_steps", []), "finalize_response"]
    response = AnalyzeResponse(
        candidate_summary=enhanced.report.candidate_summary,
        overall_score=score.overall,
        dimension_scores=score.as_dimension_scores(),
        highlights=enhanced.report.highlights,
        risks=enhanced.report.risks,
        interview_questions=enhanced.report.interview_questions,
        status=status,
        model_used=enhanced.model_used,
        model_provider=enhanced.model_provider,
        fallback_reason=enhanced.fallback_reason,
        failure_type=enhanced.failure_type,
        retry_count=enhanced.retry_count,
        routed_to=enhanced.routed_to,
        workflow_name=WORKFLOW_NAME,
        workflow_steps=steps,
        workflow_phases=_build_workflow_phases(
            steps=steps,
            status=status,
            model_used=enhanced.model_used,
            fallback_reason=enhanced.fallback_reason,
            failure_type=enhanced.failure_type,
            retry_count=enhanced.retry_count,
            routed_to=enhanced.routed_to,
        ),
        trace_id=state["trace_id"],
    )
    return {
        "response": response,
        "workflow_steps": ["finalize_response"],
    }


def _build_workflow_phases(
    *,
    steps: list[str],
    status: str,
    model_used: bool,
    fallback_reason: str | None,
    failure_type: str | None,
    retry_count: int,
    routed_to: str | None,
) -> list[WorkflowPhase]:
    step_set = set(steps)

    phases = [
        WorkflowPhase(
            key="input_validation",
            name="输入校验",
            status="completed",
            steps=[],
            summary="请求参数已通过基础校验，进入 LangGraph 主流程。",
        ),
        WorkflowPhase(
            key="parse_normalize",
            name="解析标准化",
            status=_phase_status(step_set, ["parse_resume", "parse_jd"]),
            steps=[step for step in ["parse_resume", "parse_jd"] if step in step_set],
            summary="简历与 JD 已转换为结构化字段，供后续评分使用。",
        ),
        WorkflowPhase(
            key="rule_analysis",
            name="规则分析",
            status=_phase_status(step_set, ["score_candidate", "generate_report"]),
            steps=[step for step in ["score_candidate", "generate_report"] if step in step_set],
            summary="规则引擎已完成维度评分，并生成基础初筛报告。",
        ),
        WorkflowPhase(
            key="model_enhancement",
            name="模型增强",
            status=_model_phase_status(status=status, model_used=model_used),
            steps=[step for step in ["enhance_with_model", "fallback_to_rules"] if step in step_set],
            summary="启用模型时进行结果增强，异常时保留规则引擎兜底。",
            error=fallback_reason if status == "scored_fallback" else None,
            failure_type=failure_type,
            retry_count=retry_count,
            routed_to=routed_to,
        ),
        WorkflowPhase(
            key="finalization",
            name="结果收口",
            status=_phase_status(step_set, ["finalize_response"]),
            steps=[step for step in ["finalize_response"] if step in step_set],
            summary="组装接口响应，并写入历史记录用于回看。",
        ),
    ]
    return phases


def _phase_status(step_set: set[str], required_steps: list[str]) -> str:
    return "completed" if all(step in step_set for step in required_steps) else "pending"


def _model_phase_status(*, status: str, model_used: bool) -> str:
    if model_used:
        return "completed"
    if status == "scored_fallback":
        return "degraded"
    return "skipped"


@lru_cache(maxsize=1)
def _compiled_graph():
    workflow = StateGraph(WorkflowState)
    workflow.add_node("parse_resume", _parse_resume)
    workflow.add_node("parse_jd", _parse_jd)
    workflow.add_node("score_candidate", _score_candidate)
    workflow.add_node("generate_report", _generate_report)
    workflow.add_node("enhance_with_model", _enhance_with_model)
    workflow.add_node("fallback_to_rules", _fallback_to_rules)
    workflow.add_node("finalize_response", _finalize_response)

    workflow.add_edge(START, "parse_resume")
    workflow.add_edge("parse_resume", "parse_jd")
    workflow.add_edge("parse_jd", "score_candidate")
    workflow.add_edge("score_candidate", "generate_report")
    workflow.add_edge("generate_report", "enhance_with_model")
    workflow.add_conditional_edges(
        "enhance_with_model",
        _route_after_enhance,
        {
            "fallback_to_rules": "fallback_to_rules",
            "finalize_response": "finalize_response",
        },
    )
    workflow.add_edge("fallback_to_rules", "finalize_response")
    workflow.add_edge("finalize_response", END)
    return workflow.compile()
