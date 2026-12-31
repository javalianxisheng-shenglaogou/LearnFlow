"""学习报告接口：生成 / 列表 / 详情 / 删除学习周报与阶段报告。"""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.report import ReportGenerateRequest, ReportListItem, ReportOut
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["学习报告"])


@router.post(
    "/generate",
    response_model=ReportOut,
    summary="生成学习周报或阶段报告（当期已有报告默认复用，refresh=true 重新生成）",
)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    return report_service.generate_report(
        db, current_user, payload.period_type, payload.refresh
    )


@router.get("", response_model=list[ReportListItem], summary="学习报告列表")
def list_reports(
    period_type: Literal["weekly", "stage"] | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportListItem]:
    return report_service.list_reports(db, current_user, period_type)


@router.get("/{report_id}", response_model=ReportOut, summary="学习报告详情")
def get_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    return report_service.get_report(db, current_user, report_id)


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除学习报告",
)
def delete_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    report_service.delete_report(db, current_user, report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
