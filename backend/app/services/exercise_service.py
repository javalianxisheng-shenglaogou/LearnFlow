"""练习题业务逻辑：按知识点出题与复用、作答判分、错题本、简化 SM-2 复习与掌握度写入。"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import estimate_tokens
from app.ai.grading import display_answer, grade_objective, grade_short_answer
from app.models.entities import (
    AICallLog,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningGoal,
    LearningPath,
    PathUnit,
    User,
    WrongQuestion,
)
from app.schemas.exercise import (
    AttemptAppealOut,
    AttemptFeedback,
    AttemptResultOut,
    ExerciseGenerateRequest,
    ExerciseMetaKnowledgePoint,
    ExerciseMetaOut,
    ExerciseMetaUnit,
    ExerciseOut,
    MasteryBrief,
    WrongQuestionOut,
)
from app.services.adaptive_service import build_adaptive_plan
from app.services.exercise_generator import ALL_TYPES, build_question_drafts
from app.services.path_service import (
    ensure_aware,
    knowledge_points_with_attempts,
    recompute_mastery,
    record_event,
    utcnow,
)

# 简化 SM-2：答对复习次数 1 次后隔 3 天、2 次后隔 7 天，3 次后标记已掌握
REVIEW_INTERVALS_DAYS: tuple[int, ...] = (1, 3, 7, 15, 30)
MASTERED_REVIEW_COUNT = 3


def _get_owned_exercise(db: Session, user_id: int, exercise_id: int) -> Exercise:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None or exercise.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")
    return exercise


def _get_owned_unit(db: Session, user_id: int, unit_id: int) -> PathUnit:
    unit = db.scalar(
        select(PathUnit)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .where(PathUnit.id == unit_id, LearningPath.user_id == user_id)
    )
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")
    return unit


def _get_owned_wrong_question(db: Session, user_id: int, wrong_id: int) -> WrongQuestion:
    row = db.get(WrongQuestion, wrong_id)
    if row is None or row.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="错题记录不存在")
    return row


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


def _current_unit(units: list[tuple[PathUnit, str]]) -> PathUnit | None:
    for unit, _ in units:
        if unit.status == "in_progress":
            return unit
    for unit, _ in units:
        if unit.status == "not_started":
            return unit
    return units[0][0] if units else None


def _to_exercise_out(exercise: Exercise) -> ExerciseOut:
    return ExerciseOut.model_validate(exercise)


def _to_wrong_out(row: WrongQuestion, now: datetime) -> WrongQuestionOut:
    next_review = ensure_aware(row.next_review_at)
    due = (not row.mastered) and (next_review is None or next_review <= now)
    return WrongQuestionOut(
        id=row.id,
        exercise=_to_exercise_out(row.exercise),
        review_count=row.review_count,
        wrong_count=row.wrong_count,
        mastered=row.mastered,
        next_review_at=row.next_review_at,
        last_wrong_at=row.last_wrong_at,
        due=due,
        created_at=row.created_at,
    )


def _resolve_target_knowledge_points(
    db: Session, user: User, payload: ExerciseGenerateRequest, unit: PathUnit | None
) -> list[str]:
    if payload.knowledge_points:
        cleaned = [item.strip() for item in payload.knowledge_points if item and item.strip()]
        if cleaned:
            return list(dict.fromkeys(cleaned))[:5]
    if payload.knowledge_point and payload.knowledge_point.strip():
        return [payload.knowledge_point.strip()[:100]]
    if unit is not None:
        kps = [str(kp).strip() for kp in (unit.knowledge_points or []) if str(kp).strip()]
        if kps:
            return kps
        return [unit.title]

    units = _ordered_units(_active_path(db, user.id))
    current = _current_unit(units)
    if current is not None:
        kps = [str(kp).strip() for kp in (current.knowledge_points or []) if str(kp).strip()]
        if kps:
            return kps
    mastery_rows = db.scalars(
        select(KnowledgeMastery)
        .where(KnowledgeMastery.user_id == user.id)
        .order_by(KnowledgeMastery.score.asc(), KnowledgeMastery.knowledge_point.asc())
        .limit(3)
    ).all()
    if mastery_rows:
        return [row.knowledge_point for row in mastery_rows]
    return ["Python 基础"]


def generate_exercises(
    db: Session, user: User, payload: ExerciseGenerateRequest
) -> list[ExerciseOut]:
    """按知识点/单元生成练习题：优先复用未作答旧题，不足部分由本地题库生成并做 Schema 校验。"""
    if payload.adaptive:
        # 自适应模式：仅填充调用方未显式指定的字段（知识点、题量、难度），显式传参仍然优先
        plan = build_adaptive_plan(db, user)
        updates: dict = {}
        explicit_kps: list[str] = []
        if payload.knowledge_points:
            explicit_kps = [item.strip() for item in payload.knowledge_points if item and item.strip()]
        elif payload.knowledge_point and payload.knowledge_point.strip():
            explicit_kps = [payload.knowledge_point.strip()]
        target_kp = explicit_kps[0] if explicit_kps else plan.suggested_exercise.knowledge_point
        if payload.unit_id is None and not explicit_kps:
            updates["knowledge_points"] = [plan.suggested_exercise.knowledge_point]
        target_item = next((item for item in plan.knowledge_points if item.name == target_kp), None)
        if "count" not in payload.model_fields_set:
            updates["count"] = (
                target_item.suggested_exercise_count
                if target_item is not None
                else plan.suggested_exercise.count
            )
        if "difficulty" not in payload.model_fields_set:
            updates["difficulty"] = (
                target_item.suggested_difficulty
                if target_item is not None
                else plan.suggested_exercise.difficulty
            )
        if updates:
            payload = payload.model_copy(update=updates)

    unit: PathUnit | None = None
    if payload.unit_id is not None:
        unit = _get_owned_unit(db, user.id, payload.unit_id)

    knowledge_points = _resolve_target_knowledge_points(db, user, payload, unit)
    types = list(dict.fromkeys(payload.types)) or list(ALL_TYPES)
    count = payload.count

    allocations = [count // len(knowledge_points)] * len(knowledge_points)
    for index in range(count % len(knowledge_points)):
        allocations[index] += 1

    existing = list(
        db.scalars(
            select(Exercise).where(Exercise.user_id == user.id).order_by(Exercise.id.asc())
        ).all()
    )
    attempted_ids = set(
        db.scalars(
            select(ExerciseAttempt.exercise_id).where(ExerciseAttempt.user_id == user.id)
        ).all()
    )
    existing_stems = {exercise.stem for exercise in existing}
    selected: list[Exercise] = []
    started = time.perf_counter()
    type_cursor = 0

    for kp, need in zip(knowledge_points, allocations):
        if need <= 0:
            continue
        picked: list[Exercise] = []
        if payload.reuse:
            for exercise in existing:
                if exercise.id in attempted_ids or exercise in selected:
                    continue
                if kp not in (exercise.knowledge_points or []):
                    continue
                if exercise.type not in types:
                    continue
                if payload.difficulty != "mixed" and exercise.difficulty != payload.difficulty:
                    continue
                picked.append(exercise)
                if len(picked) >= need:
                    break

        remaining = need - len(picked)
        if remaining > 0:
            offset = sum(1 for exercise in existing if kp in (exercise.knowledge_points or []))
            generated = 0
            rounds = 0
            shift = type_cursor % len(types)
            rotated_types = types[shift:] + types[:shift]
            while generated < remaining and rounds < 4:
                rounds += 1
                drafts = build_question_drafts(
                    kp,
                    difficulty=payload.difficulty,
                    types=rotated_types,
                    count=remaining - generated,
                    offset=offset,
                )
                if not drafts:
                    break
                for draft in drafts:
                    if generated >= remaining:
                        break
                    stem = draft.stem
                    variant = 2
                    while stem in existing_stems:
                        stem = f"{draft.stem}（变式 {variant}）"
                        variant += 1
                    existing_stems.add(stem)
                    exercise = Exercise(
                        user_id=user.id,
                        unit_id=unit.id if unit is not None else None,
                        type=draft.type,
                        stem=stem,
                        options=[option.model_dump() for option in draft.options],
                        answer=draft.answer,
                        answer_aliases=list(draft.answer_aliases),
                        rubric=[dict(item) for item in draft.rubric],
                        explanation=draft.explanation,
                        knowledge_points=list(draft.knowledge_points),
                        difficulty=draft.difficulty,
                        source="local_template",
                    )
                    db.add(exercise)
                    picked.append(exercise)
                    generated += 1
                offset += len(drafts)
        selected.extend(picked)
        type_cursor += need

    latency_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        AICallLog(
            user_id=user.id,
            scene="exercise_generate",
            model="mock-generator",
            prompt_tokens=0,
            completion_tokens=sum(estimate_tokens(exercise.stem) for exercise in selected),
            latency_ms=latency_ms,
            status="ok",
        )
    )
    db.commit()
    for exercise in selected:
        db.refresh(exercise)
    return [_to_exercise_out(exercise) for exercise in selected]


def list_exercises(
    db: Session,
    user_id: int,
    *,
    knowledge_point: str | None = None,
    exercise_type: str | None = None,
    difficulty: str | None = None,
    unit_id: int | None = None,
    limit: int = 50,
) -> list[ExerciseOut]:
    stmt = select(Exercise).where(Exercise.user_id == user_id)
    if exercise_type:
        stmt = stmt.where(Exercise.type == exercise_type)
    if difficulty:
        stmt = stmt.where(Exercise.difficulty == difficulty)
    if unit_id is not None:
        stmt = stmt.where(Exercise.unit_id == unit_id)
    stmt = stmt.order_by(Exercise.id.desc()).limit(max(1, min(limit, 100)))
    rows = db.scalars(stmt).all()
    if knowledge_point:
        rows = [row for row in rows if knowledge_point in (row.knowledge_points or [])]
    return [_to_exercise_out(row) for row in rows]


def get_exercise(db: Session, user: User, exercise_id: int) -> ExerciseOut:
    return _to_exercise_out(_get_owned_exercise(db, user.id, exercise_id))


def get_meta(db: Session, user: User) -> ExerciseMetaOut:
    """练习中心元信息：可选知识点、当前路径单元、练习统计与错题统计。"""
    now = utcnow()
    units = _ordered_units(_active_path(db, user.id))
    units_out = [
        ExerciseMetaUnit(
            id=unit.id,
            title=unit.title,
            status=unit.status,
            knowledge_points=[str(kp) for kp in (unit.knowledge_points or [])],
        )
        for unit, _ in units
    ]
    current = _current_unit(units)
    current_out = next((item for item in units_out if current is not None and item.id == current.id), None)

    path_kps: list[str] = []
    for unit, _ in units:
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

    ordered_names: list[str] = list(path_kps)
    for row in mastery_rows:
        if row.knowledge_point not in ordered_names:
            ordered_names.append(row.knowledge_point)

    knowledge_points: list[ExerciseMetaKnowledgePoint] = []
    attempted_kps = knowledge_points_with_attempts(db, user.id)
    for name in ordered_names:
        row = mastery_map.get(name)
        score = float(row.score) if row else 0.0
        exercise_score = float(row.exercise_score) if row else 0.0
        task_score = float(row.task_score) if row else 0.0
        coding_score = float(row.coding_score) if row else 0.0
        has_activity = (
            (task_score > 0) or (exercise_score > 0) or (coding_score > 0) or (name in attempted_kps)
        )
        knowledge_points.append(
            ExerciseMetaKnowledgePoint(
                name=name,
                score=score,
                exercise_score=exercise_score,
                task_score=task_score,
                weak=has_activity and score < 60,
                in_path=name in path_kps,
            )
        )

    total_exercises = int(
        db.scalar(select(func.count(Exercise.id)).where(Exercise.user_id == user.id)) or 0
    )
    attempts = list(
        db.scalars(select(ExerciseAttempt).where(ExerciseAttempt.user_id == user.id)).all()
    )
    total_attempts = len(attempts)
    correct_attempts = sum(1 for item in attempts if item.is_correct)
    accuracy = round(correct_attempts / total_attempts * 100, 1) if total_attempts else 0.0

    wrong_rows = list(
        db.scalars(
            select(WrongQuestion).where(
                WrongQuestion.user_id == user.id, WrongQuestion.mastered.is_(False)
            )
        ).all()
    )
    due_count = sum(
        1
        for row in wrong_rows
        if row.next_review_at is None or ensure_aware(row.next_review_at) <= now
    )

    return ExerciseMetaOut(
        knowledge_points=knowledge_points,
        units=units_out,
        current_unit=current_out,
        total_exercises=total_exercises,
        total_attempts=total_attempts,
        correct_attempts=correct_attempts,
        accuracy=accuracy,
        wrong_count=len(wrong_rows),
        due_count=due_count,
    )


def submit_answer(db: Session, user: User, exercise_id: int, answer_text: str) -> AttemptResultOut:
    """提交答案：自动判分（简答按 rubric 打分）、更新错题本与复习计划、写入掌握度。"""
    exercise = _get_owned_exercise(db, user.id, exercise_id)
    cleaned = (answer_text or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="答案内容不能为空"
        )

    started = time.perf_counter()
    if exercise.type == "short_answer":
        outcome = grade_short_answer(cleaned, exercise.rubric, exercise.answer)
        latency_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            AICallLog(
                user_id=user.id,
                scene="exercise_grade",
                model="mock-grader",
                prompt_tokens=estimate_tokens(exercise.stem + exercise.answer),
                completion_tokens=estimate_tokens(cleaned),
                latency_ms=latency_ms,
                status="ok",
            )
        )
    else:
        outcome = grade_objective(
            exercise.type, cleaned, exercise.answer, list(exercise.answer_aliases or [])
        )

    attempt = ExerciseAttempt(
        exercise_id=exercise.id,
        user_id=user.id,
        answer=cleaned,
        score=outcome.score,
        is_correct=outcome.is_correct,
        feedback=outcome.feedback,
        graded_by=outcome.graded_by,
    )
    db.add(attempt)
    db.flush()

    now = utcnow()
    wrong_row = db.scalar(
        select(WrongQuestion).where(
            WrongQuestion.user_id == user.id, WrongQuestion.exercise_id == exercise.id
        )
    )
    if not outcome.is_correct:
        if wrong_row is None:
            wrong_row = WrongQuestion(
                user_id=user.id,
                exercise_id=exercise.id,
                review_count=0,
                wrong_count=1,
                mastered=False,
                next_review_at=now + timedelta(days=REVIEW_INTERVALS_DAYS[0]),
                last_wrong_at=now,
            )
            db.add(wrong_row)
        else:
            wrong_row.wrong_count += 1
            wrong_row.review_count = 0
            wrong_row.mastered = False
            wrong_row.next_review_at = now + timedelta(days=REVIEW_INTERVALS_DAYS[0])
            wrong_row.last_wrong_at = now
            wrong_row.updated_at = now
    elif wrong_row is not None and not wrong_row.mastered:
        wrong_row.review_count += 1
        if wrong_row.review_count >= MASTERED_REVIEW_COUNT:
            wrong_row.mastered = True
            wrong_row.next_review_at = None
        else:
            days = REVIEW_INTERVALS_DAYS[min(wrong_row.review_count, len(REVIEW_INTERVALS_DAYS) - 1)]
            wrong_row.next_review_at = now + timedelta(days=days)
        wrong_row.updated_at = now

    db.flush()
    knowledge_points = [str(kp) for kp in (exercise.knowledge_points or [])]
    record_event(
        db,
        user.id,
        "exercise_submitted",
        {
            "exercise_id": exercise.id,
            "attempt_id": attempt.id,
            "type": exercise.type,
            "difficulty": exercise.difficulty,
            "score": outcome.score,
            "is_correct": outcome.is_correct,
            "knowledge_points": knowledge_points,
            "wrong_question_id": wrong_row.id if wrong_row is not None else None,
        },
    )
    recompute_mastery(db, user.id)
    db.commit()
    db.refresh(attempt)
    if wrong_row is not None:
        db.refresh(wrong_row)

    mastery_rows = (
        db.scalars(
            select(KnowledgeMastery).where(
                KnowledgeMastery.user_id == user.id,
                KnowledgeMastery.knowledge_point.in_(knowledge_points),
            )
        ).all()
        if knowledge_points
        else []
    )
    mastery = [
        MasteryBrief(
            knowledge_point=row.knowledge_point,
            score=row.score,
            exercise_score=row.exercise_score,
            task_score=row.task_score,
        )
        for row in mastery_rows
    ]

    return AttemptResultOut(
        attempt_id=attempt.id,
        exercise_id=exercise.id,
        is_correct=outcome.is_correct,
        score=outcome.score,
        correct_answer=display_answer(exercise.type, exercise.answer),
        explanation=exercise.explanation,
        feedback=AttemptFeedback(**outcome.feedback),
        knowledge_points=knowledge_points,
        mastery=mastery,
        wrong_question=_to_wrong_out(wrong_row, now) if wrong_row is not None else None,
    )


def appeal_attempt(
    db: Session, user: User, attempt_id: int, reason: str = ""
) -> AttemptAppealOut:
    """标记「评分不准」：记录用户反馈，供后续人工复核或模型优化。"""
    attempt = db.get(ExerciseAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="作答记录不存在")
    attempt.appealed = True
    attempt.appeal_reason = (reason or "").strip()[:255]
    db.commit()
    db.refresh(attempt)
    return AttemptAppealOut(
        attempt_id=attempt.id, appealed=attempt.appealed, appeal_reason=attempt.appeal_reason
    )


def list_wrong_questions(
    db: Session,
    user: User,
    *,
    knowledge_point: str | None = None,
    include_mastered: bool = False,
    due_only: bool = False,
) -> list[WrongQuestionOut]:
    stmt = select(WrongQuestion).where(WrongQuestion.user_id == user.id)
    if not include_mastered:
        stmt = stmt.where(WrongQuestion.mastered.is_(False))
    rows = list(db.scalars(stmt).all())
    now = utcnow()
    result: list[WrongQuestionOut] = []
    for row in rows:
        if knowledge_point and knowledge_point not in (row.exercise.knowledge_points or []):
            continue
        item = _to_wrong_out(row, now)
        if due_only and not item.due:
            continue
        result.append(item)
    result.sort(
        key=lambda item: (
            item.mastered,
            0 if item.due else 1,
            ensure_aware(item.next_review_at) or now,
        )
    )
    return result


def update_wrong_question(
    db: Session, user: User, wrong_id: int, mastered: bool
) -> WrongQuestionOut:
    row = _get_owned_wrong_question(db, user.id, wrong_id)
    now = utcnow()
    row.mastered = mastered
    if mastered:
        row.next_review_at = None
    elif row.next_review_at is None:
        row.next_review_at = now + timedelta(days=REVIEW_INTERVALS_DAYS[0])
    row.updated_at = now
    db.commit()
    db.refresh(row)
    return _to_wrong_out(row, now)


def delete_wrong_question(db: Session, user: User, wrong_id: int) -> None:
    row = _get_owned_wrong_question(db, user.id, wrong_id)
    db.delete(row)
    db.commit()
