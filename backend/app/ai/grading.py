"""作答判分：客观题规则判分，简答题按评分要点（rubric）打分。

当前为本地规则/Mock 评分器，后续接入真实模型时可在保持返回结构不变的前提下
替换为 LLM 评分（由 AI 适配层完成），并继续写入 ``ai_call_logs``。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class GradeOutcome:
    is_correct: bool
    score: float
    feedback: dict = field(default_factory=dict)
    graded_by: str = "rule"


_PUNCT_RE = re.compile(r"[\s，。,.!?！？；;：:、\"'“”‘’()（）\[\]【】{}<>《》_\-—/\\|]+")

_TRUE_WORDS = {"true", "t", "1", "对", "正确", "是", "yes", "y", "√"}
_FALSE_WORDS = {"false", "f", "0", "错", "错误", "否", "no", "n", "×"}


def normalize_text(text: str) -> str:
    return _PUNCT_RE.sub("", (text or "").strip().lower())


def _letters(text: str) -> list[str]:
    return [char.upper() for char in re.findall(r"[a-zA-Z]", text or "")]


def _normalize_judgment(text: str) -> str | None:
    value = normalize_text(text)
    if value in _TRUE_WORDS:
        return "true"
    if value in _FALSE_WORDS:
        return "false"
    return None


def display_answer(exercise_type: str, answer: str) -> str:
    """把标准答案转换为适合展示的文本。"""
    value = (answer or "").strip()
    if exercise_type == "judgment":
        return "正确" if value == "true" else "错误"
    if exercise_type == "multiple":
        keys = sorted(set(_letters(value)))
        return "、".join(keys)
    return value


def grade_objective(
    exercise_type: str,
    answer: str,
    correct_answer: str,
    aliases: list[str] | None = None,
) -> GradeOutcome:
    """客观题判分：单选、多选、判断、填空。"""
    given = (answer or "").strip()
    correct = (correct_answer or "").strip()

    if exercise_type == "single":
        picked = _letters(given)
        expected = _letters(correct)
        is_correct = bool(picked) and picked[0] == (expected[0] if expected else "")
        summary = (
            "回答正确"
            if is_correct
            else f"回答错误：正确答案是 {display_answer('single', correct)}，你选择了 {picked[0] if picked else '（空）'}"
        )
        return GradeOutcome(
            is_correct=is_correct,
            score=100.0 if is_correct else 0.0,
            feedback={"summary": summary, "suggestion": ""},
            graded_by="rule",
        )

    if exercise_type == "multiple":
        picked_set = set(_letters(given))
        expected_set = set(_letters(correct))
        is_correct = bool(picked_set) and picked_set == expected_set
        picked_text = "、".join(sorted(picked_set)) or "（空）"
        summary = (
            "回答正确"
            if is_correct
            else f"回答错误：正确答案是 {display_answer('multiple', correct)}，你选择了 {picked_text}"
        )
        return GradeOutcome(
            is_correct=is_correct,
            score=100.0 if is_correct else 0.0,
            feedback={"summary": summary, "suggestion": ""},
            graded_by="rule",
        )

    if exercise_type == "judgment":
        picked_value = _normalize_judgment(given)
        expected_value = _normalize_judgment(correct)
        is_correct = picked_value is not None and picked_value == expected_value
        summary = (
            "回答正确"
            if is_correct
            else f"回答错误：正确答案是 {display_answer('judgment', expected_value or correct)}"
        )
        return GradeOutcome(
            is_correct=is_correct,
            score=100.0 if is_correct else 0.0,
            feedback={"summary": summary, "suggestion": ""},
            graded_by="rule",
        )

    if exercise_type == "fill":
        normalized = normalize_text(given)
        candidates = [correct, *(aliases or [])]
        is_correct = bool(normalized) and any(
            normalized == normalize_text(candidate) for candidate in candidates if candidate
        )
        summary = "回答正确" if is_correct else f"回答错误：参考答案是「{correct}」"
        return GradeOutcome(
            is_correct=is_correct,
            score=100.0 if is_correct else 0.0,
            feedback={"summary": summary, "suggestion": ""},
            graded_by="rule",
        )

    # 未知题型按错误处理
    return GradeOutcome(
        is_correct=False,
        score=0.0,
        feedback={"summary": "无法识别的题型，未计分", "suggestion": ""},
        graded_by="rule",
    )


def _fallback_rubric(reference_answer: str) -> list[dict]:
    parts = [
        part.strip()
        for part in re.split(r"[，。、；;,.\n]+", reference_answer or "")
        if len(part.strip()) >= 2
    ]
    if not parts:
        parts = [reference_answer or "要点"]
    weight = round(100 / len(parts), 2)
    return [{"point": part, "keywords": [part], "weight": weight} for part in parts]


def grade_short_answer(
    answer: str, rubric: list[dict] | None, reference_answer: str = ""
) -> GradeOutcome:
    """简答题按评分要点打分：命中要点关键词即获得该要点权重分。"""
    points = [item for item in (rubric or []) if isinstance(item, dict)]
    if not points:
        points = _fallback_rubric(reference_answer)

    answer_norm = normalize_text(answer)
    total_weight = sum(float(item.get("weight", 0) or 0) for item in points) or 100.0
    earned = 0.0
    matched_points: list[dict] = []
    missing_points: list[dict] = []

    for item in points:
        point_text = str(item.get("point", "")).strip() or "要点"
        weight = float(item.get("weight", 0) or 0)
        keywords = [str(kw) for kw in (item.get("keywords") or []) if str(kw).strip()]
        hit_keywords = [
            kw for kw in keywords if normalize_text(kw) and normalize_text(kw) in answer_norm
        ]
        if hit_keywords:
            earned += weight
            matched_points.append(
                {"point": point_text, "weight": weight, "matched_keywords": hit_keywords}
            )
        else:
            missing_points.append({"point": point_text, "weight": weight})

    score = round(earned / total_weight * 100, 1) if total_weight else 0.0
    score = max(0.0, min(100.0, score))
    is_correct = score >= 60.0

    if is_correct:
        suggestion = (
            "已覆盖大部分评分要点，可对照参考答案补充细节，让表述更完整。"
            if missing_points
            else "要点覆盖完整，表述清晰，可以继续挑战更高难度的题目。"
        )
    else:
        suggestion = "建议对照参考答案，把未覆盖的要点用自己的话补充完整后再试一次。"

    return GradeOutcome(
        is_correct=is_correct,
        score=score,
        feedback={
            "summary": f"简答题得分 {score} 分（满分 100 分），{'达到' if is_correct else '未达到'}合格线 60 分",
            "matched_points": matched_points,
            "missing_points": missing_points,
            "suggestion": suggestion,
        },
        graded_by="mock_rubric",
    )
