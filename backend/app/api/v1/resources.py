"""学习资源推荐接口：单元推荐（精选/搜索/AI 讲解）、资源反馈与页面元信息。"""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.resource import (
    ALLOWED_SOURCES,
    ResourceFavoriteIn,
    ResourceFavoriteListOut,
    ResourceFavoriteOut,
    ResourceFeedbackIn,
    ResourceFeedbackOut,
    ResourceMetaOut,
    UnitResourcesOut,
)
from app.services import resource_service

router = APIRouter(tags=["学习资源"])


def _parse_sources(raw: str | None) -> list[str]:
    if raw is None or not raw.strip():
        return list(ALLOWED_SOURCES)
    parts = [item.strip().lower() for item in raw.split(",") if item.strip()]
    invalid = [item for item in parts if item not in ALLOWED_SOURCES]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"不支持的资源来源：{', '.join(invalid)}（可选 curated / search / ai）",
        )
    return list(dict.fromkeys(parts)) or list(ALLOWED_SOURCES)


@router.get("/resources/meta", response_model=ResourceMetaOut, summary="资源推荐元信息")
def get_resource_meta(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResourceMetaOut:
    return resource_service.get_meta(db, current_user)


@router.get(
    "/units/{unit_id}/resources",
    response_model=UnitResourcesOut,
    summary="获取学习单元的资源推荐（精选 / 联网搜索 / AI 讲解）",
)
def get_unit_resources(
    unit_id: int,
    sources: str | None = Query(
        default=None, description="来源，逗号分隔：curated,search,ai；不传为全部"
    ),
    refresh: bool = Query(default=False, description="是否重新生成推荐"),
    limit: int = Query(default=10, ge=1, le=20),
    adaptive: bool = Query(default=False, description="是否按单元知识点掌握度优先推荐对应难度资源"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnitResourcesOut:
    return resource_service.get_unit_resources(
        db,
        current_user,
        unit_id,
        sources=_parse_sources(sources),
        refresh=refresh,
        limit=limit,
        adaptive=adaptive,
    )


@router.post(
    "/resources/feedback",
    response_model=ResourceFeedbackOut,
    summary="提交资源反馈（有用 / 无用 / 太难 / 太简单）",
)
def submit_resource_feedback(
    payload: ResourceFeedbackIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResourceFeedbackOut:
    return resource_service.submit_feedback(
        db, current_user, payload.recommendation_id, payload.feedback
    )


@router.get(
    "/resources/favorites",
    response_model=ResourceFavoriteListOut,
    summary="获取资源收藏夹（支持按标签、来源、关键词筛选）",
)
def list_resource_favorites(
    tag: str | None = Query(default=None, max_length=20, description="按收藏标签筛选"),
    source_type: str | None = Query(
        default=None, description="按资源来源筛选：curated / search / ai"
    ),
    q: str | None = Query(default=None, max_length=60, description="按标题、摘要或标签搜索"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResourceFavoriteListOut:
    return resource_service.list_favorites(
        db, current_user, tag=tag, source_type=source_type, q=q
    )


@router.put(
    "/resources/favorites/{resource_id}",
    response_model=ResourceFavoriteOut,
    summary="收藏资源或更新收藏标签与备注",
)
def save_resource_favorite(
    resource_id: int,
    payload: ResourceFavoriteIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResourceFavoriteOut:
    return resource_service.upsert_favorite(db, current_user, resource_id, payload)


@router.delete(
    "/resources/favorites/{resource_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="取消收藏资源",
)
def remove_resource_favorite(
    resource_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    resource_service.remove_favorite(db, current_user, resource_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
