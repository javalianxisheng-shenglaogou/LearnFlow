"""学习目标接口。"""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import LearningGoal, User
from app.schemas.goal import GoalCreate, GoalOut, GoalUpdate
from app.services.goal_service import archive_active_goals, create_goal

router = APIRouter(prefix="/goals", tags=["学习目标"])


def _get_owned_goal(db: Session, user_id: int, goal_id: int) -> LearningGoal:
    goal = db.get(LearningGoal, goal_id)
    if goal is None or goal.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习目标不存在")
    return goal


@router.get("", response_model=list[GoalOut], summary="获取学习目标列表")
def list_goals(
    goal_status: Literal["active", "archived", "completed"] | None = Query(
        default=None, alias="status"
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GoalOut]:
    stmt = select(LearningGoal).where(LearningGoal.user_id == current_user.id)
    if goal_status is not None:
        stmt = stmt.where(LearningGoal.status == goal_status)
    stmt = stmt.order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
    goals = db.scalars(stmt).all()
    return [GoalOut.model_validate(goal) for goal in goals]


@router.post(
    "",
    response_model=GoalOut,
    status_code=status.HTTP_201_CREATED,
    summary="创建学习目标",
)
def create_new_goal(
    payload: GoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GoalOut:
    goal = create_goal(
        db,
        current_user.id,
        title=payload.title,
        description=payload.description,
        target_date=payload.target_date,
    )
    return GoalOut.model_validate(goal)


@router.patch("/{goal_id}", response_model=GoalOut, summary="更新学习目标")
def update_goal(
    goal_id: int,
    payload: GoalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GoalOut:
    goal = _get_owned_goal(db, current_user.id, goal_id)
    data = payload.model_dump(exclude_unset=True)

    if "title" in data and data["title"] is not None:
        goal.title = data["title"].strip()
    if "description" in data and data["description"] is not None:
        goal.description = data["description"].strip()
    if "target_date" in data:
        goal.target_date = data["target_date"]
    if "status" in data and data["status"] is not None:
        new_status = data["status"]
        if new_status == "active":
            archive_active_goals(db, current_user.id, exclude_goal_id=goal.id)
        goal.status = new_status

    goal.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(goal)
    return GoalOut.model_validate(goal)


@router.delete("/{goal_id}", summary="删除学习目标")
def delete_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    goal = _get_owned_goal(db, current_user.id, goal_id)
    db.delete(goal)
    db.commit()
    return {"detail": "学习目标已删除"}
