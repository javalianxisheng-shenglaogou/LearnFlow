"""学习目标相关的业务逻辑。"""
from datetime import date, datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.entities import LearningGoal


def archive_active_goals(db: Session, user_id: int, exclude_goal_id: int | None = None) -> None:
    """将用户当前所有 active 目标归档（可排除指定目标）。"""
    stmt = update(LearningGoal).where(
        LearningGoal.user_id == user_id,
        LearningGoal.status == "active",
    )
    if exclude_goal_id is not None:
        stmt = stmt.where(LearningGoal.id != exclude_goal_id)
    db.execute(stmt.values(status="archived", updated_at=datetime.now(timezone.utc)))


def create_goal(
    db: Session,
    user_id: int,
    *,
    title: str,
    description: str = "",
    target_date: date | None = None,
    status: str = "active",
    commit: bool = True,
) -> LearningGoal:
    if status == "active":
        archive_active_goals(db, user_id)

    goal = LearningGoal(
        user_id=user_id,
        title=title.strip(),
        description=description.strip(),
        target_date=target_date,
        status=status,
    )
    db.add(goal)
    if commit:
        db.commit()
        db.refresh(goal)
    else:
        db.flush()
    return goal
