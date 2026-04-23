from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import fitz
from docx import Document

from .models import ResumeData

_SKILL_KEYWORDS = {
    "sql",
    "python",
    "tableau",
    "power bi",
    "excel",
    "a/b test",
    "pandas",
    "numpy",
    "fastapi",
    "langgraph",
    "pytorch",
    "tensorflow",
    "machine learning",
    "data analysis",
    "visualization",
    "statistics",
    "机器学习",
    "数据分析",
    "可视化",
    "统计",
}


def _normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _split_items(raw: str) -> List[str]:
    items = re.split(r"[,，、/|;；\n]+", raw)
    return [item.strip() for item in items if item.strip()]


def _unique_keep_order(items: Iterable[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def extract_text_from_file(filename: str, content: bytes) -> Tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        return _extract_text_from_txt(content), "txt"
    if suffix == ".docx":
        return _extract_text_from_docx(content), "docx"
    if suffix == ".pdf":
        return _extract_text_from_pdf(content), "pdf"
    raise ValueError("unsupported file type, only .txt .docx .pdf are accepted")


def _extract_text_from_txt(content: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("failed to decode txt content with supported encodings")


def _extract_text_from_docx(content: bytes) -> str:
    document = Document(BytesIO(content))
    lines = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    if not lines:
        raise ValueError("docx has no readable text content")
    return "\n".join(lines)


def _extract_text_from_pdf(content: bytes) -> str:
    pdf = fitz.open(stream=content, filetype="pdf")
    try:
        text = "\n".join(page.get_text("text") for page in pdf)
    finally:
        pdf.close()
    text = text.strip()
    if not text:
        raise ValueError("pdf has no readable text content")
    return text


def parse_resume_text(text: str) -> ResumeData:
    normalized = _normalize_text(text)
    lines = [line.strip() for line in normalized.split("\n") if line.strip()]

    name = _extract_name(lines)
    education = _extract_education(lines)
    years_of_experience = _extract_years(normalized)
    skills = _extract_skills(lines, normalized)
    work_experience = _extract_work_experience(lines)
    projects = _extract_projects(lines)

    return ResumeData(
        name=name,
        education=education,
        years_of_experience=years_of_experience,
        skills=skills,
        work_experience=work_experience,
        projects=projects,
    )


def _extract_name(lines: List[str]) -> Optional[str]:
    if not lines:
        return None
    candidate = lines[0]
    if len(candidate) > 24:
        return None
    if re.search(r"[：:]", candidate):
        return None
    if re.search(r"(简历|resume|curriculum)", candidate, flags=re.IGNORECASE):
        return None
    return candidate


def _extract_education(lines: List[str]) -> List[str]:
    matches = []
    for line in lines:
        if re.search(
            r"(本科|硕士|博士|大专|学士|学历|education|bachelor|master|phd)",
            line,
            flags=re.IGNORECASE,
        ):
            matches.append(line)
    return _unique_keep_order(matches)


def _extract_years(text: str) -> Optional[int]:
    years = []
    for matched in re.findall(r"(\d{1,2})\s*年", text):
        value = int(matched)
        if 0 <= value <= 50:
            years.append(value)
    return max(years) if years else None


def _extract_skills(lines: List[str], text: str) -> List[str]:
    skills: List[str] = []
    for line in lines:
        if re.search(r"(技能|skill|技术栈|tools)", line, flags=re.IGNORECASE):
            skills.extend(_split_items(re.sub(r".*?[：:]", "", line)))

    text_lower = text.lower()
    for keyword in _SKILL_KEYWORDS:
        if keyword in text_lower:
            skills.append(keyword.upper() if keyword == "sql" else keyword)

    cleaned = [item.strip() for item in skills if item.strip()]
    return _unique_keep_order(cleaned)


def _extract_work_experience(lines: List[str]) -> List[str]:
    matches = []
    for line in lines:
        if re.search(
            r"(工作经历|工作经验|任职|公司|experience|intern)",
            line,
            flags=re.IGNORECASE,
        ):
            matches.append(line)
    return _unique_keep_order(matches)


def _extract_projects(lines: List[str]) -> List[str]:
    matches = []
    for line in lines:
        if re.search(r"(项目|project)", line, flags=re.IGNORECASE):
            matches.append(line)
    return _unique_keep_order(matches)
