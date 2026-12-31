"""练习题接口：生成/复用题目、作答提交与判分、评分申诉。"""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.exercise import (
    AttemptAppeal,
    AttemptAppealOut,
    AttemptResultOut,
    ExerciseGenerateRequest,
    ExerciseMetaOut,
    ExerciseOut,
    ExerciseSubmit,
)
from app.services import exercise_service

router = APIRouter(prefix="/exercises", tags=["练习题"])


@router.get("/meta", response_model=ExerciseMetaOut, summary="练习中心元信息")
def get_exercise_meta(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExerciseMetaOut:
    return exercise_service.get_meta(db, current_user)


@router.post(
    "/generate",
    response_model=list[ExerciseOut],
    status_code=status.HTTP_201_CREATED,
    summary="生成练习题（优先复用未作答旧题）",
)
def generate_exercises(
    payload: ExerciseGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExerciseOut]:
    return exercise_service.generate_exercises(db, current_user, payload)


@router.get("", response_model=list[ExerciseOut], summary="我的题目列表")
def list_exercises(
    knowledge_point: str | None = Query(default=None, max_length=100),
    exercise_type: str | None = Query(default=None, alias="type"),
    difficulty: str | None = Query(default=None),
    unit_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExerciseOut]:
    return exercise_service.list_exercises(
        db,
        current_user.id,
        knowledge_point=knowledge_point,
        exercise_type=exercise_type,
        difficulty=difficulty,
        unit_id=unit_id,
        limit=limit,
    )


@router.post(
    "/attempts/{attempt_id}/appeal",
    response_model=AttemptAppealOut,
    summary="标记评分不准（提交申诉反馈）",
)
def appeal_attempt(
    attempt_id: int,
    payload: AttemptAppeal | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttemptAppealOut:
    return exercise_service.appeal_attempt(
        db, current_user, attempt_id, payload.reason if payload is not None else ""
    )


@router.get("/{exercise_id}", response_model=ExerciseOut, summary="获取题目详情（不含答案）")
def get_exercise(
    exercise_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExerciseOut:
    return exercise_service.get_exercise(db, current_user, exercise_id)


@router.post("/{exercise_id}/submit", response_model=AttemptResultOut, summary="提交答案并判分")
def submit_answer(
    exercise_id: int,
    payload: ExerciseSubmit,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttemptResultOut:
    return exercise_service.submit_answer(db, current_user, exercise_id, payload.answer)
