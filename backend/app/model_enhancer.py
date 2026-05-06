from __future__ import annotations

import json
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .config import settings
from .models import JDData, ResumeData
from .report_generator import ReportResult
from .scoring import ScoreResult


@dataclass
class EnhanceResult:
    report: ReportResult
    model_used: bool
    model_name: Optional[str] = None
    model_provider: Optional[str] = None
    fallback_reason: Optional[str] = None
    failure_type: Optional[str] = None
    retry_count: int = 0
    routed_to: Optional[str] = None


def enhance_report_with_model(
    *,
    jd: JDData,
    resume: ResumeData,
    score: ScoreResult,
    base_report: ReportResult,
) -> EnhanceResult:
    if not settings.model_enhanced:
        return EnhanceResult(
            report=base_report,
            model_used=False,
            model_provider=settings.model_provider.lower().strip(),
            routed_to="finalize_response",
        )

    provider = settings.model_provider.lower().strip()
    if provider not in {"deepseek", "ollama"}:
        return EnhanceResult(
            report=base_report,
            model_used=False,
            model_provider=provider,
            fallback_reason=f"unsupported provider: {provider}",
            failure_type="unsupported_provider",
            routed_to="fallback_to_rules",
        )

    attempts = max(1, settings.model_retry_max + 1)
    last_error: Exception | None = None
    retry_count = 0
    for attempt in range(attempts):
        try:
            if provider == "deepseek":
                content = _call_deepseek(jd, resume, score, base_report)
                parsed = _parse_model_report(content)
                return EnhanceResult(
                    report=parsed,
                    model_used=True,
                    model_name=settings.deepseek_model,
                    model_provider=provider,
                    retry_count=retry_count,
                    routed_to="finalize_response",
                )

            content = _call_ollama(jd, resume, score, base_report)
            parsed = _parse_model_report(content)
            return EnhanceResult(
                report=parsed,
                model_used=True,
                model_name=settings.ollama_model,
                model_provider=provider,
                retry_count=retry_count,
                routed_to="finalize_response",
            )
        except Exception as exc:
            last_error = exc
            failure_type = _classify_failure(exc)
            should_retry = _is_retryable_failure(failure_type) and attempt < attempts - 1
            if not should_retry:
                break
            retry_count += 1
            time.sleep(max(0, settings.model_retry_backoff_ms) / 1000)

    failure_type = _classify_failure(last_error) if last_error else "model_failure"
    return EnhanceResult(
        report=base_report,
        model_used=False,
        model_provider=provider,
        fallback_reason=_sanitize_reason(last_error) if last_error else "model request failed",
        failure_type=failure_type,
        retry_count=retry_count,
        routed_to="fallback_to_rules",
    )


def _call_deepseek(jd: JDData, resume: ResumeData, score: ScoreResult, base_report: ReportResult) -> str:
    if not settings.deepseek_api_key:
        raise ValueError("DEEPSEEK_API_KEY is empty")

    prompt = _build_prompt(jd, resume, score, base_report)
    payload = {
        "model": settings.deepseek_model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": _system_prompt()},
            {"role": "user", "content": prompt},
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.deepseek_base_url.rstrip('/')}/chat/completions"
    data = _post_json(url, payload, headers=headers)
    return data["choices"][0]["message"]["content"]


def _call_ollama(jd: JDData, resume: ResumeData, score: ScoreResult, base_report: ReportResult) -> str:
    prompt = _build_prompt(jd, resume, score, base_report)
    payload = {
        "model": settings.ollama_model,
        "stream": False,
        "messages": [
            {"role": "system", "content": _system_prompt()},
            {"role": "user", "content": prompt},
        ],
    }
    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    data = _post_json(url, payload, headers={"Content-Type": "application/json"})
    return data["message"]["content"]


def _post_json(url: str, payload: dict, headers: dict) -> dict:
    request = urllib.request.Request(
        url=url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = response.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"model request failed: {exc.code} {detail}") from exc
    except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
        raise RuntimeError(f"temporary network failure: {exc}") from exc


def _system_prompt() -> str:
    return (
        "你是招聘分析助手。请基于输入证据优化报告表达，但不得新增未给出的事实。"
        "输出必须是严格 JSON，字段仅允许：candidate_summary, highlights, risks, interview_questions。"
        "risks 中每一项必须以“需要确认：”开头。"
        "不得输出年龄、性别、婚育、地域、学校歧视等敏感判断。"
    )


def _build_prompt(jd: JDData, resume: ResumeData, score: ScoreResult, base_report: ReportResult) -> str:
    return json.dumps(
        {
            "jd": jd.model_dump(),
            "resume": resume.model_dump(),
            "score": {
                "skills": score.skills,
                "experience": score.experience,
                "relevance": score.relevance,
                "education": score.education,
                "overall": score.overall,
                "matched_must": score.matched_must,
                "missing_must": score.missing_must,
            },
            "base_report": {
                "candidate_summary": base_report.candidate_summary,
                "highlights": base_report.highlights,
                "risks": base_report.risks,
                "interview_questions": base_report.interview_questions,
            },
            "task": "请在不改变事实的前提下优化表达，并按指定 JSON 格式输出。",
        },
        ensure_ascii=False,
    )


def _parse_model_report(content: str) -> ReportResult:
    json_text = _extract_json(content)
    payload = json.loads(json_text)
    summary = str(payload.get("candidate_summary", "")).strip()
    highlights = _ensure_list(payload.get("highlights", []), "亮点")
    risks = _ensure_list(payload.get("risks", []), "需要确认：")
    questions = _ensure_list(payload.get("interview_questions", []), "面试问题")

    normalized_risks = []
    for risk in risks:
        if not risk.startswith("需要确认："):
            normalized_risks.append(f"需要确认：{risk}")
        else:
            normalized_risks.append(risk)

    return ReportResult(
        candidate_summary=summary or "候选人匹配分析已完成。",
        highlights=highlights[:3],
        risks=normalized_risks[:3],
        interview_questions=questions[:4],
    )


def _extract_json(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    match = re.search(r"\{[\s\S]*\}", content)
    if not match:
        raise ValueError("model output does not contain json object")
    return match.group(0)


def _ensure_list(value: object, fallback: str) -> list[str]:
    if isinstance(value, list):
        result = [str(item).strip() for item in value if str(item).strip()]
        if result:
            return result
    return [fallback]


def _sanitize_reason(exc: Exception) -> str:
    message = str(exc).strip()
    if not message:
        return "model request failed"
    message = message.replace("\r", " ").replace("\n", " ")
    if len(message) > 140:
        message = f"{message[:140].rstrip()}..."
    return message


def _classify_failure(exc: Exception | None) -> str:
    if exc is None:
        return "model_failure"
    message = str(exc).lower()
    if "api_key" in message or "401" in message or "403" in message:
        return "configuration_error"
    if "429" in message or "500" in message or "502" in message or "503" in message or "504" in message:
        return "temporary_network_failure"
    if "temporary network failure" in message or "timed out" in message or "timeout" in message:
        return "temporary_network_failure"
    if "json" in message or "does not contain json" in message:
        return "model_output_invalid"
    return "model_failure"


def _is_retryable_failure(failure_type: str) -> bool:
    return failure_type in {"temporary_network_failure", "model_output_invalid", "model_failure"}
