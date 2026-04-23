from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .models import DimensionScores, JDData, ResumeData

WEIGHT_SKILLS = 0.4
WEIGHT_EXPERIENCE = 0.3
WEIGHT_RELEVANCE = 0.2
WEIGHT_EDUCATION = 0.1


@dataclass
class ScoreResult:
    skills: int
    experience: int
    relevance: int
    education: int
    overall: int
    matched_must: List[str]
    missing_must: List[str]
    matched_nice: List[str]

    def as_dimension_scores(self) -> DimensionScores:
        return DimensionScores(
            skills=self.skills,
            experience=self.experience,
            relevance=self.relevance,
            education=self.education,
        )


def score_candidate(jd: JDData, resume: ResumeData) -> ScoreResult:
    skills_score, matched_must, missing_must, matched_nice = _score_skills(jd, resume)
    experience_score = _score_experience(jd, resume)
    relevance_score = _score_relevance(jd, resume)
    education_score = _score_education(jd, resume)

    overall = round(
        skills_score * WEIGHT_SKILLS
        + experience_score * WEIGHT_EXPERIENCE
        + relevance_score * WEIGHT_RELEVANCE
        + education_score * WEIGHT_EDUCATION
    )

    return ScoreResult(
        skills=skills_score,
        experience=experience_score,
        relevance=relevance_score,
        education=education_score,
        overall=overall,
        matched_must=matched_must,
        missing_must=missing_must,
        matched_nice=matched_nice,
    )


def _score_skills(jd: JDData, resume: ResumeData) -> Tuple[int, List[str], List[str], List[str]]:
    must = [item.strip() for item in jd.must_have if item.strip()]
    nice = [item.strip() for item in jd.nice_to_have if item.strip()]
    resume_skills = [item.lower() for item in resume.skills]

    if not must and not nice:
        return 70, [], [], []

    matched_must = [req for req in must if _contains_any(req, resume_skills)]
    missing_must = [req for req in must if req not in matched_must]
    matched_nice = [req for req in nice if _contains_any(req, resume_skills)]

    must_ratio = len(matched_must) / len(must) if must else 1.0
    nice_ratio = len(matched_nice) / len(nice) if nice else 0.5
    score = round(must_ratio * 80 + nice_ratio * 20)
    return max(0, min(100, score)), matched_must, missing_must, matched_nice


def _score_experience(jd: JDData, resume: ResumeData) -> int:
    required = _extract_years(jd.experience_requirement)
    actual = resume.years_of_experience

    if required is None:
        return 70 if actual is None else min(100, 60 + actual * 5)
    if actual is None:
        return 40
    if actual >= required:
        return min(100, 80 + (actual - required) * 5)
    gap = required - actual
    return max(0, 75 - gap * 20)


def _score_relevance(jd: JDData, resume: ResumeData) -> int:
    haystack = " ".join(resume.work_experience + resume.projects + resume.skills).lower()
    keywords = []
    if jd.title:
        keywords.extend([token for token in re.split(r"[\s/、,，]+", jd.title) if token])
    keywords.extend(jd.must_have[:5])

    cleaned = [k.lower().strip() for k in keywords if k.strip()]
    if not cleaned:
        return 70

    matched = sum(1 for kw in cleaned if kw in haystack)
    ratio = matched / len(cleaned)
    return max(0, min(100, round(40 + ratio * 60)))


def _score_education(jd: JDData, resume: ResumeData) -> int:
    required_level = _education_level(jd.education_requirement)
    actual_level = _education_level(" ".join(resume.education))

    if required_level is None:
        return 70 if actual_level is None else 85
    if actual_level is None:
        return 40
    if actual_level >= required_level:
        return 100
    return 55


def _extract_years(requirement: Optional[str]) -> Optional[int]:
    if not requirement:
        return None
    match = re.search(r"(\d{1,2})", requirement)
    return int(match.group(1)) if match else None


def _education_level(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    lower = text.lower()
    if "博士" in lower or "phd" in lower:
        return 4
    if "硕士" in lower or "研究生" in lower or "master" in lower:
        return 3
    if "本科" in lower or "学士" in lower or "bachelor" in lower:
        return 2
    if "大专" in lower:
        return 1
    return None


def _contains_any(requirement: str, resume_skills_lower: List[str]) -> bool:
    tokens = [token.strip().lower() for token in re.split(r"[\s/、,，]+", requirement) if token.strip()]
    if not tokens:
        return False
    joined = " ".join(resume_skills_lower)
    return any(token in joined for token in tokens)
