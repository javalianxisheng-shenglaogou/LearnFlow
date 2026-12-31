"""Mock 搜索 Provider：开发/测试环境使用，不消耗真实额度。

按问题关键词返回预置的权威资料链接；包含特殊词时模拟失败或无结果，
用于联调「搜索失败降级为纯模型回答」。
"""
from __future__ import annotations

from urllib.parse import quote

from app.search.base import SearchProvider, SearchError, SearchResult

_FAIL_TRIGGERS = ("触发搜索失败", "search_fail", "__fail__")
_EMPTY_TRIGGERS = ("无结果", "__empty__")


def _python_results(query: str) -> list[SearchResult]:
    return [
        SearchResult(
            title="Python 官方教程（中文）",
            url="https://docs.python.org/zh-cn/3/tutorial/index.html",
            snippet="Python 官方中文教程，覆盖基础语法、数据结构、函数、模块与异常处理，适合系统入门。",
            source="mock",
        ),
        SearchResult(
            title="5. 数据结构 — Python 官方文档",
            url="https://docs.python.org/zh-cn/3/tutorial/datastructures.html",
            snippet="详细介绍列表、元组、字典、集合的用法、复杂度与适用场景，并包含列表推导式示例。",
            source="mock",
        ),
        SearchResult(
            title="Python 编程常见问题 — 官方文档",
            url="https://docs.python.org/zh-cn/3/faq/programming.html",
            snippet="解答 Python 学习与使用中的高频疑问，包括可变对象、参数传递与性能建议。",
            source="mock",
        ),
    ]


def _pandas_results(query: str) -> list[SearchResult]:
    return [
        SearchResult(
            title="pandas 用户指南（User Guide）",
            url="https://pandas.pydata.org/docs/user_guide/index.html",
            snippet="pandas 官方用户指南，系统讲解 DataFrame、索引、清洗、分组聚合与时间序列。",
            source="mock",
        ),
        SearchResult(
            title="pandas 入门教程（Getting Started）",
            url="https://pandas.pydata.org/docs/getting_started/index.html",
            snippet="面向初学者的 pandas 快速上手教程，包含安装、数据结构与常见操作示例。",
            source="mock",
        ),
        SearchResult(
            title="NumPy 用户指南",
            url="https://numpy.org/doc/stable/user/index.html",
            snippet="NumPy 官方用户指南，介绍数组创建、向量化运算、广播机制与线性代数基础。",
            source="mock",
        ),
    ]


def _fastapi_results(query: str) -> list[SearchResult]:
    return [
        SearchResult(
            title="FastAPI 官方文档（中文）",
            url="https://fastapi.tiangolo.com/zh/",
            snippet="FastAPI 官方中文文档，包含快速入门、路径参数、请求体、依赖注入与安全认证。",
            source="mock",
        ),
        SearchResult(
            title="FastAPI 教程 — 用户指南",
            url="https://fastapi.tiangolo.com/zh/tutorial/",
            snippet="逐步讲解 FastAPI 的核心功能与最佳实践，适合边学边练。",
            source="mock",
        ),
        SearchResult(
            title="HTTP 概述 — MDN Web Docs",
            url="https://developer.mozilla.org/zh-CN/docs/Web/HTTP/Overview",
            snippet="MDN 对 HTTP 请求方法、状态码、请求头与响应模型的权威说明。",
            source="mock",
        ),
    ]


def _frontend_results(query: str) -> list[SearchResult]:
    return [
        SearchResult(
            title="Vue 3 官方文档（中文）",
            url="https://cn.vuejs.org/guide/introduction.html",
            snippet="Vue 3 官方中文指南，介绍响应式基础、组件、组合式 API 与工程化实践。",
            source="mock",
        ),
        SearchResult(
            title="Vue 3 互动教程",
            url="https://cn.vuejs.org/tutorial/",
            snippet="通过交互式练习快速掌握 Vue 3 模板语法、组件通信与状态管理。",
            source="mock",
        ),
        SearchResult(
            title="JavaScript 指南 — MDN Web Docs",
            url="https://developer.mozilla.org/zh-CN/docs/Web/JavaScript/Guide",
            snippet="MDN 的 JavaScript 系统指南，覆盖语法、异步编程与 DOM 操作。",
            source="mock",
        ),
    ]


def _ai_results(query: str) -> list[SearchResult]:
    return [
        SearchResult(
            title="scikit-learn 用户指南",
            url="https://scikit-learn.org/stable/user_guide.html",
            snippet="scikit-learn 官方用户指南，覆盖分类、回归、聚类、模型评估与流水线。",
            source="mock",
        ),
        SearchResult(
            title="PyTorch 教程",
            url="https://pytorch.org/tutorials/",
            snippet="PyTorch 官方教程，从张量基础到神经网络训练与部署。",
            source="mock",
        ),
        SearchResult(
            title="动手学深度学习",
            url="https://zh.d2l.ai/",
            snippet="开源深度学习教材，理论与代码结合，适合系统学习机器学习与深度学习。",
            source="mock",
        ),
    ]


def _generic_results(query: str) -> list[SearchResult]:
    encoded = quote(query)
    return [
        SearchResult(
            title=f"维基百科：{query}",
            url=f"https://zh.wikipedia.org/wiki/Special:Search?search={encoded}",
            snippet=f"在维基百科中查找「{query}」相关的词条与背景资料（Mock 搜索结果）。",
            source="mock",
        ),
        SearchResult(
            title=f"MDN 文档搜索：{query}",
            url=f"https://developer.mozilla.org/zh-CN/search?q={encoded}",
            snippet=f"在 MDN Web 文档中搜索「{query}」相关的技术说明（Mock 搜索结果）。",
            source="mock",
        ),
        SearchResult(
            title=f"Stack Overflow：{query}",
            url=f"https://stackoverflow.com/search?q={encoded}",
            snippet=f"在 Stack Overflow 中查找「{query}」相关的问答与解决方案（Mock 搜索结果）。",
            source="mock",
        ),
    ]


class MockSearchProvider(SearchProvider):
    name = "mock"

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        text = (query or "").strip()
        lowered = text.lower()
        if any(trigger in text or trigger in lowered for trigger in _FAIL_TRIGGERS):
            raise SearchError("搜索服务请求超时（Mock 模拟失败）")
        if any(trigger in text or trigger in lowered for trigger in _EMPTY_TRIGGERS):
            return []

        if any(k in lowered for k in ("pandas", "数据分析", "dataframe", "numpy")):
            results = _pandas_results(text)
        elif any(k in lowered for k in ("fastapi", "后端", "接口", "rest", "http")):
            results = _fastapi_results(text)
        elif any(k in lowered for k in ("vue", "前端", "javascript", "typescript", "css", "html")):
            results = _frontend_results(text)
        elif any(k in lowered for k in ("机器学习", "深度学习", "人工智能", "大模型", "pytorch", "scikit")):
            results = _ai_results(text)
        elif any(k in lowered for k in ("python", "列表", "元组", "字典", "函数", "推导式", "循环", "类")):
            results = _python_results(text)
        else:
            results = _generic_results(text)
        return results[:top_k]
