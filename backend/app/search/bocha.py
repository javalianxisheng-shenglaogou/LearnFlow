"""博查（Bocha）搜索 Provider：配置 SEARCH_API_KEY 后可在 .env 切换使用。"""
from __future__ import annotations

import httpx

from app.search.base import SearchProvider, SearchError, SearchResult


class BochaSearchProvider(SearchProvider):
    name = "bocha"
    endpoint = "https://api.bochaai.com/v1/web-search"

    def __init__(self, api_key: str, timeout: float = 8.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        if not self.api_key:
            raise SearchError("未配置博查搜索 API Key（SEARCH_API_KEY）")
        try:
            response = httpx.post(
                self.endpoint,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={"query": query, "summary": True, "count": top_k},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # noqa: BLE001 网络异常统一转换为 SearchError
            raise SearchError(f"博查搜索请求失败：{exc}") from exc

        pages = ((payload.get("data") or {}).get("webPages") or {}).get("value") or []
        results: list[SearchResult] = []
        for item in pages[:top_k]:
            title = str(item.get("name") or "").strip()
            url = str(item.get("url") or "").strip()
            if not title or not url:
                continue
            results.append(
                SearchResult(
                    title=title,
                    url=url,
                    snippet=str(item.get("summary") or item.get("snippet") or "").strip(),
                    published_at=item.get("datePublished") or None,
                    source="bocha",
                )
            )
        return results
