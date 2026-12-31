"""学习周报 / 阶段报告服务：汇总周期数据、调用 AI（或本地规则）生成报告并持久化。"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, time as dt_time, timedelta, timezone

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import (
    AIError,
    ChatRequest,
    build_report_messages,
    estimate_tokens,
    get_ai_provider,
)
from app.ai.report_rules import build_report_payload
from app.core.config import settings
from app.models.entities import (
    AICallLog,
    CodeSubmission,
    CodingProblem,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    LearningReport,
    PathUnit,
    User,
    UserProfile,
    WrongQuestion,
)
from app.schemas.report import (
    ReportDraft,
    ReportListItem,
    ReportOut,
    ReportSuggestion,
)
from app.services.path_service import (
    ACTIVITY_EVENTS,
    ensure_aware,
    knowledge_points_with_attempts,
    utcnow,
)


def _active_goal(db: Session, user_id: int) -> LearningGoal | None:
    return db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )


def _active_path(db: Session, user_id: int, goal_id: int | None = None) -> LearningPath | None:
    stmt = select(LearningPath).where(
        LearningPath.user_id == user_id, LearningPath.status == "active"
    )
    if goal_id is not None:
        stmt = stmt.where(LearningPath.goal_id == goal_id)
    return db.scalar(stmt.order_by(LearningPath.version.desc(), LearningPath.id.desc()).limit(1))


def _ordered_units(path: LearningPath | None) -> list[tuple[PathUnit, str]]:
    if path is None:
        return []
    ordered: list[tuple[PathUnit, str]] = []
    for stage in sorted(path.stages, key=lambda item: (item.order_no, item.id or 0)):
        for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
            ordered.append((unit, stage.title))
    return ordered


def _current_unit(ordered: list[tuple[PathUnit, str]]) -> tuple[PathUnit, str] | None:
    for unit, stage_title in ordered:
        if unit.status == "in_progress":
            return unit, stage_title
    for unit, stage_title in ordered:
        if unit.status == "not_started":
            return unit, stage_title
    return ordered[0] if ordered else None


def _calc_streak(days: set[date], today: date) -> int:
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


def _period_window(
    db: Session, user: User, period_type: str
) -> tuple[date, date, LearningGoal | None, LearningPath | None]:
    now = utcnow()
    today = now.date()
    goal = _active_goal(db, user.id)
    path = _active_path(db, user.id, goal.id if goal is not None else None)
    if period_type == "weekly":
        start = today - timedelta(days=today.weekday())
    else:
        anchor: datetime | None = None
        if path is not None:
            anchor = ensure_aware(path.created_at)
        if anchor is None and goal is not None:
            anchor = ensure_aware(goal.created_at)
        start = anchor.date() if anchor is not None else today
    return start, today, goal, path


def collect_stats(db: Session, user: User, period_type: str) -> dict:
    """汇总报告周期内的学习统计（周报按本周一至今，阶段报告按当前路径创建至今）。"""
    now = utcnow()
    today = now.date()
    period_start, period_end, goal, path = _period_window(db, user, period_type)
    window_start = datetime.combine(period_start, dt_time.min, tzinfo=timezone.utc)
    window_end = datetime.combine(period_end + timedelta(days=1), dt_time.min, tzinfo=timezone.utc)

    ordered = _ordered_units(path)
    current = _current_unit(ordered)
    units = [unit for unit, _ in ordered]
    if period_type == "weekly":
        completed_units = [
            unit
            for unit in units
            if unit.status == "completed"
            and ensure_aware(unit.completed_at) is not None
            and ensure_aware(unit.completed_at) >= window_start
        ]
    else:
        completed_units = [unit for unit in units if unit.status == "completed"]

    study_events = db.scalars(
        select(LearningEvent).where(
            LearningEvent.user_id == user.id,
            LearningEvent.event_type == "study_time",
            LearningEvent.created_at >= window_start,
            LearningEvent.created_at < window_end,
        )
    ).all()
    event_minutes = 0
    for event in study_events:
        try:
            event_minutes += int((event.payload or {}).get("minutes", 0))
        except (TypeError, ValueError):
            continue
    study_minutes = sum(unit.estimated_minutes for unit in completed_units) + event_minutes

    activity_events = db.scalars(
        select(LearningEvent).where(
            LearningEvent.user_id == user.id,
            LearningEvent.event_type.in_(ACTIVITY_EVENTS),
        )
    ).all()
    activity_days_all = {
        ensure_aware(event.created_at).date()
        for event in activity_events
        if ensure_aware(event.created_at) is not None
    }
    active_days = len(
        {
            ensure_aware(event.created_at).date()
            for event in activity_events
            if ensure_aware(event.created_at) is not None
            and window_start <= ensure_aware(event.created_at) < window_end
        }
    )
    streak_days = _calc_streak(activity_days_all, today)

    attempts = db.scalars(
        select(ExerciseAttempt).where(
            ExerciseAttempt.user_id == user.id,
            ExerciseAttempt.created_at >= window_start,
            ExerciseAttempt.created_at < window_end,
        )
    ).all()
    correct = sum(1 for attempt in attempts if attempt.is_correct)
    accuracy = round(correct / len(attempts) * 100, 1) if attempts else 0.0

    wrong_rows = db.scalars(
        select(WrongQuestion).where(
            WrongQuestion.user_id == user.id, WrongQuestion.mastered.is_(False)
        )
    ).all()
    wrong_count = len(wrong_rows)
    due_count = sum(
        1
        for row in wrong_rows
        if row.next_review_at is None or ensure_aware(row.next_review_at) <= now
    )

    problems_count = int(
        db.scalar(
            select(func.count(CodingProblem.id)).where(CodingProblem.user_id == user.id)
        )
        or 0
    )
    submissions = db.scalars(
        select(CodeSubmission).where(
            CodeSubmission.user_id == user.id,
            CodeSubmission.kind == "submit",
            CodeSubmission.created_at >= window_start,
            CodeSubmission.created_at < window_end,
        )
    ).all()
    passed_submissions = [item for item in submissions if item.status == "passed"]
    pass_rate = (
        round(len(passed_submissions) / len(submissions) * 100, 1) if submissions else 0.0
    )
    solved_problems = len({item.problem_id for item in passed_submissions})

    feedback_events = db.scalars(
        select(LearningEvent).where(
            LearningEvent.user_id == user.id,
            LearningEvent.event_type == "resource_feedback",
            LearningEvent.created_at >= window_start,
            LearningEvent.created_at < window_end,
        )
    ).all()
    rated = len(feedback_events)
    useful = sum(1 for event in feedback_events if (event.payload or {}).get("feedback") == "useful")

    mastery_rows = db.scalars(
        select(KnowledgeMastery).where(KnowledgeMastery.user_id == user.id)
    ).all()
    average_mastery = (
        round(sum(float(row.score) for row in mastery_rows) / len(mastery_rows), 1)
        if mastery_rows
        else 0.0
    )
    attempted_kps = knowledge_points_with_attempts(db, user.id)
    weak_rows = [
        row
        for row in mastery_rows
        if float(row.score) < 60
        and (
            float(row.task_score or 0) > 0
            or float(row.exercise_score or 0) > 0
            or float(row.coding_score or 0) > 0
            or row.knowledge_point in attempted_kps
        )
    ]
    weak_rows.sort(key=lambda row: (float(row.score), row.knowledge_point))
    weak_names = [row.knowledge_point for row in weak_rows]
    mastered_names = sorted(
        row.knowledge_point for row in mastery_rows if float(row.score) >= 85
    )

    next_focus: list[str] = list(weak_names[:3])
    if current is not None:
        for kp in current[0].knowledge_points or []:
            name = str(kp).strip()
            if name and name not in next_focus and name not in mastered_names:
                next_focus.append(name)
            if len(next_focus) >= 3:
                break

    profile = db.get(UserProfile, user.id)
    goal_title = goal.title if goal is not None else ""
    display_name = (profile.display_name if profile is not None and profile.display_name else user.username)

    stage_info: dict = {}
    if current is not None:
        stage_info = {
            "stage_title": current[1],
            "current_unit": current[0].title,
            "total_units": len(units),
            "completed_units": len([unit for unit in units if unit.status == "completed"]),
        }

    return {
        "period_type": period_type,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "display_name": display_name,
        "goal_title": goal_title,
        "completed_units": [unit.title for unit in completed_units],
        "completed_unit_count": len(completed_units),
        "study_minutes": study_minutes,
        "active_days": active_days,
        "streak_days": streak_days,
        "exercise": {
            "attempts": len(attempts),
            "correct": correct,
            "accuracy": accuracy,
            "wrong_questions": wrong_count,
            "due_review": due_count,
        },
        "coding": {
            "problems": problems_count,
            "submissions": len(submissions),
            "passed": len(passed_submissions),
            "pass_rate": pass_rate,
            "solved": solved_problems,
        },
        "resources": {"rated": rated, "useful": useful},
        "mastery": {
            "average": average_mastery,
            "weak": weak_names,
            "mastered": mastered_names,
            "weak_count": len(weak_names),
            "mastered_count": len(mastered_names),
        },
        "weak_details": [
            {"name": row.knowledge_point, "score": round(float(row.score), 1)} for row in weak_rows
        ],
        "next_focus": next_focus,
        "stage": stage_info,
    }


def _parse_report_draft(text: str) -> ReportDraft:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return ReportDraft.model_validate_json(cleaned)


def _report_out(report: LearningReport) -> ReportOut:
    return ReportOut(
        id=report.id,
        period_type=report.period_type,
        period_start=report.period_start,
        period_end=report.period_end,
        title=report.title,
        summary=report.summary,
        highlights=[str(item) for item in (report.highlights or [])],
        suggestions=[
            ReportSuggestion(
                title=str(item.get("title", "")),
                detail=str(item.get("detail", "")),
            )
            for item in (report.suggestions or [])
            if isinstance(item, dict)
        ],
        stats=dict(report.stats or {}),
        model=report.model,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def generate_report(
    db: Session, user: User, period_type: str = "weekly", refresh: bool = False
) -> ReportOut:
    """生成（或复用当期）学习报告；AI 失败时降级为本地模板报告。"""
    period_start, period_end, _goal, _path = _period_window(db, user, period_type)
    existing = db.scalar(
        select(LearningReport).where(
            LearningReport.user_id == user.id,
            LearningReport.period_type == period_type,
            LearningReport.period_start == period_start,
        )
    )
    if existing is not None and not refresh:
        return _report_out(existing)

    stats = collect_stats(db, user, period_type)
    messages = build_report_messages(stats)
    provider = get_ai_provider()
    started = time.perf_counter()
    prompt_text = "\n".join(message.content for message in messages)
    log_status = "ok"
    fallback_reason = ""
    try:
        text = provider.complete(
            ChatRequest(
                messages=messages,
                scene="weekly_report",
                answer_mode="direct",
                stream=False,
                context={"stats": stats, "period_type": period_type},
            )
        )
        draft = _parse_report_draft(text)
        payload = {
            "title": draft.title.strip() or "学习报告",
            "summary": draft.summary.strip(),
            "highlights": [str(item) for item in draft.highlights][:5],
            "suggestions": [item.model_dump() for item in draft.suggestions][:5],
        }
    except (AIError, ValidationError, ValueError) as exc:
        fallback_reason = str(exc)
        log_status = "error"
        payload = build_report_payload(stats)
        payload["summary"] = (
            f"{payload['summary']}\n\n（AI 生成暂不可用，已使用本地模板生成：{fallback_reason}）"
        )
    except Exception as exc:  # noqa: BLE001 Provider 异常统一降级为本地模板
        fallback_reason = str(exc)
        log_status = "error"
        payload = build_report_payload(stats)
        payload["summary"] = (
            f"{payload['summary']}\n\n（AI 生成暂不可用，已使用本地模板生成：{fallback_reason}）"
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    model_name = provider.model or settings.ai_model or "mock-tutor"
    db.add(
        AICallLog(
            user_id=user.id,
            scene="weekly_report",
            model=model_name,
            prompt_tokens=estimate_tokens(prompt_text),
            completion_tokens=estimate_tokens(str(payload.get("summary", ""))),
            latency_ms=latency_ms,
            status=log_status,
        )
    )

    now = utcnow()
    report = existing
    if report is None:
        report = LearningReport(
            user_id=user.id,
            period_type=period_type,
            period_start=period_start,
            period_end=period_end,
            title=str(payload.get("title") or "学习报告"),
            summary=str(payload.get("summary") or ""),
            highlights=list(payload.get("highlights") or []),
            suggestions=list(payload.get("suggestions") or []),
            stats=stats,
            model=model_name,
            created_at=now,
            updated_at=now,
        )
        db.add(report)
    else:
        report.period_end = period_end
        report.title = str(payload.get("title") or "学习报告")
        report.summary = str(payload.get("summary") or "")
        report.highlights = list(payload.get("highlights") or [])
        report.suggestions = list(payload.get("suggestions") or [])
        report.stats = stats
        report.model = model_name
        report.updated_at = now
    db.commit()
    db.refresh(report)
    return _report_out(report)


def list_reports(
    db: Session, user: User, period_type: str | None = None
) -> list[ReportListItem]:
    stmt = select(LearningReport).where(LearningReport.user_id == user.id)
    if period_type:
        stmt = stmt.where(LearningReport.period_type == period_type)
    rows = db.scalars(
        stmt.order_by(LearningReport.created_at.desc(), LearningReport.id.desc()).limit(30)
    ).all()
    return [
        ReportListItem(
            id=row.id,
            period_type=row.period_type,
            period_start=row.period_start,
            period_end=row.period_end,
            title=row.title,
            model=row.model,
            created_at=row.created_at,
        )
        for row in rows
    ]


def _get_owned_report(db: Session, user_id: int, report_id: int) -> LearningReport:
    report = db.get(LearningReport, report_id)
    if report is None or report.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习报告不存在")
    return report


def get_report(db: Session, user: User, report_id: int) -> ReportOut:
    return _report_out(_get_owned_report(db, user.id, report_id))


def delete_report(db: Session, user: User, report_id: int) -> None:
    report = _get_owned_report(db, user.id, report_id)
    db.delete(report)
    db.commit()
