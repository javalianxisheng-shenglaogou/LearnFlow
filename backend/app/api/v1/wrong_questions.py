"""错题本接口：列表筛选、重做（通过提交接口）、标记掌握与移除。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.exercise import WrongQuestionOut, WrongQuestionUpdate
from app.services import exercise_service

router = APIRouter(prefix="/wrong-questions", tags=["错题本"])


@router.get("", response_model=list[WrongQuestionOut], summary="获取错题列表")
def list_wrong_questions(
    knowledge_point: str | None = Query(default=None, max_length=100),
    include_mastered: bool = Query(default=False),
    due_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WrongQuestionOut]:
    return exercise_service.list_wrong_questions(
        db,
        current_user,
        knowledge_point=knowledge_point,
        include_mastered=include_mastered,
        due_only=due_only,
    )


@router.patch("/{wrong_id}", response_model=WrongQuestionOut, summary="标记已掌握/重新加入复习")
def update_wrong_question(
    wrong_id: int,
    payload: WrongQuestionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WrongQuestionOut:
    return exercise_service.update_wrong_question(db, current_user, wrong_id, payload.mastered)


@router.delete("/{wrong_id}", summary="移除错题")
def delete_wrong_question(
    wrong_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    exercise_service.delete_wrong_question(db, current_user, wrong_id)
    return {"detail": "错题已移除"}
