"""搜索适配层：统一搜索结果结构与 Provider 接口。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass


class SearchError(RuntimeError):
    """搜索服务不可用或请求失败。"""


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    published_at: str | None = None
    source: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class SearchProvider(ABC):
    """搜索服务商统一接口。"""

    name: str = "base"

    @abstractmethod
    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """返回按相关性排序的搜索结果，失败时抛出 SearchError。"""
        raise NotImplementedError
