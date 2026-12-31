"""追问建议：根据问题类型与学习上下文生成 2–3 条后续追问（本地规则，可后续替换为模型生成）。"""
from __future__ import annotations

_MAX_SUGGESTIONS = 3
_MAX_LENGTH = 60
_TOPIC_LIMIT = 16


def _topic(question: str) -> str:
    text = " ".join((question or "").split())
    for mark in ("？", "?", "。", "！", "!"):
        text = text.replace(mark, "")
    return text[:_TOPIC_LIMIT]


def suggest_followups(
    question: str, answer_mode: str = "guided", context: dict | None = None
) -> list[str]:
    """生成追问建议：前两条来自问题类型模板，第三条优先结合当前单元或薄弱知识点。"""
    text = (question or "").lower()
    topic = _topic(question)

    if any(word in text for word in ("区别", "不同", "对比", "还是", " vs ")):
        base = [
            "能用表格对比一下它们的适用场景吗？",
            "能各举一个实际例子吗？",
            "初学者最容易混淆的地方是什么？",
        ]
    elif any(word in text for word in ("怎么", "如何", "怎样", "步骤", "流程")):
        base = [
            "能给出一个完整的操作示例吗？",
            "过程中常见的错误有哪些？",
            "如何验证我的做法是否正确？",
        ]
    elif any(word in text for word in ("为什么", "原因", "原理")):
        base = [
            "能结合一个具体场景解释吗？",
            "这个原理还有哪些常见应用？",
            "有哪些容易忽略的前提条件？",
        ]
    elif any(word in text for word in ("什么是", "是什么", "概念", "介绍", "作用")):
        base = [
            "能举一个生活中的例子吗？",
            "它最常见的应用场景有哪些？",
            "学习这个之前需要先掌握什么？",
        ]
    elif any(word in text for word in ("练习", "题目", "题", "考", "面试")):
        base = [
            "能再出一道类似的题目让我练习吗？",
            "这类题目的解题思路是什么？",
            "我答错的话通常错在哪一步？",
        ]
    else:
        base = [
            "能再详细解释一下吗？",
            "能举一个具体的例子吗？",
            "这个知识点容易在哪些地方出错？",
        ]

    ctx = context or {}
    context_items: list[str] = []
    current_unit = ctx.get("current_unit")
    if current_unit and current_unit.get("title"):
        context_items.append(f"「{current_unit['title']}」这个单元还有哪些重点需要掌握？")
    weak = ctx.get("weak_knowledge_points") or []
    if weak:
        context_items.append(f"我在「{weak[0]}」上比较薄弱，应该怎么补？")
    if topic and not context_items:
        context_items.append(f"关于「{topic}」，能给我一道练习题吗？")

    items = base[:2] + (context_items[:1] if context_items else base[2:3])
    result: list[str] = []
    for item in items:
        cleaned = item.strip()[:_MAX_LENGTH]
        if cleaned and cleaned not in result:
            result.append(cleaned)
        if len(result) >= _MAX_SUGGESTIONS:
            break
    return result
