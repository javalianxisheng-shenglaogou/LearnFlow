"""自适应推荐服务：根据知识点掌握度与学习进度，调整资源难度、练习题量与后续学习建议。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    KnowledgeMastery,
    LearningGoal,
    LearningPath,
    PathUnit,
    User,
    UserProfile,
)
from app.schemas.adaptive import (
    AdaptiveKnowledgePoint,
    AdaptiveNextStep,
    AdaptivePlanOut,
    AdaptiveUnit,
    SuggestedCoding,
    SuggestedExercise,
    SuggestedResource,
)
from app.services.path_service import build_path_summary, knowledge_points_with_attempts

DIFFICULTY_LABELS = {"easy": "基础", "medium": "中等", "hard": "进阶", "mixed": "混合"}
RESOURCE_LABELS = {"beginner": "入门", "intermediate": "进阶", "advanced": "高阶"}
LEVEL_LABELS = {"beginner": "零基础", "intermediate": "有一定基础", "advanced": "比较熟练"}


def _active_path(db: Session, user_id: int) -> LearningPath | None:
    active_goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )
    path: LearningPath | None = None
    if active_goal is not None:
        path = db.scalar(
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.goal_id == active_goal.id,
                LearningPath.status == "active",
            )
            .order_by(LearningPath.version.desc(), LearningPath.id.desc())
            .limit(1)
        )
    if path is None:
        path = db.scalar(
            select(LearningPath)
            .where(LearningPath.user_id == user_id, LearningPath.status == "active")
            .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
            .limit(1)
        )
    return path


def _ordered_units(path: LearningPath | None) -> list[tuple[PathUnit, str]]:
    if path is None:
        return []
    ordered: list[tuple[PathUnit, str]] = []
    for stage in sorted(path.stages, key=lambda item: (item.order_no, item.id or 0)):
        for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
            ordered.append((unit, stage.title))
    return ordered


def _current_unit(ordered: list[tuple[PathUnit, str]]) -> PathUnit | None:
    for unit, _ in ordered:
        if unit.status == "in_progress":
            return unit
    for unit, _ in ordered:
        if unit.status == "not_started":
            return unit
    return ordered[0][0] if ordered else None


def _profile_level(db: Session, user_id: int) -> str:
    profile = db.get(UserProfile, user_id)
    return profile.level if profile is not None and profile.level else "beginner"


def _classify(score: float, has_activity: bool) -> tuple[str, str, int, str, str, str, str]:
    """返回 (level, action, exercise_count, exercise_difficulty, coding_difficulty, resource_difficulty, reason)。"""
    if has_activity and score < 60:
        return (
            "weak",
            "remedial",
            5,
            "easy",
            "easy",
            "beginner",
            f"掌握度 {score} 分，低于 60 分，建议先补基础：看入门资源 + 5 道基础练习。",
        )
    if not has_activity:
        return (
            "new",
            "learn",
            3,
            "easy",
            "easy",
            "beginner",
            "尚未检测到学习记录，建议从基础题开始建立掌握度。",
        )
    if score < 85:
        return (
            "consolidating",
            "practice",
            4,
            "medium",
            "medium",
            "intermediate",
            f"掌握度 {score} 分，处于巩固阶段，建议用中等难度练习与编程题加深理解。",
        )
    return (
        "mastered",
        "advance",
        2,
        "hard",
        "medium",
        "advanced",
        f"掌握度 {score} 分，已掌握，建议进阶挑战或适当跳过。",
    )


def build_adaptive_plan(db: Session, user: User) -> AdaptivePlanOut:
    """生成自适应学习计划：知识点分层、推荐练习/编程/资源设置与下一步行动。"""
    path = _active_path(db, user.id)
    ordered = _ordered_units(path)
    current = _current_unit(ordered)
    summary = build_path_summary(path) if path is not None else None

    path_kps: list[str] = []
    for unit, _ in ordered:
        for kp in unit.knowledge_points or []:
            name = str(kp).strip()
            if name and name not in path_kps:
                path_kps.append(name)

    mastery_rows = list(
        db.scalars(
            select(KnowledgeMastery)
            .where(KnowledgeMastery.user_id == user.id)
            .order_by(KnowledgeMastery.score.asc(), KnowledgeMastery.knowledge_point.asc())
        ).all()
    )
    mastery_map = {row.knowledge_point: row for row in mastery_rows}
    attempted_kps = knowledge_points_with_attempts(db, user.id)

    ordered_names: list[str] = list(path_kps)
    for row in mastery_rows:
        if row.knowledge_point not in ordered_names:
            ordered_names.append(row.knowledge_point)

    kp_items: list[AdaptiveKnowledgePoint] = []
    for name in ordered_names:
        row = mastery_map.get(name)
        score = round(float(row.score), 1) if row is not None else 0.0
        has_activity = name in attempted_kps or (
            row is not None
            and (row.task_score > 0 or row.exercise_score > 0 or row.coding_score > 0)
        )
        level, action, count, diff, coding_diff, res_diff, reason = _classify(score, has_activity)
        kp_items.append(
            AdaptiveKnowledgePoint(
                name=name,
                score=score,
                level=level,
                action=action,
                reason=reason,
                suggested_exercise_count=count,
                suggested_difficulty=diff,
                suggested_coding_difficulty=coding_diff,
                suggested_resource_difficulty=res_diff,
                in_path=name in path_kps,
            )
        )

    weak_items = [item for item in kp_items if item.level == "weak"]
    mastered_items = [item for item in kp_items if item.level == "mastered"]

    current_unit_out: AdaptiveUnit | None = None
    current_unit_mastery: float | None = None
    if current is not None:
        unit_kps = [str(kp).strip() for kp in (current.knowledge_points or []) if str(kp).strip()]
        scores = [
            float(mastery_map[kp].score)
            for kp in unit_kps
            if kp in mastery_map and kp in attempted_kps
        ]
        current_unit_mastery = round(sum(scores) / len(scores), 1) if scores else None
        current_unit_out = AdaptiveUnit(
            id=current.id,
            title=current.title,
            stage_title=next((stage for unit, stage in ordered if unit.id == current.id), ""),
            status=current.status,
            knowledge_points=unit_kps,
            mastery=current_unit_mastery if current_unit_mastery is not None else 0.0,
        )

    # 练习推荐：优先薄弱知识点，其次当前单元首个未掌握知识点
    focus_item: AdaptiveKnowledgePoint | None = None
    if weak_items:
        focus_item = weak_items[0]
    elif current is not None:
        unit_kps = [str(kp).strip() for kp in (current.knowledge_points or []) if str(kp).strip()]
        for kp in unit_kps:
            candidate = next((item for item in kp_items if item.name == kp), None)
            if candidate is not None and candidate.level != "mastered":
                focus_item = candidate
                break
        if focus_item is None and unit_kps:
            focus_item = next((item for item in kp_items if item.name == unit_kps[0]), None)
    if focus_item is None and kp_items:
        focus_item = kp_items[0]
    if focus_item is None:
        focus_item = AdaptiveKnowledgePoint(
            name="Python 基础",
            score=0.0,
            level="new",
            action="learn",
            reason="尚未生成学习路径，先按 Python 基础开始练习。",
        )

    suggested_exercise = SuggestedExercise(
        knowledge_point=focus_item.name,
        knowledge_points=[focus_item.name],
        count=focus_item.suggested_exercise_count,
        difficulty=focus_item.suggested_difficulty,
        reason=focus_item.reason,
    )

    if current_unit_mastery is None:
        unit_bucket = "beginner" if _profile_level(db, user.id) == "beginner" else "intermediate"
    elif current_unit_mastery < 60:
        unit_bucket = "beginner"
    elif current_unit_mastery < 85:
        unit_bucket = "intermediate"
    else:
        unit_bucket = "advanced"
    coding_difficulty = {"beginner": "easy", "intermediate": "medium", "advanced": "hard"}[
        unit_bucket
    ]

    suggested_coding = SuggestedCoding(
        unit_id=current.id if current is not None else None,
        unit_title=current.title if current is not None else "",
        difficulty=coding_difficulty,
        count=1,
        reason=(
            f"当前单元掌握度 {current_unit_mastery} 分，推荐{DIFFICULTY_LABELS[coding_difficulty]}难度编程题。"
            if current_unit_mastery is not None
            else "结合当前学习单元推荐 1 道编程题，提交后查看 AI review。"
        ),
    )
    suggested_resource = SuggestedResource(
        unit_id=current.id if current is not None else None,
        unit_title=current.title if current is not None else "",
        difficulty=unit_bucket,
        note=(
            f"当前单元掌握度 {current_unit_mastery} 分，优先看{RESOURCE_LABELS[unit_bucket]}难度资源。"
            if current_unit_mastery is not None
            else f"暂无单元掌握度记录，按当前水平优先推荐{RESOURCE_LABELS[unit_bucket]}难度资源。"
        ),
    )

    next_steps: list[AdaptiveNextStep] = []
    if weak_items:
        weak = weak_items[0]
        next_steps.append(
            AdaptiveNextStep(
                type="review",
                title=f"巩固薄弱知识点「{weak.name}」",
                description=weak.reason,
                route="/resources",
                priority=1,
            )
        )
        next_steps.append(
            AdaptiveNextStep(
                type="practice",
                title=f"完成 {weak.suggested_exercise_count} 道基础练习",
                description=f"针对「{weak.name}」先做基础题，答错会自动进入错题本并安排复习。",
                route="/exercises",
                priority=2,
            )
        )
    else:
        next_steps.append(
            AdaptiveNextStep(
                type="practice",
                title=f"练习「{focus_item.name}」（{focus_item.suggested_exercise_count} 题）",
                description=focus_item.reason,
                route="/exercises",
                priority=1,
            )
        )

    if current is not None:
        next_steps.append(
            AdaptiveNextStep(
                type="coding",
                title=f"编程实战：{current.title}",
                description=suggested_coding.reason,
                route="/coding",
                priority=3,
            )
        )
        next_steps.append(
            AdaptiveNextStep(
                type="resource",
                title=f"学习资源：{current.title}",
                description=suggested_resource.note,
                route=f"/resources?unit={current.id}",
                priority=4,
            )
        )
        next_steps.append(
            AdaptiveNextStep(
                type="unit",
                title=f"推进学习单元「{current.title}」",
                description="按路径顺序完成当前单元，完成后掌握度的任务分项会同步提升。",
                route="/path",
                priority=5,
            )
        )
    else:
        next_steps.append(
            AdaptiveNextStep(
                type="goal",
                title="先生成学习目标与路径",
                description="完成首次引导或新建学习目标后生成学习路径，自适应推荐会更准确。",
                route="/profile",
                priority=2,
            )
        )
        next_steps.append(
            AdaptiveNextStep(
                type="coding",
                title="开始一次编程练习",
                description="按知识点「Python 基础」生成 1 道题，体验运行、判题与 AI review。",
                route="/coding",
                priority=3,
            )
        )

    average_mastery = (
        round(sum(item.score for item in kp_items) / len(kp_items), 1) if kp_items else 0.0
    )
    progress_percent = summary.progress_percent if summary is not None else 0.0
    if weak_items:
        summary_text = (
            f"当前平均掌握度 {average_mastery} 分，学习进度 {progress_percent}%。"
            f"优先巩固薄弱知识点「{weak_items[0].name}」（{weak_items[0].score} 分），"
            f"建议先看{RESOURCE_LABELS[weak_items[0].suggested_resource_difficulty]}资源，"
            f"再完成 {weak_items[0].suggested_exercise_count} 道基础练习。"
        )
    elif focus_item is not None and kp_items:
        summary_text = (
            f"当前平均掌握度 {average_mastery} 分，学习进度 {progress_percent}%。"
            f"推荐围绕「{focus_item.name}」完成 {focus_item.suggested_exercise_count} 道"
            f"{DIFFICULTY_LABELS[focus_item.suggested_difficulty]}练习，保持学习节奏。"
        )
    else:
        summary_text = "还没有学习数据，先完成学习引导并生成学习路径吧。"

    next_steps.sort(key=lambda item: item.priority)
    return AdaptivePlanOut(
        average_mastery=average_mastery,
        progress_percent=progress_percent,
        completed_units=summary.completed_units if summary is not None else 0,
        total_units=summary.total_units if summary is not None else 0,
        weak_count=len(weak_items),
        mastered_count=len(mastered_items),
        current_unit=current_unit_out,
        knowledge_points=kp_items,
        suggested_exercise=suggested_exercise,
        suggested_coding=suggested_coding,
        suggested_resource=suggested_resource,
        next_steps=next_steps[:5],
        summary=summary_text,
    )
