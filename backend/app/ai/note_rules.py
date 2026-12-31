"""学习笔记本地规则生成：Mock 导师或 AI 异常/超时时使用，保证基于真实数据产出可复习笔记。"""
from __future__ import annotations

_CATEGORY_LABELS = {"high_freq": "高频易错", "weak": "薄弱巩固", "recent": "最近学习"}


def _truncate(text: str, limit: int) -> str:
    clean = str(text or "").strip()
    return clean if len(clean) <= limit else clean[:limit] + "…（已截断）"


def describe_knowledge_point(name: str, units: list[str] | None = None, score: float | None = None) -> dict:
    """依据内置主题知识包与掌握度，生成知识点要点、复习建议与常见误区。"""
    from app.ai.mock import _match_topic  # 延迟导入，避免与 mock.py 循环依赖

    unit_list = sorted(units or [])
    topic = _match_topic(name + " " + " ".join(unit_list))
    if topic is not None:
        summary = _truncate(topic.concept, 600)
        points = [_truncate(item, 240) for item in topic.points[:3]]
        pitfalls = [_truncate(item, 160) for item in (topic.pitfalls or ())[:3]]
        review_item = points[0] if points else "用自己的话复述概念并完成 1 道基础练习"
        next_step = _truncate(topic.next_step, 200) if topic.next_step else "完成 1 道基础练习并核对解析"
    else:
        unit_text = "、".join(unit_list[:2]) or "当前学习路径"
        summary = (
            f"「{name}」出现在{unit_text}中，建议按「回看定义 → 最小示例 → 练习检验」的顺序巩固。"
        )
        review_item = f"回看「{name}」的核心定义与示例，用自己的话写出 2 条要点"
        pitfalls = ["只看结论不动手验证", "遇到报错不读提示直接跳过"]
        next_step = "完成 2 道基础练习并复盘错题解析"

    if score is not None and score < 60:
        review_item = f"薄弱项（掌握度 {score:.0f} 分）：{_truncate(review_item, 420)}"
    return {
        "summary": summary,
        "review_item": review_item,
        "pitfalls": pitfalls,
        "next_step": next_step,
    }


def build_note_payload(note_data: dict) -> dict:
    """根据确定性采集结果生成 StudyNoteDraft 兼容的 JSON 字典。"""
    items = [item for item in (note_data.get("knowledge_points") or []) if isinstance(item, dict)]
    summary = note_data.get("summary") or {}
    window_label = str(note_data.get("window_label") or "近 7 天")
    display_name = str(note_data.get("display_name") or "同学")

    sections: list[dict] = []
    review_checklist: list[str] = []
    highlights: list[str] = []

    for item in items:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        units = [str(unit) for unit in (item.get("units") or [])]
        score = item.get("score")
        is_weak = bool(item.get("is_weak"))
        category = str(item.get("category") or "recent")
        desc = describe_knowledge_point(name, units, score)
        section = {
            "knowledge_point": name,
            "category": category,
            "score": score,
            "is_weak": is_weak,
            "error_count": int(item.get("error_count") or 0),
            "wrong_question_count": int(item.get("wrong_question_count") or 0),
            "units": units[:6],
            "summary": str(item.get("summary") or desc["summary"]),
            "review_item": str(item.get("review_item") or desc["review_item"]),
            "pitfalls": [str(p) for p in (item.get("pitfalls") or desc["pitfalls"])][:3],
            "wrong_examples": list(item.get("wrong_examples") or []),
        }
        sections.append(section)
        tag = " `薄弱`" if is_weak else ""
        review_checklist.append(f"- [ ] **{name}**{tag}：{section['review_item']}")
        if is_weak:
            highlights.append(f"薄弱知识点「{name}」需要优先复习")

    if not highlights:
        if sections:
            highlights.append(f"本次收录 {len(sections)} 个知识点，建议按复习清单逐项核对")
        else:
            highlights.append("当前窗口还没有可归档的学习记录，先完成一个单元或一道练习吧")

    matched = int(summary.get("matched_knowledge_points") or 0)
    selected = int(summary.get("selected_knowledge_points") or len(sections))
    truncated = int(summary.get("truncated_knowledge_points") or max(0, matched - selected))
    matched_wrong = int(summary.get("matched_wrong_questions") or 0)
    selected_wrong = int(summary.get("selected_wrong_examples") or 0)
    truncated_wrong = int(summary.get("truncated_wrong_questions") or max(0, matched_wrong - selected_wrong))

    overview_lines = [
        f"{display_name}，这份笔记按知识点汇总了{window_label}的学习内容与易错点，可直接用于离线复习。",
        f"- 知识点：共命中 {matched} 个，收录 {selected} 个，已截断 {truncated} 个。",
        f"- 错题：共命中 {matched_wrong} 条，收录 {selected_wrong} 条，已截断 {truncated_wrong} 条。",
    ]
    weak_names = [str(s["knowledge_point"]) for s in sections if s.get("is_weak")]
    if weak_names:
        overview_lines.append(f"- 重点薄弱：{'、'.join(weak_names[:6])}（掌握度低于 60 分）。")
    if truncated:
        overview_lines.append(
            "  截断说明：优先保留高频错题与薄弱知识点，最近学习知识点按时间倒序补足副槽位。"
        )
    overview_lines.append("- 建议用法：先做「高频易错复盘」，再对照「薄弱与复习清单」逐项打勾。")

    title = f"学习笔记 · {window_label}（收录 {selected} 个知识点）"
    return {
        "title": title,
        "overview": "\n".join(overview_lines),
        "sections": sections,
        "review_checklist": review_checklist,
        "highlights": highlights[:5],
    }


__all__ = ["build_note_payload", "describe_knowledge_point", "_CATEGORY_LABELS"]
