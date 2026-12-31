"""学习资源推荐服务：多来源（精选资源库 / 联网搜索 / AI 讲解）推荐、反馈与排序。"""
from __future__ import annotations

import time

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import (
    AIError,
    ChatRequest,
    build_explain_messages,
    estimate_tokens,
    get_ai_provider,
)
from app.core.config import settings
from app.models.entities import (
    AICallLog,
    KnowledgeMastery,
    LearningGoal,
    LearningPath,
    PathStage,
    PathUnit,
    Resource,
    ResourceFavorite,
    ResourceRecommendation,
    User,
    UserProfile,
)
from app.schemas.resource import (
    ALLOWED_SOURCES,
    ResourceFavoriteIn,
    ResourceFavoriteListOut,
    ResourceFavoriteOut,
    ResourceFeedbackOut,
    ResourceItemOut,
    ResourceMetaOut,
    ResourceMetaUnit,
    ResourceUnitOut,
    UnitResourcesOut,
)
from app.search.service import perform_search
from app.services.path_service import record_event, utcnow
from app.services.resource_library import (
    LEVEL_LABELS,
    build_fallback_explanation,
    match_curated,
)

CURATED_LIMIT = 4
SEARCH_TOP_K = 3
AI_DURATION_MINUTES = 8
AI_SUMMARY_MAX_CHARS = 4000

_FEEDBACK_RANK = {"useful": 0, "": 1, "too_easy": 2, "too_hard": 2, "useless": 3}
_SOURCE_RANK = {"curated": 0, "ai": 1, "search": 2}
_ADAPTIVE_DIFFICULTY_LABELS = {"beginner": "入门", "intermediate": "进阶", "advanced": "高阶"}


def _active_path(db: Session, user_id: int) -> LearningPath | None:
    active_goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )
    path: LearningPath | None = None
    if active_goal is not None:
        path = db.scalar(
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.goal_id == active_goal.id,
                LearningPath.status == "active",
            )
            .order_by(LearningPath.version.desc(), LearningPath.id.desc())
            .limit(1)
        )
    if path is None:
        path = db.scalar(
            select(LearningPath)
            .where(LearningPath.user_id == user_id, LearningPath.status == "active")
            .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
            .limit(1)
        )
    return path


def _ordered_units(db: Session, user_id: int) -> list[tuple[PathUnit, str]]:
    path = _active_path(db, user_id)
    if path is None:
        return []
    ordered: list[tuple[PathUnit, str]] = []
    for stage in sorted(path.stages, key=lambda item: (item.order_no, item.id or 0)):
        for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
            ordered.append((unit, stage.title))
    return ordered


def _current_unit(units: list[tuple[PathUnit, str]]) -> PathUnit | None:
    for unit, _ in units:
        if unit.status == "in_progress":
            return unit
    for unit, _ in units:
        if unit.status == "not_started":
            return unit
    return units[0][0] if units else None


def _unit_with_stage(db: Session, user_id: int, unit_id: int) -> tuple[PathUnit, str]:
    row = db.execute(
        select(PathUnit, PathStage.title)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .join(PathStage, PathUnit.stage_id == PathStage.id)
        .where(PathUnit.id == unit_id, LearningPath.user_id == user_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")
    return row[0], row[1]


def _profile_level(db: Session, user_id: int) -> str:
    profile = db.get(UserProfile, user_id)
    if profile is None or not profile.level:
        return "beginner"
    return profile.level


def _unit_out(unit: PathUnit, stage_title: str) -> ResourceUnitOut:
    return ResourceUnitOut(
        id=unit.id,
        title=unit.title,
        status=unit.status,
        stage_title=stage_title,
        knowledge_points=[str(kp) for kp in (unit.knowledge_points or [])],
        estimated_minutes=unit.estimated_minutes,
    )


def _unit_kps(unit: PathUnit) -> list[str]:
    kps = [str(kp).strip() for kp in (unit.knowledge_points or []) if str(kp).strip()]
    return kps or [unit.title]


def _get_or_create_resource(
    db: Session,
    *,
    source_type: str,
    title: str,
    url: str,
    summary: str,
    difficulty: str,
    duration_minutes: int,
    tags: list[str],
) -> Resource:
    existing: Resource | None = None
    if url:
        existing = db.scalar(select(Resource).where(Resource.url == url))
    else:
        existing = db.scalar(
            select(Resource).where(
                Resource.source_type == source_type, Resource.title == title[:200]
            )
        )
    if existing is not None:
        if source_type == "ai_explain":
            existing.summary = summary
            existing.difficulty = difficulty
            existing.duration_minutes = duration_minutes
            existing.tags = tags
        return existing

    resource = Resource(
        title=title[:200],
        url=url[:500],
        source_type=source_type,
        summary=summary,
        difficulty=difficulty,
        duration_minutes=duration_minutes,
        tags=tags,
    )
    db.add(resource)
    db.flush()
    return resource


def _upsert_recommendation(
    db: Session,
    *,
    user_id: int,
    unit_id: int,
    resource: Resource,
    reason: str,
    score: float,
) -> ResourceRecommendation:
    row = db.scalar(
        select(ResourceRecommendation).where(
            ResourceRecommendation.user_id == user_id,
            ResourceRecommendation.unit_id == unit_id,
            ResourceRecommendation.resource_id == resource.id,
        )
    )
    now = utcnow()
    if row is None:
        row = ResourceRecommendation(
            user_id=user_id,
            unit_id=unit_id,
            resource_id=resource.id,
            reason=reason,
            score=score,
            feedback="",
        )
        db.add(row)
        db.flush()
        return row
    row.reason = reason
    row.score = score
    row.updated_at = now
    return row


def _existing_recs(
    db: Session, user_id: int, unit_id: int, source_type: str
) -> list[ResourceRecommendation]:
    rows = db.execute(
        select(ResourceRecommendation)
        .join(Resource, ResourceRecommendation.resource_id == Resource.id)
        .where(
            ResourceRecommendation.user_id == user_id,
            ResourceRecommendation.unit_id == unit_id,
            Resource.source_type == source_type,
        )
    ).all()
    return [row[0] for row in rows]


def _generate_curated(db: Session, user_id: int, unit: PathUnit, level: str, refresh: bool) -> int:
    existing = _existing_recs(db, user_id, unit.id, "curated")
    if existing and not refresh:
        return 0
    matches = match_curated(
        unit.title,
        list(unit.knowledge_points or []),
        list(unit.objectives or []),
        level=level,
        limit=CURATED_LIMIT,
    )
    created = 0
    for curated, score, reason in matches:
        resource = _get_or_create_resource(
            db,
            source_type="curated",
            title=curated.title,
            url=curated.url,
            summary=curated.summary,
            difficulty=curated.difficulty,
            duration_minutes=curated.duration_minutes,
            tags=list(curated.tags),
        )
        if resource.source_type != "curated":
            continue
        _upsert_recommendation(
            db,
            user_id=user_id,
            unit_id=unit.id,
            resource=resource,
            reason=reason,
            score=score,
        )
        created += 1
    return created


def _generate_search(
    db: Session, user_id: int, unit: PathUnit, level: str, refresh: bool
) -> tuple[int, bool, bool, str | None]:
    """返回 (新增数量, 本次是否使用搜索, 是否命中缓存, 错误信息)。"""
    existing = _existing_recs(db, user_id, unit.id, "search")
    if existing and not refresh:
        return 0, True, True, None

    kps = _unit_kps(unit)
    query = f"{unit.title} {' '.join(kps[:2])} 教程".strip()
    outcome = perform_search(db, query, top_k=SEARCH_TOP_K)
    if outcome.error:
        return 0, False, False, outcome.error

    created = 0
    for index, item in enumerate(outcome.results):
        resource = _get_or_create_resource(
            db,
            source_type="search",
            title=item.title,
            url=item.url,
            summary=item.snippet,
            difficulty=level,
            duration_minutes=15,
            tags=kps,
        )
        if resource.source_type != "search":
            # 与精选资源 URL 重复时按 URL 去重，不重复推荐
            continue
        reason = f"联网搜索「{query}」的结果，可点击查看原文进一步阅读；预计 15 分钟。"
        score = 40.0 + max(0, SEARCH_TOP_K - index) * 2
        _upsert_recommendation(
            db,
            user_id=user_id,
            unit_id=unit.id,
            resource=resource,
            reason=reason,
            score=score,
        )
        created += 1
    used = created > 0
    return created, used, outcome.cached, None


def _generate_ai(
    db: Session, user: User, unit: PathUnit, level: str, refresh: bool
) -> tuple[int, bool, str | None]:
    """返回 (新增数量, AI 是否成功生成, 错误信息)。"""
    existing = _existing_recs(db, user.id, unit.id, "ai_explain")
    if existing and not refresh:
        return 0, True, None

    kps = _unit_kps(unit)
    title = f"AI 讲解：{unit.title}"
    messages = build_explain_messages(
        unit_title=unit.title,
        knowledge_points=kps,
        objectives=list(unit.objectives or []),
        level=level,
    )
    provider = get_ai_provider()
    started = time.perf_counter()
    prompt_text = "\n".join(message.content for message in messages)
    text = ""
    ai_error: str | None = None
    status_value = "ok"
    try:
        text = provider.complete(
            ChatRequest(
                messages=messages,
                scene="resource_explain",
                answer_mode="direct",
                stream=False,
                context={
                    "unit_title": unit.title,
                    "knowledge_points": kps,
                    "objectives": list(unit.objectives or []),
                    "level": level,
                },
            )
        )
    except AIError as exc:
        ai_error = str(exc)
        status_value = "error"
    except Exception as exc:  # noqa: BLE001 Provider 异常统一降级为本地讲解
        ai_error = f"AI 讲解生成失败：{exc}"
        status_value = "error"

    text = (text or "").strip()
    ai_used = bool(text) and status_value == "ok"
    if not ai_used:
        ai_error = ai_error or "AI 返回内容为空"
        status_value = "error"
        summary = build_fallback_explanation(unit.title, kps, level)
    else:
        summary = text[:AI_SUMMARY_MAX_CHARS]

    latency_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        AICallLog(
            user_id=user.id,
            scene="resource_explain",
            model=provider.model or settings.ai_model or "mock-tutor",
            prompt_tokens=estimate_tokens(prompt_text),
            completion_tokens=estimate_tokens(summary),
            latency_ms=latency_ms,
            status=status_value,
        )
    )

    resource = _get_or_create_resource(
        db,
        source_type="ai_explain",
        title=title,
        url="",
        summary=summary,
        difficulty=level,
        duration_minutes=AI_DURATION_MINUTES,
        tags=kps,
    )
    reason = (
        f"AI 根据本单元知识点生成的讲解与学习建议；适合{LEVEL_LABELS.get(level, '当前')}水平；"
        f"预计 {AI_DURATION_MINUTES} 分钟。"
    )
    _upsert_recommendation(
        db,
        user_id=user.id,
        unit_id=unit.id,
        resource=resource,
        reason=reason,
        score=55.0,
    )
    return 1, ai_used, ai_error


def _to_item(
    row: ResourceRecommendation, resource: Resource, favorited: bool = False
) -> ResourceItemOut:
    source_type = "ai" if resource.source_type == "ai_explain" else resource.source_type
    return ResourceItemOut(
        recommendation_id=row.id,
        resource_id=resource.id,
        title=resource.title,
        url=resource.url,
        source_type=source_type,
        summary=resource.summary,
        difficulty=resource.difficulty,
        duration_minutes=resource.duration_minutes,
        tags=[str(tag) for tag in (resource.tags or [])],
        reason=row.reason,
        score=round(float(row.score or 0.0), 1),
        feedback=row.feedback or "",
        ai_generated=source_type == "ai",
        favorited=favorited,
        created_at=row.created_at,
    )


def _adaptive_difficulty(
    db: Session, user: User, unit: PathUnit, level: str
) -> tuple[str, str]:
    """按单元知识点掌握度确定推荐资源难度，返回 (难度, 说明)。"""
    kps = _unit_kps(unit)
    rows = db.scalars(
        select(KnowledgeMastery).where(
            KnowledgeMastery.user_id == user.id,
            KnowledgeMastery.knowledge_point.in_(kps),
        )
    ).all()
    scored = [
        float(row.score)
        for row in rows
        if float(row.task_score or 0) > 0
        or float(row.exercise_score or 0) > 0
        or float(row.coding_score or 0) > 0
    ]
    if scored:
        average = round(sum(scored) / len(scored), 1)
        if average < 60:
            return (
                "beginner",
                f"当前单元知识点掌握度平均 {average} 分（低于 60 分），优先推荐入门难度资源。",
            )
        if average < 85:
            return (
                "intermediate",
                f"当前单元知识点掌握度平均 {average} 分，优先推荐进阶难度资源。",
            )
        return (
            "advanced",
            f"当前单元知识点掌握度平均 {average} 分，已掌握，优先推荐高阶难度资源。",
        )
    bucket = {"beginner": "beginner", "intermediate": "intermediate", "advanced": "advanced"}.get(
        level, "beginner"
    )
    return bucket, (
        f"暂无单元掌握度记录，按当前水平优先推荐"
        f"{_ADAPTIVE_DIFFICULTY_LABELS.get(bucket, bucket)}难度资源。"
    )


def _sort_items(items: list[ResourceItemOut]) -> list[ResourceItemOut]:
    return sorted(
        items,
        key=lambda item: (
            _FEEDBACK_RANK.get(item.feedback, 1),
            -item.score,
            _SOURCE_RANK.get(item.source_type, 9),
            item.recommendation_id,
        ),
    )


def get_unit_resources(
    db: Session,
    user: User,
    unit_id: int,
    *,
    sources: list[str],
    refresh: bool = False,
    limit: int = 10,
    adaptive: bool = False,
) -> UnitResourcesOut:
    """获取某学习单元的资源推荐：按来源补齐并复用已有推荐，反馈参与排序。

    ``adaptive=True`` 时根据单元知识点掌握度提升对应难度精选资源的排序，并返回难度说明。
    """
    unit, stage_title = _unit_with_stage(db, user.id, unit_id)
    level = _profile_level(db, user.id)
    requested = [item for item in sources if item in ALLOWED_SOURCES]
    if not requested:
        requested = list(ALLOWED_SOURCES)

    search_cached = False
    search_error: str | None = None
    ai_used = False
    ai_error: str | None = None

    if "curated" in requested:
        _generate_curated(db, user.id, unit, level, refresh)
    if "search" in requested:
        _, _, search_cached, search_error = _generate_search(db, user.id, unit, level, refresh)
    if "ai" in requested:
        _, ai_used, ai_error = _generate_ai(db, user, unit, level, refresh)
    db.commit()

    db_sources = ["ai_explain" if source == "ai" else source for source in requested]
    rows = db.execute(
        select(ResourceRecommendation, Resource)
        .join(Resource, ResourceRecommendation.resource_id == Resource.id)
        .where(
            ResourceRecommendation.user_id == user.id,
            ResourceRecommendation.unit_id == unit.id,
            Resource.source_type.in_(db_sources),
        )
    ).all()
    favorite_ids = _favorite_ids(db, user.id)
    items = [
        _to_item(row, resource, resource.id in favorite_ids) for row, resource in rows
    ]
    adaptive_difficulty = ""
    adaptive_note = ""
    if adaptive:
        adaptive_difficulty, adaptive_note = _adaptive_difficulty(db, user, unit, level)
        for item in items:
            if item.source_type == "curated" and item.difficulty == adaptive_difficulty:
                item.score = min(100.0, round(item.score + 6.0, 1))
                item.reason = (
                    f"{item.reason} 已根据掌握度优先推荐"
                    f"{_ADAPTIVE_DIFFICULTY_LABELS.get(adaptive_difficulty, adaptive_difficulty)}"
                    "难度资源。"
                )
    items = _sort_items(items)[: max(1, limit)]
    search_used = any(item.source_type == "search" for item in items)
    if "ai" in requested and not ai_used and not ai_error:
        ai_used = any(item.source_type == "ai" for item in items)

    return UnitResourcesOut(
        unit=_unit_out(unit, stage_title),
        items=items,
        sources=requested,
        search_used=search_used,
        search_cached=search_cached,
        search_error=search_error,
        ai_used=ai_used,
        ai_error=ai_error,
        total=len(items),
        adaptive_difficulty=adaptive_difficulty,
        adaptive_note=adaptive_note,
    )


def _favorite_ids(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(ResourceFavorite.resource_id).where(ResourceFavorite.user_id == user_id)
        ).all()
    )


def _favorite_out(row: ResourceFavorite, resource: Resource) -> ResourceFavoriteOut:
    source_type = "ai" if resource.source_type == "ai_explain" else resource.source_type
    return ResourceFavoriteOut(
        resource_id=resource.id,
        title=resource.title,
        url=resource.url,
        source_type=source_type,
        summary=resource.summary,
        difficulty=resource.difficulty,
        duration_minutes=resource.duration_minutes,
        resource_tags=[str(tag) for tag in (resource.tags or [])],
        tags=[str(tag) for tag in (row.tags or [])],
        note=row.note or "",
        ai_generated=source_type == "ai",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_favorites(
    db: Session,
    user: User,
    *,
    tag: str | None = None,
    source_type: str | None = None,
    q: str | None = None,
) -> ResourceFavoriteListOut:
    """资源收藏夹列表：支持按收藏标签、资源来源与关键词筛选。"""
    rows = db.execute(
        select(ResourceFavorite, Resource)
        .join(Resource, ResourceFavorite.resource_id == Resource.id)
        .where(ResourceFavorite.user_id == user.id)
        .order_by(ResourceFavorite.created_at.desc(), ResourceFavorite.id.desc())
    ).all()
    all_tags = sorted({str(t) for row, _ in rows for t in (row.tags or [])})
    items = [_favorite_out(row, resource) for row, resource in rows]

    clean_tag = (tag or "").strip()
    if clean_tag:
        items = [item for item in items if clean_tag in item.tags]
    clean_source = (source_type or "").strip().lower()
    if clean_source:
        if clean_source not in ALLOWED_SOURCES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"不支持的资源来源：{clean_source}（可选 curated / search / ai）",
            )
        items = [item for item in items if item.source_type == clean_source]
    keyword = (q or "").strip().lower()
    if keyword:
        items = [
            item
            for item in items
            if keyword in item.title.lower()
            or keyword in item.summary.lower()
            or any(keyword in t.lower() for t in item.tags + item.resource_tags)
        ]
    return ResourceFavoriteListOut(items=items, tags=all_tags, total=len(items))


def upsert_favorite(
    db: Session, user: User, resource_id: int, payload: ResourceFavoriteIn
) -> ResourceFavoriteOut:
    """收藏资源；已收藏时更新标签与备注。"""
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="资源不存在")
    row = db.scalar(
        select(ResourceFavorite).where(
            ResourceFavorite.user_id == user.id,
            ResourceFavorite.resource_id == resource_id,
        )
    )
    if row is None:
        row = ResourceFavorite(
            user_id=user.id,
            resource_id=resource_id,
            tags=list(payload.tags),
            note=payload.note.strip(),
        )
        db.add(row)
    else:
        row.tags = list(payload.tags)
        row.note = payload.note.strip()
        row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _favorite_out(row, resource)


def remove_favorite(db: Session, user: User, resource_id: int) -> None:
    row = db.scalar(
        select(ResourceFavorite).where(
            ResourceFavorite.user_id == user.id,
            ResourceFavorite.resource_id == resource_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="尚未收藏该资源")
    db.delete(row)
    db.commit()


def submit_feedback(
    db: Session, user: User, recommendation_id: int, feedback: str
) -> ResourceFeedbackOut:
    """提交或清除资源反馈（有用 / 无用 / 太难 / 太简单），反馈参与后续排序。"""
    row = db.get(ResourceRecommendation, recommendation_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="推荐记录不存在")
    row.feedback = feedback
    row.updated_at = utcnow()
    if feedback:
        resource = db.get(Resource, row.resource_id)
        record_event(
            db,
            user.id,
            "resource_feedback",
            {
                "recommendation_id": row.id,
                "resource_id": row.resource_id,
                "title": resource.title if resource is not None else "",
                "feedback": feedback,
            },
        )
    db.commit()
    db.refresh(row)
    return ResourceFeedbackOut(
        recommendation_id=row.id,
        resource_id=row.resource_id,
        feedback=row.feedback,
        updated_at=row.updated_at,
    )


def get_meta(db: Session, user: User) -> ResourceMetaOut:
    """资源推荐页元信息：可选单元、当前单元与推荐/反馈统计。"""
    ordered = _ordered_units(db, user.id)
    units = [
        ResourceMetaUnit(
            id=unit.id,
            title=unit.title,
            status=unit.status,
            stage_title=stage_title,
            knowledge_points=[str(kp) for kp in (unit.knowledge_points or [])],
        )
        for unit, stage_title in ordered
    ]
    current = _current_unit(ordered)
    current_out = next((item for item in units if current is not None and item.id == current.id), None)

    favorite_count = len(_favorite_ids(db, user.id))
    rows = db.execute(
        select(ResourceRecommendation.feedback, Resource.source_type)
        .join(Resource, ResourceRecommendation.resource_id == Resource.id)
        .where(ResourceRecommendation.user_id == user.id)
    ).all()
    source_counts = {source: 0 for source in ALLOWED_SOURCES}
    rated_count = 0
    useful_count = 0
    for feedback, source_type in rows:
        key = "ai" if source_type == "ai_explain" else source_type
        if key in source_counts:
            source_counts[key] += 1
        if feedback:
            rated_count += 1
        if feedback == "useful":
            useful_count += 1

    return ResourceMetaOut(
        units=units,
        current_unit=current_out,
        total_recommendations=len(rows),
        rated_count=rated_count,
        useful_count=useful_count,
        favorite_count=favorite_count,
        source_counts=source_counts,
    )
