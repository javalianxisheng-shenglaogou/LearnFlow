"""学习笔记接口：生成 / 列表 / 详情 / 删除 / 按 ID 导出与最新快捷导出。"""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.note import NoteGenerateRequest, NoteListItem, NoteOut
from app.services import note_service

router = APIRouter(prefix="/notes", tags=["学习笔记"])


@router.post(
    "/generate",
    response_model=NoteOut,
    summary="生成学习笔记（同水位线且非降级记录默认复用，refresh=true 强制重新生成）",
)
def generate_note(
    payload: NoteGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NoteOut:
    return note_service.generate_note(
        db, current_user, payload.window_days, payload.options, payload.refresh
    )


@router.get("", response_model=list[NoteListItem], summary="学习笔记历史列表")
def list_notes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NoteListItem]:
    return note_service.list_notes(db, current_user)


@router.get("/export", summary="导出当前账号最新一份学习笔记（md / json）")
def export_latest_note(
    format: Literal["md", "json"] = Query(default="md"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, headers = note_service.export_latest_note(db, current_user, format)
    return Response(content=content, media_type=media_type, headers=headers)


@router.get("/{note_id}", response_model=NoteOut, summary="学习笔记详情")
def get_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NoteOut:
    return note_service.get_note(db, current_user, note_id)


@router.delete(
    "/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除学习笔记",
)
def delete_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    note_service.delete_note(db, current_user, note_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{note_id}/export", summary="按 ID 导出指定快照的学习笔记（md / json）")
def export_note(
    note_id: int,
    format: Literal["md", "json"] = Query(default="md"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, headers = note_service.export_note(db, current_user, note_id, format)
    return Response(content=content, media_type=media_type, headers=headers)
