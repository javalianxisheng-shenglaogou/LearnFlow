"""学习路径业务逻辑：生成、重新规划、单元状态流转、事件记录与掌握度重算。"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.entities import (
    CodeSubmission,
    CodingProblem,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    PathStage,
    PathUnit,
    User,
    UserProfile,
)
from app.schemas.path import PathDetailOut, PathSummaryOut, StageOut, UnitOut
from app.services.path_planner import PathPlan, build_path_plan

# 计入连续学习天数的学习行为事件
ACTIVITY_EVENTS = (
    "unit_started",
    "unit_completed",
    "unit_skipped",
    "unit_reopened",
    "study_time",
    "exercise_submitted",
    "coding_submitted",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware(value: datetime | None) -> datetime | None:
    """SQLite 读取的 datetime 可能不带时区，统一补成 UTC。"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def record_event(db: Session, user_id: int, event_type: str, payload: dict | None = None) -> LearningEvent:
    event = LearningEvent(user_id=user_id, event_type=event_type, payload=payload or {})
    db.add(event)
    return event


def knowledge_points_with_attempts(db: Session, user_id: int) -> set[str]:
    """返回用户已有作答/编程提交记录的知识点集合（用于判断薄弱知识点）。"""
    rows = db.execute(
        select(Exercise.knowledge_points)
        .join(ExerciseAttempt, ExerciseAttempt.exercise_id == Exercise.id)
        .where(Exercise.user_id == user_id)
    ).all()
    coding_rows = db.execute(
        select(CodingProblem.knowledge_points)
        .join(CodeSubmission, CodeSubmission.problem_id == CodingProblem.id)
        .where(
            CodingProblem.user_id == user_id,
            CodeSubmission.kind == "submit",
        )
    ).all()
    result: set[str] = set()
    for (kps,) in [*rows, *coding_rows]:
        for kp in kps or []:
            name = str(kp).strip()
            if name:
                result.add(name)
    return result


def recompute_mastery(db: Session, user_id: int) -> None:
    """重算知识点掌握度：练习 40% + 编程 40% + 任务 20%。

    - 任务分项：当前 active 路径中已完成单元占比；
    - 练习分项（M4）：每道题取最近一次作答得分，按知识点求平均；
    - 编程分项（M6）：每道编程题取最近一次提交的通过率（0–100），按知识点求平均。
    """
    active_path_ids = db.scalars(
        select(LearningPath.id).where(
            LearningPath.user_id == user_id, LearningPath.status == "active"
        )
    ).all()
    task_stats: dict[str, list[int]] = {}
    if active_path_ids:
        units = db.scalars(select(PathUnit).where(PathUnit.path_id.in_(active_path_ids))).all()
        for unit in units:
            if unit.status == "skipped":
                continue
            for kp in unit.knowledge_points or []:
                name = str(kp).strip()
                if not name:
                    continue
                bucket = task_stats.setdefault(name, [0, 0])
                bucket[1] += 1
                if unit.status == "completed":
                    bucket[0] += 1

    exercises = db.scalars(select(Exercise).where(Exercise.user_id == user_id)).all()
    attempts = db.scalars(
        select(ExerciseAttempt)
        .where(ExerciseAttempt.user_id == user_id)
        .order_by(ExerciseAttempt.id.asc())
    ).all()
    latest_attempt: dict[int, ExerciseAttempt] = {}
    for attempt in attempts:
        latest_attempt[attempt.exercise_id] = attempt
    exercise_buckets: dict[str, list[float]] = {}
    for exercise in exercises:
        attempt = latest_attempt.get(exercise.id)
        if attempt is None:
            continue
        for kp in exercise.knowledge_points or []:
            name = str(kp).strip()
            if name:
                exercise_buckets.setdefault(name, []).append(float(attempt.score or 0.0))
    exercise_scores = {
        kp: round(sum(values) / len(values), 1)
        for kp, values in exercise_buckets.items()
        if values
    }

    coding_problems = db.scalars(
        select(CodingProblem).where(CodingProblem.user_id == user_id)
    ).all()
    coding_submissions = db.scalars(
        select(CodeSubmission)
        .where(CodeSubmission.user_id == user_id, CodeSubmission.kind == "submit")
        .order_by(CodeSubmission.id.asc())
    ).all()
    latest_submission: dict[int, CodeSubmission] = {}
    for submission in coding_submissions:
        latest_submission[submission.problem_id] = submission
    coding_buckets: dict[str, list[float]] = {}
    for problem in coding_problems:
        submission = latest_submission.get(problem.id)
        if submission is None:
            continue
        total = submission.total_count or 0
        coding_score = round(submission.passed_count / total * 100, 1) if total else 0.0
        for kp in problem.knowledge_points or []:
            name = str(kp).strip()
            if name:
                coding_buckets.setdefault(name, []).append(coding_score)
    coding_scores = {
        kp: round(sum(values) / len(values), 1)
        for kp, values in coding_buckets.items()
        if values
    }

    existing = {
        item.knowledge_point: item
        for item in db.scalars(
            select(KnowledgeMastery).where(KnowledgeMastery.user_id == user_id)
        ).all()
    }
    now = utcnow()
    all_kps = list(
        dict.fromkeys([*task_stats.keys(), *exercise_scores.keys(), *coding_scores.keys()])
    )
    for kp in all_kps:
        task_score = 0.0
        if kp in task_stats:
            done, total = task_stats[kp]
            task_score = round(done / total * 100, 1) if total else 0.0
        exercise_score = exercise_scores.get(kp, 0.0)
        coding_score = coding_scores.get(kp, 0.0)
        mastery = existing.get(kp)
        if mastery is None:
            mastery = KnowledgeMastery(
                user_id=user_id,
                knowledge_point=kp,
                exercise_score=0.0,
                coding_score=0.0,
                task_score=0.0,
                score=0.0,
            )
            db.add(mastery)
            existing[kp] = mastery
        mastery.task_score = task_score
        mastery.exercise_score = exercise_score
        mastery.coding_score = coding_score
        mastery.score = round(
            0.4 * exercise_score
            + 0.4 * coding_score
            + 0.2 * task_score,
            1,
        )
        mastery.updated_at = now


def build_path_summary(path: LearningPath, goal_title: str | None = None) -> PathSummaryOut:
    units = [unit for stage in path.stages for unit in stage.units]
    total = len(units)
    completed = sum(1 for unit in units if unit.status == "completed")
    skipped = sum(1 for unit in units if unit.status == "skipped")
    denominator = total - skipped
    progress = round(completed / denominator * 100, 1) if denominator > 0 else 0.0
    total_minutes = sum(unit.estimated_minutes for unit in units)
    completed_minutes = sum(unit.estimated_minutes for unit in units if unit.status == "completed")
    return PathSummaryOut(
        id=path.id,
        goal_id=path.goal_id,
        goal_title=goal_title if goal_title is not None else (path.goal.title if path.goal else ""),
        version=path.version,
        summary=path.summary,
        status=path.status,
        source=path.source,
        total_units=total,
        completed_units=completed,
        skipped_units=skipped,
        progress_percent=progress,
        total_minutes=total_minutes,
        completed_minutes=completed_minutes,
        created_at=path.created_at,
        updated_at=path.updated_at,
    )


def to_path_detail(path: LearningPath, goal_title: str | None = None) -> PathDetailOut:
    summary = build_path_summary(path, goal_title)
    ordered_stages = sorted(path.stages, key=lambda item: (item.order_no, item.id or 0))
    stages: list[StageOut] = []
    ordered_units: list[PathUnit] = []
    for stage in ordered_stages:
        stage_units = sorted(stage.units, key=lambda item: (item.order_no, item.id or 0))
        ordered_units.extend(stage_units)
        stages.append(
            StageOut(
                id=stage.id,
                path_id=stage.path_id,
                order_no=stage.order_no,
                title=stage.title,
                objective=stage.objective,
                acceptance_criteria=stage.acceptance_criteria,
                estimated_minutes=stage.estimated_minutes,
                units=[UnitOut.model_validate(unit) for unit in stage_units],
            )
        )

    current = next((unit for unit in ordered_units if unit.status == "in_progress"), None)
    if current is None:
        current = next((unit for unit in ordered_units if unit.status == "not_started"), None)

    return PathDetailOut(
        **summary.model_dump(),
        stages=stages,
        current_unit_id=current.id if current is not None else None,
    )


def _get_owned_path(db: Session, user_id: int, path_id: int) -> LearningPath:
    path = db.get(LearningPath, path_id)
    if path is None or path.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习路径不存在")
    return path


def _persist_plan(
    db: Session,
    *,
    user_id: int,
    goal: LearningGoal,
    plan: PathPlan,
    version: int,
    source: str,
    summary: str | None = None,
) -> LearningPath:
    """把通过 Schema 校验的路径草案写入数据库。"""
    path = LearningPath(
        user_id=user_id,
        goal_id=goal.id,
        version=version,
        summary=(summary or plan.summary)[:2000],
        status="active",
        source=source,
    )
    db.add(path)
    db.flush()

    for stage_index, stage_plan in enumerate(plan.stages, start=1):
        stage = PathStage(
            path_id=path.id,
            order_no=stage_index,
            title=stage_plan.title,
            objective=stage_plan.objective,
            acceptance_criteria=stage_plan.acceptance_criteria,
            estimated_minutes=stage_plan.estimated_minutes,
        )
        db.add(stage)
        db.flush()
        for unit_index, unit_plan in enumerate(stage_plan.units, start=1):
            db.add(
                PathUnit(
                    path_id=path.id,
                    stage_id=stage.id,
                    order_no=unit_index,
                    title=unit_plan.title,
                    objectives=list(unit_plan.objectives),
                    knowledge_points=list(unit_plan.knowledge_points),
                    estimated_minutes=unit_plan.estimated_minutes,
                )
            )
    db.flush()
    return path


def _archive_active_paths(db: Session, user_id: int, exclude_path_id: int | None = None) -> None:
    stmt = update(LearningPath).where(
        LearningPath.user_id == user_id, LearningPath.status == "active"
    )
    if exclude_path_id is not None:
        stmt = stmt.where(LearningPath.id != exclude_path_id)
    db.execute(stmt.values(status="archived", updated_at=utcnow()))


def _resolve_goal(db: Session, user_id: int, goal_id: int | None) -> LearningGoal:
    if goal_id is not None:
        goal = db.get(LearningGoal, goal_id)
        if goal is None or goal.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习目标不存在")
        return goal
    goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )
    if goal is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请先创建进行中的学习目标，再生成学习路径",
        )
    return goal


def _next_version(db: Session, goal_id: int) -> int:
    current_max = db.scalar(
        select(func.max(LearningPath.version)).where(LearningPath.goal_id == goal_id)
    )
    return int(current_max or 0) + 1


def _profile_context(db: Session, user: User) -> tuple[str, float, list[str]]:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        return "beginner", 5.0, []
    return profile.level or "beginner", float(profile.weekly_hours or 5.0), list(profile.interests or [])


def generate_path(db: Session, user: User, goal_id: int | None = None) -> PathDetailOut:
    """根据当前目标与档案生成新的学习路径（同目标旧版本归档，版本号递增）。"""
    goal = _resolve_goal(db, user.id, goal_id)
    level, weekly_hours, interests = _profile_context(db, user)

    plan, template_key = build_path_plan(
        goal_title=goal.title,
        goal_description=goal.description or "",
        level=level,
        weekly_hours=weekly_hours,
        interests=interests,
        target_date=goal.target_date,
    )

    _archive_active_paths(db, user.id)
    version = _next_version(db, goal.id)
    source = f"local_template:{template_key}"[:30]
    path = _persist_plan(
        db,
        user_id=user.id,
        goal=goal,
        plan=plan,
        version=version,
        source=source,
    )

    record_event(
        db,
        user.id,
        "path_generated",
        {
            "path_id": path.id,
            "goal_id": goal.id,
            "goal_title": goal.title,
            "version": version,
            "stages": len(plan.stages),
            "units": sum(len(stage.units) for stage in plan.stages),
            "template": template_key,
        },
    )
    recompute_mastery(db, user.id)
    db.commit()
    db.refresh(path)
    return to_path_detail(path, goal.title)


def replan_path(db: Session, user: User, path_id: int) -> PathDetailOut:
    """重新规划：生成新版本路径并归档旧版本，保留已完成记录，针对薄弱知识点增加复习阶段。"""
    path = _get_owned_path(db, user.id, path_id)
    if path.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="只能重新规划当前进行中的学习路径",
        )
    goal = db.get(LearningGoal, path.goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习目标不存在")
    level, weekly_hours, interests = _profile_context(db, user)

    old_units = [unit for stage in path.stages for unit in stage.units]
    completed_kps: set[str] = set()
    in_progress_kps: list[str] = []
    for unit in old_units:
        if unit.status == "completed":
            completed_kps.update(unit.knowledge_points or [])
        elif unit.status == "in_progress":
            for kp in unit.knowledge_points or []:
                if kp not in in_progress_kps:
                    in_progress_kps.append(kp)

    mastery_rows = db.scalars(
        select(KnowledgeMastery).where(KnowledgeMastery.user_id == user.id)
    ).all()
    attempted_kps = knowledge_points_with_attempts(db, user.id)
    weak_kps: list[str] = []
    for row in mastery_rows:
        has_activity = (
            row.task_score > 0
            or row.exercise_score > 0
            or row.coding_score > 0
            or row.knowledge_point in attempted_kps
        )
        if has_activity and row.score < 60 and row.knowledge_point not in completed_kps:
            weak_kps.append(row.knowledge_point)
    for kp in in_progress_kps:
        if kp not in completed_kps and kp not in weak_kps:
            weak_kps.append(kp)
    weak_kps = [kp for kp in weak_kps if kp not in completed_kps]

    plan, template_key = build_path_plan(
        goal_title=goal.title,
        goal_description=goal.description or "",
        level=level,
        weekly_hours=weekly_hours,
        interests=interests,
        target_date=goal.target_date,
        weak_kps=weak_kps,
    )

    _archive_active_paths(db, user.id)
    version = _next_version(db, goal.id)
    source = f"local_template:{template_key}"[:30]
    new_path = _persist_plan(
        db,
        user_id=user.id,
        goal=goal,
        plan=plan,
        version=version,
        source=source,
    )

    # 把已完成的知识点对应的新单元标记为已完成（保留完成记录）
    now = utcnow()
    carried = 0
    for stage in new_path.stages:
        for unit in stage.units:
            kps = [kp for kp in (unit.knowledge_points or []) if kp]
            if kps and set(kps) <= completed_kps:
                unit.status = "completed"
                unit.started_at = now
                unit.completed_at = now
                carried += 1

    notes: list[str] = []
    if weak_kps:
        notes.append(f"新增「复习与补基础」阶段，覆盖 {len(weak_kps)} 个薄弱知识点")
    if carried:
        notes.append(f"保留 {carried} 个已完成单元")
    summary = f"第 {version} 版路径：{plan.summary}"
    if notes:
        summary += "本次调整：" + "，".join(notes) + "。"
    new_path.summary = summary[:2000]
    new_path.updated_at = now

    record_event(
        db,
        user.id,
        "path_replanned",
        {
            "path_id": new_path.id,
            "previous_path_id": path.id,
            "goal_id": goal.id,
            "version": version,
            "weak_knowledge_points": weak_kps[:10],
            "carried_over_units": carried,
            "template": template_key,
        },
    )
    recompute_mastery(db, user.id)
    db.commit()
    db.refresh(new_path)
    return to_path_detail(new_path, goal.title)


def update_unit_status(db: Session, user: User, unit_id: int, new_status: str) -> UnitOut:
    """更新学习单元状态并记录学习事件。"""
    unit = db.scalar(
        select(PathUnit)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .where(PathUnit.id == unit_id, LearningPath.user_id == user.id)
    )
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")

    old_status = unit.status
    if old_status == new_status:
        return UnitOut.model_validate(unit)

    path = db.get(LearningPath, unit.path_id)
    now = utcnow()
    event_type = "unit_updated"

    if new_status == "in_progress":
        unit.started_at = unit.started_at or now
        unit.completed_at = None
        event_type = "unit_started" if old_status == "not_started" else "unit_reopened"
    elif new_status == "completed":
        unit.started_at = unit.started_at or now
        unit.completed_at = now
        event_type = "unit_completed"
    elif new_status == "skipped":
        unit.completed_at = None
        event_type = "unit_skipped"
    elif new_status == "not_started":
        unit.started_at = None
        unit.completed_at = None
        event_type = "unit_reopened"

    unit.status = new_status
    unit.updated_at = now
    if path is not None:
        path.updated_at = now

    record_event(
        db,
        user.id,
        event_type,
        {
            "unit_id": unit.id,
            "path_id": unit.path_id,
            "title": unit.title,
            "from": old_status,
            "to": new_status,
            "knowledge_points": list(unit.knowledge_points or []),
            "estimated_minutes": unit.estimated_minutes,
        },
    )
    recompute_mastery(db, user.id)
    db.commit()
    db.refresh(unit)
    return UnitOut.model_validate(unit)


def list_paths(
    db: Session,
    user_id: int,
    *,
    goal_id: int | None = None,
    path_status: str | None = None,
) -> list[PathSummaryOut]:
    stmt = select(LearningPath).where(LearningPath.user_id == user_id)
    if goal_id is not None:
        stmt = stmt.where(LearningPath.goal_id == goal_id)
    if path_status is not None:
        stmt = stmt.where(LearningPath.status == path_status)
    stmt = stmt.order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
    paths = db.scalars(stmt).all()
    return [build_path_summary(path) for path in paths]


def get_path_detail(db: Session, user_id: int, path_id: int) -> PathDetailOut:
    path = _get_owned_path(db, user_id, path_id)
    return to_path_detail(path)
