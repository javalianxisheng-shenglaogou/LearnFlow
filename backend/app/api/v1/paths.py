"""学习路径接口：生成、查看、重新规划。"""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.path import PathDetailOut, PathGenerateRequest, PathSummaryOut
from app.services import path_service

router = APIRouter(prefix="/paths", tags=["学习路径"])


@router.post(
    "/generate",
    response_model=PathDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="生成学习路径",
)
def generate_path(
    payload: PathGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PathDetailOut:
    goal_id = payload.goal_id if payload is not None else None
    return path_service.generate_path(db, current_user, goal_id)


@router.get("", response_model=list[PathSummaryOut], summary="获取学习路径列表")
def list_paths(
    goal_id: int | None = Query(default=None),
    path_status: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PathSummaryOut]:
    return path_service.list_paths(
        db, current_user.id, goal_id=goal_id, path_status=path_status
    )


@router.get("/{path_id}", response_model=PathDetailOut, summary="获取学习路径详情")
def get_path(
    path_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PathDetailOut:
    return path_service.get_path_detail(db, current_user.id, path_id)


@router.post(
    "/{path_id}/replan",
    response_model=PathDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="重新规划学习路径（生成新版本）",
)
def replan_path(
    path_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PathDetailOut:
    return path_service.replan_path(db, current_user, path_id)
