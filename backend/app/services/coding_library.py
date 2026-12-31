"""内置 Python 编程题库：按知识点匹配题目，提供题面、示例、约束、测试用例与初始模板。

首版只支持 Python，题目为本地精选模板（``source="local_template"``）；
后续接入 AI 出题时沿用 ``CodingProblemDraft`` 相同的字段结构即可。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LibraryProblem:
    slug: str
    title: str
    difficulty: str
    tags: tuple[str, ...]
    statement: str
    examples: tuple[dict, ...]
    constraints: tuple[str, ...]
    test_cases: tuple[dict, ...]
    template_code: str
    reference_code: str


_GENERIC_TAGS = {"基础语法", "环境", "变量", "入门", "通用"}
_SPECIFIC_WEIGHT = 3
_GENERIC_WEIGHT = 1

CATALOG: tuple[LibraryProblem, ...] = (
    LibraryProblem(
        slug="even_sum",
        title="偶数求和",
        difficulty="easy",
        tags=("循环", "条件", "基础语法", "变量", "运算符", "环境", "Python 基础"),
        statement=(
            "读取一行用空格分隔的整数，输出其中所有偶数的和。\n"
            "如果没有偶数，输出 0。"
        ),
        examples=(
            {"input": "1 2 3 4 5 6", "output": "12", "explanation": "偶数 2 + 4 + 6 = 12"},
            {"input": "1 3 5", "output": "0", "explanation": "没有偶数，和为 0"},
        ),
        constraints=("输入为一行整数，个数 1–1000", "每个整数的绝对值不超过 10^6"),
        test_cases=(
            {"input": "1 2 3 4 5 6", "expected_output": "12", "hidden": False},
            {"input": "1 3 5", "expected_output": "0", "hidden": False},
            {"input": "-2 -4 7", "expected_output": "-6", "hidden": True},
            {"input": "0", "expected_output": "0", "hidden": True},
        ),
        template_code=(
            "nums = list(map(int, input().split()))\n"
            "\n"
            "# TODO: 计算并输出所有偶数的和\n"
            "total = 0\n"
            "print(total)\n"
        ),
        reference_code=(
            "nums = list(map(int, input().split()))\n"
            "print(sum(n for n in nums if n % 2 == 0))\n"
        ),
    ),
    LibraryProblem(
        slug="fizzbuzz",
        title="FizzBuzz",
        difficulty="easy",
        tags=("循环", "条件", "基础语法", "变量", "环境"),
        statement=(
            "输入一个正整数 n，依次输出 1 到 n 的每个数字（每个占一行）。\n"
            "- 如果数字是 3 的倍数，输出 Fizz；\n"
            "- 如果是 5 的倍数，输出 Buzz；\n"
            "- 如果同时是 3 和 5 的倍数，输出 FizzBuzz；\n"
            "- 否则输出该数字本身。"
        ),
        examples=(
            {"input": "5", "output": "1\n2\nFizz\n4\nBuzz", "explanation": "3 输出 Fizz，5 输出 Buzz"},
            {"input": "3", "output": "1\n2\nFizz", "explanation": "只有 3 是 3 的倍数"},
        ),
        constraints=("1 ≤ n ≤ 1000",),
        test_cases=(
            {"input": "5", "expected_output": "1\n2\nFizz\n4\nBuzz", "hidden": False},
            {"input": "3", "expected_output": "1\n2\nFizz", "hidden": False},
            {
                "input": "15",
                "expected_output": (
                    "1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz"
                ),
                "hidden": True,
            },
            {"input": "1", "expected_output": "1", "hidden": True},
        ),
        template_code=(
            "n = int(input())\n"
            "for i in range(1, n + 1):\n"
            "    # TODO: 按规则输出 Fizz / Buzz / FizzBuzz / 数字\n"
            "    pass\n"
        ),
        reference_code=(
            "n = int(input())\n"
            "for i in range(1, n + 1):\n"
            "    if i % 15 == 0:\n"
            "        print('FizzBuzz')\n"
            "    elif i % 3 == 0:\n"
            "        print('Fizz')\n"
            "    elif i % 5 == 0:\n"
            "        print('Buzz')\n"
            "    else:\n"
            "        print(i)\n"
        ),
    ),
    LibraryProblem(
        slug="reverse_words",
        title="反转单词顺序",
        difficulty="easy",
        tags=("字符串", "列表", "基础语法", "环境", "变量"),
        statement="输入一行用空格分隔的单词，按相反顺序输出，单词之间用一个空格分隔。",
        examples=(
            {"input": "hello world", "output": "world hello", "explanation": "交换两个单词的顺序"},
            {"input": "a b c", "output": "c b a", "explanation": "三个单词逆序"},
        ),
        constraints=("单词之间以单个空格分隔", "单词总数 1–1000"),
        test_cases=(
            {"input": "hello world", "expected_output": "world hello", "hidden": False},
            {"input": "a b c", "expected_output": "c b a", "hidden": False},
            {"input": "Python is fun", "expected_output": "fun is Python", "hidden": True},
            {"input": "one", "expected_output": "one", "hidden": True},
        ),
        template_code=(
            "words = input().split()\n"
            "\n"
            "# TODO: 反转单词顺序并输出\n"
            "print(' '.join(words))\n"
        ),
        reference_code="print(' '.join(input().split()[::-1]))\n",
    ),
    LibraryProblem(
        slug="two_sum",
        title="两数之和",
        difficulty="medium",
        tags=("列表", "字典", "循环", "哈希", "算法", "基础语法"),
        statement=(
            "第一行输入若干个整数（空格分隔），第二行输入目标值 target。\n"
            "请找出数组中和为 target 的两个数的下标 i 和 j（i < j），输出 `i j`。\n"
            "题目保证恰好存在一个答案。"
        ),
        examples=(
            {"input": "2 7 11 15\n9", "output": "0 1", "explanation": "nums[0] + nums[1] = 2 + 7 = 9"},
            {"input": "3 2 4\n6", "output": "1 2", "explanation": "nums[1] + nums[2] = 2 + 4 = 6"},
        ),
        constraints=("2 ≤ 数组长度 ≤ 10^4", "只会存在一个有效答案"),
        test_cases=(
            {"input": "2 7 11 15\n9", "expected_output": "0 1", "hidden": False},
            {"input": "3 2 4\n6", "expected_output": "1 2", "hidden": False},
            {"input": "3 3\n6", "expected_output": "0 1", "hidden": True},
            {"input": "1 5 9 12\n13", "expected_output": "0 3", "hidden": True},
        ),
        template_code=(
            "nums = list(map(int, input().split()))\n"
            "target = int(input())\n"
            "\n"
            "# TODO: 找到两个数的下标并输出\n"
        ),
        reference_code=(
            "nums = list(map(int, input().split()))\n"
            "target = int(input())\n"
            "seen = {}\n"
            "for i, value in enumerate(nums):\n"
            "    need = target - value\n"
            "    if need in seen:\n"
            "        print(seen[need], i)\n"
            "        break\n"
            "    seen[value] = i\n"
        ),
    ),
    LibraryProblem(
        slug="word_count",
        title="单词计数",
        difficulty="medium",
        tags=("字典", "字符串", "循环", "基础语法"),
        statement=(
            "输入一行用空格分隔的单词，不区分大小写。\n"
            "统计每个单词出现的次数，按单词字典序升序输出，每行格式为 `word:count`。"
        ),
        examples=(
            {"input": "apple banana apple", "output": "apple:2\nbanana:1", "explanation": "apple 出现 2 次"},
            {"input": "A a b", "output": "a:2\nb:1", "explanation": "A 和 a 视为同一个单词"},
        ),
        constraints=("单词总数 1–10^4", "只包含英文字母"),
        test_cases=(
            {"input": "apple banana apple", "expected_output": "apple:2\nbanana:1", "hidden": False},
            {"input": "A a b", "expected_output": "a:2\nb:1", "hidden": False},
            {
                "input": "cat dog dog bird cat",
                "expected_output": "bird:1\ncat:2\ndog:2",
                "hidden": True,
            },
            {"input": "x", "expected_output": "x:1", "hidden": True},
        ),
        template_code=(
            "words = input().lower().split()\n"
            "\n"
            "# TODO: 统计每个单词出现次数并按字典序输出\n"
        ),
        reference_code=(
            "words = input().lower().split()\n"
            "counts = {}\n"
            "for word in words:\n"
            "    counts[word] = counts.get(word, 0) + 1\n"
            "for word in sorted(counts):\n"
            "    print(f'{word}:{counts[word]}')\n"
        ),
    ),
    LibraryProblem(
        slug="unique_sorted",
        title="去重并排序",
        difficulty="easy",
        tags=("列表", "集合", "排序", "基础语法", "变量"),
        statement="输入一行用空格分隔的整数，去重后按升序输出，数字之间用一个空格分隔。",
        examples=(
            {"input": "3 1 2 3 2", "output": "1 2 3", "explanation": "去重后为 3 1 2，排序得 1 2 3"},
            {"input": "5 5 5", "output": "5", "explanation": "去重后只剩 5"},
        ),
        constraints=("整数个数 1–10^4", "每个整数的绝对值不超过 10^6"),
        test_cases=(
            {"input": "3 1 2 3 2", "expected_output": "1 2 3", "hidden": False},
            {"input": "5 5 5", "expected_output": "5", "hidden": False},
            {"input": "-1 0 -1 2", "expected_output": "-1 0 2", "hidden": True},
            {"input": "10 9 8", "expected_output": "8 9 10", "hidden": True},
        ),
        template_code=(
            "nums = list(map(int, input().split()))\n"
            "\n"
            "# TODO: 去重并升序输出\n"
            "print(' '.join(map(str, nums)))\n"
        ),
        reference_code=(
            "nums = list(map(int, input().split()))\n"
            "print(' '.join(map(str, sorted(set(nums)))))\n"
        ),
    ),
    LibraryProblem(
        slug="is_palindrome",
        title="回文判断",
        difficulty="easy",
        tags=("字符串", "双指针", "条件", "基础语法"),
        statement=(
            "输入一个字符串（忽略首尾空格与大小写），判断它是否是回文串。\n"
            "是回文输出 `yes`，否则输出 `no`。"
        ),
        examples=(
            {"input": "Level", "output": "yes", "explanation": "忽略大小写后 level 正反相同"},
            {"input": "hello", "output": "no", "explanation": "hello 反转为 olleh，不相同"},
        ),
        constraints=("字符串长度 1–1000",),
        test_cases=(
            {"input": "Level", "expected_output": "yes", "hidden": False},
            {"input": "hello", "expected_output": "no", "hidden": False},
            {"input": "  Abba  ", "expected_output": "yes", "hidden": True},
            {"input": "a", "expected_output": "yes", "hidden": True},
        ),
        template_code=(
            "s = input().strip().lower()\n"
            "\n"
            "# TODO: 判断 s 是否为回文并输出 yes / no\n"
        ),
        reference_code=(
            "s = input().strip().lower()\n"
            "print('yes' if s == s[::-1] else 'no')\n"
        ),
    ),
    LibraryProblem(
        slug="factorial",
        title="阶乘计算",
        difficulty="easy",
        tags=("函数", "递归", "循环", "基础语法"),
        statement=(
            "输入一个非负整数 n，输出 n 的阶乘（0! = 1）。\n"
            "请用函数实现阶乘计算。"
        ),
        examples=(
            {"input": "5", "output": "120", "explanation": "5! = 5 × 4 × 3 × 2 × 1 = 120"},
            {"input": "0", "output": "1", "explanation": "0! 规定为 1"},
        ),
        constraints=("0 ≤ n ≤ 12",),
        test_cases=(
            {"input": "5", "expected_output": "120", "hidden": False},
            {"input": "0", "expected_output": "1", "hidden": False},
            {"input": "1", "expected_output": "1", "hidden": True},
            {"input": "10", "expected_output": "3628800", "hidden": True},
        ),
        template_code=(
            "def factorial(n: int) -> int:\n"
            "    # TODO: 计算 n 的阶乘\n"
            "    return 1\n"
            "\n"
            "\n"
            "n = int(input())\n"
            "print(factorial(n))\n"
        ),
        reference_code=(
            "def factorial(n: int) -> int:\n"
            "    result = 1\n"
            "    for i in range(2, n + 1):\n"
            "        result *= i\n"
            "    return result\n"
            "\n"
            "\n"
            "n = int(input())\n"
            "print(factorial(n))\n"
        ),
    ),
    LibraryProblem(
        slug="average_score",
        title="成绩统计",
        difficulty="easy",
        tags=("数据分析", "列表", "统计", "基础语法"),
        statement=(
            "输入一行用空格分隔的成绩（整数），输出平均分（保留两位小数）和最高分，\n"
            "两者之间用一个空格分隔，例如 `90.00 100`。"
        ),
        examples=(
            {"input": "80 90 100", "output": "90.00 100", "explanation": "平均分 90.00，最高分 100"},
            {"input": "60 75", "output": "67.50 75", "explanation": "平均分 67.50，最高分 75"},
        ),
        constraints=("成绩个数 1–1000", "0 ≤ 成绩 ≤ 100"),
        test_cases=(
            {"input": "80 90 100", "expected_output": "90.00 100", "hidden": False},
            {"input": "60 75", "expected_output": "67.50 75", "hidden": False},
            {"input": "59", "expected_output": "59.00 59", "hidden": True},
            {"input": "88 92 100 76", "expected_output": "89.00 100", "hidden": True},
        ),
        template_code=(
            "scores = list(map(int, input().split()))\n"
            "\n"
            "# TODO: 输出平均分（两位小数）和最高分\n"
        ),
        reference_code=(
            "scores = list(map(int, input().split()))\n"
            "average = sum(scores) / len(scores)\n"
            "print(f'{average:.2f} {max(scores)}')\n"
        ),
    ),
    LibraryProblem(
        slug="odd_squares",
        title="奇数平方列表",
        difficulty="easy",
        tags=("推导式", "列表", "循环", "基础语法"),
        statement=(
            "输入一个正整数 n，用列表推导式生成 1 到 n 中所有奇数的平方，\n"
            "按升序输出，数字之间用一个空格分隔。"
        ),
        examples=(
            {"input": "5", "output": "1 9 25", "explanation": "1² = 1，3² = 9，5² = 25"},
            {"input": "6", "output": "1 9 25", "explanation": "6 以内奇数仍是 1、3、5"},
        ),
        constraints=("1 ≤ n ≤ 1000",),
        test_cases=(
            {"input": "5", "expected_output": "1 9 25", "hidden": False},
            {"input": "6", "expected_output": "1 9 25", "hidden": False},
            {"input": "1", "expected_output": "1", "hidden": True},
            {"input": "10", "expected_output": "1 9 25 49 81", "hidden": True},
        ),
        template_code=(
            "n = int(input())\n"
            "\n"
            "# TODO: 使用列表推导式生成 1..n 中奇数的平方\n"
            "squares = []\n"
            "print(' '.join(map(str, squares)))\n"
        ),
        reference_code=(
            "n = int(input())\n"
            "squares = [x * x for x in range(1, n + 1) if x % 2 == 1]\n"
            "print(' '.join(map(str, squares)))\n"
        ),
    ),
)

_BY_SLUG = {problem.slug: problem for problem in CATALOG}
_FALLBACK_SLUGS = ("even_sum", "reverse_words", "fizzbuzz")


def _tag_hit(tag: str, token: str) -> bool:
    t = tag.lower().strip()
    value = token.lower().strip()
    if not t or not value:
        return False
    if t in value:
        return True
    return len(value) >= 2 and len(value) <= 12 and value in t


def match_problems(
    unit_title: str,
    knowledge_points: list[str] | None,
    objectives: list[str] | None = None,
    difficulty: str = "mixed",
    limit: int = 3,
) -> list[tuple[LibraryProblem, float, list[str]]]:
    """按单元标题、知识点与学习目标匹配编程题，返回 (题目, 匹配分, 命中知识点)。"""
    kps = [str(kp).strip() for kp in (knowledge_points or []) if str(kp).strip()]
    objs = [str(obj).strip() for obj in (objectives or []) if str(obj).strip()]
    tokens = [item for item in [unit_title, *kps, *objs] if item and item.strip()]
    token_lowers = [token.lower() for token in tokens]
    full_text = " ".join(token_lowers)
    difficulty_rank = {"easy": 0, "medium": 1, "hard": 2}

    scored: list[tuple[LibraryProblem, float, list[str]]] = []
    for problem in CATALOG:
        weight = 0
        for tag in problem.tags:
            tag_lower = tag.lower()
            hit = tag_lower in full_text or any(_tag_hit(tag_lower, token) for token in token_lowers)
            if hit:
                weight += _GENERIC_WEIGHT if tag in _GENERIC_TAGS else _SPECIFIC_WEIGHT
        if weight < _SPECIFIC_WEIGHT:
            continue
        matched_kps = [
            kp for kp in kps if any(_tag_hit(tag, kp) for tag in problem.tags)
        ]
        score = 40.0 + weight * 2
        if difficulty in difficulty_rank:
            if problem.difficulty == difficulty:
                score += 4
            elif abs(difficulty_rank[problem.difficulty] - difficulty_rank[difficulty]) == 1:
                score += 2
        scored.append((problem, min(100.0, score), matched_kps))

    scored.sort(key=lambda item: (-item[1], difficulty_rank.get(item[0].difficulty, 1), item[0].slug))
    selected = scored[: max(1, limit)]
    if len(selected) < max(1, limit):
        chosen = {item[0].slug for item in selected}
        for slug in _FALLBACK_SLUGS:
            if len(selected) >= max(1, limit):
                break
            if slug in chosen:
                continue
            selected.append((_BY_SLUG[slug], 30.0, []))
            chosen.add(slug)
    if not selected:
        selected = [(_BY_SLUG[slug], 30.0, []) for slug in _FALLBACK_SLUGS[: max(1, limit)]]
    return selected


def get_problem_by_slug(slug: str) -> LibraryProblem | None:
    return _BY_SLUG.get(slug)
