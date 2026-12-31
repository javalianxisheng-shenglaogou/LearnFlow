"""本地 Mock 导师：不调用外部模型，基于学习上下文与内置知识生成可流式输出的回答。

用于未配置 AI 密钥时跑通答疑闭环与功能测试；接入真实模型后由
``OpenAICompatibleProvider`` 替换，接口与输出格式保持一致。
"""
from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass

from app.ai.base import AIProvider, ChatRequest
from app.ai.note_rules import build_note_payload
from app.ai.report_rules import build_report_payload
from app.ai.review_rules import build_review_payload

CHUNK_SIZE = 18
CHUNK_DELAY_SECONDS = 0.008


@dataclass(frozen=True)
class _Topic:
    keys: tuple[str, ...]
    concept: str
    points: tuple[str, ...]
    code: str = ""
    code_lang: str = "python"
    pitfalls: tuple[str, ...] = ()
    guided: tuple[str, ...] = ()
    next_step: str = ""


_TOPICS: tuple[_Topic, ...] = (
    _Topic(
        keys=("学习计划", "怎么学", "如何学", "安排", "规划", "计划", "进度"),
        concept="围绕「{goal}」，建议按「当前单元 → 薄弱知识点 → 练习巩固」的节奏推进学习。",
        points=(
            "先完成当前推荐单元「{unit}」，把新知识点过一遍并动手练习。",
            "每天安排 25–40 分钟专注学习，学完后用自己的话总结 2–3 条要点。",
            "针对薄弱知识点「{weak}」各做 1–2 道基础练习，确认不再卡壳。",
            "每周末复盘一次：完成了哪些单元、哪些地方仍然模糊，再决定下周重点。",
        ),
        pitfalls=("只看不练，进度条涨了但掌握度没涨", "一次安排太多内容，导致无法坚持"),
        guided=(
            "你这周能拿出几个完整的学习时段？每个时段大概多长？",
            "当前单元里，哪一个小节你最没有把握？",
            "如果只能先补一个薄弱知识点，你会选「{weak}」中的哪一个？",
        ),
        next_step="打开「学习路径」页，从当前推荐单元开始，完成后回到仪表盘看看进度变化。",
    ),
    _Topic(
        keys=("推导式", "comprehension"),
        concept="列表推导式用一行代码从可迭代对象生成新列表，语法是 `[表达式 for 变量 in 可迭代对象 if 条件]`。",
        points=(
            "`for` 部分负责遍历可迭代对象，`if` 部分负责筛选，`表达式` 决定每个元素的新值。",
            "推导式适合「简单转换 + 筛选」，逻辑复杂时优先写普通循环，可读性更好。",
            "除列表外还有集合推导式 `{...}` 和字典推导式 `{k: v ...}`。",
        ),
        code=(
            "squares = [x * x for x in range(1, 6)]\n"
            "print(squares)  # [1, 4, 9, 16, 25]\n\n"
            "even_squares = [x * x for x in range(1, 11) if x % 2 == 0]\n"
            "print(even_squares)  # [4, 16, 36, 64, 100]"
        ),
        pitfalls=("把有副作用的操作写进推导式", "嵌套推导式过深导致难以阅读"),
        guided=(
            "如果不用推导式，你会怎么用普通 for 循环实现同样的结果？",
            "`if` 条件应该放在 `for` 前面还是后面？",
            "试着把 `range(1, 6)` 改成 `range(1, 11)`，预测输出会怎样变化？",
        ),
        next_step="亲手改写上面的示例：筛选出 1–20 中所有 3 的倍数并求平方。",
    ),
    _Topic(
        keys=("元组", "tuple", "列表和元组", "列表与元组"),
        concept="列表（list）是可变的序列，元组（tuple）是不可变的序列；需要频繁修改用列表，需要保护数据不被修改或作为字典键时用元组。",
        points=(
            "列表用方括号 `[]`，支持增删改；元组用圆括号 `()`，创建后不能修改元素。",
            "元组可以作为字典的键，列表不可以（因为列表不可哈希）。",
            "两者都支持索引、切片、解包和遍历，很多函数返回的其实是元组。",
        ),
        code=(
            "nums = [1, 2, 3]\n"
            "nums.append(4)          # 列表可以修改\n"
            "point = (10, 20)\n"
            "x, y = point            # 元组支持解包\n"
            "print(nums, point, x, y)"
        ),
        pitfalls=("误以为元组完全不能包含可变对象", "在需要修改的场景下选了元组导致反复转换类型"),
        guided=(
            "你希望这份数据在创建后被修改吗？如果不需要，哪种类型更合适？",
            "为什么列表不能作为字典的键，而元组可以？",
            "试着写出一个用元组保存坐标、用列表保存坐标集合的小例子。",
        ),
        next_step="列出你最近写过的代码里哪些数据应该是「不可变」的，并尝试改成元组。",
    ),
    _Topic(
        keys=("字典", "dict"),
        concept="字典用键值对存储数据，通过键可以在平均 O(1) 时间内查找对应的值。",
        points=(
            "用 `{}` 或 `dict()` 创建，键必须是可哈希的不可变对象（如字符串、数字、元组）。",
            "常用操作：`d[key]` 取值、`d.get(key, default)` 安全取值、`d.items()` 遍历键值对。",
            "Python 3.7+ 的字典会保持插入顺序。",
        ),
        code=(
            "scores = {\"alice\": 90, \"bob\": 85}\n"
            "scores[\"carol\"] = 92\n"
            "for name, score in scores.items():\n"
            "    print(f\"{name}: {score}\")\n"
            "print(scores.get(\"dave\", 0))  # 不存在的键返回默认值 0"
        ),
        pitfalls=("直接用 `d[key]` 读取不存在的键导致 KeyError", "用可变对象（如列表）作为键"),
        guided=(
            "你的数据里，哪一部分适合作为「键」，哪一部分适合作为「值」？",
            "如果键可能不存在，用 `d[key]` 和 `d.get(key)` 有什么区别？",
            "如何统计一段文本中每个单词出现的次数？",
        ),
        next_step="用字典实现一个简单的词频统计：统计一句话中每个单词出现的次数。",
    ),
    _Topic(
        keys=("函数", "def ", "参数", "返回值"),
        concept="函数把一段可复用的逻辑封装起来，通过参数接收输入、通过 return 返回结果。",
        points=(
            "用 `def 函数名(参数):` 定义函数，函数体需要缩进。",
            "参数可以有默认值，也可以用关键字参数调用，提高可读性。",
            "`return` 会结束函数并返回结果；没有 `return` 时返回 `None`。",
        ),
        code=(
            "def average(numbers):\n"
            "    if not numbers:\n"
            "        return 0\n"
            "    return sum(numbers) / len(numbers)\n\n"
            "print(average([80, 90, 100]))  # 90.0"
        ),
        pitfalls=("可变对象（如列表）作为默认参数导致多次调用共享同一对象", "混淆 print 输出与 return 返回值"),
        guided=(
            "这个函数需要哪些输入？你希望它返回什么？",
            "如果输入为空列表，函数应该返回什么？",
            "把函数拆成「校验输入 → 计算 → 返回结果」三步，你会怎么组织？",
        ),
        next_step="把示例改写成「求最大值」的函数，并补上空列表的边界处理。",
    ),
    _Topic(
        keys=("循环", "for ", "while", "遍历"),
        concept="循环用于重复执行同一段逻辑：`for` 适合遍历可迭代对象，`while` 适合在条件满足时持续执行。",
        points=(
            "`for 变量 in 可迭代对象:` 依次取出每个元素，适合列表、字符串、range、字典等。",
            "`while 条件:` 在条件为真时重复执行，务必确保循环内有让条件变化的语句。",
            "`break` 提前结束循环，`continue` 跳过本次迭代。",
        ),
        code=(
            "total = 0\n"
            "for number in range(1, 101):\n"
            "    total += number\n"
            "print(total)  # 5050\n\n"
            "count = 3\n"
            "while count > 0:\n"
            "    print(count)\n"
            "    count -= 1"
        ),
        pitfalls=("while 循环忘记更新条件导致死循环", "在遍历列表的同时修改列表长度"),
        guided=(
            "你需要在循环开始前准备哪些变量？循环结束后它们应该是什么值？",
            "用 for 和 while 分别实现，哪个更自然？",
            "如果要在满足某个条件时提前结束，应该用哪个关键字？",
        ),
        next_step="用循环打印九九乘法表，并尝试只用一层循环完成。",
    ),
    _Topic(
        keys=("异常", "报错", "错误", "traceback", "调试", "bug"),
        concept="异常处理让程序在出错时给出可读提示并继续运行：用 `try / except / else / finally` 捕获和处理异常。",
        points=(
            "先看 traceback 的最后一行，确认异常类型和错误信息。",
            "只捕获你能处理的异常类型，避免裸 `except:` 吞掉所有问题。",
            "必要时用 `raise` 重新抛出或自定义异常，并记录足够的上下文。",
        ),
        code=(
            "def parse_age(text):\n"
            "    try:\n"
            "        age = int(text)\n"
            "    except ValueError:\n"
            "        print(f\"无法解析年龄：{text!r}\")\n"
            "        return None\n"
            "    if age < 0:\n"
            "        raise ValueError(\"年龄不能为负数\")\n"
            "    return age\n\n"
            "print(parse_age(\"18\"))   # 18\n"
            "print(parse_age(\"abc\"))  # 提示后返回 None"
        ),
        pitfalls=("捕获异常后什么都不做，导致问题被隐藏", "try 块范围过大，把无关代码也包进去"),
        guided=(
            "traceback 的最后一行说了什么？异常类型是什么？",
            "这个错误是输入问题、逻辑问题还是环境问题？",
            "如果这个错误再次发生，你希望程序给出什么提示？",
        ),
        next_step="把最近遇到的一次报错贴出来，先读 traceback 最后一行，再定位到具体代码行。",
    ),
    _Topic(
        keys=("pandas", "dataframe", "数据分析", "数据清洗", "缺失值"),
        concept="Pandas 的核心是 DataFrame（二维表格）与 Series（一列数据），常用流程是「读取 → 查看 → 清洗 → 分析 → 可视化」。",
        points=(
            "用 `pd.read_csv()` 读取数据后，先用 `head()`、`info()`、`describe()` 了解数据概况。",
            "清洗阶段重点处理缺失值（`dropna` / `fillna`）、重复值（`drop_duplicates`）和类型转换。",
            "分析阶段用布尔索引筛选、`groupby` 分组聚合、`sort_values` 排序。",
        ),
        code=(
            "import pandas as pd\n\n"
            "df = pd.read_csv(\"sales.csv\")\n"
            "print(df.info())\n"
            "df = df.drop_duplicates()\n"
            "df[\"amount\"] = df[\"amount\"].fillna(0)\n"
            "summary = df.groupby(\"category\")[\"amount\"].sum().sort_values(ascending=False)\n"
            "print(summary)"
        ),
        pitfalls=("在原始数据上直接修改导致无法复现", "忽略数据类型导致分组或计算异常"),
        guided=(
            "这份数据有哪些列？每一列的数据类型和含义是什么？",
            "缺失值出现在哪些列？是删除还是填充更合理？",
            "你希望按什么维度分组，计算什么指标？",
        ),
        next_step="找一份 CSV 数据，完成一次「读取 → 清洗 → 分组统计」的最小流程。",
    ),
    _Topic(
        keys=("fastapi", "路由", "接口", "后端", "rest", "http"),
        concept="FastAPI 用类型标注和 Pydantic 模型定义接口：路由负责接收请求，模型负责校验参数，返回模型负责序列化响应。",
        points=(
            "用 `@app.get(\"/path\")` 定义路由，路径参数和查询参数会自动校验。",
            "请求体用 Pydantic 模型声明，FastAPI 会自动生成 OpenAPI 文档。",
            "用 `Depends` 组织数据库会话、鉴权等公共依赖。",
        ),
        code=(
            "from fastapi import FastAPI\n"
            "from pydantic import BaseModel\n\n"
            "app = FastAPI()\n\n"
            "class Item(BaseModel):\n"
            "    name: str\n"
            "    price: float\n\n"
            "@app.post(\"/items\")\n"
            "def create_item(item: Item):\n"
            "    return {\"message\": \"created\", \"item\": item}"
        ),
        code_lang="python",
        pitfalls=("把业务逻辑全部写在路由函数里", "忽略响应模型导致返回多余字段"),
        guided=(
            "这个接口的输入是什么？需要哪些字段校验？",
            "接口成功和失败时分别应该返回什么状态码和结构？",
            "哪些逻辑可以抽成依赖或服务层，让路由保持轻薄？",
        ),
        next_step="打开 `/docs`，用 Swagger 页面实际调用一次你写的接口，观察请求与响应结构。",
    ),
    _Topic(
        keys=("vue", "组件", "响应式", "前端", "pinia", "router"),
        concept="Vue 3 的核心是响应式数据驱动视图：用 `ref` / `reactive` 管理状态，用组件拆分界面，用 props 与事件完成通信。",
        points=(
            "`ref` 适合基本类型和需要整体替换的对象，模板中自动解包。",
            "`computed` 派生状态、`watch` 响应变化执行副作用，避免手动同步。",
            "组件通过 props 接收数据、通过 emit 通知父组件，状态跨页面共享用 Pinia。",
        ),
        code=(
            "<script setup lang=\"ts\">\n"
            "import { computed, ref } from 'vue'\n\n"
            "const count = ref(0)\n"
            "const double = computed(() => count.value * 2)\n"
            "</script>\n\n"
            "<template>\n"
            "  <button @click=\"count++\">count: {{ count }}</button>\n"
            "  <p>double: {{ double }}</p>\n"
            "</template>"
        ),
        code_lang="vue",
        pitfalls=("直接修改 props", "在模板里写过多逻辑导致难以维护"),
        guided=(
            "这个页面有哪些独立的数据和交互？哪些可以拆成子组件？",
            "哪些值是「派生」出来的，可以用 computed 而不是手动维护？",
            "子组件需要向父组件传递什么信息？",
        ),
        next_step="把上面的计数器改成子组件，通过 props 传入初始值、通过 emit 通知父组件。",
    ),
    _Topic(
        keys=("python", "代码", "编程", "语法"),
        concept="学习 Python 语法时，建议围绕「变量与类型 → 流程控制 → 数据结构 → 函数 → 小项目」的顺序推进，每学一个概念都配上可运行示例。",
        points=(
            "先把一个最小示例跑起来，再逐行修改观察输出变化。",
            "遇到报错先读最后一行异常类型和错误信息。",
            "每学完一个知识点，用自己的话写 3 行总结并做 1 道小练习。",
        ),
        code=(
            "def greet(name: str) -> str:\n"
            "    return f\"你好，{name}！欢迎学习 Python。\"\n\n"
            "print(greet(\"同学\"))"
        ),
        pitfalls=("只看视频不动手", "复制代码但不理解每一行的作用"),
        guided=(
            "你现在卡住的是语法、概念还是不知道怎么写代码？",
            "能不能把问题缩小到一个最小示例？",
            "如果让你给这段代码加一行打印，你会加在哪里来观察程序状态？",
        ),
        next_step="把示例代码复制到本地运行，修改 greeting 文案并增加一个参数试试。",
    ),
)

_LEVEL_LABELS = {"beginner": "零基础", "intermediate": "有一定基础", "advanced": "比较熟练"}


def _match_topic(question: str) -> _Topic | None:
    text = question.lower()
    for topic in _TOPICS:
        if any(key.lower() in text for key in topic.keys):
            return topic
    return None


def _fill(template: str, context: dict) -> str:
    goal = (context.get("goal") or {}).get("title") or "当前学习目标"
    unit = (context.get("current_unit") or {}).get("title") or "当前学习单元"
    weak_list = context.get("weak_knowledge_points") or []
    weak = "、".join(weak_list[:3]) if weak_list else "近期学习内容"
    return template.replace("{goal}", goal).replace("{unit}", unit).replace("{weak}", weak)


def _context_block(context: dict) -> str:
    parts: list[str] = []
    unit = context.get("current_unit") or {}
    goal = context.get("goal") or {}
    weak = context.get("weak_knowledge_points") or []
    if unit:
        kps = "、".join(unit.get("knowledge_points") or [])
        parts.append(
            f"你当前正在学习单元「{unit.get('title', '')}」"
            f"（阶段：{unit.get('stage', '')}，知识点：{kps}）"
        )
    elif goal:
        parts.append(f"你的当前学习目标是「{goal.get('title', '')}」")
    if weak:
        parts.append(f"最近需要加强的知识点：{'、'.join(weak[:4])}")
    if not parts:
        return ""
    return "**结合你的学习情况**：" + "；".join(parts) + "。"


def _search_block(request: ChatRequest) -> str:
    citations = request.citations or []
    search_ctx = (request.context or {}).get("search") or {}
    if citations:
        lines = ["### 联网资料参考"]
        for item in citations[:4]:
            lines.append(f"- [{item.get('index')}] 《{item.get('title', '')}》：{item.get('snippet', '')}")
        lines.append("")
        lines.append("> 以上是本次联网搜索返回的来源，正文中的 [编号] 对应这些资料，可点击查看原文。")
        return "\n".join(lines)
    if search_ctx.get("requested") and not search_ctx.get("used"):
        error = search_ctx.get("error") or "搜索服务暂不可用"
        return f"> 注：本次联网搜索未成功（{error}），以下回答基于学习上下文与本地知识。"
    return ""


def _guided_answer(question: str, context: dict, topic: _Topic | None, request: ChatRequest) -> str:
    context_line = _context_block(context)
    if topic is not None:
        questions = topic.guided or (
            "这个问题涉及的核心概念是什么？",
            "你能举一个最小例子来验证自己的理解吗？",
            "如果结果不符合预期，你打算怎么定位问题？",
        )
        hint = _fill(topic.points[0], context) if topic.points else ""
        concept_line = _fill(topic.concept, context)
    else:
        questions = (
            "你能用自己的话把这个问题复述一遍，并标出已知条件和目标吗？",
            "这个问题涉及的核心概念是什么？你目前对它的理解是什么？",
            "如果只保留一个最小示例，你会怎么构造它？",
        )
        hint = "先回到定义和最小示例，确认每一步的输入与输出，再逐步增加复杂度。"
        concept_line = f"关于「{question}」，可以按「澄清概念 → 最小示例 → 对比辨析 → 练习巩固」的顺序来理解和掌握。"

    lines = [
        "先别急着看完整答案，我们一步步把这个问题的思路理清。",
        "",
        f"**你问的是**：{question}",
        "",
        f"**核心概念**：{concept_line}",
        "",
    ]
    if context_line:
        lines.extend([context_line, ""])
    lines.append("### 先思考这几个问题")
    for index, item in enumerate(questions, start=1):
        lines.append(f"{index}. {_fill(item, context)}")
    lines.extend(["", "### 一点提示", _fill(hint, context)])
    if topic is not None and topic.code:
        lines.extend(
            [
                "",
                "可以先运行下面的最小示例，观察输出后再自己改写：",
                "",
                f"```{topic.code_lang}",
                topic.code,
                "```",
            ]
        )
    lines.extend(
        [
            "",
            "> 当前是「引导式」回答。如果想直接看完整思路和示例，可以把回答模式切换为「直接解答」。",
        ]
    )
    search_block = _search_block(request)
    if search_block:
        lines.extend(["", search_block])
    return "\n".join(lines)


def _direct_answer(question: str, context: dict, topic: _Topic | None, request: ChatRequest) -> str:
    context_line = _context_block(context)
    if topic is not None:
        concept = _fill(topic.concept, context)
        points = [_fill(point, context) for point in topic.points]
        code = topic.code
        code_lang = topic.code_lang
        pitfalls = list(topic.pitfalls) or ("只看不练，缺少动手验证",)
        next_step = _fill(topic.next_step, context) if topic.next_step else "把示例亲手运行一遍，并尝试修改条件观察结果。"
    else:
        concept = f"关于「{question}」，可以按「澄清概念 → 最小示例 → 对比辨析 → 练习巩固」的顺序来理解和掌握。"
        points = [
            "先用自己的话复述问题，明确已知条件和目标。",
            "回到教材或官方文档，找到核心定义与最小示例。",
            "动手写一个最小可运行示例，观察结果并尝试修改。",
            "把仍然卡住的地方整理成更具体的问题继续追问。",
        ]
        code = ""
        code_lang = "python"
        pitfalls = ("只记结论不理解过程", "跳过最小示例直接做复杂任务")
        next_step = "把上面的步骤落到纸面或代码里，先完成一个最小验证。"

    lines = [f"**核心结论**：{concept}", ""]
    if context_line:
        lines.extend([context_line, ""])
    lines.append("### 分步讲解")
    for index, point in enumerate(points, start=1):
        lines.append(f"{index}. {point}")
    if code:
        lines.extend(["", "### 示例", "", f"```{code_lang}", code, "```"])
    lines.extend(["", "### 常见误区"])
    for item in pitfalls:
        lines.append(f"- {item}")
    lines.extend(["", "### 下一步建议", f"- {next_step}"])
    search_block = _search_block(request)
    if search_block:
        lines.extend(["", search_block])
    return "\n".join(lines)


def _resource_explanation(context: dict) -> str:
    """为资源推荐生成单元知识讲解（Markdown），按主题包组织内容。"""
    unit_title = str(context.get("unit_title") or "当前学习单元")
    kps = [str(kp) for kp in (context.get("knowledge_points") or []) if str(kp).strip()]
    level = str(context.get("level") or "beginner")
    topic = _match_topic(unit_title + " " + " ".join(kps))
    fill_context = {
        "goal": {"title": "当前学习目标"},
        "current_unit": {"title": unit_title},
        "weak_knowledge_points": kps,
    }
    if topic is not None:
        concept = _fill(topic.concept, fill_context)
        points = [_fill(point, fill_context) for point in topic.points]
        pitfalls = list(topic.pitfalls) or ("只看不练，缺少动手验证",)
        next_step = (
            _fill(topic.next_step, fill_context)
            if topic.next_step
            else "把示例亲手运行一遍，并尝试修改条件观察结果。"
        )
        code = topic.code
        code_lang = topic.code_lang
    else:
        kp_text = "、".join(kps) if kps else unit_title
        concept = f"本单元围绕「{kp_text}」展开，建议按「理解概念 → 最小示例 → 练习巩固」的顺序学习。"
        points = [
            f"先明确「{kp_text}」要解决的问题，并拆成 2–3 个可验证的小目标。",
            "结合教程运行一个最小示例，观察每一步的输入与输出。",
            "学完后用自己的话总结要点，并完成配套练习检验掌握情况。",
        ]
        pitfalls = ("只看不练，忽略动手验证", "遇到报错不读错误信息，直接跳过")
        next_step = "写一个最小示例并尝试修改参数，观察输出变化。"
        code = ""
        code_lang = "python"

    lines = [
        f"### {unit_title}",
        "",
        f"**核心概念**：{concept}",
        "",
        "### 学习要点",
    ]
    lines.extend(f"{index}. {point}" for index, point in enumerate(points, start=1))
    if code:
        lines.extend(["", "### 最小示例", "", f"```{code_lang}", code, "```"])
    lines.extend(["", "### 常见误区"])
    lines.extend(f"- {item}" for item in pitfalls)
    lines.extend(
        [
            "",
            "### 动手建议",
            f"- {next_step}",
            "",
            f"> 本讲解由 AI 生成（Mock 导师），适合{_LEVEL_LABELS.get(level, '当前')}水平，仅供学习参考。",
        ]
    )
    return "\n".join(lines)


class MockTutorProvider(AIProvider):
    """本地 Mock 导师：规则化生成引导式/直接解答回答，支持引用与学习上下文。"""

    name = "mock"
    model = "mock-tutor"

    def build_answer(self, request: ChatRequest) -> str:
        context = request.context or {}
        if request.scene == "resource_explain":
            return _resource_explanation(context)
        if request.scene == "code_review":
            payload = build_review_payload(
                str(context.get("code", "")),
                language=str(context.get("language", "python")),
                problem_title=str(context.get("problem_title", "")),
                status=str(context.get("status", "failed")),
                passed_count=int(context.get("passed_count", 0)),
                total_count=int(context.get("total_count", 0)),
            )
            return json.dumps(payload, ensure_ascii=False)
        if request.scene == "weekly_report":
            return json.dumps(
                build_report_payload(context.get("stats") or {}), ensure_ascii=False
            )
        if request.scene == "study_note":
            return json.dumps(
                build_note_payload(context.get("note_data") or {}), ensure_ascii=False
            )
        question = ""
        for message in reversed(request.messages):
            if message.role == "user":
                question = message.content.strip()
                break
        if not question:
            question = "（空问题）"
        topic = _match_topic(question)
        if request.answer_mode == "direct":
            return _direct_answer(question, context, topic, request)
        return _guided_answer(question, context, topic, request)

    def stream(self, request: ChatRequest) -> Iterator[str]:
        answer = self.build_answer(request)
        for start in range(0, len(answer), CHUNK_SIZE):
            yield answer[start : start + CHUNK_SIZE]
            if CHUNK_DELAY_SECONDS > 0:
                time.sleep(CHUNK_DELAY_SECONDS)
