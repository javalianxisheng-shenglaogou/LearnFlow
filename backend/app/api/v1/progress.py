"""学习进度接口：仪表盘、知识点掌握度、学习时长记录、自适应推荐与学习计时。"""
from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.adaptive import AdaptivePlanOut
from app.schemas.progress import (
    DashboardOut,
    EventOut,
    MasteryOut,
    StudyTimeCreate,
    TimerFinishOut,
    TimerFinishRequest,
    TimerManualRequest,
    TimerStartRequest,
    TimerStateOut,
)
from app.services import adaptive_service, progress_service, timer_service

router = APIRouter(prefix="/progress", tags=["学习进度"])


@router.get("/dashboard", response_model=DashboardOut, summary="获取学习仪表盘")
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    return progress_service.get_dashboard(db, current_user)


@router.get("/mastery", response_model=list[MasteryOut], summary="获取知识点掌握度")
def get_mastery(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MasteryOut]:
    return progress_service.list_mastery(db, current_user.id)


@router.post(
    "/events",
    response_model=EventOut,
    status_code=status.HTTP_201_CREATED,
    summary="记录学习时长",
)
def create_study_time(
    payload: StudyTimeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventOut:
    return progress_service.record_study_time(db, current_user, payload.minutes, payload.note)


@router.get(
    "/adaptive",
    response_model=AdaptivePlanOut,
    summary="自适应推荐：按掌握度与进度调整资源难度、练习题量与下一步建议",
)
def get_adaptive_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdaptivePlanOut:
    return adaptive_service.build_adaptive_plan(db, current_user)


@router.get("/timer", response_model=TimerStateOut, summary="获取学习计时状态与今日/本周时长")
def get_timer_state(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerStateOut:
    return timer_service.get_state(db, current_user)


@router.post("/timer/start", response_model=TimerStateOut, summary="开始学习计时")
def start_timer(
    payload: TimerStartRequest = Body(default=TimerStartRequest()),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerStateOut:
    return timer_service.start_timer(db, current_user, payload.unit_id)


@router.post("/timer/pause", response_model=TimerStateOut, summary="暂停学习计时")
def pause_timer(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerStateOut:
    return timer_service.pause_timer(db, current_user)


@router.post("/timer/resume", response_model=TimerStateOut, summary="继续学习计时")
def resume_timer(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerStateOut:
    return timer_service.resume_timer(db, current_user)


@router.post("/timer/finish", response_model=TimerFinishOut, summary="结束学习计时并计入学习时长")
def finish_timer(
    payload: TimerFinishRequest = Body(default=TimerFinishRequest()),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerFinishOut:
    return timer_service.finish_timer(db, current_user, payload.note)


@router.post(
    "/timer/manual",
    response_model=TimerFinishOut,
    summary="手动补录学习时长（可关联学习单元）",
)
def manual_study_time(
    payload: TimerManualRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimerFinishOut:
    return timer_service.manual_log(
        db, current_user, payload.minutes, payload.unit_id, payload.note
    )
