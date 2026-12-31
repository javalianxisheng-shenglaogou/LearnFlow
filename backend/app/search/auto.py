"""自动联网判定：对时效性 / 事实性问题自动触发搜索，其余问题默认不联网。

本地规则实现（关键词 + 年份识别），无需额外调用模型；后续可替换为模型分类。
"""
from __future__ import annotations

import re

# 时效性关键词（小写匹配；中文直接包含判断）
_TIME_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("最新", "最新"),
    ("最近", "最近"),
    ("目前", "目前"),
    ("当前", "当前"),
    ("今年", "今年"),
    ("去年", "去年"),
    ("明年", "明年"),
    ("今天", "今天"),
    ("今日", "今日"),
    ("本周", "本周"),
    ("本月", "本月"),
    ("实时", "实时"),
    ("刚刚", "刚刚"),
    ("什么时候", "什么时候"),
    ("几月", "几月"),
    ("几号", "几号"),
    ("新闻", "新闻"),
    ("新特性", "新特性"),
    ("新功能", "新功能"),
    ("新版本", "新版本"),
    ("发布", "发布"),
    ("上市", "上市"),
    ("价格", "价格"),
    ("股价", "股价"),
    ("汇率", "汇率"),
    ("天气", "天气"),
    ("赛程", "赛程"),
    ("赛事", "赛事"),
    ("排名", "排名"),
    ("榜单", "榜单"),
    ("财报", "财报"),
    ("政策", "政策"),
    ("发布会", "发布会"),
    ("latest", "latest"),
    ("newest", "newest"),
    ("today", "today"),
    ("news", "news"),
    ("release", "release"),
)

_YEAR_PATTERN = re.compile(r"(?:19|20)\d{2}\s*年?")


def detect_auto_search(question: str) -> tuple[bool, str]:
    """判断问题是否需要自动联网，返回 ``(是否触发, 触发说明)``。"""
    text = (question or "").strip()
    if not text:
        return False, ""
    lowered = text.lower()
    for keyword, label in _TIME_KEYWORDS:
        if keyword in lowered:
            return True, f"检测到时效性关键词「{label}」，已自动联网搜索"
    matched = _YEAR_PATTERN.search(text)
    if matched:
        year = matched.group(0).strip()
        return True, f"检测到年份「{year}」，已自动联网搜索"
    return False, ""
