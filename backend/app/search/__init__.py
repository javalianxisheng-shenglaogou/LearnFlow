"""搜索适配层：统一 Provider 接口与搜索服务。"""
from app.search.auto import detect_auto_search
from app.search.base import SearchError, SearchProvider, SearchResult
from app.search.service import (
    SearchOutcome,
    citations_from_results,
    get_search_provider,
    perform_search,
)

__all__ = [
    "detect_auto_search",
    "SearchError",
    "SearchProvider",
    "SearchResult",
    "SearchOutcome",
    "get_search_provider",
    "perform_search",
    "citations_from_results",
]
