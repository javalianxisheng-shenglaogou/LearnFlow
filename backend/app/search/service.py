"""搜索服务：Provider 选择、结果去重截断、缓存与失败降级。"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import SearchCache
from app.search.base import SearchError, SearchProvider, SearchResult
from app.search.bocha import BochaSearchProvider
from app.search.mock import MockSearchProvider


@dataclass
class SearchOutcome:
    results: list[SearchResult] = field(default_factory=list)
    provider: str = "mock"
    cached: bool = False
    error: str | None = None


def get_search_provider() -> SearchProvider:
    provider_name = (settings.search_provider or "mock").strip().lower()
    if provider_name == "bocha":
        return BochaSearchProvider(settings.search_api_key, float(settings.search_timeout_seconds))
    return MockSearchProvider()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _query_hash(provider_name: str, query: str) -> str:
    raw = f"{provider_name}:{query.strip().lower()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _dedupe(results: list[SearchResult], top_k: int) -> list[SearchResult]:
    seen: set[str] = set()
    cleaned: list[SearchResult] = []
    for item in results:
        url = (item.url or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        cleaned.append(
            SearchResult(
                title=(item.title or "").strip()[:200],
                url=url[:500],
                snippet=(item.snippet or "").strip()[:500],
                published_at=item.published_at,
                source=item.source or "",
            )
        )
        if len(cleaned) >= top_k:
            break
    return cleaned


def perform_search(db: Session, query: str, top_k: int = 5) -> SearchOutcome:
    """执行联网搜索：优先读缓存；Provider 失败时返回带 error 的空结果（由调用方降级）。"""
    query = (query or "").strip()
    if not query:
        return SearchOutcome(results=[], provider="none", error="搜索关键词为空")

    provider = get_search_provider()
    cache_key = _query_hash(provider.name, query)
    now = _now()

    cached_row = db.scalar(select(SearchCache).where(SearchCache.query_hash == cache_key))
    if cached_row is not None and _ensure_aware(cached_row.expires_at) > now:
        raw_results = (cached_row.result or {}).get("results", [])
        results = [SearchResult(**item) for item in raw_results if isinstance(item, dict)]
        return SearchOutcome(results=results[:top_k], provider=provider.name, cached=True)

    try:
        raw = provider.search(query, top_k)
    except SearchError as exc:
        return SearchOutcome(results=[], provider=provider.name, error=str(exc))
    except Exception as exc:  # noqa: BLE001 Provider 异常统一降级
        return SearchOutcome(results=[], provider=provider.name, error=f"搜索服务异常：{exc}")

    results = _dedupe(raw, top_k)
    expires_at = now + timedelta(hours=max(1, int(settings.search_cache_ttl_hours)))
    stored = {"results": [item.to_dict() for item in results]}
    if cached_row is None:
        db.add(
            SearchCache(
                query_hash=cache_key,
                provider=provider.name,
                result=stored,
                expires_at=expires_at,
            )
        )
    else:
        cached_row.result = stored
        cached_row.expires_at = expires_at
        cached_row.provider = provider.name
    db.commit()
    return SearchOutcome(results=results, provider=provider.name, cached=False)


def citations_from_results(results: list[SearchResult]) -> list[dict]:
    """转换成前端/消息中保存的引用格式（带编号）。"""
    return [
        {
            "index": index,
            "title": item.title,
            "url": item.url,
            "snippet": item.snippet,
            "source": item.source,
            "published_at": item.published_at,
        }
        for index, item in enumerate(results, start=1)
    ]
