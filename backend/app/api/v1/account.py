"""账号与数据接口：导出全部学习数据、注销账号（需密码确认）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.account import AccountDeleteRequest
from app.services import account_service

router = APIRouter(prefix="/account", tags=["账号与数据"])


@router.get("/export", summary="导出当前账号的全部学习数据（JSON）")
def export_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return account_service.export_data(db, current_user)


@router.delete("", summary="注销账号并删除全部关联数据（需验证密码）")
def delete_account(
    payload: AccountDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return account_service.delete_account(db, current_user, payload.password)
