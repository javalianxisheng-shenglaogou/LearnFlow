"""账号与数据服务：修改密码、导出全部学习数据、注销账号并级联删除关联数据。"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.models.entities import (
    AICallLog,
    CodeReview,
    CodeSubmission,
    CodingProblem,
    Conversation,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    LearningReport,
    Message,
    PathStage,
    PathUnit,
    Resource,
    ResourceFavorite,
    ResourceRecommendation,
    StudyNote,
    StudyTimer,
    User,
    UserProfile,
    WrongQuestion,
)
from app.schemas.profile import ProfileOut
from app.services.path_service import utcnow


def _iso(value: date | datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def change_password(db: Session, user: User, old_password: str, new_password: str) -> dict:
    """修改密码：校验当前密码，拒绝与旧密码相同的新密码。"""
    if not verify_password(old_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码不正确"
        )
    if verify_password(new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="新密码不能与当前密码相同"
        )
    user.password_hash = hash_password(new_password)
    user.updated_at = utcnow()
    db.commit()
    return {"detail": "密码已修改"}


def _path_dict(path: LearningPath) -> dict:
    stages = []
    for stage in sorted(path.stages, key=lambda item: (item.order_no, item.id or 0)):
        units = []
        for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
            units.append(
                {
                    "id": unit.id,
                    "order_no": unit.order_no,
                    "title": unit.title,
                    "objectives": list(unit.objectives or []),
                    "knowledge_points": list(unit.knowledge_points or []),
                    "estimated_minutes": unit.estimated_minutes,
                    "status": unit.status,
                    "started_at": _iso(unit.started_at),
                    "completed_at": _iso(unit.completed_at),
                }
            )
        stages.append(
            {
                "id": stage.id,
                "order_no": stage.order_no,
                "title": stage.title,
                "objective": stage.objective or "",
                "acceptance_criteria": stage.acceptance_criteria or "",
                "estimated_minutes": stage.estimated_minutes,
                "units": units,
            }
        )
    return {
        "id": path.id,
        "goal_id": path.goal_id,
        "version": path.version,
        "summary": path.summary or "",
        "status": path.status,
        "source": path.source,
        "created_at": _iso(path.created_at),
        "updated_at": _iso(path.updated_at),
        "stages": stages,
    }


def export_data(db: Session, user: User) -> dict:
    """导出当前账号的全部学习数据（不包含密码哈希等敏感字段）。"""
    uid = user.id
    profile = db.get(UserProfile, uid)

    goals = [
        {
            "id": goal.id,
            "title": goal.title,
            "description": goal.description or "",
            "target_date": _iso(goal.target_date),
            "status": goal.status,
            "created_at": _iso(goal.created_at),
            "updated_at": _iso(goal.updated_at),
        }
        for goal in db.scalars(
            select(LearningGoal).where(LearningGoal.user_id == uid).order_by(LearningGoal.id)
        ).all()
    ]

    paths = [
        _path_dict(path)
        for path in db.scalars(
            select(LearningPath).where(LearningPath.user_id == uid).order_by(LearningPath.id)
        ).all()
    ]

    mastery = [
        {
            "knowledge_point": row.knowledge_point,
            "exercise_score": row.exercise_score,
            "coding_score": row.coding_score,
            "task_score": row.task_score,
            "score": row.score,
            "updated_at": _iso(row.updated_at),
        }
        for row in db.scalars(
            select(KnowledgeMastery)
            .where(KnowledgeMastery.user_id == uid)
            .order_by(KnowledgeMastery.id)
        ).all()
    ]

    events = [
        {
            "event_type": row.event_type,
            "payload": row.payload or {},
            "created_at": _iso(row.created_at),
        }
        for row in db.scalars(
            select(LearningEvent).where(LearningEvent.user_id == uid).order_by(LearningEvent.id)
        ).all()
    ]

    exercises = [
        {
            "id": row.id,
            "unit_id": row.unit_id,
            "type": row.type,
            "stem": row.stem,
            "options": row.options or [],
            "answer": row.answer or "",
            "answer_aliases": row.answer_aliases or [],
            "rubric": row.rubric or [],
            "explanation": row.explanation or "",
            "knowledge_points": row.knowledge_points or [],
            "difficulty": row.difficulty,
            "source": row.source,
            "created_at": _iso(row.created_at),
        }
        for row in db.scalars(
            select(Exercise).where(Exercise.user_id == uid).order_by(Exercise.id)
        ).all()
    ]
    exercise_attempts = [
        {
            "id": row.id,
            "exercise_id": row.exercise_id,
            "answer": row.answer or "",
            "score": row.score,
            "is_correct": row.is_correct,
            "feedback": row.feedback or {},
            "graded_by": row.graded_by,
            "appealed": row.appealed,
            "appeal_reason": row.appeal_reason or "",
            "created_at": _iso(row.created_at),
        }
        for row in db.scalars(
            select(ExerciseAttempt)
            .where(ExerciseAttempt.user_id == uid)
            .order_by(ExerciseAttempt.id)
        ).all()
    ]
    wrong_questions = [
        {
            "id": row.id,
            "exercise_id": row.exercise_id,
            "review_count": row.review_count,
            "wrong_count": row.wrong_count,
            "mastered": row.mastered,
            "next_review_at": _iso(row.next_review_at),
            "last_wrong_at": _iso(row.last_wrong_at),
            "created_at": _iso(row.created_at),
        }
        for row in db.scalars(
            select(WrongQuestion).where(WrongQuestion.user_id == uid).order_by(WrongQuestion.id)
        ).all()
    ]

    conversations = []
    message_total = 0
    for conversation in db.scalars(
        select(Conversation).where(Conversation.user_id == uid).order_by(Conversation.id)
    ).all():
        messages = [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "citations": message.citations or [],
                "model": message.model,
                "token_usage": message.token_usage or {},
                "suggestions": message.suggestions or [],
                "created_at": _iso(message.created_at),
            }
            for message in db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.id)
            ).all()
        ]
        message_total += len(messages)
        conversations.append(
            {
                "id": conversation.id,
                "title": conversation.title,
                "context_unit_id": conversation.context_unit_id,
                "created_at": _iso(conversation.created_at),
                "updated_at": _iso(conversation.updated_at),
                "messages": messages,
            }
        )

    favorites = [
        {
            "resource_id": favorite.resource_id,
            "title": resource.title,
            "url": resource.url,
            "source_type": "ai" if resource.source_type == "ai_explain" else resource.source_type,
            "tags": favorite.tags or [],
            "resource_tags": resource.tags or [],
            "note": favorite.note or "",
            "created_at": _iso(favorite.created_at),
        }
        for favorite, resource in db.execute(
            select(ResourceFavorite, Resource)
            .join(Resource, ResourceFavorite.resource_id == Resource.id)
            .where(ResourceFavorite.user_id == uid)
            .order_by(ResourceFavorite.id)
        ).all()
    ]

    resource_feedback = [
        {
            "recommendation_id": rec.id,
            "resource_id": rec.resource_id,
            "unit_id": rec.unit_id,
            "title": resource.title,
            "feedback": rec.feedback or "",
            "reason": rec.reason or "",
            "score": rec.score,
            "created_at": _iso(rec.created_at),
        }
        for rec, resource in db.execute(
            select(ResourceRecommendation, Resource)
            .join(Resource, ResourceRecommendation.resource_id == Resource.id)
            .where(
                ResourceRecommendation.user_id == uid,
                ResourceRecommendation.feedback != "",
            )
            .order_by(ResourceRecommendation.id)
        ).all()
    ]

    coding_problems = [
        {
            "id": problem.id,
            "unit_id": problem.unit_id,
            "title": problem.title,
            "statement": problem.statement,
            "examples": problem.examples or [],
            "constraints": problem.constraints or [],
            "template_code": problem.template_code or "",
            "language": problem.language,
            "difficulty": problem.difficulty,
            "knowledge_points": problem.knowledge_points or [],
            "source": problem.source,
            "created_at": _iso(problem.created_at),
        }
        for problem in db.scalars(
            select(CodingProblem).where(CodingProblem.user_id == uid).order_by(CodingProblem.id)
        ).all()
    ]
    coding_submissions = []
    for submission in db.scalars(
        select(CodeSubmission)
        .where(CodeSubmission.user_id == uid)
        .order_by(CodeSubmission.id)
    ).all():
        review = db.scalar(
            select(CodeReview).where(CodeReview.submission_id == submission.id)
        )
        coding_submissions.append(
            {
                "id": submission.id,
                "problem_id": submission.problem_id,
                "code": submission.code,
                "language": submission.language,
                "kind": submission.kind,
                "status": submission.status,
                "passed_count": submission.passed_count,
                "total_count": submission.total_count,
                "runtime_ms": submission.runtime_ms,
                "result": submission.result or {},
                "created_at": _iso(submission.created_at),
                "review": (
                    {
                        "overall_score": review.overall_score,
                        "summary": review.summary,
                        "dimensions": review.dimensions or [],
                        "issues": review.issues or [],
                        "improved_code": review.improved_code or "",
                        "model": review.model,
                        "created_at": _iso(review.created_at),
                    }
                    if review is not None
                    else None
                ),
            }
        )

    reports = [
        {
            "id": report.id,
            "period_type": report.period_type,
            "period_start": _iso(report.period_start),
            "period_end": _iso(report.period_end),
            "title": report.title,
            "summary": report.summary,
            "highlights": report.highlights or [],
            "suggestions": report.suggestions or [],
            "stats": report.stats or {},
            "model": report.model,
            "created_at": _iso(report.created_at),
            "updated_at": _iso(report.updated_at),
        }
        for report in db.scalars(
            select(LearningReport)
            .where(LearningReport.user_id == uid)
            .order_by(LearningReport.id)
        ).all()
    ]

    study_timers = [
        {
            "id": timer.id,
            "unit_id": timer.unit_id,
            "status": timer.status,
            "source": timer.source,
            "started_at": _iso(timer.started_at),
            "ended_at": _iso(timer.ended_at),
            "accumulated_seconds": timer.accumulated_seconds,
            "duration_seconds": timer.duration_seconds,
            "note": timer.note or "",
            "created_at": _iso(timer.created_at),
        }
        for timer in db.scalars(
            select(StudyTimer).where(StudyTimer.user_id == uid).order_by(StudyTimer.id)
        ).all()
    ]

    study_notes = [
        {
            "id": note.id,
            "window_days": note.window_days,
            "title": note.title,
            "markdown": note.markdown,
            "sections": note.sections or [],
            "stats": note.stats or {},
            "is_degraded": note.is_degraded,
            "degraded_reason": note.degraded_reason or "",
            "model": note.model,
            "prompt_version": note.prompt_version,
            "created_at": _iso(note.created_at),
            "updated_at": _iso(note.updated_at),
        }
        for note in db.scalars(
            select(StudyNote).where(StudyNote.user_id == uid).order_by(StudyNote.id)
        ).all()
    ]

    return {
        "exported_at": utcnow().isoformat(),
        "app": {"name": settings.app_name, "version": settings.app_version},
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "created_at": _iso(user.created_at),
        },
        "profile": (
            ProfileOut.model_validate(profile).model_dump(mode="json")
            if profile is not None
            else None
        ),
        "goals": goals,
        "paths": paths,
        "mastery": mastery,
        "events": events,
        "exercises": {"items": exercises, "attempts": exercise_attempts},
        "wrong_questions": wrong_questions,
        "conversations": conversations,
        "resource_favorites": favorites,
        "resource_feedback": resource_feedback,
        "coding": {"problems": coding_problems, "submissions": coding_submissions},
        "reports": reports,
        "study_timers": study_timers,
        "study_notes": study_notes,
        "stats": {
            "goals": len(goals),
            "paths": len(paths),
            "units": sum(len(stage["units"]) for path in paths for stage in path["stages"]),
            "mastery": len(mastery),
            "events": len(events),
            "exercises": len(exercises),
            "exercise_attempts": len(exercise_attempts),
            "wrong_questions": len(wrong_questions),
            "conversations": len(conversations),
            "messages": message_total,
            "resource_favorites": len(favorites),
            "resource_feedback": len(resource_feedback),
            "coding_problems": len(coding_problems),
            "coding_submissions": len(coding_submissions),
            "reports": len(reports),
            "study_timers": len(study_timers),
            "study_notes": len(study_notes),
        },
    }


def delete_account(db: Session, user: User, password: str) -> dict:
    """注销账号：校验密码后按依赖顺序删除该用户的全部关联数据。"""
    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="密码不正确，无法注销账号"
        )
    uid = user.id
    path_ids = select(LearningPath.id).where(LearningPath.user_id == uid)
    conversation_ids = select(Conversation.id).where(Conversation.user_id == uid)

    # 先删子表，再删主表，避免外键约束冲突
    db.execute(delete(CodeReview).where(CodeReview.user_id == uid))
    db.execute(delete(CodeSubmission).where(CodeSubmission.user_id == uid))
    db.execute(delete(CodingProblem).where(CodingProblem.user_id == uid))
    db.execute(delete(ResourceFavorite).where(ResourceFavorite.user_id == uid))
    db.execute(delete(ResourceRecommendation).where(ResourceRecommendation.user_id == uid))
    db.execute(delete(WrongQuestion).where(WrongQuestion.user_id == uid))
    db.execute(delete(ExerciseAttempt).where(ExerciseAttempt.user_id == uid))
    db.execute(delete(Exercise).where(Exercise.user_id == uid))
    db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
    db.execute(delete(Conversation).where(Conversation.user_id == uid))
    db.execute(delete(StudyTimer).where(StudyTimer.user_id == uid))
    db.execute(delete(StudyNote).where(StudyNote.user_id == uid))
    db.execute(delete(LearningReport).where(LearningReport.user_id == uid))
    db.execute(delete(KnowledgeMastery).where(KnowledgeMastery.user_id == uid))
    db.execute(delete(LearningEvent).where(LearningEvent.user_id == uid))
    db.execute(delete(PathUnit).where(PathUnit.path_id.in_(path_ids)))
    db.execute(delete(PathStage).where(PathStage.path_id.in_(path_ids)))
    db.execute(delete(LearningPath).where(LearningPath.user_id == uid))
    db.execute(delete(LearningGoal).where(LearningGoal.user_id == uid))
    db.execute(delete(UserProfile).where(UserProfile.user_id == uid))
    db.execute(delete(AICallLog).where(AICallLog.user_id == uid))
    db.execute(delete(User).where(User.id == uid))
    db.commit()
    return {"detail": "账号及关联数据已注销"}
