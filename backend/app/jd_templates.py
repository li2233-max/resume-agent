from __future__ import annotations

from .models import JDTemplateItem

_TEMPLATES: list[JDTemplateItem] = [
    JDTemplateItem(
        id="pm-general",
        name="产品经理（通用）",
        title="产品经理",
        tags=["产品", "需求", "协作"],
        description="适合 B 端 / C 端通用产品岗位初筛。",
        jd_text=(
            "岗位：产品经理\n"
            "岗位职责：负责需求分析、方案设计与跨团队协作推进，跟进版本上线与效果复盘。\n"
            "任职要求：3年以上产品经验，能独立产出PRD和流程图，具备数据分析意识。\n"
            "加分项：有增长、商业化或中后台产品经验。\n"
            "学历要求：本科及以上。"
        ),
    ),
    JDTemplateItem(
        id="data-analyst",
        name="数据分析师",
        title="数据分析师",
        tags=["SQL", "报表", "A/B Test"],
        description="用于业务分析、增长分析和数据报表类岗位。",
        jd_text=(
            "岗位：数据分析师\n"
            "任职要求：3年以上经验，熟悉SQL、数据分析、报表体系。\n"
            "加分项：Python、A/B Test。\n"
            "学历要求：本科及以上。"
        ),
    ),
    JDTemplateItem(
        id="java-engineer",
        name="Java工程师",
        title="Java工程师",
        tags=["Java", "Spring Boot", "MySQL"],
        description="适合后端研发岗位基础筛选。",
        jd_text=(
            "岗位：Java工程师\n"
            "任职要求：3年以上Java开发经验，熟悉Spring Boot、MySQL、Redis。\n"
            "有良好编码规范和问题排查能力，能独立负责业务模块。\n"
            "加分项：有微服务与高并发系统经验。\n"
            "学历要求：本科及以上。"
        ),
    ),
    JDTemplateItem(
        id="sales-ops",
        name="销售运营",
        title="销售运营",
        tags=["CRM", "流程优化", "数据复盘"],
        description="适合销售支持、流程运营和经营分析场景。",
        jd_text=(
            "岗位：销售运营\n"
            "岗位职责：负责销售流程优化、CRM数据管理、经营数据复盘与策略支持。\n"
            "任职要求：2年以上销售运营或业务运营经验，具备跨部门沟通与推进能力。\n"
            "加分项：熟悉SQL或BI工具。\n"
            "学历要求：本科及以上。"
        ),
    ),
]


def list_jd_templates() -> list[JDTemplateItem]:
    return _TEMPLATES
