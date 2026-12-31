"""答疑会话业务逻辑：会话管理、学习上下文注入、联网搜索集成与 SSE 流式回答。"""
from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai import AIError, ChatRequest, build_chat_messages, estimate_tokens, get_ai_provider
from app.ai.followups import suggest_followups
from app.ai.prompts import PROMPT_VERSION
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import (
    AICallLog,
    Conversation,
    LearningGoal,
    LearningPath,
    Message,
    PathUnit,
    User,
    UserProfile,
)
from app.schemas.chat import (
    ConversationDetailOut,
    ConversationOut,
    MessageCreate,
    MessageOut,
    RegenerateRequest,
    SearchResponse,
    SearchResultOut,
)
from app.search import citations_from_results, detect_auto_search, perform_search
from app.services.progress_service import list_mastery
from app.services.path_service import knowledge_points_with_attempts


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_owned_conversation(db: Session, user_id: int, conversation_id: int) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    return conversation


def _conversation_out(conversation: Conversation, message_count: int) -> ConversationOut:
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        context_unit_id=conversation.context_unit_id,
        message_count=message_count,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _escape_like(keyword: str) -> str:
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_conversations(
    db: Session, user: User, q: str | None = None
) -> list[ConversationOut]:
    """会话列表；``q`` 非空时按标题或消息内容模糊搜索（不区分大小写）。"""
    stmt = (
        select(Conversation, func.count(Message.id))
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(Conversation.user_id == user.id)
    )
    keyword = (q or "").strip()
    if keyword:
        pattern = f"%{_escape_like(keyword)}%"
        matched_ids = select(Message.conversation_id).where(
            Message.content.ilike(pattern, escape="\\")
        )
        stmt = stmt.where(
            or_(
                Conversation.title.ilike(pattern, escape="\\"),
                Conversation.id.in_(matched_ids),
            )
        )
    rows = db.execute(
        stmt.group_by(Conversation.id).order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    ).all()
    return [_conversation_out(conversation, count) for conversation, count in rows]


def create_conversation(
    db: Session,
    user: User,
    *,
    title: str | None = None,
    context_unit_id: int | None = None,
) -> ConversationOut:
    if context_unit_id is not None:
        owned_unit = db.scalar(
            select(PathUnit)
            .join(LearningPath, PathUnit.path_id == LearningPath.id)
            .where(PathUnit.id == context_unit_id, LearningPath.user_id == user.id)
        )
        if owned_unit is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")

    clean_title = (title or "").strip() or "新对话"
    conversation = Conversation(
        user_id=user.id,
        title=clean_title[:120],
        context_unit_id=context_unit_id,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return _conversation_out(conversation, 0)


def get_conversation_detail(db: Session, user: User, conversation_id: int) -> ConversationDetailOut:
    conversation = get_owned_conversation(db, user.id, conversation_id)
    messages = list(conversation.messages)
    return ConversationDetailOut(
        **_conversation_out(conversation, len(messages)).model_dump(),
        messages=[MessageOut.model_validate(message) for message in messages],
    )


def rename_conversation(
    db: Session, user: User, conversation_id: int, title: str
) -> ConversationOut:
    conversation = get_owned_conversation(db, user.id, conversation_id)
    clean_title = title.strip()
    if not clean_title:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="会话标题不能为空")
    conversation.title = clean_title[:120]
    conversation.updated_at = _now()
    db.commit()
    db.refresh(conversation)
    count = db.scalar(
        select(func.count(Message.id)).where(Message.conversation_id == conversation.id)
    )
    return _conversation_out(conversation, int(count or 0))


def delete_conversation(db: Session, user: User, conversation_id: int) -> None:
    conversation = get_owned_conversation(db, user.id, conversation_id)
    db.delete(conversation)
    db.commit()


def _current_unit_context(db: Session, user: User, conversation: Conversation | None) -> dict | None:
    unit: PathUnit | None = None
    if conversation is not None and conversation.context_unit_id is not None:
        unit = db.scalar(
            select(PathUnit)
            .join(LearningPath, PathUnit.path_id == LearningPath.id)
            .where(PathUnit.id == conversation.context_unit_id, LearningPath.user_id == user.id)
        )

    if unit is None:
        active_goal = db.scalar(
            select(LearningGoal)
            .where(LearningGoal.user_id == user.id, LearningGoal.status == "active")
            .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
            .limit(1)
        )
        active_path: LearningPath | None = None
        if active_goal is not None:
            active_path = db.scalar(
                select(LearningPath)
                .where(
                    LearningPath.user_id == user.id,
                    LearningPath.goal_id == active_goal.id,
                    LearningPath.status == "active",
                )
                .order_by(LearningPath.version.desc(), LearningPath.id.desc())
                .limit(1)
            )
        if active_path is None:
            active_path = db.scalar(
                select(LearningPath)
                .where(LearningPath.user_id == user.id, LearningPath.status == "active")
                .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
                .limit(1)
            )
        if active_path is not None:
            ordered: list[tuple[PathUnit, str]] = []
            for stage in sorted(active_path.stages, key=lambda item: (item.order_no, item.id or 0)):
                for item in sorted(stage.units, key=lambda u: (u.order_no, u.id or 0)):
                    ordered.append((item, stage.title))
            picked = next((pair for pair in ordered if pair[0].status == "in_progress"), None)
            if picked is None:
                picked = next((pair for pair in ordered if pair[0].status == "not_started"), None)
            if picked is not None:
                unit = picked[0]
                stage_title = picked[1]
                return {
                    "unit_id": unit.id,
                    "title": unit.title,
                    "stage": stage_title,
                    "knowledge_points": list(unit.knowledge_points or []),
                    "objectives": list(unit.objectives or []),
                }

    if unit is None:
        return None
    stage_title = unit.stage.title if unit.stage is not None else ""
    return {
        "unit_id": unit.id,
        "title": unit.title,
        "stage": stage_title,
        "knowledge_points": list(unit.knowledge_points or []),
        "objectives": list(unit.objectives or []),
    }


def build_learning_context(
    db: Session, user: User, conversation: Conversation | None = None
) -> dict:
    """组装学习上下文：档案、当前目标、当前学习单元、薄弱知识点。"""
    profile = db.get(UserProfile, user.id)
    active_goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user.id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )
    mastery = list_mastery(db, user.id)
    attempted_kps = knowledge_points_with_attempts(db, user.id)
    weak = [
        item.knowledge_point
        for item in mastery
        if item.score < 60
        and (
            item.task_score > 0
            or item.exercise_score > 0
            or item.coding_score > 0
            or item.knowledge_point in attempted_kps
        )
    ][:5]

    return {
        "display_name": (profile.display_name if profile and profile.display_name else user.username),
        "level": (profile.level if profile else "beginner") or "beginner",
        "answer_mode": (profile.answer_mode if profile else "guided") or "guided",
        "goal": (
            {"title": active_goal.title, "description": active_goal.description or ""}
            if active_goal is not None
            else None
        ),
        "current_unit": _current_unit_context(db, user, conversation),
        "weak_knowledge_points": weak,
    }


def create_user_message(
    db: Session, user: User, conversation: Conversation, payload: MessageCreate
) -> tuple[Message, str]:
    """保存用户消息、必要时自动生成会话标题，返回 (消息, 本次回答模式)。"""
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="问题内容不能为空")

    profile = db.get(UserProfile, user.id)
    answer_mode = payload.answer_mode or (profile.answer_mode if profile else "guided") or "guided"

    message = Message(conversation_id=conversation.id, role="user", content=content)
    db.add(message)
    if (conversation.title or "").strip() in ("", "新对话"):
        first_line = content.splitlines()[0].strip()
        conversation.title = (first_line[:24] + "…") if len(first_line) > 24 else first_line
    conversation.updated_at = _now()
    db.commit()
    db.refresh(message)
    return message, answer_mode


def prepare_regenerate(
    db: Session,
    user: User,
    conversation_id: int,
    message_id: int,
    payload: RegenerateRequest | None = None,
) -> tuple[Conversation, Message, str, bool]:
    """校验并准备重新生成：只能对最近一条 AI 回答重新生成，返回 (会话, 用户问题, 回答模式, 是否联网)。"""
    conversation = get_owned_conversation(db, user.id, conversation_id)
    message = db.get(Message, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消息不存在")
    if message.role != "assistant":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="只能重新生成 AI 回答"
        )
    last_message = db.scalar(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.id.desc())
        .limit(1)
    )
    if last_message is None or last_message.id != message.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="只能重新生成最近一条回答"
        )
    user_message = db.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.role == "user",
            Message.id < message.id,
        )
        .order_by(Message.id.desc())
        .limit(1)
    )
    if user_message is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="没有可重新生成的问题"
        )
    profile = db.get(UserProfile, user.id)
    answer_mode = (
        (payload.answer_mode if payload is not None else None)
        or (profile.answer_mode if profile else "guided")
        or "guided"
    )
    use_search = bool(payload.use_search) if payload is not None else False
    return conversation, user_message, answer_mode, use_search


def stream_answer(
    *,
    user_id: int,
    conversation_id: int,
    user_message_id: int,
    content: str,
    use_search: bool,
    answer_mode: str,
    replace_message_id: int | None = None,
) -> Iterator[str]:
    """SSE 生成器：搜索 → 组装上下文 → 流式生成 → 保存回答与调用日志。

    使用独立数据库会话，确保 StreamingResponse 生命周期内会话有效；
    客户端断开时保存已生成的部分回答并记录 cancelled 日志。
    ``replace_message_id`` 非空时为「重新生成」：生成成功后删除旧回答，失败且无内容时保留旧回答。
    """
    db = SessionLocal()
    started = time.perf_counter()
    assistant_content = ""
    citations: list[dict] = []
    model_name = ""
    provider_name = ""
    prompt_tokens = 0
    completion_tokens = 0
    call_status = "ok"
    saved = False

    try:
        user = db.get(User, user_id)
        conversation = db.get(Conversation, conversation_id)
        if user is None or conversation is None:
            yield _sse("error", {"detail": "会话不存在"})
            call_status = "error"
            return

        context = build_learning_context(db, user, conversation)
        if answer_mode not in ("guided", "direct"):
            answer_mode = context.get("answer_mode") or "guided"

        requested_search = bool(use_search)
        auto_search = False
        auto_reason = ""
        if not requested_search:
            auto_search, auto_reason = detect_auto_search(content)
        do_search = requested_search or auto_search
        search_meta = {
            "enabled": do_search,
            "requested": requested_search,
            "auto": auto_search,
            "auto_reason": auto_reason,
            "provider": "none",
            "cached": False,
            "used": False,
            "error": None,
        }
        if do_search:
            outcome = perform_search(db, content, top_k=5)
            citations = citations_from_results(outcome.results) if not outcome.error else []
            search_meta.update(
                {
                    "provider": outcome.provider,
                    "cached": outcome.cached,
                    "used": bool(citations),
                    "error": outcome.error,
                }
            )
        context["search"] = {
            "requested": do_search,
            "used": bool(citations),
            "error": search_meta.get("error"),
        }

        history_filters = [
            Message.conversation_id == conversation.id,
            Message.id != user_message_id,
        ]
        if replace_message_id is not None:
            history_filters.append(Message.id != replace_message_id)
        history_rows = db.scalars(
            select(Message)
            .where(*history_filters)
            .order_by(Message.id.desc())
            .limit(max(0, int(settings.chat_history_limit)))
        ).all()
        history = [
            {"role": row.role, "content": row.content}
            for row in reversed(history_rows)
            if row.role in ("user", "assistant")
        ]

        messages = build_chat_messages(
            answer_mode=answer_mode,
            context=context,
            citations=citations,
            history=history,
            question=content,
        )
        provider = get_ai_provider()
        provider_name = provider.name
        model_name = getattr(provider, "model", "") or settings.ai_model
        prompt_tokens = sum(estimate_tokens(message.content) for message in messages)

        yield _sse(
            "meta",
            {
                "conversation_id": conversation.id,
                "user_message_id": user_message_id,
                "answer_mode": answer_mode,
                "provider": provider_name,
                "model": model_name,
                "prompt_version": PROMPT_VERSION,
                "search": search_meta,
                "citations": citations,
                "regenerate_of": replace_message_id,
            },
        )

        request = ChatRequest(
            messages=messages,
            scene="chat",
            answer_mode=answer_mode,
            stream=True,
            context=context,
            citations=citations,
        )
        try:
            for chunk in provider.stream(request):
                if not chunk:
                    continue
                assistant_content += chunk
                yield _sse("delta", {"content": chunk})
        except AIError as exc:
            call_status = "error"
            yield _sse("error", {"detail": str(exc)})
        except Exception as exc:  # noqa: BLE001 模型异常统一转为 SSE 错误事件
            call_status = "error"
            yield _sse("error", {"detail": f"生成回答失败：{exc}"})

        if assistant_content:
            completion_tokens = estimate_tokens(assistant_content)
            assistant_message = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=assistant_content,
                citations=citations,
                model=model_name,
                token_usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                },
                suggestions=suggest_followups(content, answer_mode, context),
            )
            db.add(assistant_message)
            if replace_message_id is not None:
                old_message = db.get(Message, replace_message_id)
                if old_message is not None and old_message.conversation_id == conversation.id:
                    db.delete(old_message)
            conversation.updated_at = _now()
            db.commit()
            db.refresh(assistant_message)
            saved = True
            yield _sse(
                "done",
                {
                    "conversation_id": conversation.id,
                    "answer_mode": answer_mode,
                    "search": search_meta,
                    "regenerate_of": replace_message_id,
                    "message": MessageOut.model_validate(assistant_message).model_dump(mode="json"),
                },
            )
        elif call_status == "ok":
            call_status = "empty"
            yield _sse("error", {"detail": "模型没有返回内容，请稍后重试"})
    except GeneratorExit:
        call_status = "cancelled"
        if assistant_content and not saved:
            try:
                completion_tokens = estimate_tokens(assistant_content)
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=assistant_content,
                        citations=citations,
                        model=model_name,
                        token_usage={
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                        },
                        suggestions=[],
                    )
                )
                if replace_message_id is not None:
                    old_message = db.get(Message, replace_message_id)
                    if old_message is not None and old_message.conversation_id == conversation_id:
                        db.delete(old_message)
                conversation = db.get(Conversation, conversation_id)
                if conversation is not None:
                    conversation.updated_at = _now()
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
        raise
    finally:
        latency_ms = int((time.perf_counter() - started) * 1000)
        try:
            db.add(
                AICallLog(
                    user_id=user_id,
                    scene="chat",
                    model=model_name or provider_name or "unknown",
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens or estimate_tokens(assistant_content),
                    latency_ms=latency_ms,
                    status=call_status,
                )
            )
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        db.close()


def search_web(db: Session, query: str, top_k: int = 5) -> SearchResponse:
    outcome = perform_search(db, query, top_k)
    citations = citations_from_results(outcome.results) if not outcome.error else []
    return SearchResponse(
        query=query,
        provider=outcome.provider,
        cached=outcome.cached,
        results=[SearchResultOut(**item) for item in citations],
        error=outcome.error,
    )
