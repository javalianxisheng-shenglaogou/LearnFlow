"""学习笔记服务（M9）：确定性采集、配额分桶、水位线缓存、字段级修复与降级、Markdown 渲染与导出。"""
from __future__ import annotations

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import (
    AIError,
    ChatRequest,
    NOTE_PROMPT_VERSION,
    build_note_messages,
    estimate_tokens,
    get_ai_provider,
)
from app.ai.note_rules import build_note_payload, describe_knowledge_point
from app.core.config import settings
from app.models.entities import (
    AICallLog,
    CodeSubmission,
    CodingProblem,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningPath,
    Message,
    PathUnit,
    Resource,
    ResourceFavorite,
    StudyNote,
    User,
    UserProfile,
    WrongQuestion,
)
from app.schemas.note import (
    NoteListItem,
    NoteOptions,
    NoteOut,
    StudyNoteDraft,
)
from app.services.path_service import ACTIVITY_EVENTS, ensure_aware, utcnow

STATS_VERSION = "note-stats-v1"
PRIMARY_QUOTA = 12
SECONDARY_QUOTA = 8
MAX_EXAMPLES_PER_KP = 3
MAX_DEGRADE_RATIO = 0.30

LINE_MAX = 120
OUTPUT_MAX = 300
STEM_MAX = 240
EXPLANATION_MAX = 400
CORRECT_MAX = 160
SUMMARY_MAX = 600
OVERVIEW_MAX = 1200

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WINDOW_LABELS = {7: "近 7 天", 14: "近 14 天", 30: "近 30 天", 0: "全部时间"}


def sanitize_text(text: Any, limit: int | None = None, single_line: bool = False) -> str:
    """清洗 ANSI 与控制字符，按上限截断；失败提交输出可强制单行。"""
    value = _ANSI_RE.sub("", str(text or ""))
    value = _CONTROL_RE.sub("", value)
    if single_line:
        value = " ".join(value.split())
    else:
        value = value.replace("\r\n", "\n").strip()
    if limit is not None and len(value) > limit:
        value = value[:limit] + "…（已截断）"
    return value


def _fix_delimiters(text: str) -> tuple[str, bool]:
    """闭合未配对的代码围栏与行内公式分隔符。"""
    fixed = text
    if fixed.count("```") % 2 == 1:
        fixed = fixed.rstrip() + "\n```"
    if fixed.count("$") % 2 == 1:
        fixed = fixed.rstrip() + "$"
    return fixed, fixed != text


def _truncate_total(text: str, limit: int) -> str:
    """保证总长不超过 limit（含截断标记）。"""
    if len(text) <= limit:
        return text
    return text[: limit - 6] + "（已截断）"


def _sanitize_submission_output(result: dict | None) -> dict:
    """从判题结果中提取脱敏断言摘要；隐藏用例不写入，完整代码与长堆栈不写入。"""
    cases = [item for item in ((result or {}).get("cases") or []) if isinstance(item, dict)]
    visible = [item for item in cases if not item.get("hidden")]
    failed = [item for item in visible if not item.get("passed")]
    target = failed or visible
    expected_parts: list[str] = []
    actual_parts: list[str] = []
    stderr_parts: list[str] = []
    messages: list[str] = []

    for case in target[:3]:
        message = sanitize_text(case.get("message"), 60, single_line=True)
        if message:
            messages.append(message)
        exp = sanitize_text(case.get("expected_output"), LINE_MAX, single_line=True)
        act = sanitize_text(case.get("actual_output"), LINE_MAX, single_line=True)
        err = sanitize_text(case.get("stderr"), LINE_MAX, single_line=True)
        if exp:
            expected_parts.append(f"期望 {exp}")
        if act:
            actual_parts.append(f"实际 {act}")
        if err:
            stderr_parts.append(err)

    your_answer = _truncate_total("；".join(actual_parts) or "（无标准输出）", OUTPUT_MAX)
    correct_answer = _truncate_total("；".join(expected_parts) or "通过全部可见测试用例", LINE_MAX)
    explanation = _truncate_total(
        "；".join([p for p in messages + stderr_parts if p]) or "请对照断言输出检查实现逻辑",
        OUTPUT_MAX,
    )
    hint = _truncate_total(
        "仅收录可见用例断言摘要与提交引用，完整代码与隐藏用例已脱敏", OUTPUT_MAX
    )
    return {
        "your_answer": your_answer,
        "correct_answer": correct_answer,
        "explanation": explanation,
        "hint": hint,
    }


def _window_cutoff(window_days: int) -> datetime | None:
    """按自然日对齐窗口起点，保证同一天内水位线稳定、不会因调用时刻变化而误判失效。"""
    if not window_days:
        return None
    start_date = (utcnow() - timedelta(days=window_days)).date()
    return datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)


def _in_window(value: datetime | None, cutoff: datetime | None) -> bool:
    if value is None:
        return False
    if cutoff is None:
        return True
    aware = ensure_aware(value)
    return aware is not None and aware >= cutoff


def _ts(value: datetime | None) -> float:
    aware = ensure_aware(value)
    return aware.timestamp() if aware is not None else 0.0


def options_hash(options: NoteOptions) -> str:
    payload = json.dumps(options.model_dump(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_watermark(
    db: Session, user: User, window_days: int, options: NoteOptions
) -> tuple[str, dict]:
    """计算窗口内数据源水位线：最大时间戳 + 各表行数快照哈希。"""
    cutoff = _window_cutoff(window_days)
    uid = user.id
    sources: dict[str, dict] = {}

    def _record(name: str, max_ts: datetime | None, count: int) -> None:
        sources[name] = {
            "max_ts": ensure_aware(max_ts).isoformat() if max_ts is not None else "",
            "count": int(count),
        }

    event_stmt = select(func.max(LearningEvent.created_at), func.count(LearningEvent.id)).where(
        LearningEvent.user_id == uid
    )
    if cutoff is not None:
        event_stmt = event_stmt.where(LearningEvent.created_at >= cutoff)
    row = db.execute(event_stmt).one()
    _record("learning_events", row[0], row[1] or 0)

    attempt_stmt = select(
        func.max(ExerciseAttempt.created_at), func.count(ExerciseAttempt.id)
    ).where(ExerciseAttempt.user_id == uid)
    if cutoff is not None:
        attempt_stmt = attempt_stmt.where(ExerciseAttempt.created_at >= cutoff)
    row = db.execute(attempt_stmt).one()
    _record("exercise_attempts", row[0], row[1] or 0)

    wrong_stmt = select(
        func.max(WrongQuestion.updated_at), func.count(WrongQuestion.id)
    ).where(WrongQuestion.user_id == uid)
    if cutoff is not None:
        wrong_stmt = wrong_stmt.where(WrongQuestion.last_wrong_at >= cutoff)
    row = db.execute(wrong_stmt).one()
    _record("wrong_questions", row[0], row[1] or 0)

    sub_stmt = select(
        func.max(CodeSubmission.created_at), func.count(CodeSubmission.id)
    ).where(CodeSubmission.user_id == uid, CodeSubmission.kind == "submit")
    if cutoff is not None:
        sub_stmt = sub_stmt.where(CodeSubmission.created_at >= cutoff)
    row = db.execute(sub_stmt).one()
    _record("code_submissions", row[0], row[1] or 0)

    mastery_stmt = select(
        func.max(KnowledgeMastery.updated_at), func.count(KnowledgeMastery.id)
    ).where(KnowledgeMastery.user_id == uid)
    if cutoff is not None:
        mastery_stmt = mastery_stmt.where(KnowledgeMastery.updated_at >= cutoff)
    row = db.execute(mastery_stmt).one()
    _record("knowledge_mastery", row[0], row[1] or 0)

    unit_stmt = select(
        func.max(PathUnit.completed_at), func.count(PathUnit.id)
    ).join(LearningPath, PathUnit.path_id == LearningPath.id).where(
        LearningPath.user_id == uid, PathUnit.completed_at.is_not(None)
    )
    if cutoff is not None:
        unit_stmt = unit_stmt.where(PathUnit.completed_at >= cutoff)
    row = db.execute(unit_stmt).one()
    _record("path_units", row[0], row[1] or 0)

    fav_stmt = select(
        func.max(ResourceFavorite.updated_at), func.count(ResourceFavorite.id)
    ).where(ResourceFavorite.user_id == uid)
    if cutoff is not None:
        fav_stmt = fav_stmt.where(ResourceFavorite.created_at >= cutoff)
    row = db.execute(fav_stmt).one()
    _record("resource_favorites", row[0], row[1] or 0)

    if options.include_chat:
        from app.models.entities import Conversation

        msg_stmt = (
            select(func.max(Message.created_at), func.count(Message.id))
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.user_id == uid, Message.role == "user")
        )
        if cutoff is not None:
            msg_stmt = msg_stmt.where(Message.created_at >= cutoff)
        row = db.execute(msg_stmt).one()
        _record("messages", row[0], row[1] or 0)

    snapshot = {"cutoff": cutoff.isoformat() if cutoff is not None else "all", "sources": sources}
    digest = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return digest, snapshot


def _new_kp() -> dict:
    return {
        "score": None,
        "score_updated_at": None,
        "is_weak": False,
        "error_count": 0,
        "wrong_question_count": 0,
        "last_wrong_at": None,
        "last_activity": None,
        "activities": [],
        "units": set(),
        "examples": {},
        "chat_questions": [],
        "favorite_tags": set(),
        "has_activity": False,
    }


def _touch(kp_data: dict, name: str, when: datetime | None, activity: str | None = None) -> None:
    if not name:
        return
    item = kp_data.setdefault(name, _new_kp())
    item["has_activity"] = True
    if when is not None and _ts(when) > _ts(item["last_activity"]):
        item["last_activity"] = when
    if activity and activity not in item["activities"] and len(item["activities"]) < 6:
        item["activities"].append(sanitize_text(activity, 100, single_line=True))


def collect_note_data(
    db: Session, user: User, window_days: int, options: NoteOptions
) -> dict:
    """从现有表确定性采集并归因，所有事实均来自数据库。"""
    cutoff = _window_cutoff(window_days)
    uid = user.id
    kp_data: dict[str, dict] = {}
    profile = db.get(UserProfile, uid)
    from app.models.entities import LearningGoal

    active_goal = db.scalar(
        select(LearningGoal).where(LearningGoal.user_id == uid, LearningGoal.status == "active")
    )
    display_name = (
        (profile.display_name if profile is not None and profile.display_name else user.username)
        or "同学"
    )

    exercises = {
        row.id: row
        for row in db.scalars(select(Exercise).where(Exercise.user_id == uid)).all()
    }
    problems = {
        row.id: row
        for row in db.scalars(select(CodingProblem).where(CodingProblem.user_id == uid)).all()
    }
    mastery_rows = db.scalars(
        select(KnowledgeMastery).where(KnowledgeMastery.user_id == uid)
    ).all()
    units = db.scalars(
        select(PathUnit)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .where(LearningPath.user_id == uid)
    ).all()
    unit_titles = {unit.id: unit.title for unit in units}

    # 知识点 → 来源单元
    for unit in units:
        recent_unit = (
            (unit.status == "in_progress")
            or _in_window(unit.completed_at, cutoff)
            or _in_window(unit.started_at, cutoff)
        )
        if not recent_unit and cutoff is not None:
            continue
        for raw_kp in unit.knowledge_points or []:
            name = sanitize_text(raw_kp, 100, single_line=True)
            if name:
                item = kp_data.setdefault(name, _new_kp())
                item["units"].add(unit.title)
                if recent_unit:
                    _touch(kp_data, name, unit.completed_at or unit.updated_at, f"学习单元「{unit.title}」")

    # 学习行为事件
    event_stmt = select(LearningEvent).where(LearningEvent.user_id == uid)
    if cutoff is not None:
        event_stmt = event_stmt.where(LearningEvent.created_at >= cutoff)
    events = db.scalars(event_stmt.order_by(LearningEvent.created_at)).all()
    for event in events:
        payload = event.payload or {}
        label = ""
        if event.event_type == "unit_completed":
            unit_id = payload.get("unit_id")
            label = f"完成单元「{unit_titles.get(unit_id, '') or '学习单元'}」"
        elif event.event_type == "study_time":
            label = f"学习时长 {payload.get('minutes', 0)} 分钟"
        elif event.event_type == "exercise_submitted":
            label = "练习作答"
        elif event.event_type == "coding_submitted":
            label = "编程提交"
        elif event.event_type in ACTIVITY_EVENTS:
            label = event.event_type
        kps = payload.get("knowledge_points") or []
        if isinstance(kps, list) and kps:
            for raw_kp in kps:
                _touch(kp_data, sanitize_text(raw_kp, 100, single_line=True), event.created_at, label)
        else:
            unit_id = payload.get("unit_id")
            unit = next((u for u in units if u.id == unit_id), None)
            if unit is not None:
                for raw_kp in unit.knowledge_points or []:
                    _touch(kp_data, sanitize_text(raw_kp, 100, single_line=True), event.created_at, label)

    # 掌握度
    for row in mastery_rows:
        name = sanitize_text(row.knowledge_point, 100, single_line=True)
        if not name:
            continue
        item = kp_data.setdefault(name, _new_kp())
        item["score"] = round(float(row.score), 1)
        item["score_updated_at"] = row.updated_at
        if options.include_weak and float(row.score) < 60 and item["has_activity"]:
            item["is_weak"] = True
        if _in_window(row.updated_at, cutoff):
            _touch(kp_data, name, row.updated_at, "掌握度更新")

    # 练习作答与错题本
    attempt_stmt = select(ExerciseAttempt).where(ExerciseAttempt.user_id == uid)
    if cutoff is not None:
        attempt_stmt = attempt_stmt.where(ExerciseAttempt.created_at >= cutoff)
    attempts = db.scalars(attempt_stmt.order_by(ExerciseAttempt.created_at)).all()
    latest_failed_attempt: dict[int, ExerciseAttempt] = {}
    failed_attempt_counts: dict[int, int] = {}
    for attempt in attempts:
        if not attempt.is_correct:
            latest_failed_attempt[attempt.exercise_id] = attempt
            failed_attempt_counts[attempt.exercise_id] = failed_attempt_counts.get(attempt.exercise_id, 0) + 1
        exercise = exercises.get(attempt.exercise_id)
        if exercise is None:
            continue
        for raw_kp in exercise.knowledge_points or []:
            kp = sanitize_text(raw_kp, 100, single_line=True)
            if not kp:
                continue
            _touch(kp_data, kp, attempt.created_at, "练习作答")
            if not attempt.is_correct and options.include_wrong:
                kp_data[kp]["error_count"] += 1
                if _ts(attempt.created_at) > _ts(kp_data[kp]["last_wrong_at"]):
                    kp_data[kp]["last_wrong_at"] = attempt.created_at

    wrong_stmt = select(WrongQuestion).where(WrongQuestion.user_id == uid)
    if cutoff is not None:
        wrong_stmt = wrong_stmt.where(WrongQuestion.last_wrong_at >= cutoff)
    wrong_rows = db.scalars(wrong_stmt).all()
    for wrong in wrong_rows:
        exercise = exercises.get(wrong.exercise_id)
        if exercise is None:
            continue
        failed = latest_failed_attempt.get(wrong.exercise_id)
        wrong_count = max(int(wrong.wrong_count or 1), failed_attempt_counts.get(wrong.exercise_id, 0))
        for raw_kp in exercise.knowledge_points or []:
            kp = sanitize_text(raw_kp, 100, single_line=True)
            if not kp:
                continue
            item = kp_data.setdefault(kp, _new_kp())
            _touch(kp_data, kp, wrong.last_wrong_at, "错题本记录")
            if options.include_wrong:
                item["wrong_question_count"] += 1
                if _ts(wrong.last_wrong_at) > _ts(item["last_wrong_at"]):
                    item["last_wrong_at"] = wrong.last_wrong_at
                example = {
                    "source": "exercise",
                    "question_id": exercise.id,
                    "submission_id": None,
                    "type": sanitize_text(exercise.type, 20, single_line=True),
                    "stem": sanitize_text(exercise.stem, STEM_MAX),
                    "your_answer": sanitize_text(
                        failed.answer if failed is not None else "（未记录作答）", LINE_MAX, single_line=True
                    ),
                    "correct_answer": sanitize_text(exercise.answer, CORRECT_MAX, single_line=True),
                    "explanation": sanitize_text(exercise.explanation, EXPLANATION_MAX),
                    "hint": sanitize_text(
                        (failed.feedback or {}).get("suggestion", "对照正确答案与解析复盘错因"),
                        200,
                        single_line=True,
                    ),
                    "wrong_count": wrong_count,
                    "last_wrong_at": ensure_aware(wrong.last_wrong_at).isoformat()
                    if wrong.last_wrong_at is not None
                    else "",
                }
                item["examples"][("exercise", exercise.id)] = example

    # 失败练习作答（未进入错题本的记录也作为代表性错题来源）
    if options.include_wrong:
        for exercise_id, count in failed_attempt_counts.items():
            exercise = exercises.get(exercise_id)
            attempt = latest_failed_attempt.get(exercise_id)
            if exercise is None or attempt is None:
                continue
            for raw_kp in exercise.knowledge_points or []:
                kp = sanitize_text(raw_kp, 100, single_line=True)
                if not kp:
                    continue
                item = kp_data.setdefault(kp, _new_kp())
                key = ("exercise", exercise.id)
                if key in item["examples"]:
                    item["examples"][key]["wrong_count"] = max(
                        int(item["examples"][key]["wrong_count"]), count
                    )
                    continue
                item["examples"][key] = {
                    "source": "exercise",
                    "question_id": exercise.id,
                    "submission_id": None,
                    "type": sanitize_text(exercise.type, 20, single_line=True),
                    "stem": sanitize_text(exercise.stem, STEM_MAX),
                    "your_answer": sanitize_text(attempt.answer, LINE_MAX, single_line=True),
                    "correct_answer": sanitize_text(exercise.answer, CORRECT_MAX, single_line=True),
                    "explanation": sanitize_text(exercise.explanation, EXPLANATION_MAX),
                    "hint": sanitize_text(
                        (attempt.feedback or {}).get("suggestion", "对照正确答案与解析复盘错因"),
                        200,
                        single_line=True,
                    ),
                    "wrong_count": count,
                    "last_wrong_at": ensure_aware(attempt.created_at).isoformat(),
                }

    # 编程提交（非 passed），失败输出脱敏
    sub_stmt = select(CodeSubmission).where(
        CodeSubmission.user_id == uid, CodeSubmission.kind == "submit"
    )
    if cutoff is not None:
        sub_stmt = sub_stmt.where(CodeSubmission.created_at >= cutoff)
    submissions = db.scalars(sub_stmt.order_by(CodeSubmission.created_at)).all()
    coding_fail_counts: dict[int, int] = {}
    for submission in submissions:
        problem = problems.get(submission.problem_id)
        if problem is None:
            continue
        for raw_kp in problem.knowledge_points or []:
            _touch(kp_data, sanitize_text(raw_kp, 100, single_line=True), submission.created_at, "编程提交")
        if submission.status == "passed" or not options.include_wrong:
            continue
        coding_fail_counts[submission.problem_id] = coding_fail_counts.get(submission.problem_id, 0) + 1
        sanitized = _sanitize_submission_output(submission.result)
        for raw_kp in problem.knowledge_points or []:
            kp = sanitize_text(raw_kp, 100, single_line=True)
            if not kp:
                continue
            item = kp_data.setdefault(kp, _new_kp())
            item["error_count"] += 1
            if _ts(submission.created_at) > _ts(item["last_wrong_at"]):
                item["last_wrong_at"] = submission.created_at
            item["examples"][("coding", submission.problem_id)] = {
                "source": "coding",
                "question_id": submission.problem_id,
                "submission_id": submission.id,
                "type": "coding",
                "stem": sanitize_text(f"编程题：{problem.title}", STEM_MAX),
                "your_answer": sanitized["your_answer"],
                "correct_answer": sanitized["correct_answer"],
                "explanation": sanitized["explanation"],
                "hint": sanitize_text(f"提交 #{submission.id}；{sanitized['hint']}", 200),
                "wrong_count": coding_fail_counts[submission.problem_id],
                "last_wrong_at": ensure_aware(submission.created_at).isoformat(),
            }

    # 可选补充：最近答疑提问与资源收藏
    if options.include_chat:
        from app.models.entities import Conversation

        msg_stmt = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.user_id == uid, Message.role == "user")
        )
        if cutoff is not None:
            msg_stmt = msg_stmt.where(Message.created_at >= cutoff)
        messages = db.scalars(msg_stmt.order_by(Message.created_at.desc()).limit(20)).all()
        for message in messages:
            question = sanitize_text(message.content, 120, single_line=True)
            for kp, item in kp_data.items():
                if kp in question and question not in item["chat_questions"]:
                    item["chat_questions"].append(question)
                    if len(item["chat_questions"]) >= 2:
                        break
        for question in [sanitize_text(m.content, 120, single_line=True) for m in messages[:3]]:
            if question and not kp_data:
                kp_data["答疑高频问题"] = _new_kp()
                kp_data["答疑高频问题"]["chat_questions"].append(question)
                _touch(kp_data, "答疑高频问题", messages[0].created_at, "答疑提问")

    fav_tags: list[str] = []
    if options.include_favorites or options.include_chat:
        favorites = db.execute(
            select(ResourceFavorite, Resource)
            .join(Resource, ResourceFavorite.resource_id == Resource.id)
            .where(ResourceFavorite.user_id == uid)
        ).all()
        for favorite, resource in favorites:
            tags = [sanitize_text(tag, 20, single_line=True) for tag in (favorite.tags or [])]
            tags += [sanitize_text(tag, 20, single_line=True) for tag in (resource.tags or [])]
            for tag in tags:
                if tag and tag not in fav_tags:
                    fav_tags.append(tag)
                if tag:
                    for kp, item in kp_data.items():
                        if tag in kp and tag not in item["favorite_tags"]:
                            item["favorite_tags"].add(tag)

    # 分桶与配额（主槽位高频错题/薄弱 12 + 副槽位最近学习 8）
    candidates: list[tuple[str, dict, bool, bool, bool]] = []
    for name, item in kp_data.items():
        repeated_error = bool(
            options.include_wrong
            and (item["error_count"] >= 2 or item["wrong_question_count"] >= 2)
        )
        weak = bool(options.include_weak and item["is_weak"] and item["has_activity"])
        recent = bool(options.include_recent and item["has_activity"])
        if not (repeated_error or weak or recent):
            continue
        candidates.append((name, item, repeated_error, weak, recent))

    primary = [entry for entry in candidates if entry[2] or entry[3]]
    secondary = [entry for entry in candidates if not (entry[2] or entry[3]) and entry[4]]
    primary.sort(
        key=lambda entry: (
            -(entry[1]["error_count"] + entry[1]["wrong_question_count"]),
            entry[1]["score"] if entry[1]["score"] is not None else 999.0,
            -_ts(entry[1]["last_wrong_at"]),
            entry[0],
        )
    )
    secondary.sort(key=lambda entry: (-_ts(entry[1]["last_activity"]), entry[0]))
    selected_primary = primary[:PRIMARY_QUOTA]
    selected_secondary = secondary[:SECONDARY_QUOTA]
    selected = selected_primary + selected_secondary

    matched_count = len(candidates)
    selected_count = len(selected)
    truncated_count = max(0, matched_count - selected_count)

    all_examples = sum(len(item["examples"]) for _, item, _, _, _ in candidates)
    included_examples = 0
    knowledge_points: list[dict] = []

    for name, item, repeated_error, weak, _recent in selected:
        examples = sorted(
            item["examples"].values(),
            key=lambda ex: (-int(ex.get("wrong_count") or 1), -_ts_str(ex.get("last_wrong_at")), ex.get("source", ""), int(ex.get("question_id") or 0)),
        )[:MAX_EXAMPLES_PER_KP]
        included_examples += len(examples)
        category = "high_freq" if repeated_error else ("weak" if weak else "recent")
        desc = describe_knowledge_point(name, sorted(item["units"]), item["score"])
        summary = desc["summary"]
        review_item = desc["review_item"]
        if item["chat_questions"] and options.include_chat:
            summary += f" 近期答疑涉及：「{item['chat_questions'][0]}」。"
        if item["favorite_tags"] and options.include_favorites:
            review_item += f"（收藏标签：{'、'.join(sorted(item['favorite_tags'])[:3])}）"
        knowledge_points.append(
            {
                "name": name,
                "category": category,
                "score": item["score"],
                "is_weak": weak,
                "error_count": item["error_count"],
                "wrong_question_count": item["wrong_question_count"],
                "last_activity": ensure_aware(item["last_activity"]).isoformat()
                if item["last_activity"] is not None
                else "",
                "units": sorted(item["units"])[:6],
                "recent_activities": item["activities"],
                "summary": summary,
                "review_item": review_item,
                "pitfalls": desc["pitfalls"],
                "wrong_examples": examples,
                "chat_questions": item["chat_questions"] if options.include_chat else [],
                "favorite_tags": sorted(item["favorite_tags"]) if options.include_favorites else [],
            }
        )

    summary_counts = {
        "matched_knowledge_points": matched_count,
        "selected_knowledge_points": selected_count,
        "truncated_knowledge_points": truncated_count,
        "matched_wrong_questions": all_examples,
        "selected_wrong_examples": included_examples,
        "truncated_wrong_questions": max(0, all_examples - included_examples),
        "matched_high_freq_weak": len(primary),
        "matched_recent": len(secondary),
        "weak_count": sum(1 for kp in knowledge_points if kp["is_weak"]),
        "high_freq_count": sum(1 for kp in knowledge_points if kp["category"] == "high_freq"),
    }

    return {
        "window_days": window_days,
        "window_label": _WINDOW_LABELS.get(window_days, f"近 {window_days} 天"),
        "generated_at": utcnow().isoformat(),
        "display_name": display_name,
        "goal_title": active_goal.title if active_goal is not None else "",
        "summary": summary_counts,
        "favorite_tags": fav_tags[:8] if options.include_favorites else [],
        "knowledge_points": knowledge_points,
    }


def _ts_str(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return 0.0


def _parse_draft(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("AI 返回不是 JSON 对象")
    return data


def _repair_draft(raw: dict, note_data: dict) -> tuple[dict, int, bool, str]:
    """字段级修复；必填段失效超过 30% 时返回整单降级标记。"""
    try:
        StudyNoteDraft.model_validate(raw)
    except ValidationError as exc:
        return {}, 0, True, f"AI 草稿结构校验失败：{exc.errors()[0]['msg'] if exc.errors() else 'invalid'}"

    base = build_note_payload(note_data)
    collected = {
        str(item.get("name")): item
        for item in (note_data.get("knowledge_points") or [])
        if isinstance(item, dict) and item.get("name")
    }
    raw_sections = [s for s in (raw.get("sections") or []) if isinstance(s, dict)]
    required_total = 4 + 3 * len(raw_sections)
    invalid = 0
    for key in ("title", "overview", "sections", "review_checklist"):
        value = raw.get(key)
        if value is None or value == "" or value == []:
            invalid += 1
    for section in raw_sections:
        if not str(section.get("knowledge_point") or "").strip():
            invalid += 1
        if not str(section.get("summary") or "").strip():
            invalid += 1
        if not str(section.get("review_item") or "").strip():
            invalid += 1
    if required_total > 0 and invalid / required_total > MAX_DEGRADE_RATIO:
        return {}, 0, True, f"AI 草稿必填段失效 {invalid}/{required_total}（超过 30%）"

    repairs = 0
    fixed_sections: list[dict] = []
    seen: set[str] = set()
    for section in raw_sections:
        name = sanitize_text(section.get("knowledge_point"), 100, single_line=True)
        source = collected.get(name)
        if not name or source is None or name in seen:
            if name:
                repairs += 1
            continue
        seen.add(name)
        summary = sanitize_text(section.get("summary"), SUMMARY_MAX)
        if not summary:
            summary = sanitize_text(source["summary"], SUMMARY_MAX)
            repairs += 1
        summary, changed = _fix_delimiters(summary)
        repairs += int(changed)

        review_item = sanitize_text(section.get("review_item"), SUMMARY_MAX)
        if not review_item:
            review_item = sanitize_text(source["review_item"], SUMMARY_MAX)
            repairs += 1
        review_item, changed = _fix_delimiters(review_item)
        repairs += int(changed)

        pitfalls = [sanitize_text(p, 160, single_line=True) for p in (section.get("pitfalls") or [])]
        pitfalls = [p for p in pitfalls if p][:3]
        if not pitfalls:
            pitfalls = [str(p) for p in source["pitfalls"]]
            repairs += 1

        raw_examples = section.get("wrong_examples") or []
        examples = source["wrong_examples"]
        if len(raw_examples) != len(examples) or any(
            str(ex.get("explanation") or "").strip() == "" for ex in raw_examples if isinstance(ex, dict)
        ):
            repairs += 1
        # 事实以数据库采集为准，防止模型改写题干或编造解析
        clean_examples: list[dict] = []
        for ex in examples:
            explanation = sanitize_text(ex.get("explanation"), EXPLANATION_MAX)
            if not explanation:
                explanation = "（暂无数据库原解析，请对照参考答案复盘）"
                repairs += 1
            explanation, changed = _fix_delimiters(explanation)
            repairs += int(changed)
            clean_examples.append(
                {
                    "source": sanitize_text(ex.get("source"), 20, single_line=True) or "exercise",
                    "question_id": int(ex.get("question_id") or 0),
                    "submission_id": ex.get("submission_id"),
                    "type": sanitize_text(ex.get("type"), 20, single_line=True),
                    "stem": sanitize_text(ex.get("stem"), STEM_MAX),
                    "your_answer": _truncate_total(
                        sanitize_text(ex.get("your_answer"), OUTPUT_MAX, single_line=True), OUTPUT_MAX
                    ),
                    "correct_answer": sanitize_text(ex.get("correct_answer"), CORRECT_MAX, single_line=True),
                    "explanation": explanation,
                    "hint": sanitize_text(ex.get("hint"), 200, single_line=True),
                    "wrong_count": int(ex.get("wrong_count") or 1),
                    "last_wrong_at": str(ex.get("last_wrong_at") or ""),
                }
            )

        fixed_sections.append(
            {
                "knowledge_point": name,
                "category": str(source["category"]),
                "score": source["score"],
                "is_weak": bool(source["is_weak"]),
                "error_count": int(source["error_count"]),
                "wrong_question_count": int(source["wrong_question_count"]),
                "units": [str(u) for u in source["units"]],
                "summary": summary,
                "review_item": review_item,
                "pitfalls": pitfalls,
                "wrong_examples": clean_examples,
            }
        )

    # 补齐 AI 漏掉知识点，保持配额与顺序一致
    for source in note_data.get("knowledge_points") or []:
        name = str(source.get("name") or "")
        if name and name not in seen:
            repairs += 1
            rebuilt = build_note_payload({"knowledge_points": [source], "window_label": note_data.get("window_label", "")})
            if rebuilt["sections"]:
                fixed_sections.append(rebuilt["sections"][0])
                seen.add(name)

    title = sanitize_text(raw.get("title"), 200, single_line=True)
    if not title:
        title = str(base["title"])
        repairs += 1
    overview = sanitize_text(raw.get("overview"), OVERVIEW_MAX)
    if not overview:
        overview = str(base["overview"])
        repairs += 1
    overview, changed = _fix_delimiters(overview)
    repairs += int(changed)

    checklist = [
        sanitize_text(item, SUMMARY_MAX)
        for item in (raw.get("review_checklist") or [])
        if isinstance(item, str) and str(item).strip()
    ]
    expected_checklist = [
        f"- [ ] **{s['knowledge_point']}**{' `薄弱`' if s['is_weak'] else ''}：{s['review_item']}"
        for s in fixed_sections
    ]
    if not checklist or any(
        s["is_weak"] and s["knowledge_point"] not in " ".join(checklist) for s in fixed_sections
    ):
        checklist = expected_checklist
        repairs += 1

    highlights = [
        sanitize_text(item, 200, single_line=True)
        for item in (raw.get("highlights") or [])
        if isinstance(item, str) and str(item).strip()
    ][:5]
    if not highlights:
        highlights = [str(item) for item in base["highlights"]]

    return {
        "title": title,
        "overview": overview,
        "sections": fixed_sections,
        "review_checklist": checklist[:25],
        "highlights": highlights,
    }, repairs, False, ""


def render_markdown(draft: dict, note_data: dict, stats: dict) -> str:
    """由已校验草稿渲染最终可离线阅读的 Markdown 笔记。"""
    window_label = str(note_data.get("window_label") or "近 7 天")
    summary = stats.get("summary") or {}
    model = str(stats.get("model") or "mock-tutor")
    generated_at = str(stats.get("generated_at") or note_data.get("generated_at") or "")
    lines = [
        f"# {draft.get('title') or '学习笔记'}",
        "",
        f"> 时间窗口：{window_label} ｜ 生成时间：{generated_at} ｜ 模型：{model}",
        f"> 共命中 {summary.get('matched_knowledge_points', 0)} 个知识点，"
        f"收录 {summary.get('selected_knowledge_points', 0)} 个，"
        f"已截断 {summary.get('truncated_knowledge_points', 0)} 个；"
        f"错题命中 {summary.get('matched_wrong_questions', 0)} 条，"
        f"收录 {summary.get('selected_wrong_examples', 0)} 条，"
        f"已截断 {summary.get('truncated_wrong_questions', 0)} 条。",
    ]
    if stats.get("is_degraded"):
        lines.append(f"> ⚠️ 本次为本地模板降级生成：{stats.get('degraded_reason') or 'AI 暂不可用'}")
    if int(stats.get("repair_count") or 0) > 0:
        lines.append(f"> 字段级自动修复：{stats['repair_count']} 处（已回填原解析或清洗格式）")
    lines.extend(["", "## 一、学习概览", "", str(draft.get("overview") or ""), ""])
    highlights = [str(item) for item in (draft.get("highlights") or []) if str(item).strip()]
    if highlights:
        lines.append("**本次重点**")
        for item in highlights[:5]:
            lines.append(f"- {item}")
        lines.append("")

    sections = [s for s in (draft.get("sections") or []) if isinstance(s, dict)]
    error_sections = [s for s in sections if s.get("category") in ("high_freq", "weak")]
    recent_sections = [s for s in sections if s.get("category") not in ("high_freq", "weak")]

    lines.extend(["## 二、高频易错复盘", ""])
    if not error_sections:
        lines.extend(["> 本窗口暂无多次错误或薄弱知识点，继续保持练习节奏。", ""])
    for index, section in enumerate(error_sections, start=1):
        tags = ["高频易错" if section.get("category") == "high_freq" else "薄弱巩固"]
        if section.get("is_weak"):
            tags.append("薄弱")
        tag_text = " ".join(f"`{tag}`" for tag in tags)
        score_text = f"{section['score']:.0f} 分" if section.get("score") is not None else "暂无记录"
        lines.extend(
            [
                f"### {index}. {section.get('knowledge_point', '')} {tag_text}",
                "",
                f"- 掌握度：{score_text} ｜ 错误次数：{section.get('error_count', 0)}"
                f" ｜ 错题数：{section.get('wrong_question_count', 0)}"
                f" ｜ 关联单元：{'、'.join(section.get('units') or []) or '未关联单元'}",
                f"- 知识点要点：{section.get('summary', '')}",
                "",
            ]
        )
        examples = [ex for ex in (section.get("wrong_examples") or []) if isinstance(ex, dict)]
        if not examples:
            lines.extend(["> 暂无代表性错题，建议完成 2 道基础练习以检验掌握情况。", ""])
            continue
        for ex_index, ex in enumerate(examples, start=1):
            ref = f" ｜ 提交引用 #{ex['submission_id']}" if ex.get("submission_id") else ""
            lines.extend(
                [
                    f"**错题 {ex_index}**（{ex.get('type', '练习')}｜错误 {ex.get('wrong_count', 1)} 次{ref}）",
                    "",
                    f"- 题干：{ex.get('stem', '')}",
                    f"- 你的错误答案：{ex.get('your_answer', '')}",
                    f"- 正确答案：{ex.get('correct_answer', '')}",
                    f"- 解析：{ex.get('explanation', '')}",
                    f"- 错因提示：{ex.get('hint', '')}",
                    "",
                ]
            )
        pitfalls = [str(item) for item in (section.get("pitfalls") or []) if str(item).strip()]
        if pitfalls:
            lines.append("**常见误区**：" + "；".join(pitfalls[:3]))
            lines.append("")

    lines.extend(["## 三、最近学习知识点", ""])
    if not recent_sections:
        lines.extend(["> 本窗口的知识点已全部归入上方高频易错或薄弱复盘。", ""])
    for index, section in enumerate(recent_sections, start=1):
        tag = "`薄弱`" if section.get("is_weak") else "`最近学习`"
        score_text = f"{section['score']:.0f} 分" if section.get("score") is not None else "暂无记录"
        lines.extend(
            [
                f"### {index}. {section.get('knowledge_point', '')} {tag}",
                "",
                f"- 掌握度：{score_text} ｜ 关联单元：{'、'.join(section.get('units') or []) or '未关联单元'}",
                f"- 知识点要点：{section.get('summary', '')}",
                f"- 复习建议：{section.get('review_item', '')}",
                "",
            ]
        )

    lines.extend(["## 四、薄弱与复习清单", ""])
    checklist = [
        str(item) for item in (draft.get("review_checklist") or []) if str(item).strip()
    ]
    if not checklist and sections:
        checklist = [
            f"- [ ] **{s.get('knowledge_point', '')}**{' `薄弱`' if s.get('is_weak') else ''}：{s.get('review_item', '')}"
            for s in sections
        ]
    if checklist:
        lines.extend(checklist)
    else:
        lines.append("- [ ] 暂无学习记录，先完成当前路径中的一个单元并做 1 道练习。")
    lines.extend(
        [
            "",
            "---",
            f"统计口径：{STATS_VERSION} ｜ 提示词：{NOTE_PROMPT_VERSION} ｜ "
            f"说明：失败提交仅保留可见用例断言摘要与提交 ID，隐藏用例与完整代码未写入笔记。",
            "",
        ]
    )
    return "\n".join(lines)


def _stats_snapshot(
    note_data: dict,
    *,
    options: NoteOptions,
    opt_hash: str,
    watermark_hash: str,
    watermark: dict,
    repair_count: int,
    degraded: bool,
    degraded_reason: str,
    model: str,
) -> dict:
    summary = dict(note_data["summary"])
    return {
        "stats_version": STATS_VERSION,
        "prompt_version": NOTE_PROMPT_VERSION,
        "window_days": note_data["window_days"],
        "window_label": note_data["window_label"],
        "generated_at": note_data["generated_at"],
        "display_name": note_data["display_name"],
        "goal_title": note_data["goal_title"],
        "options": options.model_dump(),
        "options_hash": opt_hash,
        "watermark": watermark,
        "watermark_hash": watermark_hash,
        "summary": summary,
        **summary,
        "repair_count": repair_count,
        "is_degraded": degraded,
        "degraded_reason": degraded_reason,
        "model": model,
        "knowledge_points": [
            {
                "name": kp["name"],
                "category": kp["category"],
                "score": kp["score"],
                "is_weak": kp["is_weak"],
                "error_count": kp["error_count"],
                "wrong_question_count": kp["wrong_question_count"],
                "wrong_examples_count": len(kp["wrong_examples"]),
            }
            for kp in note_data["knowledge_points"]
        ],
    }


def _note_out(
    note: StudyNote, *, is_reused: bool = False, reused_from: dict | None = None
) -> NoteOut:
    return NoteOut(
        id=note.id,
        window_days=note.window_days,
        options=dict(note.options or {}),
        title=note.title,
        markdown=note.markdown,
        sections=[dict(item) for item in (note.sections or []) if isinstance(item, dict)],
        stats=dict(note.stats or {}),
        is_degraded=bool(note.is_degraded),
        degraded_reason=note.degraded_reason or "",
        model=note.model,
        prompt_version=note.prompt_version,
        is_reused=is_reused,
        reused_from=reused_from,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def generate_note(
    db: Session,
    user: User,
    window_days: int = 7,
    options: NoteOptions | None = None,
    refresh: bool = False,
) -> NoteOut:
    """生成（或按水位线复用）学习笔记；同步硬超时或 AI 异常降级落库。"""
    opts = options or NoteOptions()
    opt_hash = options_hash(opts)
    watermark_hash, watermark = compute_watermark(db, user, window_days, opts)

    existing = db.scalar(
        select(StudyNote)
        .where(
            StudyNote.user_id == user.id,
            StudyNote.window_days == window_days,
            StudyNote.options_hash == opt_hash,
            StudyNote.watermark_hash == watermark_hash,
            StudyNote.is_degraded.is_(False),
        )
        .order_by(StudyNote.created_at.desc(), StudyNote.id.desc())
        .limit(1)
    )
    if existing is not None and not refresh:
        return _note_out(
            existing,
            is_reused=True,
            reused_from={"id": existing.id, "created_at": existing.created_at.isoformat()},
        )

    note_data = collect_note_data(db, user, window_days, opts)
    messages = build_note_messages(note_data)
    provider = get_ai_provider()
    model_name = provider.model or settings.ai_model or "mock-tutor"
    started = time.perf_counter()
    prompt_text = "\n".join(message.content for message in messages)

    raw_text = ""
    ai_error = ""
    log_status = "ok"
    degraded = False
    degraded_reason = ""
    repair_count = 0
    timeout_seconds = float(settings.note_ai_timeout_seconds or 8.0)

    def _call_provider() -> str:
        return provider.complete(
            ChatRequest(
                messages=messages,
                scene="study_note",
                answer_mode="direct",
                stream=False,
                context={"note_data": note_data, "stats": note_data["summary"]},
            )
        )

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(_call_provider)
            try:
                raw_text = future.result(timeout=timeout_seconds)
            except FutureTimeout as exc:
                raise TimeoutError(f"生成超时（{int(timeout_seconds)}s），已使用本地模板") from exc
        raw = _parse_draft(raw_text)
        draft, repair_count, degraded, degraded_reason = _repair_draft(raw, note_data)
        if degraded:
            log_status = "error"
            ai_error = degraded_reason
    except (AIError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        ai_error = str(exc)
        log_status = "error"
    except TimeoutError as exc:
        ai_error = str(exc)
        log_status = "error"
    except Exception as exc:  # noqa: BLE001 所有 Provider 异常统一降级
        ai_error = str(exc)
        log_status = "error"

    if ai_error or degraded:
        degraded = True
        degraded_reason = degraded_reason or (
            f"生成超时（{int(timeout_seconds)}s），已使用本地模板"
            if "生成超时" in ai_error
            else f"AI 生成暂不可用，已使用本地模板：{ai_error}"
        )
        draft = build_note_payload(note_data)
        markdown = render_markdown(
            draft,
            note_data,
            {
                "generated_at": note_data["generated_at"],
                "model": model_name,
                "is_degraded": True,
                "degraded_reason": degraded_reason,
                "repair_count": repair_count,
                "summary": note_data["summary"],
            },
        )
    else:
        markdown = render_markdown(
            draft,
            note_data,
            {
                "generated_at": note_data["generated_at"],
                "model": model_name,
                "is_degraded": False,
                "degraded_reason": "",
                "repair_count": repair_count,
                "summary": note_data["summary"],
            },
        )

    latency_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        AICallLog(
            user_id=user.id,
            scene="study_note",
            model=model_name,
            prompt_tokens=estimate_tokens(prompt_text),
            completion_tokens=estimate_tokens(markdown),
            latency_ms=latency_ms,
            status=log_status,
        )
    )

    stats = _stats_snapshot(
        note_data,
        options=opts,
        opt_hash=opt_hash,
        watermark_hash=watermark_hash,
        watermark=watermark,
        repair_count=repair_count,
        degraded=degraded,
        degraded_reason=degraded_reason,
        model=model_name,
    )
    now = utcnow()
    target = None
    if refresh:
        target = db.scalar(
            select(StudyNote)
            .where(
                StudyNote.user_id == user.id,
                StudyNote.window_days == window_days,
                StudyNote.options_hash == opt_hash,
                StudyNote.watermark_hash == watermark_hash,
            )
            .order_by(StudyNote.created_at.desc(), StudyNote.id.desc())
            .limit(1)
        )
    if target is None:
        target = StudyNote(user_id=user.id, created_at=now)
        db.add(target)
    target.window_days = window_days
    target.options = opts.model_dump()
    target.options_hash = opt_hash
    target.watermark_hash = watermark_hash
    target.title = str(draft.get("title") or note_data["window_label"] + "学习笔记")
    target.markdown = markdown
    target.sections = [dict(item) for item in (draft.get("sections") or []) if isinstance(item, dict)]
    target.stats = stats
    target.is_degraded = degraded
    target.degraded_reason = degraded_reason
    target.model = model_name
    target.prompt_version = NOTE_PROMPT_VERSION
    target.updated_at = now
    db.commit()
    db.refresh(target)
    return _note_out(target)


def list_notes(db: Session, user: User) -> list[NoteListItem]:
    rows = db.scalars(
        select(StudyNote)
        .where(StudyNote.user_id == user.id)
        .order_by(StudyNote.created_at.desc(), StudyNote.id.desc())
        .limit(50)
    ).all()
    return [
        NoteListItem(
            id=row.id,
            window_days=row.window_days,
            title=row.title,
            model=row.model,
            is_degraded=bool(row.is_degraded),
            degraded_reason=row.degraded_reason or "",
            stats=dict(row.stats or {}),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


def _get_owned_note(db: Session, user_id: int, note_id: int) -> StudyNote:
    note = db.get(StudyNote, note_id)
    if note is None or note.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习笔记不存在")
    return note


def get_note(db: Session, user: User, note_id: int) -> NoteOut:
    return _note_out(_get_owned_note(db, user.id, note_id))


def delete_note(db: Session, user: User, note_id: int) -> None:
    note = _get_owned_note(db, user.id, note_id)
    db.delete(note)
    db.commit()


def _export_response(note: StudyNote, fmt: str) -> tuple[bytes, str, dict[str, str]]:
    window = f"{note.window_days}d" if note.window_days else "all"
    date_str = ensure_aware(note.created_at).date().isoformat()
    ext = "md" if fmt == "md" else "json"
    filename = f"学习笔记-{window}-{date_str}-{note.id}.{ext}"
    ascii_name = f"study-note-{window}-{date_str}-{note.id}.{ext}"
    headers = {
        "Content-Disposition": (
            f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'
        )
    }
    if fmt == "md":
        return note.markdown.encode("utf-8"), "text/markdown; charset=utf-8", headers
    payload = _note_out(note).model_dump(mode="json")
    return (
        json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        "application/json; charset=utf-8",
        headers,
    )


def export_note(db: Session, user: User, note_id: int, fmt: str = "md") -> tuple[bytes, str, dict[str, str]]:
    return _export_response(_get_owned_note(db, user.id, note_id), fmt)


def export_latest_note(db: Session, user: User, fmt: str = "md") -> tuple[bytes, str, dict[str, str]]:
    note = db.scalar(
        select(StudyNote)
        .where(StudyNote.user_id == user.id)
        .order_by(StudyNote.created_at.desc(), StudyNote.id.desc())
        .limit(1)
    )
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="暂无可导出的学习笔记")
    return _export_response(note, fmt)
