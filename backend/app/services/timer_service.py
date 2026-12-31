"""学习计时服务：单元计时（开始 / 暂停 / 继续 / 结束）与手动补录，计入学习时长事件。"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import LearningPath, PathUnit, StudyTimer, User
from app.schemas.progress import TimerFinishOut, TimerOut, TimerStateOut
from app.services.path_service import ensure_aware, record_event, utcnow
from app.services.progress_service import sum_study_events, week_study_minutes


def _owned_unit(db: Session, user_id: int, unit_id: int) -> PathUnit:
    unit = db.scalar(
        select(PathUnit)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .where(PathUnit.id == unit_id, LearningPath.user_id == user_id)
    )
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")
    return unit


def _unit_title(db: Session, unit_id: int | None) -> str:
    if unit_id is None:
        return ""
    unit = db.get(PathUnit, unit_id)
    return unit.title if unit is not None else ""


def _elapsed_seconds(timer: StudyTimer, now: datetime | None = None) -> int:
    now = now or utcnow()
    elapsed = int(timer.accumulated_seconds or 0)
    if timer.status == "running" and timer.started_at is not None:
        started = ensure_aware(timer.started_at)
        if started is not None:
            elapsed += max(0, int((now - started).total_seconds()))
    return max(0, elapsed)


def _to_timer_out(timer: StudyTimer, unit_title: str, now: datetime | None = None) -> TimerOut:
    elapsed = _elapsed_seconds(timer, now)
    if timer.status == "completed":
        elapsed = int(timer.duration_seconds or timer.accumulated_seconds or elapsed)
    minutes = int(round(elapsed / 60)) if elapsed > 0 else 0
    return TimerOut(
        id=timer.id,
        unit_id=timer.unit_id,
        unit_title=unit_title,
        status=timer.status,
        source=timer.source,
        started_at=timer.started_at,
        ended_at=timer.ended_at,
        elapsed_seconds=elapsed,
        duration_seconds=int(timer.duration_seconds or 0),
        minutes=minutes,
        note=timer.note or "",
        created_at=timer.created_at,
    )


def _active_timer(db: Session, user_id: int) -> StudyTimer | None:
    return db.scalar(
        select(StudyTimer)
        .where(StudyTimer.user_id == user_id, StudyTimer.status.in_(("running", "paused")))
        .order_by(StudyTimer.id.desc())
        .limit(1)
    )


def _minute_stats(db: Session, user_id: int, now: datetime) -> tuple[int, int]:
    today = now.date()
    today_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
    week_start_day = today - timedelta(days=today.weekday())
    week_start = datetime.combine(week_start_day, time.min, tzinfo=timezone.utc)
    today_minutes = sum_study_events(db, user_id, today_start)
    week_minutes = week_study_minutes(db, user_id, week_start)
    return today_minutes, week_minutes


def get_state(db: Session, user: User) -> TimerStateOut:
    now = utcnow()
    active = _active_timer(db, user.id)
    active_out = (
        _to_timer_out(active, _unit_title(db, active.unit_id), now) if active is not None else None
    )
    recent_rows = db.scalars(
        select(StudyTimer)
        .where(StudyTimer.user_id == user.id, StudyTimer.status == "completed")
        .order_by(StudyTimer.ended_at.desc(), StudyTimer.id.desc())
        .limit(5)
    ).all()
    recent = [_to_timer_out(row, _unit_title(db, row.unit_id), now) for row in recent_rows]
    today_minutes, week_minutes = _minute_stats(db, user.id, now)
    return TimerStateOut(
        active=active_out,
        today_minutes=today_minutes,
        week_minutes=week_minutes,
        recent=recent,
    )


def start_timer(db: Session, user: User, unit_id: int | None) -> TimerStateOut:
    if unit_id is not None:
        _owned_unit(db, user.id, unit_id)
    if _active_timer(db, user.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="已有进行中的学习计时，请先结束或继续当前计时",
        )
    now = utcnow()
    timer = StudyTimer(
        user_id=user.id,
        unit_id=unit_id,
        status="running",
        source="timer",
        started_at=now,
        accumulated_seconds=0,
    )
    db.add(timer)
    db.commit()
    return get_state(db, user)


def pause_timer(db: Session, user: User) -> TimerStateOut:
    active = _active_timer(db, user.id)
    if active is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="当前没有进行中的学习计时")
    now = utcnow()
    if active.status == "running":
        active.accumulated_seconds = _elapsed_seconds(active, now)
        active.status = "paused"
        active.updated_at = now
        db.commit()
    return get_state(db, user)


def resume_timer(db: Session, user: User) -> TimerStateOut:
    active = _active_timer(db, user.id)
    if active is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="当前没有可继续的学习计时")
    now = utcnow()
    if active.status == "paused":
        active.status = "running"
        active.started_at = now
        active.updated_at = now
        db.commit()
    return get_state(db, user)


def finish_timer(db: Session, user: User, note: str = "") -> TimerFinishOut:
    active = _active_timer(db, user.id)
    if active is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="当前没有进行中的学习计时")
    now = utcnow()
    seconds = _elapsed_seconds(active, now)
    active.status = "completed"
    active.ended_at = now
    active.accumulated_seconds = seconds
    active.duration_seconds = seconds
    active.note = (note or "").strip()[:200]
    active.updated_at = now
    # 不足 1 分钟按 1 分钟计，保证短时学习也能被记录
    minutes = max(1, int(round(seconds / 60))) if seconds > 0 else 1
    record_event(
        db,
        user.id,
        "study_time",
        {
            "minutes": minutes,
            "note": active.note,
            "unit_id": active.unit_id,
            "source": "timer",
            "seconds": seconds,
        },
    )
    db.commit()
    db.refresh(active)
    today_minutes, week_minutes = _minute_stats(db, user.id, now)
    return TimerFinishOut(
        timer=_to_timer_out(active, _unit_title(db, active.unit_id), now),
        minutes=minutes,
        today_minutes=today_minutes,
        week_minutes=week_minutes,
        message=f"本次学习 {minutes} 分钟，已计入学习时长",
    )


def manual_log(
    db: Session, user: User, minutes: int, unit_id: int | None = None, note: str = ""
) -> TimerFinishOut:
    if unit_id is not None:
        _owned_unit(db, user.id, unit_id)
    now = utcnow()
    note_text = (note or "").strip()[:200]
    timer = StudyTimer(
        user_id=user.id,
        unit_id=unit_id,
        status="completed",
        source="manual",
        started_at=now,
        ended_at=now,
        accumulated_seconds=minutes * 60,
        duration_seconds=minutes * 60,
        note=note_text,
    )
    db.add(timer)
    record_event(
        db,
        user.id,
        "study_time",
        {
            "minutes": minutes,
            "note": note_text,
            "unit_id": unit_id,
            "source": "manual",
        },
    )
    db.commit()
    db.refresh(timer)
    today_minutes, week_minutes = _minute_stats(db, user.id, now)
    return TimerFinishOut(
        timer=_to_timer_out(timer, _unit_title(db, timer.unit_id), now),
        minutes=minutes,
        today_minutes=today_minutes,
        week_minutes=week_minutes,
        message=f"已补录 {minutes} 分钟学习时长",
    )
