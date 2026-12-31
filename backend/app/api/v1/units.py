"""学习单元接口：状态流转（开始 / 完成 / 跳过 / 重开）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.path import UnitOut, UnitUpdate
from app.services import path_service

router = APIRouter(prefix="/units", tags=["学习单元"])


@router.patch("/{unit_id}", response_model=UnitOut, summary="更新学习单元状态")
def update_unit(
    unit_id: int,
    payload: UnitUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnitOut:
    return path_service.update_unit_status(db, current_user, unit_id, payload.status)
