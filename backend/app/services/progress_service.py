"""学习进度业务逻辑：仪表盘、掌握度查询、学习时长记录。"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    PathUnit,
    User,
    WrongQuestion,
)
from app.schemas.goal import GoalOut
from app.schemas.progress import DashboardOut, EventOut, MasteryOut, TodayTaskOut
from app.services.path_service import (
    ACTIVITY_EVENTS,
    build_path_summary,
    ensure_aware,
    knowledge_points_with_attempts,
    record_event,
    utcnow,
)


def list_mastery(db: Session, user_id: int) -> list[MasteryOut]:
    rows = db.scalars(
        select(KnowledgeMastery)
        .where(KnowledgeMastery.user_id == user_id)
        .order_by(KnowledgeMastery.score.asc(), KnowledgeMastery.knowledge_point.asc())
    ).all()
    return [MasteryOut.model_validate(row) for row in rows]


def sum_study_events(
    db: Session, user_id: int, start: datetime, end: datetime | None = None
) -> int:
    """统计某个时间起点之后的 study_time 事件分钟数。"""
    stmt = select(LearningEvent).where(
        LearningEvent.user_id == user_id,
        LearningEvent.event_type == "study_time",
        LearningEvent.created_at >= start,
    )
    if end is not None:
        stmt = stmt.where(LearningEvent.created_at < end)
    total = 0
    for event in db.scalars(stmt).all():
        try:
            total += int((event.payload or {}).get("minutes", 0))
        except (TypeError, ValueError):
            continue
    return total


def week_study_minutes(db: Session, user_id: int, week_start: datetime) -> int:
    """本周学习时长：本周完成单元的预计时长 + 本周 study_time 事件分钟数。"""
    active_path_ids = list(
        db.scalars(
            select(LearningPath.id).where(
                LearningPath.user_id == user_id, LearningPath.status == "active"
            )
        ).all()
    )
    scope_ids = active_path_ids or list(
        db.scalars(select(LearningPath.id).where(LearningPath.user_id == user_id)).all()
    )
    total = 0
    if scope_ids:
        units = db.scalars(
            select(PathUnit).where(
                PathUnit.path_id.in_(scope_ids), PathUnit.status == "completed"
            )
        ).all()
        for unit in units:
            completed_at = ensure_aware(unit.completed_at)
            if completed_at is not None and completed_at >= week_start:
                total += unit.estimated_minutes
    return total + sum_study_events(db, user_id, week_start)


def record_study_time(db: Session, user: User, minutes: int, note: str = "") -> EventOut:
    """手动补录学习时长（计入周学习时长与连续学习天数）。"""
    event = record_event(
        db,
        user.id,
        "study_time",
        {"minutes": minutes, "note": note.strip()},
    )
    db.commit()
    db.refresh(event)
    return EventOut.model_validate(event)


def _calc_streak(days: set[date], today: date) -> int:
    """连续学习天数：从今天（或昨天）向前数连续有学习行为的天数。"""
    if today in days:
        cursor = today
    elif (today - timedelta(days=1)) in days:
        cursor = today - timedelta(days=1)
    else:
        return 0
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def get_dashboard(db: Session, user: User) -> DashboardOut:
    now = utcnow()
    today = now.date()
    today_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
    week_start_day = today - timedelta(days=today.weekday())
    week_start = datetime.combine(week_start_day, time.min, tzinfo=timezone.utc)

    active_goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user.id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )

    active_path: LearningPath | None = None
    if active_goal is not None:
        active_path = db.scalar(
            select(LearningPath)
            .where(
                LearningPath.user_id == user.id,
                LearningPath.goal_id == active_goal.id,
                LearningPath.status == "active",
            )
            .order_by(LearningPath.version.desc(), LearningPath.id.desc())
            .limit(1)
        )
    if active_path is None:
        active_path = db.scalar(
            select(LearningPath)
            .where(LearningPath.user_id == user.id, LearningPath.status == "active")
            .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
            .limit(1)
        )

    active_path_ids = db.scalars(
        select(LearningPath.id).where(
            LearningPath.user_id == user.id, LearningPath.status == "active"
        )
    ).all()
    if active_path_ids:
        scope_ids = list(active_path_ids)
    else:
        scope_ids = list(
            db.scalars(select(LearningPath.id).where(LearningPath.user_id == user.id)).all()
        )

    units: list[PathUnit] = []
    if scope_ids:
        units = list(db.scalars(select(PathUnit).where(PathUnit.path_id.in_(scope_ids))).all())

    # 今日任务：进行中的单元优先，其次按顺序取未开始的单元
    today_tasks: list[TodayTaskOut] = []
    if active_path is not None:
        ordered_stages = sorted(active_path.stages, key=lambda item: (item.order_no, item.id or 0))
        flattened: list[tuple[PathUnit, str]] = []
        for stage in ordered_stages:
            for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
                flattened.append((unit, stage.title))
        candidates = [item for item in flattened if item[0].status == "in_progress"] + [
            item for item in flattened if item[0].status == "not_started"
        ]
        for unit, stage_title in candidates[:3]:
            today_tasks.append(
                TodayTaskOut(
                    unit_id=unit.id,
                    path_id=unit.path_id,
                    title=unit.title,
                    stage_title=stage_title,
                    knowledge_points=list(unit.knowledge_points or []),
                    estimated_minutes=unit.estimated_minutes,
                    status=unit.status,
                )
            )

    completed_units = [unit for unit in units if unit.status == "completed"]
    today_completed = sum(
        1
        for unit in completed_units
        if ensure_aware(unit.completed_at) is not None
        and ensure_aware(unit.completed_at) >= today_start
    )
    week_completed = [
        unit
        for unit in completed_units
        if ensure_aware(unit.completed_at) is not None
        and ensure_aware(unit.completed_at) >= week_start
    ]
    week_completed_units = len(week_completed)
    week_study_minutes = sum(unit.estimated_minutes for unit in week_completed)

    week_study_minutes += sum_study_events(db, user.id, week_start)

    activity_events = db.scalars(
        select(LearningEvent).where(
            LearningEvent.user_id == user.id,
            LearningEvent.event_type.in_(ACTIVITY_EVENTS),
        )
    ).all()
    activity_days = {
        ensure_aware(event.created_at).date()
        for event in activity_events
        if ensure_aware(event.created_at) is not None
    }
    streak_days = _calc_streak(activity_days, today)

    mastery = list_mastery(db, user.id)
    attempted_kps = knowledge_points_with_attempts(db, user.id)
    weak = [
        item
        for item in mastery
        if item.score < 60
        and (
            item.task_score > 0
            or item.exercise_score > 0
            or item.coding_score > 0
            or item.knowledge_point in attempted_kps
        )
    ]
    average_mastery = round(sum(item.score for item in mastery) / len(mastery), 1) if mastery else 0.0

    wrong_rows = db.scalars(
        select(WrongQuestion).where(
            WrongQuestion.user_id == user.id, WrongQuestion.mastered.is_(False)
        )
    ).all()
    wrong_question_count = len(wrong_rows)
    due_review_count = sum(
        1
        for row in wrong_rows
        if row.next_review_at is None or ensure_aware(row.next_review_at) <= now
    )

    recent_events = db.scalars(
        select(LearningEvent)
        .where(LearningEvent.user_id == user.id)
        .order_by(LearningEvent.created_at.desc(), LearningEvent.id.desc())
        .limit(10)
    ).all()

    return DashboardOut(
        active_goal=GoalOut.model_validate(active_goal) if active_goal is not None else None,
        path=build_path_summary(active_path) if active_path is not None else None,
        today_tasks=today_tasks,
        today_completed=today_completed,
        week_completed_units=week_completed_units,
        week_study_minutes=week_study_minutes,
        streak_days=streak_days,
        total_completed_units=len(completed_units),
        average_mastery=average_mastery,
        mastery=mastery,
        weak_knowledge_points=weak,
        wrong_question_count=wrong_question_count,
        due_review_count=due_review_count,
        recent_events=[EventOut.model_validate(event) for event in recent_events],
    )
