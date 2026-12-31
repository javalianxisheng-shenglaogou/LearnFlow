"""答疑对话接口：会话管理与 SSE 流式消息。"""
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.chat import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    RegenerateRequest,
)
from app.services import chat_service

router = APIRouter(prefix="/conversations", tags=["答疑对话"])


@router.post(
    "",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="新建会话",
)
def create_conversation(
    payload: ConversationCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    return chat_service.create_conversation(
        db,
        current_user,
        title=payload.title if payload is not None else None,
        context_unit_id=payload.context_unit_id if payload is not None else None,
    )


@router.get("", response_model=list[ConversationOut], summary="获取会话列表（支持按标题/消息内容搜索）")
def list_conversations(
    q: str | None = Query(default=None, max_length=60, description="按标题或消息内容搜索"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    return chat_service.list_conversations(db, current_user, q)


@router.get("/{conversation_id}", response_model=ConversationDetailOut, summary="获取会话详情")
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    return chat_service.get_conversation_detail(db, current_user, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationOut, summary="重命名会话")
def rename_conversation(
    conversation_id: int,
    payload: ConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    return chat_service.rename_conversation(db, current_user, conversation_id, payload.title)


@router.delete("/{conversation_id}", summary="删除会话")
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    chat_service.delete_conversation(db, current_user, conversation_id)
    return {"detail": "会话已删除"}


@router.post("/{conversation_id}/messages", summary="发送消息（SSE 流式回答）")
def send_message(
    conversation_id: int,
    payload: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    conversation = chat_service.get_owned_conversation(db, current_user.id, conversation_id)
    user_message, answer_mode = chat_service.create_user_message(db, current_user, conversation, payload)
    stream = chat_service.stream_answer(
        user_id=current_user.id,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        content=user_message.content,
        use_search=payload.use_search,
        answer_mode=answer_mode,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/{conversation_id}/messages/{message_id}/regenerate",
    summary="重新生成最近一条 AI 回答（SSE 流式，成功后替换旧回答）",
)
def regenerate_message(
    conversation_id: int,
    message_id: int,
    payload: RegenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    conversation, user_message, answer_mode, use_search = chat_service.prepare_regenerate(
        db, current_user, conversation_id, message_id, payload
    )
    stream = chat_service.stream_answer(
        user_id=current_user.id,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        content=user_message.content,
        use_search=use_search,
        answer_mode=answer_mode,
        replace_message_id=message_id,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
