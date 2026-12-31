"""学习报告本地规则生成：AI 不可用或使用 Mock 导师时，根据统计数据生成总结与建议。"""
from __future__ import annotations


def _period_label(period_type: str) -> str:
    return "本周" if period_type == "weekly" else "本阶段"


def build_report_payload(stats: dict) -> dict:
    """根据统计字典生成 {title, summary, highlights, suggestions}。"""
    period_type = str(stats.get("period_type") or "weekly")
    label = _period_label(period_type)
    start = str(stats.get("period_start") or "")
    end = str(stats.get("period_end") or "")
    goal_title = str(stats.get("goal_title") or "当前学习目标")
    display_name = str(stats.get("display_name") or "同学")

    completed_units = [str(item) for item in (stats.get("completed_units") or [])]
    completed_count = int(stats.get("completed_unit_count") or len(completed_units))
    study_minutes = int(stats.get("study_minutes") or 0)
    active_days = int(stats.get("active_days") or 0)
    streak_days = int(stats.get("streak_days") or 0)

    exercise = stats.get("exercise") or {}
    attempts = int(exercise.get("attempts") or 0)
    correct = int(exercise.get("correct") or 0)
    accuracy = float(exercise.get("accuracy") or 0.0)
    wrong_count = int(exercise.get("wrong_questions") or 0)
    due_count = int(exercise.get("due_review") or 0)

    coding = stats.get("coding") or {}
    submissions = int(coding.get("submissions") or 0)
    passed = int(coding.get("passed") or 0)
    pass_rate = float(coding.get("pass_rate") or 0.0)
    solved = int(coding.get("solved") or 0)
    problems = int(coding.get("problems") or 0)

    mastery = stats.get("mastery") or {}
    average = float(mastery.get("average") or 0.0)
    weak = [str(item) for item in (mastery.get("weak") or [])]
    mastered = [str(item) for item in (mastery.get("mastered") or [])]
    weak_count = int(mastery.get("weak_count") or len(weak))
    mastered_count = int(mastery.get("mastered_count") or len(mastered))

    resources = stats.get("resources") or {}
    useful = int(resources.get("useful") or 0)
    rated = int(resources.get("rated") or 0)

    next_focus = [str(item) for item in (stats.get("next_focus") or []) if str(item).strip()]
    if not next_focus:
        next_focus = weak[:3]

    has_activity = bool(
        completed_count or study_minutes or attempts or submissions or active_days
    )

    if period_type == "weekly":
        title = f"本周学习报告（{start} 至 {end}）" if start and end else "本周学习报告"
    else:
        title = f"阶段学习报告（{goal_title}）"

    summary_lines: list[str] = []
    if has_activity:
        summary_lines.append(
            f"**{display_name}，这是你{label}的学习总结。** 围绕「{goal_title}」，"
            f"你{label}完成 {completed_count} 个学习单元，累计学习 {study_minutes} 分钟，"
            f"活跃 {active_days} 天，连续学习 {streak_days} 天。"
        )
    else:
        summary_lines.append(
            f"**{display_name}，这是你{label}的学习总结。** 围绕「{goal_title}」，"
            f"{label}还没有记录到学习行为。可以先从当前推荐单元开始，学完后用计时器记录时长，"
            "再完成几道练习检验效果。"
        )
    summary_lines.append("")
    summary_lines.append(
        f"- 练习：作答 {attempts} 次，答对 {correct} 次，正确率 {accuracy}%；"
        f"错题本待巩固 {wrong_count} 道，其中今日待复习 {due_count} 道。"
    )
    summary_lines.append(
        f"- 编程：累计 {problems} 道题，提交 {submissions} 次，通过 {passed} 次，"
        f"通过率 {pass_rate}%，已解决 {solved} 道。"
    )
    summary_lines.append(
        f"- 掌握度：平均 {average} 分；已掌握 {mastered_count} 个知识点，薄弱 {weak_count} 个；"
        f"资源反馈 {rated} 条（有用 {useful} 条）。"
    )
    if completed_units:
        shown = "、".join(completed_units[:4])
        more = f" 等 {len(completed_units)} 个单元" if len(completed_units) > 4 else ""
        summary_lines.append(f"- 完成单元：{shown}{more}。")
    if weak:
        summary_lines.append(f"- 需要加强：{'、'.join(weak[:4])}。")
    if mastered:
        summary_lines.append(f"- 已掌握：{'、'.join(mastered[:4])}。")
    summary_lines.append("")
    if next_focus:
        summary_lines.append(
            f"下一阶段建议优先关注「{'、'.join(next_focus[:2])}」，"
            "结合基础资源、练习与编程题逐步提升掌握度。"
        )
    else:
        summary_lines.append("继续保持当前节奏，学完单元后及时练习并查看掌握度变化。")

    highlights: list[str] = []
    if completed_count:
        highlights.append(f"完成 {completed_count} 个学习单元")
    if study_minutes:
        highlights.append(f"累计学习 {study_minutes} 分钟")
    if streak_days >= 2:
        highlights.append(f"连续学习 {streak_days} 天")
    if attempts and accuracy >= 60:
        highlights.append(f"练习正确率 {accuracy}%")
    if passed:
        highlights.append(f"编程题通过 {passed} 次，解决 {solved} 道题")
    if mastered:
        highlights.append(f"掌握度达到 85 分以上的知识点：{'、'.join(mastered[:3])}")
    if not highlights:
        highlights.append("本期暂无学习记录，从完成一个小单元开始积累吧。")

    focus_kp = next_focus[0] if next_focus else "当前单元核心知识点"
    focus_score = 0.0
    for item in stats.get("weak_details") or []:
        if str(item.get("name")) == focus_kp:
            focus_score = float(item.get("score") or 0.0)
            break
    suggestions: list[dict] = []
    if weak:
        suggestions.append(
            {
                "title": f"优先巩固「{focus_kp}」",
                "detail": (
                    f"当前掌握度 {focus_score} 分（低于 60 分视为薄弱），建议先看基础资源，"
                    "再完成 5 道基础练习，最后用 1 道编程题检验。"
                ),
            }
        )
    else:
        suggestions.append(
            {
                "title": f"围绕「{focus_kp}」安排练习",
                "detail": "完成 3–5 道练习并提交 1 道编程题，把新知识点转化为稳定掌握度。",
            }
        )
    if submissions:
        suggestions.append(
            {
                "title": "复盘编程提交",
                "detail": "对比最近两次提交，重点查看 AI review 中的边界条件与复杂度建议，尝试独立改写一版。",
            }
        )
    else:
        suggestions.append(
            {
                "title": "安排一次编程实战",
                "detail": "在编程练习页按当前单元生成 1 道题，先自己写，再提交看测试结果与 AI review。",
            }
        )
    if due_count or wrong_count:
        suggestions.append(
            {
                "title": "清理错题本",
                "detail": f"错题本还有 {wrong_count} 道待巩固（{due_count} 道今日待复习），优先重做到期错题并标记掌握。",
            }
        )
    else:
        suggestions.append(
            {
                "title": "保持学习节奏",
                "detail": "每天固定 25–40 分钟学习时间，使用计时器记录时长，并在周末生成一次周报复盘。",
            }
        )

    return {
        "title": title,
        "summary": "\n".join(summary_lines),
        "highlights": highlights[:5],
        "suggestions": suggestions[:4],
    }
