"""本地代码 review 规则引擎：Mock 评审与 AI 不可用时的降级报告共用。

输出结构与真实模型返回的 JSON 一致，便于后续切换模型时不改数据结构。
"""
from __future__ import annotations

import re

DIMENSION_WEIGHTS: dict[str, float] = {
    "正确性": 0.35,
    "边界条件": 0.20,
    "复杂度": 0.15,
    "可读性": 0.10,
    "命名": 0.10,
    "安全隐患": 0.10,
}

_SINGLE_LETTER_ASSIGN = re.compile(r"(?m)^\s*([a-zA-Z])\s*=(?!=)")


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


def build_review_payload(
    code: str,
    *,
    language: str = "python",
    problem_title: str = "",
    status: str = "failed",
    passed_count: int = 0,
    total_count: int = 0,
) -> dict:
    """根据代码文本与测试结果生成结构化 review 报告（启发式规则）。"""
    code = code or ""
    lines = [line for line in code.splitlines() if line.strip()]
    line_count = len(lines)
    lower = code.lower()
    passed_all = total_count > 0 and passed_count == total_count

    # 1. 正确性
    if passed_all:
        correctness = 95.0
    elif status == "timeout":
        correctness = 30.0
    elif passed_count > 0:
        correctness = 55.0
    else:
        correctness = 40.0

    # 2. 边界条件
    edge = 70.0
    if "if " in code or "try:" in code:
        edge += 10
    if any(token in code for token in ("len(", "range(", "strip(", "split(", "in ")):
        edge += 8
    if "while true" in lower:
        edge -= 15
    if not passed_all:
        edge = min(edge, 60.0)
    edge = _clamp(edge)

    # 3. 复杂度
    loop_count = len(re.findall(r"(?m)^\s*(for|while)\b", code))
    uses_hash = any(token in code for token in ("set(", "{", "dict(", "in seen"))
    if loop_count >= 2 and not uses_hash:
        complexity = 70.0
    elif uses_hash:
        complexity = 88.0
    else:
        complexity = 82.0
    if line_count > 40:
        complexity -= 8
    complexity = _clamp(complexity)

    # 4. 可读性
    readability = 76.0
    if "def " in code:
        readability += 10
    if "#" in code:
        readability += 5
    if line_count > 40:
        readability -= 8
    if line_count <= 3:
        readability += 4
    readability = _clamp(readability)

    # 5. 命名
    naming = 82.0
    single_letters = {
        match.group(1)
        for match in _SINGLE_LETTER_ASSIGN.finditer(code)
        if match.group(1) not in ("i", "j", "k", "n", "x", "y")
    }
    if single_letters:
        naming -= min(15.0, 5.0 * len(single_letters))
    if "def " in code:
        naming += 6
    naming = _clamp(naming)

    # 6. 安全隐患
    security = 92.0
    security_notes: list[str] = []
    if "eval(" in code or "exec(" in code:
        security -= 45
        security_notes.append("使用了 eval/exec 动态执行代码")
    if any(token in code for token in ("os.system", "subprocess", "shutil.rmtree")):
        security -= 30
        security_notes.append("调用了系统命令或危险文件操作")
    if any(token in code for token in ("import socket", "import urllib", "import requests", "http://", "https://")):
        security -= 25
        security_notes.append("存在网络访问相关调用")
    if "open(" in code:
        security -= 12
        security_notes.append("涉及文件读写")
    security = _clamp(security)

    dims = {
        "正确性": (correctness, "全部测试用例通过" if passed_all else f"通过 {passed_count}/{total_count} 个测试用例"),
        "边界条件": (edge, "考虑了条件分支与输入边界" if edge >= 75 else "边界处理仍有提升空间"),
        "复杂度": (complexity, "使用哈希结构降低查找复杂度" if uses_hash else "注意循环嵌套带来的复杂度"),
        "可读性": (readability, "结构清晰，建议保持适当注释" if readability >= 80 else "可以拆分函数并补充注释"),
        "命名": (naming, "变量命名基本清晰" if naming >= 80 else "存在单字母变量，建议使用语义化命名"),
        "安全隐患": (security, "未发现明显安全隐患" if security >= 85 else "；".join(security_notes)),
    }
    dimensions = [
        {"name": name, "score": _clamp(score), "comment": comment}
        for name, (score, comment) in dims.items()
    ]
    overall = sum(dims[name][0] * weight for name, weight in DIMENSION_WEIGHTS.items())

    issues: list[dict] = []
    if not passed_all:
        if status == "timeout":
            issues.append(
                {
                    "severity": "error",
                    "title": "执行超时",
                    "detail": "程序在规定时间内没有结束，可能存在死循环或效率过低。",
                    "suggestion": "检查 while 循环的退出条件，避免重复计算。",
                }
            )
        elif status == "error":
            issues.append(
                {
                    "severity": "error",
                    "title": "运行出错",
                    "detail": "程序在部分测试用例上抛出异常并退出。",
                    "suggestion": "根据错误输出定位异常，检查输入解析与下标访问。",
                }
            )
        else:
            issues.append(
                {
                    "severity": "error",
                    "title": "测试用例未全部通过",
                    "detail": f"通过 {passed_count}/{total_count} 个测试用例。",
                    "suggestion": "对照未通过的用例检查边界情况与输出格式（空格、换行、大小写）。",
                }
            )
    if "eval(" in code or "exec(" in code:
        issues.append(
            {
                "severity": "error",
                "title": "存在不安全的动态执行",
                "detail": "eval/exec 会执行任意字符串代码，在真实项目中风险很高。",
                "suggestion": "改用显式解析或条件分支，避免动态执行用户输入。",
            }
        )
    if "while true" in lower:
        issues.append(
            {
                "severity": "warning",
                "title": "无限循环风险",
                "detail": "代码中出现 while True，需要确保存在明确的 break 条件。",
                "suggestion": "为循环设置清晰的退出条件或改用 for 循环。",
            }
        )
    if loop_count >= 2 and not uses_hash:
        issues.append(
            {
                "severity": "info",
                "title": "可能存在嵌套循环",
                "detail": "检测到多个循环且未使用哈希结构，数据量大时可能达到 O(n²)。",
                "suggestion": "考虑用字典或集合把查找降到 O(1)。",
            }
        )
    if "def " not in code:
        issues.append(
            {
                "severity": "info",
                "title": "建议拆分函数",
                "detail": "当前代码全部写在顶层，复用与测试都不方便。",
                "suggestion": "把核心逻辑封装成函数，例如 def solve(): ...。",
            }
        )
    if "#" not in code:
        issues.append(
            {
                "severity": "info",
                "title": "缺少注释",
                "detail": "代码没有注释，过一段时间后不容易快速理解思路。",
                "suggestion": "在关键步骤补充简短注释说明意图。",
            }
        )
    if single_letters:
        issues.append(
            {
                "severity": "info",
                "title": "变量命名可更清晰",
                "detail": f"检测到单字母变量：{'、'.join(sorted(single_letters))}。",
                "suggestion": "使用能表达含义的变量名，例如 total、result。",
            }
        )
    if not issues:
        issues.append(
            {
                "severity": "info",
                "title": "整体表现良好",
                "detail": "测试全部通过，代码结构清晰。",
                "suggestion": "可以尝试进一步优化变量命名与注释，提升可维护性。",
            }
        )

    if passed_all:
        summary = (
            f"「{problem_title or '本题'}」的代码通过全部 {total_count} 个测试用例。"
            f"整体得分 {_clamp(overall)} 分，正确性表现良好；"
            + ("可读性与命名仍有优化空间。" if overall < 85 else "结构清晰，继续保持。")
        )
    else:
        summary = (
            f"「{problem_title or '本题'}」的代码通过 {passed_count}/{total_count} 个测试用例，"
            f"整体得分 {_clamp(overall)} 分。建议先根据未通过的用例修正逻辑，再关注可读性与边界处理。"
        )

    improved = code if code.endswith("\n") else f"{code}\n"
    return {
        "overall_score": _clamp(overall),
        "summary": summary,
        "dimensions": dimensions,
        "issues": issues,
        "improved_code": improved,
    }
