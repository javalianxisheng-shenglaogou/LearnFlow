"""练习题生成器（本地模板 + 通用兜底），输出统一 QuestionDraft Schema 供校验入库。

当前为无密钥可用的本地出题器，后续接入真实 AI 时沿用同一 Schema 校验；
每个知识点都至少能生成单选、多选、判断、填空、简答五种题型。
"""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.exercise import Difficulty, ExerciseType, OptionOut

ALL_TYPES: tuple[str, ...] = ("single", "multiple", "judgment", "fill", "short_answer")
DIFFICULTY_CYCLE: tuple[str, ...] = ("easy", "medium", "hard")


class QuestionDraft(BaseModel):
    """结构化题目草案：生成后必须通过本 Schema 校验才能入库。"""

    type: ExerciseType
    stem: str = Field(min_length=4, max_length=1000)
    options: list[OptionOut] = Field(default_factory=list)
    answer: str = Field(min_length=1, max_length=2000)
    answer_aliases: list[str] = Field(default_factory=list)
    rubric: list[dict] = Field(default_factory=list)
    explanation: str = Field(min_length=4, max_length=2000)
    difficulty: Difficulty = "medium"
    knowledge_points: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def check_shape(self) -> "QuestionDraft":
        if self.type in ("single", "multiple"):
            if len(self.options) < 2:
                raise ValueError("选择题至少需要 2 个选项")
            keys = [option.key.upper() for option in self.options]
            if len(set(keys)) != len(keys):
                raise ValueError("选项标识不能重复")
            answer_keys = {char.upper() for char in re.findall(r"[a-zA-Z]", self.answer)}
            if not answer_keys or not answer_keys.issubset(set(keys)):
                raise ValueError("答案必须是有效选项标识")
            if self.type == "single" and len(answer_keys) != 1:
                raise ValueError("单选题答案只能有一个选项")
        elif self.type == "judgment":
            if self.answer not in ("true", "false"):
                raise ValueError("判断题答案必须为 true 或 false")
        elif self.type == "fill":
            if not self.answer.strip():
                raise ValueError("填空题参考答案不能为空")
        elif self.type == "short_answer":
            if not self.rubric:
                raise ValueError("简答题必须提供评分要点 rubric")
            for point in self.rubric:
                if not point.get("point") or not point.get("keywords"):
                    raise ValueError("评分要点必须包含 point 与 keywords")
        return self


# ---------------------------------------------------------------------------
# 构造辅助
# ---------------------------------------------------------------------------
def _options(pairs: tuple[tuple[str, str], ...]) -> list[dict]:
    return [{"key": key, "text": text} for key, text in pairs]


def _single(
    stem: str,
    options: tuple[tuple[str, str], ...],
    answer: str,
    explanation: str,
    difficulty: str = "medium",
) -> dict:
    return {
        "type": "single",
        "stem": stem,
        "options": _options(options),
        "answer": answer,
        "explanation": explanation,
        "difficulty": difficulty,
    }


def _multi(
    stem: str,
    options: tuple[tuple[str, str], ...],
    answer: str,
    explanation: str,
    difficulty: str = "medium",
) -> dict:
    return {
        "type": "multiple",
        "stem": stem,
        "options": _options(options),
        "answer": answer,
        "explanation": explanation,
        "difficulty": difficulty,
    }


def _judge(stem: str, answer: str, explanation: str, difficulty: str = "easy") -> dict:
    return {
        "type": "judgment",
        "stem": stem,
        "answer": answer,
        "explanation": explanation,
        "difficulty": difficulty,
    }


def _fill(
    stem: str,
    answer: str,
    explanation: str,
    aliases: tuple[str, ...] = (),
    difficulty: str = "easy",
) -> dict:
    return {
        "type": "fill",
        "stem": stem,
        "answer": answer,
        "answer_aliases": list(aliases),
        "explanation": explanation,
        "difficulty": difficulty,
    }


def _short(
    stem: str,
    reference: str,
    rubric: tuple[tuple[str, tuple[str, ...], float], ...],
    explanation: str,
    difficulty: str = "medium",
) -> dict:
    return {
        "type": "short_answer",
        "stem": stem,
        "answer": reference,
        "rubric": [
            {"point": point, "keywords": list(keywords), "weight": weight}
            for point, keywords, weight in rubric
        ],
        "explanation": explanation,
        "difficulty": difficulty,
    }


# ---------------------------------------------------------------------------
# 精选主题题库
# ---------------------------------------------------------------------------
_PACKS: list[tuple[tuple[str, ...], list[dict]]] = [
    (
        ("变量", "数据类型", "运算符", "输入输出", "基础语法"),
        [
            _single(
                "在 Python 中，表达式 `3 / 2` 的结果是什么？",
                (("A", "1"), ("B", "1.5"), ("C", "2"), ("D", "报错")),
                "B",
                "Python 3 中 `/` 是真除法，结果为浮点数 1.5；`//` 才是整除。",
                "easy",
            ),
            _multi(
                "下列哪些是 Python 的内置基本数据类型？",
                (("A", "int"), ("B", "str"), ("C", "list"), ("D", "table")),
                "A,B,C",
                "int、str、list 都是 Python 内置类型，table 不是 Python 内置类型。",
                "easy",
            ),
            _judge(
                "在 Python 中，变量在使用前必须先声明类型。",
                "false",
                "Python 是动态类型语言，变量在赋值时自动确定类型，无需显式声明。",
                "easy",
            ),
            _fill(
                "在 Python 中，`input()` 函数返回的数据类型是____。",
                "str",
                "input() 始终返回字符串，需要数字时可用 int() 或 float() 转换。",
                ("字符串", "string"),
            ),
            _short(
                "请解释 Python 中「变量与数据类型」的关系，并举例说明为什么需要类型转换。",
                "变量是存储数据的名字，数据类型决定该数据可以参与哪些运算。例如 input() 返回字符串，做算术运算前需要用 int() 或 float() 转换。",
                (
                    ("说明变量是数据的名字/引用", ("变量", "名字", "引用", "存储", "指向"), 35),
                    ("说明类型决定可执行的操作", ("类型", "运算", "操作", "决定", "区分"), 35),
                    ("给出类型转换示例", ("int", "float", "str", "转换", "input"), 30),
                ),
                "变量是数据的引用，类型决定可执行的操作；input() 返回 str，做算术前需要 int()/float() 转换。",
            ),
        ],
    ),
    (
        ("列表", "元组", "集合"),
        [
            _single(
                "下列哪种 Python 数据结构是不可变的？",
                (("A", "list"), ("B", "dict"), ("C", "tuple"), ("D", "set")),
                "C",
                "元组（tuple）创建后不能修改元素；list、dict、set 都是可变对象。",
                "easy",
            ),
            _multi(
                "关于列表和元组的区别，下列说法正确的有哪些？",
                (
                    ("A", "列表可变，元组不可变"),
                    ("B", "元组可以作为字典的键"),
                    ("C", "列表支持 append 操作"),
                    ("D", "元组不能遍历"),
                ),
                "A,B,C",
                "列表可变且支持 append；元组不可变、可哈希，能作为字典的键，也可以正常遍历。",
                "medium",
            ),
            _judge(
                "集合（set）中的元素可以重复。",
                "false",
                "集合会自动去重，元素唯一且要求可哈希。",
                "easy",
            ),
            _fill(
                "表达式 `len([1, 2, 3])` 的值是____。",
                "3",
                "len() 返回容器中元素的个数，列表 [1, 2, 3] 有 3 个元素。",
                ("三",),
            ),
            _short(
                "请说明列表（list）与元组（tuple）的主要区别，并给出各自适合的使用场景。",
                "列表可变，适合需要频繁增删改的数据集合；元组不可变、可哈希，适合保存不应被修改的数据（如坐标）或作为字典的键。",
                (
                    ("列表可变、元组不可变", ("可变", "不可变", "修改"), 40),
                    ("元组可作字典键/列表不可哈希", ("字典键", "哈希", "键"), 20),
                    ("给出使用场景", ("场景", "频繁修改", "保护", "坐标", "固定"), 40),
                ),
                "列表可变适合频繁修改；元组不可变，适合保护数据或作为字典键。",
            ),
        ],
    ),
    (
        ("字典",),
        [
            _single(
                "已知 `d = {\"a\": 1}`，读取不存在的键 `\"b\"` 时不会抛出 KeyError 的写法是？",
                (("A", "d[\"b\"]"), ("B", "d.get(\"b\")"), ("C", "d.pop(\"b\")"), ("D", "d[\"b\"] + 1")),
                "B",
                "d.get(\"b\") 在键不存在时返回 None（或指定的默认值），不会抛异常。",
                "easy",
            ),
            _multi(
                "下列关于 Python 字典的说法正确的有哪些？",
                (
                    ("A", "键必须是可哈希对象"),
                    ("B", "可以通过 `d.items()` 遍历键值对"),
                    ("C", "字典保持插入顺序（Python 3.7+）"),
                    ("D", "列表可以作为字典的键"),
                ),
                "A,B,C",
                "字典的键必须可哈希，列表不可哈希；items() 用于遍历键值对，3.7+ 保持插入顺序。",
                "medium",
            ),
            _judge(
                "在 Python 字典中，同一个键可以同时对应多个不同的值。",
                "false",
                "字典的键唯一，重复赋值会覆盖旧值。",
                "easy",
            ),
            _fill(
                "统计列表中元素出现次数时，通常使用 `collections` 模块中的____类。",
                "Counter",
                "collections.Counter 专门用于计数统计，返回元素到出现次数的映射。",
                ("counter", "计数器"),
                "medium",
            ),
            _short(
                "请说明字典 `d.get(key, default)` 与 `d[key]` 的区别，以及各自适用的场景。",
                "d[key] 在键不存在时会抛出 KeyError，适合键一定存在的场景；d.get(key, default) 在键不存在时返回默认值，适合键可能不存在或需要安全取值的场景。",
                (
                    ("d[key] 键不存在会抛 KeyError", ("keyerror", "不存在", "报错", "异常"), 35),
                    ("d.get 键不存在返回默认值/None", ("默认值", "none", "get", "返回"), 35),
                    ("说明适用场景", ("场景", "不确定", "可能不存在", "安全", "统计"), 30),
                ),
                "d[key] 键不存在会抛 KeyError；d.get(key, default) 会返回默认值，更安全。",
            ),
        ],
    ),
    (
        ("条件", "循环"),
        [
            _single(
                "下列代码的输出是什么？`for i in range(1, 4): print(i, end=\" \")`",
                (("A", "1 2 3 4"), ("B", "1 2 3"), ("C", "0 1 2 3"), ("D", "1 2")),
                "B",
                "range(1, 4) 生成 1、2、3，不包含终点 4。",
                "easy",
            ),
            _multi(
                "关于 Python 循环控制，下列说法正确的有哪些？",
                (
                    ("A", "`break` 会立即结束当前循环"),
                    ("B", "`continue` 会跳过本次循环剩余语句"),
                    ("C", "`for...else` 在循环未被 break 时执行 else"),
                    ("D", "`while` 循环条件永远为真时无法退出"),
                ),
                "A,B,C",
                "break 结束循环，continue 跳过本次迭代，for...else 在未 break 时执行；while True 仍可通过 break 或 return 退出。",
                "medium",
            ),
            _judge(
                "在 Python 中，`range(5)` 会生成 0 到 5 的整数（包含 5）。",
                "false",
                "range(5) 生成 0、1、2、3、4，不包含终点 5。",
                "easy",
            ),
            _fill(
                "在循环中，想要立即跳出整个循环应使用关键字____。",
                "break",
                "break 会立即终止当前循环；continue 只跳过本次迭代。",
                ("break语句",),
            ),
            _short(
                "请解释 `for` 循环和 `while` 循环的适用场景，并说明如何避免死循环。",
                "for 适合遍历序列或已知循环次数；while 适合条件驱动、次数未知的循环。避免死循环要确保循环条件会变化，必要时设置最大次数或使用 break 退出。",
                (
                    ("for 适合遍历可迭代对象/已知次数", ("遍历", "可迭代", "次数", "序列", "range"), 35),
                    ("while 适合条件驱动/未知次数", ("条件", "未知", "直到", "满足"), 35),
                    ("避免死循环的方法", ("更新", "退出", "break", "条件", "变化", "死循环"), 30),
                ),
                "for 用于遍历或已知次数，while 用于条件驱动；避免死循环需保证条件会变化并及时 break。",
            ),
        ],
    ),
    (
        ("函数", "参数", "模块", "包"),
        [
            _single(
                "在 Python 中，定义函数使用的关键字是？",
                (("A", "func"), ("B", "function"), ("C", "def"), ("D", "lambda")),
                "C",
                "Python 使用 def 定义函数，lambda 用于创建匿名函数。",
                "easy",
            ),
            _multi(
                "下列关于 Python 函数参数的说法正确的有哪些？",
                (
                    ("A", "支持默认参数"),
                    ("B", "支持关键字参数调用"),
                    ("C", "函数通过 return 返回值"),
                    ("D", "没有 return 时函数返回空字符串"),
                ),
                "A,B,C",
                "函数没有 return 时默认返回 None，而不是空字符串。",
                "easy",
            ),
            _judge(
                "在 Python 中，函数的默认参数如果使用可变对象（如列表），多次调用可能共享同一个对象。",
                "true",
                "默认参数在函数定义时只求值一次，可变默认参数会在多次调用间共享，推荐用 None 代替。",
                "medium",
            ),
            _fill(
                "在 Python 中，函数没有显式 return 语句时，默认返回____。",
                "None",
                "没有 return 的函数默认返回 None。",
                ("none", "空", "None值"),
                "easy",
            ),
            _short(
                "请说明位置参数、关键字参数和默认参数的区别，并各举一个调用示例。",
                "位置参数按顺序传入；关键字参数按参数名传入，顺序可调整；默认参数在定义时给出默认值，调用时可省略。例如 def f(a, b=2): ...，调用 f(1) 或 f(a=1, b=3)。",
                (
                    ("位置参数按顺序传入", ("位置", "顺序", "依次"), 30),
                    ("关键字参数按参数名传入", ("关键字", "参数名", "名称"), 30),
                    ("默认参数有默认值可省略", ("默认", "省略", "不传"), 20),
                    ("给出示例", ("=", "def", "调用", "例如"), 20),
                ),
                "位置参数按顺序传，关键字参数按名传，默认参数可省略；示例 def f(a, b=2) 与 f(1)、f(a=1, b=3)。",
            ),
        ],
    ),
    (
        ("推导式", "comprehension"),
        [
            _single(
                "下列哪个表达式能生成 `[0, 4, 16, 36]`？",
                (
                    ("A", "`[x*x for x in range(4)]`"),
                    ("B", "`[x*x for x in range(0, 8, 2)]`"),
                    ("C", "`[x*2 for x in range(4)]`"),
                    ("D", "`[x for x in range(4) if x % 2 == 0]`"),
                ),
                "B",
                "range(0, 8, 2) 生成 0、2、4、6，平方后为 0、4、16、36。",
                "medium",
            ),
            _multi(
                "关于列表推导式，下列说法正确的有哪些？",
                (
                    ("A", "可以带 if 条件筛选"),
                    ("B", "可以嵌套循环"),
                    ("C", "推导式一定比普通循环可读性好"),
                    ("D", "会生成新的列表"),
                ),
                "A,B,D",
                "推导式支持条件筛选和嵌套循环并生成新列表，但逻辑复杂时可读性不如普通循环。",
                "medium",
            ),
            _judge(
                "字典推导式可以写成 `{k: v for k, v in pairs}` 的形式。",
                "true",
                "字典推导式用键值对表达式生成字典，如 {k: v for k, v in pairs}。",
                "easy",
            ),
            _fill(
                "表达式 `[x * 2 for x in range(3)]` 的结果是____。",
                "[0, 2, 4]",
                "range(3) 生成 0、1、2，分别乘 2 得到 [0, 2, 4]。",
                ("[0,2,4]", "0,2,4"),
            ),
            _short(
                "请用列表推导式写出「生成 1 到 10 中所有偶数的平方」的代码，并说明推导式各部分的作用。",
                "`[x * x for x in range(1, 11) if x % 2 == 0]`：for 负责遍历 1 到 10，if 负责筛选偶数，表达式 x*x 计算平方并放入新列表。",
                (
                    ("写出正确代码（含 for/if/平方）", ("for", "if", "range", "**", "*", "%"), 40),
                    ("说明 for 遍历作用", ("遍历", "迭代", "循环", "range"), 20),
                    ("说明 if 筛选作用", ("筛选", "条件", "过滤", "偶数"), 20),
                    ("说明表达式生成新元素", ("表达式", "平方", "新列表", "元素"), 20),
                ),
                "代码为 [x * x for x in range(1, 11) if x % 2 == 0]，for 遍历、if 筛选、表达式计算平方。",
                "medium",
            ),
        ],
    ),
    (
        ("异常", "文件", "上下文"),
        [
            _single(
                "在 Python 中，捕获异常使用的关键字组合是？",
                (("A", "try / catch"), ("B", "try / except"), ("C", "try / finally only"), ("D", "catch / finally")),
                "B",
                "Python 使用 try/except 捕获异常，finally 用于收尾。",
                "easy",
            ),
            _multi(
                "关于文件读写与异常处理，下列说法正确的有哪些？",
                (
                    ("A", "使用 `with open(...)` 可以自动关闭文件"),
                    ("B", "`finally` 中的代码无论是否异常都会执行"),
                    ("C", "可以用 `json.dump` 把数据写入文件"),
                    ("D", "文件打开后不需要关闭"),
                ),
                "A,B,C",
                "with 会在退出代码块时自动关闭文件；finally 总会执行；json.dump 可写 JSON；文件应正确关闭。",
                "medium",
            ),
            _judge(
                "在 Python 中，`finally` 代码块只有在发生异常时才会执行。",
                "false",
                "无论是否发生异常，finally 代码块都会执行。",
                "easy",
            ),
            _fill(
                "以只读方式打开文件的模式参数是____。",
                "r",
                "open(path, \"r\") 以只读模式打开文件，默认模式也是 r。",
                ("'r'", "\"r\"", "read", "读模式"),
            ),
            _short(
                "请说明为什么要使用 `with open(...)` 打开文件，以及 `try/except/finally` 的执行顺序。",
                "with open 会在代码块结束时自动关闭文件、释放资源，即使发生异常也能正确关闭。try 中的代码可能抛出异常；发生异常时进入 except 处理；无论是否异常，finally 最后都会执行。",
                (
                    ("with 自动关闭/释放资源", ("自动关闭", "关闭", "释放", "资源", "with"), 35),
                    ("try 放可能出错的代码", ("尝试", "可能", "出错", "异常", "try"), 20),
                    ("except 捕获处理异常", ("捕获", "处理", "except"), 20),
                    ("finally 总会执行", ("finally", "总会", "无论", "都会"), 25),
                ),
                "with 自动关闭文件；执行顺序为 try → 异常时 except → 最后 finally 总会执行。",
            ),
        ],
    ),
    (
        ("类与对象", "继承", "组合", "面向对象"),
        [
            _single(
                "在 Python 中，定义类使用的关键字是？",
                (("A", "class"), ("B", "struct"), ("C", "object"), ("D", "interface")),
                "A",
                "Python 使用 class 定义类。",
                "easy",
            ),
            _multi(
                "下列关于 Python 面向对象的说法正确的有哪些？",
                (
                    ("A", "`__init__` 在创建实例时被调用"),
                    ("B", "子类可以重写父类方法"),
                    ("C", "组合通常比多层继承更灵活"),
                    ("D", "实例属性在所有实例间共享"),
                ),
                "A,B,C",
                "实例属性属于各自实例，类属性才在实例间共享。",
                "medium",
            ),
            _judge(
                "在 Python 中，类属性由所有实例共享，修改类属性会影响所有实例的访问结果。",
                "true",
                "类属性定义在类上，由所有实例共享。",
                "medium",
            ),
            _fill(
                "在类的方法中，指向实例本身的第一个参数通常命名为____。",
                "self",
                "实例方法的第一个参数约定命名为 self，指向调用该方法的实例。",
                ("self参数",),
            ),
            _short(
                "请说明继承与组合的区别，并说明什么时候更适合使用组合。",
                "继承表示 is-a 关系，子类复用并扩展父类；组合表示 has-a 关系，一个类包含另一个类的对象。当对象关系复杂、继承层次过深或只是想复用功能时，组合通常更灵活、耦合更低。",
                (
                    ("继承表示 is-a 关系/复用父类", ("继承", "父类", "is-a", "复用", "子类"), 35),
                    ("组合表示 has-a 关系/包含对象", ("组合", "包含", "has-a", "对象", "成员"), 35),
                    ("组合适用场景", ("灵活", "耦合", "深层", "复杂", "替代"), 30),
                ),
                "继承是 is-a，组合是 has-a；关系复杂或继承层次过深时优先用组合。",
            ),
        ],
    ),
    (
        ("Pandas", "DataFrame", "Series", "数据清洗", "缺失值", "数据筛选", "分组聚合", "透视表", "描述性统计", "探索性"),
        [
            _single(
                "在 Pandas 中，查看 DataFrame 前 5 行的常用方法是？",
                (("A", "`df.tail()`"), ("B", "`df.head()`"), ("C", "`df.info()`"), ("D", "`df.describe()`")),
                "B",
                "df.head() 默认返回前 5 行，df.tail() 返回后 5 行。",
                "easy",
            ),
            _multi(
                "关于 Pandas 数据清洗，下列说法正确的有哪些？",
                (
                    ("A", "`df.dropna()` 可以删除缺失值所在行"),
                    ("B", "`df.fillna(0)` 可以用 0 填充缺失值"),
                    ("C", "`df.drop_duplicates()` 可以去除重复行"),
                    ("D", "`df.groupby()` 会直接删除所有缺失值"),
                ),
                "A,B,C",
                "groupby 分组时默认会忽略分组键中的缺失值，但不会删除整个 DataFrame 的所有缺失值。",
                "medium",
            ),
            _judge(
                "在 Pandas 中，`df.groupby(\"city\")[\"sales\"].sum()` 可以按城市分组并计算销售额总和。",
                "true",
                "groupby(\"city\") 按城市分组，[\"sales\"].sum() 对销售额求和。",
                "easy",
            ),
            _fill(
                "在 Pandas 中，读取 CSV 文件的函数是 `pd.____(\"data.csv\")`。",
                "read_csv",
                "pandas.read_csv() 用于读取 CSV 文件，读取 Excel 用 read_excel()。",
                ("read_csv()",),
            ),
            _short(
                "请描述用 Pandas 处理一份脏数据的基本步骤，并说明每一步常用的方法。",
                "先用 read_csv 读取数据，再用 head/info/describe 查看概况；然后处理缺失值（dropna/fillna）和重复值（drop_duplicates），必要时转换类型（astype）；最后做筛选、排序、groupby 分组聚合等整理。",
                (
                    ("读取数据（read_csv/read_excel）", ("read_csv", "read_excel", "读取"), 20),
                    ("查看概况（head/info/describe）", ("head", "info", "describe", "查看", "概况"), 20),
                    ("处理缺失值与重复值", ("dropna", "fillna", "drop_duplicates", "缺失", "重复"), 30),
                    ("筛选/分组/类型转换等整理", ("筛选", "groupby", "astype", "转换", "排序", "分组"), 30),
                ),
                "读取 → 查看概况 → 处理缺失/重复值 → 类型转换与筛选分组，常用 read_csv、info、dropna、fillna、groupby。",
                "medium",
            ),
        ],
    ),
    (
        ("NumPy", "向量化"),
        [
            _single(
                "在 NumPy 中，创建全零数组的函数是？",
                (("A", "`np.ones(3)`"), ("B", "`np.zeros(3)`"), ("C", "`np.arange(3)`"), ("D", "`np.eye(3)`")),
                "B",
                "np.zeros(3) 创建长度为 3 的全零数组。",
                "easy",
            ),
            _multi(
                "关于 NumPy 向量化运算，下列说法正确的有哪些？",
                (
                    ("A", "通常比 Python 循环更快"),
                    ("B", "可以直接对数组做加减乘除"),
                    ("C", "支持广播机制"),
                    ("D", "只能在 CPU 上逐个元素解释执行"),
                ),
                "A,B,C",
                "NumPy 底层用 C 实现向量化运算，速度快并支持广播；不是逐个元素解释执行。",
                "medium",
            ),
            _judge(
                "NumPy 数组要求同一数组中的元素具有相同的数据类型。",
                "true",
                "ndarray 是同质数组，所有元素共享同一 dtype。",
                "easy",
            ),
            _fill(
                "在 NumPy 中，查看数组形状的属性是 `arr.____`。",
                "shape",
                "arr.shape 返回数组各维度大小的元组。",
                ("shape属性",),
            ),
            _short(
                "请解释 NumPy 的广播机制（broadcasting），并举一个例子说明。",
                "广播机制允许形状不同的数组进行算术运算：运算时从尾部维度对齐，大小为 1 的维度可以扩展成另一数组对应维度的大小。例如形状 (3, 1) 与 (1, 4) 的数组相加得到 (3, 4)。",
                (
                    ("广播允许不同形状数组进行运算", ("不同形状", "形状", "广播", "broadcast"), 40),
                    ("规则：维度对齐/大小为1可扩展", ("维度", "1", "扩展", "对齐", "兼容"), 30),
                    ("给出示例", ("例如", "比如", "+", "示例", "(3,1)"), 30),
                ),
                "广播让不同形状数组按尾部维度对齐，大小为 1 的维度可扩展，例如 (3,1)+(1,4) 得到 (3,4)。",
                "hard",
            ),
        ],
    ),
    (
        ("可视化", "Matplotlib", "Seaborn", "图表"),
        [
            _single(
                "在 Matplotlib 中，绘制折线图最常用的函数是？",
                (("A", "`plt.bar()`"), ("B", "`plt.plot()`"), ("C", "`plt.scatter()`"), ("D", "`plt.pie()`")),
                "B",
                "plt.plot() 绘制折线图；bar 是柱状图，scatter 是散点图，pie 是饼图。",
                "easy",
            ),
            _multi(
                "关于图表选择，下列说法正确的有哪些？",
                (
                    ("A", "展示趋势常用折线图"),
                    ("B", "比较类别大小常用柱状图"),
                    ("C", "展示两个变量的相关性常用散点图"),
                    ("D", "展示占比结构可用饼图或堆叠柱状图"),
                ),
                "A,B,C,D",
                "折线看趋势、柱状比大小、散点看相关性、饼图/堆叠图看占比。",
                "easy",
            ),
            _judge(
                "在 Matplotlib 中，`plt.xlabel()` 用于设置 x 轴标签。",
                "true",
                "plt.xlabel() 设置 x 轴标签，plt.ylabel() 设置 y 轴标签。",
                "easy",
            ),
            _fill(
                "在 Matplotlib 中，显示图形的函数是 `plt.____()`。",
                "show",
                "plt.show() 用于显示当前图形。",
                ("show()",),
            ),
            _short(
                "请说明如何根据数据关系选择合适的图表类型，并至少举出三种图表及其适用场景。",
                "展示趋势用折线图，比较类别大小用柱状图，观察两个变量相关性用散点图，查看分布用直方图，展示占比用饼图或堆叠柱状图。",
                (
                    ("趋势/时间序列→折线图", ("趋势", "时间", "折线"), 30),
                    ("比较/类别→柱状图", ("比较", "类别", "柱状"), 30),
                    ("相关/分布→散点图或直方图", ("相关", "散点", "分布", "直方图"), 20),
                    ("占比→饼图/堆叠图", ("占比", "比例", "饼图", "堆叠"), 20),
                ),
                "折线看趋势、柱状比大小、散点看相关、直方图看分布、饼图看占比。",
                "medium",
            ),
        ],
    ),
    (
        ("FastAPI", "路由", "请求参数", "Pydantic", "依赖注入", "OpenAPI", "接口调试"),
        [
            _single(
                "在 FastAPI 中，定义 GET 路由最常用的装饰器是？",
                (
                    ("A", "`@app.get(\"/items\")`"),
                    ("B", "`@app.route(\"/items\")`"),
                    ("C", "`@app.post(\"/items\")`"),
                    ("D", "`@app.put(\"/items\")`"),
                ),
                "A",
                "FastAPI 使用 @app.get/post/put/delete 等装饰器按 HTTP 方法注册路由。",
                "easy",
            ),
            _multi(
                "关于 FastAPI 与 Pydantic，下列说法正确的有哪些？",
                (
                    ("A", "Pydantic 模型用于请求体校验"),
                    ("B", "路径参数通过函数参数声明"),
                    ("C", "`Depends` 用于依赖注入"),
                    ("D", "FastAPI 不会自动生成接口文档"),
                ),
                "A,B,C",
                "FastAPI 会基于 OpenAPI 自动生成 Swagger 文档（默认 /docs）。",
                "medium",
            ),
            _judge(
                "FastAPI 会自动生成 Swagger UI 文档，默认路径通常是 `/docs`。",
                "true",
                "FastAPI 默认在 /docs 提供 Swagger UI，在 /redoc 提供 ReDoc。",
                "easy",
            ),
            _fill(
                "在 FastAPI 中，声明依赖注入常写作 `param: Type = ____()`（填函数名）。",
                "Depends",
                "Depends() 用于声明依赖项，例如 current_user = Depends(get_current_user)。",
                ("depends", "Depends()"),
                "medium",
            ),
            _short(
                "请说明 FastAPI 中路径参数、查询参数和请求体的区别，并给出各自的声明方式。",
                "路径参数位于 URL 路径中，通过函数参数名与路径中的 {name} 对应；查询参数是 URL 中 ? 之后的键值对，通过函数参数默认值声明；请求体通常用 Pydantic 模型声明，FastAPI 会自动解析并校验 JSON。",
                (
                    ("路径参数在 URL 路径中/用花括号声明", ("路径", "url", "{", "花括号"), 35),
                    ("查询参数是 URL ? 后的键值/函数默认参数声明", ("查询", "?", "默认", "函数参数"), 35),
                    ("请求体用 Pydantic 模型声明", ("请求体", "pydantic", "模型", "body"), 30),
                ),
                "路径参数在路径中用 {name} 声明；查询参数是 ? 后的键值，用函数默认参数声明；请求体用 Pydantic 模型声明。",
                "medium",
            ),
        ],
    ),
    (
        ("SQL", "SQLite", "SQLAlchemy", "ORM", "Alembic", "数据库迁移", "CRUD"),
        [
            _single(
                "SQL 中，用于查询数据的语句是？",
                (("A", "SELECT"), ("B", "INSERT"), ("C", "UPDATE"), ("D", "DELETE")),
                "A",
                "SELECT 用于查询，INSERT 插入，UPDATE 更新，DELETE 删除。",
                "easy",
            ),
            _multi(
                "关于 SQL 与 ORM，下列说法正确的有哪些？",
                (
                    ("A", "`WHERE` 用于筛选记录"),
                    ("B", "`GROUP BY` 用于分组统计"),
                    ("C", "SQLAlchemy 可以把类映射为数据库表"),
                    ("D", "ORM 会完全取代 SQL，开发者无需了解数据库"),
                ),
                "A,B,C",
                "ORM 简化了数据库操作，但复杂查询与性能优化仍需要理解 SQL 与数据库原理。",
                "medium",
            ),
            _judge(
                "在 SQL 中，主键（PRIMARY KEY）用于唯一标识表中的每一行记录。",
                "true",
                "主键唯一标识一行记录，且不能重复、不能为 NULL。",
                "easy",
            ),
            _fill(
                "SQL 中，向表中插入新记录的语句关键字是____。",
                "INSERT",
                "INSERT INTO 表名 (列...) VALUES (...) 用于插入新记录。",
                ("insert", "INSERT INTO"),
            ),
            _short(
                "请说明使用 ORM（如 SQLAlchemy）相比直接写 SQL 的优缺点，并举例说明一个典型用法。",
                "ORM 的优点是开发效率高、模型清晰、类型安全且易维护；缺点是复杂查询不够直观、可能有性能开销、需要学习框架用法。典型用法：定义模型类后通过 session.add(obj)、session.commit() 写入，用 session.scalars(select(Model).where(...)) 查询。",
                (
                    ("优点：开发效率/类型安全/可维护", ("效率", "类型", "可维护", "抽象", "方便"), 30),
                    ("缺点：复杂查询性能/学习成本/不够直观", ("性能", "复杂", "学习成本", "不透明", "SQL"), 30),
                    ("给出 ORM 用法示例", ("模型", "session", "query", "filter", "add", "commit", "例如"), 40),
                ),
                "ORM 提升开发效率与可维护性，但复杂查询仍需 SQL 知识；常见用法是模型 + session.add/commit 与 select 查询。",
                "medium",
            ),
        ],
    ),
    (
        ("HTTP", "REST", "JWT", "认证", "接口测试", "pytest", "异步", "日志", "配置管理", "部署"),
        [
            _single(
                "HTTP 状态码 401 通常表示什么？",
                (("A", "请求成功"), ("B", "未认证/需要登录"), ("C", "资源不存在"), ("D", "服务器内部错误")),
                "B",
                "401 表示未认证或认证失败；404 表示资源不存在，500 表示服务器内部错误。",
                "easy",
            ),
            _multi(
                "关于 RESTful 接口设计与 JWT，下列说法正确的有哪些？",
                (
                    ("A", "GET 通常用于查询资源"),
                    ("B", "POST 通常用于创建资源"),
                    ("C", "JWT 常放在 `Authorization: Bearer <token>` 请求头中"),
                    ("D", "JWT 签发后服务端必须保存每个用户的会话状态"),
                ),
                "A,B,C",
                "JWT 是无状态令牌，服务端通过校验签名与过期时间验证，无需保存会话状态。",
                "medium",
            ),
            _judge(
                "在 pytest 中，测试函数的名称通常需要以 `test_` 开头才能被自动发现。",
                "true",
                "pytest 默认发现 test_ 开头的函数和 test_ 开头的文件。",
                "easy",
            ),
            _fill(
                "HTTP 状态码____表示请求的资源不存在。",
                "404",
                "404 Not Found 表示服务器找不到请求的资源。",
                ("404 Not Found",),
            ),
            _short(
                "请说明 JWT 认证的基本流程，以及后端如何保护需要登录的接口。",
                "用户登录成功后服务端签发 JWT；客户端在后续请求的 Authorization 请求头中携带 Bearer token；后端校验 token 的签名与有效期，解析出用户身份，无效或过期时返回 401。",
                (
                    ("用户登录成功后签发 token", ("登录", "签发", "token", "生成"), 30),
                    ("客户端携带 token（Authorization Bearer）", ("header", "请求头", "bearer", "authorization", "携带"), 35),
                    ("服务端校验 token 并拒绝无效请求", ("校验", "验证", "解析", "401", "无效", "过期"), 35),
                ),
                "登录签发 JWT → 客户端通过 Authorization: Bearer 携带 → 后端校验签名与有效期，无效返回 401。",
                "medium",
            ),
        ],
    ),
    (
        ("Vue", "组件", "Props", "响应式", "Vue Router", "Pinia", "Element Plus", "表单"),
        [
            _single(
                "在 Vue 3 的组合式 API 中，声明响应式基本类型数据最常用的函数是？",
                (("A", "`ref()`"), ("B", "`computed()`"), ("C", "`watch()`"), ("D", "`onMounted()`")),
                "A",
                "ref() 用于声明响应式数据，在脚本中通过 .value 访问；computed 用于派生状态。",
                "easy",
            ),
            _multi(
                "关于 Vue 3 组件通信与状态管理，下列说法正确的有哪些？",
                (
                    ("A", "父组件通过 props 向子组件传值"),
                    ("B", "子组件通过 emit 触发事件通知父组件"),
                    ("C", "Pinia 可以管理跨组件共享状态"),
                    ("D", "props 可以在子组件中直接修改并自动同步父组件"),
                ),
                "A,B,C",
                "props 是单向数据流，子组件不能直接修改 props，应通过 emit 通知父组件修改。",
                "medium",
            ),
            _judge(
                "在 Vue 3 中，`computed` 计算属性会基于其响应式依赖进行缓存。",
                "true",
                "computed 只有依赖变化时才重新计算，否则返回缓存结果。",
                "easy",
            ),
            _fill(
                "在 Vue 3 中，`v-for` 指令渲染列表时通常需要绑定 `:____` 属性来提升更新性能。",
                "key",
                "v-for 配合唯一的 key 可以帮助 Vue 高效复用和更新 DOM 节点。",
                ("key属性",),
            ),
            _short(
                "请说明 Vue 中 `ref` 与 `reactive` 的区别，并说明各自适合的使用场景。",
                "ref 可以包装任意类型的数据，在脚本中通过 .value 读写；reactive 用于对象、数组等，直接访问属性。基本类型或需要整体替换的数据用 ref，字段较多的对象/表单状态可用 reactive。",
                (
                    ("ref 可包装任意类型/通过 .value 访问", ("ref", ".value", "任意", "基本类型"), 40),
                    ("reactive 用于对象/数组，直接访问属性", ("reactive", "对象", "数组", "代理", "属性"), 30),
                    ("适用场景说明", ("场景", "基本", "复杂", "表单", "状态"), 30),
                ),
                "ref 包装任意类型并用 .value 访问；reactive 用于对象/数组并直接访问属性；基本类型用 ref，对象状态可用 reactive。",
                "medium",
            ),
        ],
    ),
    (
        ("TypeScript", "JavaScript", "ES6", "Promise", "DOM", "事件", "HTML", "CSS", "Flex", "Grid", "Vite", "Axios", "模块化", "类型系统"),
        [
            _single(
                "在 JavaScript 中，`Promise` 的状态不包括下列哪一项？",
                (("A", "pending"), ("B", "fulfilled"), ("C", "rejected"), ("D", "running")),
                "D",
                "Promise 只有 pending、fulfilled、rejected 三种状态。",
                "easy",
            ),
            _multi(
                "关于现代前端基础，下列说法正确的有哪些？",
                (
                    ("A", "`const` 声明的变量不能重新赋值"),
                    ("B", "`async/await` 基于 Promise"),
                    ("C", "TypeScript 会在编译阶段检查类型"),
                    ("D", "Flex 布局是一维布局，Grid 布局是二维布局"),
                ),
                "A,B,C,D",
                "const 声明的绑定不可重新赋值；async/await 是 Promise 的语法糖；TS 在编译期检查类型；Flex 一维、Grid 二维。",
                "medium",
            ),
            _judge(
                "在 TypeScript 中，`interface` 可以用来描述对象的形状（结构类型）。",
                "true",
                "interface 用于描述对象的结构，TypeScript 采用结构化类型系统。",
                "easy",
            ),
            _fill(
                "在 CSS 中，设置弹性盒子布局需要把 `display` 设为 `____`。",
                "flex",
                "display: flex 启用弹性盒子布局；display: grid 启用网格布局。",
                ("flexbox",),
            ),
            _short(
                "请说明 TypeScript 相比 JavaScript 的主要优势，并举例说明类型标注如何帮助发现错误。",
                "TypeScript 提供静态类型检查，能在编译阶段发现类型不匹配、拼写错误等问题，并提升代码可读性、可维护性与编辑器提示。例如函数参数标注为 number 后，传入字符串会直接报错。",
                (
                    ("静态类型检查/编译期发现错误", ("类型", "静态", "编译", "检查", "错误"), 40),
                    ("提升可读性与可维护性/编辑器提示", ("可读", "维护", "提示", "补全", "文档"), 30),
                    ("给出类型标注示例", ("interface", "type", ": string", ": number", "函数", "例如"), 30),
                ),
                "TS 的静态类型检查能在编译期发现错误并提升可读性与维护性，例如给参数标注 number 后传字符串会报错。",
                "medium",
            ),
        ],
    ),
]


# ---------------------------------------------------------------------------
# 通用兜底题库（任意知识点均可出题）
# ---------------------------------------------------------------------------
def _generic_questions(kp: str) -> dict[str, list[dict]]:
    concept_keywords = ("概念", "定义", "含义", "指", "用于", "表示", "核心", "理解", "就是")
    example_keywords = ("例如", "比如", "示例", "例子", "场景", "应用", "实践", "用来", "练习", "动手")
    notice_keywords = ("注意", "作用", "区别", "适用", "优点", "缺点", "避免", "需要", "条件", "误区")

    return {
        "single": [
            _single(
                f"学习「{kp}」时，下列做法最有助于真正掌握它的是？",
                (
                    ("A", "只背结论，不关心推导过程"),
                    ("B", "结合最小示例动手实践并总结规律"),
                    ("C", "跳过基础直接做综合项目"),
                    ("D", "只看视频不动手"),
                ),
                "B",
                "理解概念后结合最小示例动手实践并总结，是掌握知识点的有效方式；只背结论或只看不练都容易停留在表面。",
                "easy",
            ),
            _single(
                f"关于「{kp}」，下列学习方式最不可取的是？",
                (
                    ("A", "理解它的概念与适用条件"),
                    ("B", "通过练习检验自己的理解"),
                    ("C", "遇到错误时分析原因并修正"),
                    ("D", "只收藏资料，从不动手实践"),
                ),
                "D",
                "收藏资料不等于掌握，只有理解、练习和复盘才能真正内化知识。",
                "easy",
            ),
        ],
        "multiple": [
            _multi(
                f"想要真正掌握「{kp}」，以下哪些做法有帮助？",
                (
                    ("A", "用自己的话复述核心概念"),
                    ("B", "完成最小示例并观察结果"),
                    ("C", "对比相近概念之间的区别"),
                    ("D", "只记答案，不关心过程"),
                ),
                "A,B,C",
                "复述概念、动手示例、对比辨析都有助于理解；只记答案不关心过程不利于迁移应用。",
                "easy",
            ),
        ],
        "judgment": [
            _judge(
                f"学习「{kp}」时，只要记住结论，不需要理解它的适用条件。",
                "false",
                "只记结论而不理解适用条件，遇到变化的问题就容易出错；理解条件与边界同样重要。",
                "easy",
            ),
            _judge(
                f"学完「{kp}」后，通过练习和复盘可以发现自己的理解盲区。",
                "true",
                "练习暴露问题、复盘定位盲区，是检验和巩固理解的有效方式。",
                "easy",
            ),
        ],
        "fill": [
            _fill(
                f"学习「{kp}」时，验证自己是否真正理解的有效方式之一是亲手完成一个最小____并观察运行结果。",
                "示例",
                "通过最小示例动手验证，可以快速检验自己是否理解了核心概念。",
                ("例子", "案例", "实验", "demo"),
                "easy",
            ),
            _fill(
                f"掌握「{kp}」通常需要经历「理解概念 → 动手实践 → ____ → 再实践」的循环。",
                "复盘",
                "复盘总结能帮助把零散经验沉淀为可迁移的方法。",
                ("总结", "反思", "复习"),
                "medium",
            ),
        ],
        "short_answer": [
            _short(
                f"请用自己的话解释「{kp}」的核心概念，并举一个实际应用场景。",
                f"「{kp}」指其核心概念与作用；例如在实际任务中可以用它解决相关问题，使用时需要注意适用条件。",
                (
                    ("说明核心概念", concept_keywords, 40),
                    ("给出应用场景/示例", example_keywords, 40),
                    ("说明作用或注意事项", notice_keywords, 20),
                ),
                f"回答「{kp}」时可按「定义 → 示例 → 注意事项」的结构组织，用自己的语言表述。",
                "medium",
            ),
            _short(
                f"学习「{kp}」时，你打算如何检验自己是否真正掌握？请列出至少两个具体做法。",
                f"例如：完成与「{kp}」相关的最小示例并观察结果；用自己的话复述概念并讲解给他人；做几道练习题并复盘错因。",
                (
                    ("通过练习或最小示例检验", ("练习", "示例", "动手", "做题", "代码", "实践"), 35),
                    ("通过复述/讲解/对比检验理解", ("复述", "讲解", "总结", "对比", "笔记", "讲给"), 35),
                    ("通过复盘错因巩固", ("复盘", "错因", "错误", "反思", "回顾", "总结"), 30),
                ),
                f"可以从动手实践、复述讲解、错题复盘三个角度检验对「{kp}」的掌握程度。",
                "medium",
            ),
        ],
    }


def _match_pack(kp: str) -> list[dict]:
    text = kp.lower()
    for keys, questions in _PACKS:
        for key in keys:
            key_lower = key.lower()
            if key_lower in text or (len(text) >= 2 and text in key_lower):
                return questions
    return []


def build_question_drafts(
    knowledge_point: str,
    difficulty: str = "mixed",
    types: list[str] | None = None,
    count: int = 5,
    offset: int = 0,
) -> list[QuestionDraft]:
    """为指定知识点生成题目草案（已通过 QuestionDraft Schema 校验）。"""
    kp = (knowledge_point or "").strip() or "Python 基础"
    selected_types = [t for t in (types or list(ALL_TYPES)) if t in ALL_TYPES]
    if not selected_types:
        selected_types = list(ALL_TYPES)

    pack_questions = _match_pack(kp)
    generic = _generic_questions(kp)
    pools: dict[str, list[dict]] = {}
    for qtype in selected_types:
        pools[qtype] = [q for q in pack_questions if q.get("type") == qtype] + list(
            generic.get(qtype, [])
        )

    counters = {qtype: offset for qtype in selected_types}
    drafts: list[QuestionDraft] = []
    for index in range(count):
        qtype = selected_types[index % len(selected_types)]
        pool = pools.get(qtype) or []
        if not pool:
            continue
        raw: dict[str, Any] = dict(pool[counters[qtype] % len(pool)])
        counters[qtype] += 1
        raw["options"] = [dict(item) for item in raw.get("options", [])]
        raw["answer_aliases"] = list(raw.get("answer_aliases", []))
        raw["rubric"] = [dict(item) for item in raw.get("rubric", [])]
        raw["knowledge_points"] = [kp]
        if difficulty != "mixed":
            raw["difficulty"] = difficulty
        else:
            raw["difficulty"] = raw.get("difficulty") or DIFFICULTY_CYCLE[index % 3]
        drafts.append(QuestionDraft.model_validate(raw))
    return drafts
