from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .models import JDData, ResumeData
from .scoring import ScoreResult

_SENSITIVE_TERMS = {
    "年龄",
    "性别",
    "婚育",
    "已婚",
    "未婚",
    "地域歧视",
    "学校歧视",
    "male",
    "female",
    "marital",
    "age",
}


@dataclass
class ReportResult:
    candidate_summary: str
    highlights: List[str]
    risks: List[str]
    interview_questions: List[str]


def generate_report(jd: JDData, resume: ResumeData, score: ScoreResult) -> ReportResult:
    summary = _build_summary(jd, resume, score)
    highlights = _build_highlights(jd, resume, score)
    risks = _build_risks(score)
    interview_questions = _build_interview_questions(score)

    return ReportResult(
        candidate_summary=_sanitize_line(summary),
        highlights=_sanitize_list(highlights, max_items=3),
        risks=_sanitize_list(risks, max_items=3),
        interview_questions=_sanitize_list(interview_questions, max_items=4),
    )


def _build_summary(jd: JDData, resume: ResumeData, score: ScoreResult) -> str:
    parts = []
    if resume.name:
        parts.append(f"{resume.name} 的岗位匹配分析已完成")
    else:
        parts.append("候选人的岗位匹配分析已完成")

    if jd.title:
        parts.append(f"目标岗位为 {jd.title}")
    if resume.years_of_experience is not None:
        parts.append(f"简历显示工作年限约 {resume.years_of_experience} 年")
    parts.append(f"综合评分为 {score.overall}")
    return "，".join(parts) + "。"


def _build_highlights(jd: JDData, resume: ResumeData, score: ScoreResult) -> List[str]:
    highlights: List[str] = []
    if score.matched_must:
        highlights.append(f"命中关键要求：{', '.join(score.matched_must[:3])}")
    if score.matched_nice:
        highlights.append(f"命中加分项：{', '.join(score.matched_nice[:2])}")
    if resume.years_of_experience is not None:
        highlights.append(f"具备 {resume.years_of_experience} 年相关经验（来自简历文本）")
    if jd.education_requirement and resume.education:
        highlights.append("简历中包含学历信息，可用于岗位学历要求核对")
    if not highlights:
        highlights.append("已完成基础匹配计算，建议补充更完整简历信息以提高判断准确性")
    return highlights


def _build_risks(score: ScoreResult) -> List[str]:
    risks: List[str] = []
    if score.missing_must:
        risks.append(f"需要确认：以下必备项在简历中未明确体现：{', '.join(score.missing_must[:3])}")
    if score.experience < 60:
        risks.append("需要确认：工作年限与岗位要求可能存在差距。")
    if score.education < 70:
        risks.append("需要确认：学历信息可能不足以满足岗位要求。")
    if score.relevance < 60:
        risks.append("需要确认：岗位相关项目或场景经验在简历中体现有限。")
    if not risks:
        risks.append("需要确认：建议在面试中核实候选人的关键项目贡献与业务指标结果。")
    return risks


def _build_interview_questions(score: ScoreResult) -> List[str]:
    questions = [
        "请介绍一个与你目标岗位最相关的项目，并说明你的具体贡献和结果。",
        "你如何验证自己的分析结论是可靠的？请给出一个实际例子。",
    ]
    if score.missing_must:
        questions.append(f"请补充你在 {score.missing_must[0]} 方面的实践经验。")
    if score.relevance < 60:
        questions.append("你过去的项目如何与当前岗位的业务场景建立直接关联？")
    return questions


def _sanitize_list(lines: List[str], max_items: int) -> List[str]:
    sanitized = [_sanitize_line(line) for line in lines]
    sanitized = [line for line in sanitized if line]
    return sanitized[:max_items]


def _sanitize_line(line: str) -> str:
    clean = line
    lower = clean.lower()
    if any(term in clean for term in _SENSITIVE_TERMS) or any(term in lower for term in _SENSITIVE_TERMS):
        return "内容触发合规拦截，已移除，请人工确认。"
    clean = clean.replace("肯定不行", "需要确认")
    clean = clean.replace("不适合", "需要确认")
    return clean.strip()
