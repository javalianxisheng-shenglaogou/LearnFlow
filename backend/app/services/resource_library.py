"""内置精选资源库：按单元知识点与用户水平匹配文章、官方文档、教程与书籍章节。

首版只保存标题、链接、摘要与元数据，不抓取课程全文，避免版权风险。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CuratedResource:
    title: str
    url: str
    summary: str
    difficulty: str
    duration_minutes: int
    tags: tuple[str, ...]


LEVEL_LABELS = {"beginner": "零基础", "intermediate": "有一定基础", "advanced": "比较熟练"}
DIFFICULTY_LABELS = {"beginner": "入门", "intermediate": "进阶", "advanced": "高阶"}

# 泛化标签权重较低，避免「基础」「语法」等词把所有资源都匹配进来
_GENERIC_TAGS = {"基础", "入门", "语法", "学习", "通用", "教程", "规范"}
_SPECIFIC_WEIGHT = 3
_GENERIC_WEIGHT = 1


CATALOG: tuple[CuratedResource, ...] = (
    CuratedResource(
        title="Python 官方教程（中文）",
        url="https://docs.python.org/zh-cn/3/tutorial/index.html",
        summary="Python 官方中文教程，覆盖基础语法、数据结构、函数、模块与异常处理，适合系统入门。",
        difficulty="beginner",
        duration_minutes=90,
        tags=("python", "基础", "语法", "入门", "环境", "变量", "数据类型"),
    ),
    CuratedResource(
        title="Python 官方文档：内置数据类型",
        url="https://docs.python.org/zh-cn/3/library/stdtypes.html",
        summary="系统介绍数字、字符串、列表、元组、字典、集合等内置类型的常用方法与适用场景。",
        difficulty="intermediate",
        duration_minutes=60,
        tags=("数据类型", "变量", "列表", "元组", "字典", "集合", "字符串", "数据结构"),
    ),
    CuratedResource(
        title="廖雪峰 Python 教程",
        url="https://liaoxuefeng.com/books/python/introduction/index.html",
        summary="中文 Python 入门教程，从环境安装到函数、模块、文件、异常与面向对象，配有大量示例。",
        difficulty="beginner",
        duration_minutes=120,
        tags=("python", "基础", "语法", "函数", "循环", "条件", "模块", "文件", "异常", "面向对象"),
    ),
    CuratedResource(
        title="菜鸟教程：Python3 教程",
        url="https://www.runoob.com/python3/python3-tutorial.html",
        summary="适合边查边练的 Python3 速查教程，涵盖基础语法、流程控制、数据结构与常用模块。",
        difficulty="beginner",
        duration_minutes=60,
        tags=("python", "基础", "语法", "入门", "环境", "循环", "条件"),
    ),
    CuratedResource(
        title="Python 官方教程：列表推导式",
        url="https://docs.python.org/zh-cn/3/tutorial/datastructures.html#list-comprehensions",
        summary="官方文档中关于列表推导式的说明与示例，包含嵌套推导式与集合、字典推导式的对比。",
        difficulty="beginner",
        duration_minutes=20,
        tags=("推导式", "列表推导式", "列表", "数据结构"),
    ),
    CuratedResource(
        title="Python 官方教程：定义函数",
        url="https://docs.python.org/zh-cn/3/tutorial/controlflow.html#defining-functions",
        summary="讲解函数定义、参数默认值、关键字参数、可变参数与作用域规则。",
        difficulty="beginner",
        duration_minutes=30,
        tags=("函数", "参数", "返回值", "作用域"),
    ),
    CuratedResource(
        title="Python 官方教程：错误和异常",
        url="https://docs.python.org/zh-cn/3/tutorial/errors.html",
        summary="介绍异常处理语法、常见异常类型以及如何阅读 traceback 定位问题。",
        difficulty="beginner",
        duration_minutes=25,
        tags=("异常", "错误", "调试", "try", "traceback"),
    ),
    CuratedResource(
        title="Python 官方教程：模块",
        url="https://docs.python.org/zh-cn/3/tutorial/modules.html",
        summary="讲解模块与包的组织方式、import 用法以及脚本运行时的 __name__ 约定。",
        difficulty="beginner",
        duration_minutes=25,
        tags=("模块", "包", "导入", "import"),
    ),
    CuratedResource(
        title="Python 官方教程：类与对象",
        url="https://docs.python.org/zh-cn/3/tutorial/classes.html",
        summary="系统讲解类定义、实例属性、方法、继承与特殊方法，是面向对象入门的核心材料。",
        difficulty="intermediate",
        duration_minutes=40,
        tags=("类", "对象", "面向对象", "继承", "封装"),
    ),
    CuratedResource(
        title="Python 官方文档：文件和目录访问",
        url="https://docs.python.org/zh-cn/3/library/filesys.html",
        summary="汇总文件读写、路径处理与目录遍历相关模块，适合在练习文件操作时查阅。",
        difficulty="intermediate",
        duration_minutes=25,
        tags=("文件", "读写", "目录", "路径"),
    ),
    CuratedResource(
        title="pandas 用户指南（User Guide）",
        url="https://pandas.pydata.org/docs/user_guide/index.html",
        summary="pandas 官方用户指南，系统讲解 DataFrame、索引、清洗、分组聚合与时间序列。",
        difficulty="intermediate",
        duration_minutes=60,
        tags=("pandas", "数据分析", "dataframe", "数据清洗", "分组", "缺失值", "可视化"),
    ),
    CuratedResource(
        title="pandas 入门教程（Getting Started）",
        url="https://pandas.pydata.org/docs/getting_started/index.html",
        summary="面向初学者的 pandas 快速上手教程，包含安装、数据结构与常见操作示例。",
        difficulty="beginner",
        duration_minutes=45,
        tags=("pandas", "数据分析", "dataframe", "入门"),
    ),
    CuratedResource(
        title="NumPy 用户指南",
        url="https://numpy.org/doc/stable/user/index.html",
        summary="NumPy 官方用户指南，介绍数组创建、向量化运算、广播机制与线性代数基础。",
        difficulty="intermediate",
        duration_minutes=50,
        tags=("numpy", "数组", "数据分析", "向量化"),
    ),
    CuratedResource(
        title="Matplotlib 官方教程",
        url="https://matplotlib.org/stable/tutorials/index.html",
        summary="Matplotlib 官方教程合集，覆盖常见图表绘制、子图布局与样式调整。",
        difficulty="beginner",
        duration_minutes=40,
        tags=("matplotlib", "可视化", "图表", "数据分析"),
    ),
    CuratedResource(
        title="SQL 教程（菜鸟教程）",
        url="https://www.runoob.com/sql/sql-tutorial.html",
        summary="SQL 基础教程，覆盖查询、筛选、排序、分组、连接与建表等常用语法。",
        difficulty="beginner",
        duration_minutes=45,
        tags=("sql", "数据库", "查询", "表", "后端"),
    ),
    CuratedResource(
        title="FastAPI 官方文档（中文）",
        url="https://fastapi.tiangolo.com/zh/",
        summary="FastAPI 官方中文文档，包含快速入门、路径参数、请求体、依赖注入与安全认证。",
        difficulty="intermediate",
        duration_minutes=60,
        tags=("fastapi", "后端", "接口", "路由", "api"),
    ),
    CuratedResource(
        title="FastAPI 教程 — 用户指南",
        url="https://fastapi.tiangolo.com/zh/tutorial/",
        summary="逐步讲解 FastAPI 的核心功能与最佳实践，适合边学边练。",
        difficulty="intermediate",
        duration_minutes=45,
        tags=("fastapi", "接口", "依赖注入", "请求体", "后端"),
    ),
    CuratedResource(
        title="SQLAlchemy 2.0 文档",
        url="https://docs.sqlalchemy.org/en/20/",
        summary="SQLAlchemy 官方文档，讲解 ORM 模型、会话管理与查询写法。",
        difficulty="intermediate",
        duration_minutes=45,
        tags=("sqlalchemy", "orm", "数据库", "模型", "后端"),
    ),
    CuratedResource(
        title="HTTP 概述 — MDN Web Docs",
        url="https://developer.mozilla.org/zh-CN/docs/Web/HTTP/Overview",
        summary="MDN 对 HTTP 请求方法、状态码、请求头与响应模型的权威说明。",
        difficulty="beginner",
        duration_minutes=20,
        tags=("http", "后端", "接口", "rest", "请求", "响应"),
    ),
    CuratedResource(
        title="Vue 3 官方文档（中文）",
        url="https://cn.vuejs.org/guide/introduction.html",
        summary="Vue 3 官方中文指南，介绍响应式基础、组件、组合式 API 与工程化实践。",
        difficulty="beginner",
        duration_minutes=50,
        tags=("vue", "前端", "组件", "响应式"),
    ),
    CuratedResource(
        title="Vue 3 互动教程",
        url="https://cn.vuejs.org/tutorial/",
        summary="通过交互式练习快速掌握 Vue 3 模板语法、组件通信与状态管理。",
        difficulty="beginner",
        duration_minutes=30,
        tags=("vue", "前端", "模板", "组件"),
    ),
    CuratedResource(
        title="JavaScript 指南 — MDN Web Docs",
        url="https://developer.mozilla.org/zh-CN/docs/Web/JavaScript/Guide",
        summary="MDN 的 JavaScript 系统指南，覆盖语法、异步编程与 DOM 操作。",
        difficulty="beginner",
        duration_minutes=60,
        tags=("javascript", "前端", "语法", "异步", "dom"),
    ),
    CuratedResource(
        title="TypeScript 手册",
        url="https://www.typescriptlang.org/docs/handbook/intro.html",
        summary="TypeScript 官方手册，介绍类型系统、接口、泛型与工程配置。",
        difficulty="intermediate",
        duration_minutes=50,
        tags=("typescript", "前端", "类型"),
    ),
    CuratedResource(
        title="scikit-learn 用户指南",
        url="https://scikit-learn.org/stable/user_guide.html",
        summary="scikit-learn 官方用户指南，覆盖分类、回归、聚类、模型评估与流水线。",
        difficulty="intermediate",
        duration_minutes=60,
        tags=("scikit-learn", "机器学习", "分类", "回归", "模型"),
    ),
    CuratedResource(
        title="动手学深度学习",
        url="https://zh.d2l.ai/",
        summary="开源深度学习教材，理论与代码结合，适合系统学习机器学习与深度学习。",
        difficulty="intermediate",
        duration_minutes=120,
        tags=("深度学习", "机器学习", "神经网络", "pytorch"),
    ),
    CuratedResource(
        title="PyTorch 教程",
        url="https://pytorch.org/tutorials/",
        summary="PyTorch 官方教程，从张量基础到神经网络训练与部署。",
        difficulty="intermediate",
        duration_minutes=90,
        tags=("pytorch", "深度学习", "神经网络", "模型"),
    ),
    CuratedResource(
        title="提问的智慧（中文版）",
        url="https://github.com/ryanhanwu/How-To-Ask-Questions-The-Smart-Way/blob/main/README-zh_CN.md",
        summary="经典技术提问指南：如何描述问题、提供最小复现与已尝试的方案，提升求助效率。",
        difficulty="beginner",
        duration_minutes=15,
        tags=("学习方法", "提问", "通用", "调试", "问题"),
    ),
)

_FALLBACK_TITLES = (
    "Python 官方教程（中文）",
    "菜鸟教程：Python3 教程",
    "提问的智慧（中文版）",
)


def _tag_matches(tag: str, text: str) -> bool:
    t = tag.lower().strip()
    if not t:
        return False
    return t in text


def _tag_matches_token(tag: str, token: str) -> bool:
    t = tag.lower().strip()
    value = token.lower().strip()
    if not t or not value:
        return False
    if t in value:
        return True
    return len(value) >= 2 and len(value) <= 12 and value in t


def _level_bonus(resource_level: str, user_level: str) -> int:
    order = {"beginner": 0, "intermediate": 1, "advanced": 2}
    if resource_level == user_level:
        return 2
    if abs(order.get(resource_level, 0) - order.get(user_level, 0)) == 1:
        return 1
    return 0


def match_curated(
    unit_title: str,
    knowledge_points: list[str] | None,
    objectives: list[str] | None = None,
    level: str = "beginner",
    limit: int = 4,
) -> list[tuple[CuratedResource, float, str]]:
    """按单元标题、知识点与学习目标匹配精选资源，返回 (资源, 推荐分, 推荐理由)。"""
    kps = [str(kp).strip() for kp in (knowledge_points or []) if str(kp).strip()]
    objs = [str(obj).strip() for obj in (objectives or []) if str(obj).strip()]
    tokens = [item for item in [unit_title, *kps, *objs] if item and item.strip()]
    token_lowers = [token.lower() for token in tokens]
    full_text = " ".join(token_lowers)

    scored: list[tuple[CuratedResource, float, str]] = []
    for resource in CATALOG:
        matched_tags: list[str] = []
        weight = 0
        for tag in resource.tags:
            tag_lower = tag.lower()
            hit = _tag_matches(tag_lower, full_text) or any(
                _tag_matches_token(tag_lower, token) for token in token_lowers
            )
            if not hit:
                continue
            matched_tags.append(tag)
            weight += _GENERIC_WEIGHT if tag in _GENERIC_TAGS else _SPECIFIC_WEIGHT
        if weight < _SPECIFIC_WEIGHT:
            # 至少命中一个具体主题标签，避免仅凭「基础」「语法」等泛化词匹配
            continue

        matched_kps = [
            kp
            for kp in kps
            if any(_tag_matches_token(tag, kp) for tag in resource.tags)
        ]
        bonus = _level_bonus(resource.difficulty, level)
        score = min(100.0, round(40 + weight * 2 + bonus * 2, 1))

        parts: list[str] = []
        if matched_kps:
            parts.append(f"对应知识点「{'、'.join(matched_kps[:2])}」")
        else:
            parts.append(f"覆盖「{'、'.join(matched_tags[:2])}」主题")
        if resource.difficulty == level:
            parts.append(f"难度与你的{LEVEL_LABELS.get(level, '当前')}水平匹配")
        else:
            parts.append(f"适合{DIFFICULTY_LABELS.get(resource.difficulty, resource.difficulty)}阶段")
        parts.append(f"预计 {resource.duration_minutes} 分钟")
        reason = "；".join(parts) + "。"

        scored.append((resource, score, reason))

    scored.sort(key=lambda item: (-item[1], item[0].duration_minutes, item[0].title))
    if not scored:
        fallback = [item for item in CATALOG if item.title in _FALLBACK_TITLES]
        return [
            (
                resource,
                30.0 - index,
                f"通用入门资源；适合打基础；预计 {resource.duration_minutes} 分钟。",
            )
            for index, resource in enumerate(fallback[: max(1, min(limit, 3))])
        ]
    return scored[: max(1, limit)]


def build_fallback_explanation(
    unit_title: str, knowledge_points: list[str] | None, level: str = "beginner"
) -> str:
    """AI 服务不可用时的本地讲解模板，保证资源推荐仍有可读内容。"""
    kps = [str(kp).strip() for kp in (knowledge_points or []) if str(kp).strip()]
    kp_text = "、".join(kps) if kps else unit_title
    points = [
        f"先明确本单元要解决的问题，把「{kp_text}」拆成 2–3 个可验证的小目标。",
        "结合官方文档或教程运行一个最小示例，观察每一步的输入与输出。",
        "学完后用自己的话总结要点，并完成配套练习检验掌握情况。",
    ]
    lines = [
        f"### {unit_title}",
        "",
        f"**核心概念**：本单元围绕「{kp_text}」展开，建议按「理解概念 → 最小示例 → 练习巩固」的顺序学习。",
        "",
        "### 学习要点",
    ]
    lines.extend(f"{index}. {point}" for index, point in enumerate(points, start=1))
    lines.extend(
        [
            "",
            "### 常见误区",
            "- 只看不练，忽略动手验证。",
            "- 遇到报错不读错误信息，直接跳过。",
            "",
            f"> 本讲解由本地模板生成（适合{LEVEL_LABELS.get(level, '当前')}水平），AI 服务恢复后会自动更新。",
        ]
    )
    return "\n".join(lines)
