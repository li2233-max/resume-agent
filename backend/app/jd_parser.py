from __future__ import annotations

import re
from typing import Iterable, List, Optional

from .models import JDData

_MUST_HINTS = ("必须", "必备", "任职要求", "岗位要求", "required", "must")
_NICE_HINTS = ("加分", "优先", "bonus", "preferred", "nice to have")
_ROLE_KEYWORDS = {
    "数据分析师": ("数据分析", "sql", "报表"),
    "产品经理": ("产品", "需求", "prd"),
    "java工程师": ("java", "spring", "后端"),
    "前端工程师": ("vue", "react", "前端"),
}


def _normalize(text: str) -> str:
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


def parse_jd_text(jd_text: str) -> JDData:
    text = _normalize(jd_text)
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    title = _extract_title(lines)
    must_have = _extract_requirements(lines, _MUST_HINTS)
    nice_to_have = _extract_requirements(lines, _NICE_HINTS)
    experience_requirement = _extract_experience_requirement(text)
    education_requirement = _extract_education_requirement(text)
    role_type = _infer_role_type(text, title)

    return JDData(
        title=title,
        must_have=must_have,
        nice_to_have=nice_to_have,
        experience_requirement=experience_requirement,
        education_requirement=education_requirement,
        role_type=role_type,
    )


def _extract_title(lines: List[str]) -> Optional[str]:
    if not lines:
        return None

    for line in lines[:5]:
        match = re.search(r"(岗位|职位|title)[：:]\s*(.+)", line, flags=re.IGNORECASE)
        if match:
            return match.group(2).strip()

    first = lines[0]
    if len(first) <= 40 and not re.search(r"(职责|要求|描述|工作内容)", first):
        return first
    return None


def _extract_requirements(lines: List[str], hints: tuple[str, ...]) -> List[str]:
    results: List[str] = []
    for line in lines:
        lower_line = line.lower()
        if any(hint in line or hint in lower_line for hint in hints):
            tail = re.sub(r".*?[：:]", "", line)
            results.extend(_split_items(tail))

    # If no explicit section is found, try bullets as fallback.
    if not results:
        for line in lines:
            if line.startswith(("-", "•", "*", "1.", "2.", "3.")):
                results.extend(_split_items(line))

    return _unique_keep_order(results)


def _extract_experience_requirement(text: str) -> Optional[str]:
    match = re.search(r"(\d{1,2})\s*年(?:以上|及以上|\+)?", text)
    if match:
        return f"{match.group(1)}年以上"
    if re.search(r"(经验不限|应届|校招)", text):
        return "经验不限"
    return None


def _extract_education_requirement(text: str) -> Optional[str]:
    if re.search(r"(博士)", text):
        return "博士及以上"
    if re.search(r"(硕士|研究生)", text):
        return "硕士及以上"
    if re.search(r"(本科)", text):
        return "本科及以上"
    if re.search(r"(大专)", text):
        return "大专及以上"
    return None


def _infer_role_type(text: str, title: Optional[str]) -> Optional[str]:
    lower_text = text.lower()
    if title:
        lower_text = f"{title.lower()}\n{lower_text}"
    for role, keywords in _ROLE_KEYWORDS.items():
        if any(keyword in lower_text for keyword in keywords):
            return role
    return None
