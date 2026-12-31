"""M6 端到端冒烟验证：对运行中的本地服务验证编程练习（出题复用 / 受限子进程运行 / 判题 / 掌握度 40-40-20 / AI review / 提交历史）与前端代理。

用法（先启动后端 8000 与前端 5173）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m6.py
"""
from __future__ import annotations

import re
import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"

REVIEW_DIMENSIONS = ["正确性", "边界条件", "复杂度", "可读性", "命名", "安全隐患"]

REFERENCE_CODES: dict[str, str] = {
    "偶数求和": "nums = list(map(int, input().split()))\nprint(sum(n for n in nums if n % 2 == 0))\n",
    "FizzBuzz": (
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
    "反转单词顺序": "print(' '.join(input().split()[::-1]))\n",
    "两数之和": (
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
    "单词计数": (
        "words = input().lower().split()\n"
        "counts = {}\n"
        "for word in words:\n"
        "    counts[word] = counts.get(word, 0) + 1\n"
        "for word in sorted(counts):\n"
        "    print(f'{word}:{counts[word]}')\n"
    ),
    "去重并排序": (
        "nums = list(map(int, input().split()))\n"
        "print(' '.join(map(str, sorted(set(nums)))))\n"
    ),
    "回文判断": (
        "s = input().strip().lower()\n"
        "print('yes' if s == s[::-1] else 'no')\n"
    ),
    "阶乘计算": (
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
    "成绩统计": (
        "scores = list(map(int, input().split()))\n"
        "average = sum(scores) / len(scores)\n"
        "print(f'{average:.2f} {max(scores)}')\n"
    ),
    "奇数平方列表": (
        "n = int(input())\n"
        "squares = [x * x for x in range(1, n + 1) if x % 2 == 1]\n"
        "print(' '.join(map(str, squares)))\n"
    ),
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def normalize_output(text: str) -> str:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def base_title(title: str) -> str:
    return re.sub(r"（变体 \d+）$", "", title)


def reference_for(title: str) -> str:
    base = base_title(title)
    if base not in REFERENCE_CODES:
        raise AssertionError(f"本地题库缺少参考解：{title}")
    return REFERENCE_CODES[base]


def weighted_score(brief: dict) -> float:
    return round(
        0.4 * brief["exercise_score"] + 0.4 * brief["coding_score"] + 0.2 * brief["task_score"], 1
    )


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m6_{suffix}"
    client = httpx.Client(timeout=90.0)

    print("1. 健康检查")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.7.0", f"后端版本 0.7.0（实际 {health.get('version')}）")

    print("2. 注册、引导与生成学习路径")
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "secret123"},
    )
    check(resp.status_code == 201, "注册成功")
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小码",
            "level": "beginner",
            "interests": ["Python", "编程入门"],
            "weekly_hours": 6,
            "learning_style": "mixed",
            "answer_mode": "guided",
            "goal_title": "3 个月掌握 Python 编程基础",
            "goal_description": "能独立完成基础编程题",
            "target_date": "2027-03-31",
        },
    )
    check(resp.status_code == 201, "完成学习引导")

    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    check(resp.status_code in (200, 201), f"生成学习路径（{resp.status_code}）")
    path = resp.json()
    first_unit = path["stages"][0]["units"][0]
    unit_id = first_unit["id"]
    print(f"     当前学习单元：{first_unit['title']}（知识点 {first_unit.get('knowledge_points')}）")

    print("3. 编程练习元信息")
    resp = client.get(f"{API}/coding/meta", headers=headers)
    check(resp.status_code == 200, "获取 /coding/meta")
    meta = resp.json()
    check(meta["current_unit"] is not None, "返回当前单元")
    check(meta["current_unit"]["id"] == unit_id, f"当前单元为「{meta['current_unit']['title']}」")
    check(len(meta["units"]) == path["total_units"], f"可选单元数 {len(meta['units'])} 与路径一致")
    check(meta["total_problems"] == 0, "首次进入时题目数为 0")
    check(meta["total_submissions"] == 0 and meta["pass_rate"] == 0.0, "首次进入时提交统计为 0")

    print("4. 按当前单元生成编程题（复用旧题）")
    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"unit_id": unit_id, "difficulty": "mixed", "count": 1, "reuse": True},
    )
    check(resp.status_code == 201, f"生成编程题（{resp.status_code}）")
    problems = resp.json()
    check(len(problems) == 1, "返回 1 道编程题")
    problem = problems[0]
    problem_id = problem["id"]
    check(problem["language"] == "python", "语言为 python")
    check(problem["source"] == "local_template", "来源为本地题库 local_template")
    check(len(problem["sample_cases"]) == 2, "仅暴露 2 个非隐藏样例用例")
    check(all(case["input"] and case["expected_output"] for case in problem["sample_cases"]), "样例用例含输入与期望输出")
    check(bool(problem["statement"]) and bool(problem["template_code"]), "题面与模板代码非空")
    check(len(problem["knowledge_points"]) >= 1, "题目带知识点")
    reference_code = reference_for(problem["title"])
    print(f"     题目：{problem['title']}（难度 {problem['difficulty']}）")

    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"unit_id": unit_id, "difficulty": "mixed", "count": 1, "reuse": True},
    )
    check(resp.status_code == 201, "再次生成编程题")
    check(resp.json()[0]["id"] == problem_id, "默认复用未通过的旧题（同一条记录）")

    resp = client.get(f"{API}/coding/problems", headers=headers, params={"unit_id": unit_id})
    check(resp.status_code == 200 and any(item["id"] == problem_id for item in resp.json()), "题目列表包含该题")

    print("5. 关闭复用生成变体题，并按知识点出题")
    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"unit_id": unit_id, "count": 1, "reuse": False},
    )
    check(resp.status_code == 201, "关闭复用生成新题")
    variant = resp.json()[0]
    check(variant["id"] != problem_id, "新题为不同记录")
    check("变体" in variant["title"] and base_title(variant["title"]) == base_title(problem["title"]), f"标题追加变体后缀：{variant['title']}")

    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"knowledge_point": "函数", "count": 1, "reuse": False},
    )
    check(resp.status_code == 201, "按知识点「函数」出题")
    func_problem = resp.json()[0]
    check(func_problem["title"].startswith("阶乘计算"), f"命中函数类题目：{func_problem['title']}")
    check(func_problem["knowledge_points"] == ["函数"], "知识点为 函数")
    func_reference = reference_for(func_problem["title"])

    print("6. 自定义运行（不计分、不写提交记录）")
    first_case = problem["sample_cases"][0]
    resp = client.post(f"{API}/coding/problems/{problem_id}/run", headers=headers, json={"code": reference_code})
    check(resp.status_code == 200, "运行参考解")
    run_out = resp.json()
    check(run_out["status"] == "ok" and run_out["exit_code"] == 0, "运行状态 ok")
    check(
        normalize_output(run_out["stdout"]) == normalize_output(first_case["expected_output"]),
        f"默认使用首个样例输入，输出正确：{run_out['stdout'].strip()!r}",
    )
    check(run_out["timed_out"] is False and run_out["truncated"] is False, "未超时、未截断")

    resp = client.post(f"{API}/coding/problems/{problem_id}/run", headers=headers, json={"code": "print(1 / 0)\n"})
    run_err = resp.json()
    check(run_err["status"] == "error" and run_err["exit_code"] not in (0, None), "运行出错返回 error 与非零退出码")
    check("ZeroDivisionError" in run_err["stderr"], "stderr 含异常信息")

    resp = client.post(
        f"{API}/coding/problems/{problem_id}/run",
        headers=headers,
        json={"code": "while True:\n    pass\n"},
    )
    run_timeout = resp.json()
    check(run_timeout["status"] == "timeout" and run_timeout["timed_out"] is True, "死循环被超时终止")
    check("执行超时" in run_timeout["stderr"], "超时提示写入 stderr")

    resp = client.post(
        f"{API}/coding/problems/{problem_id}/run",
        headers=headers,
        json={"code": "s = input()\nprint(s[::-1])\n", "stdin": "abc\n"},
    )
    run_stdin = resp.json()
    check(run_stdin["status"] == "ok" and run_stdin["stdout"].strip() == "cba", "支持自定义 stdin")

    resp = client.get(f"{API}/coding/submissions", headers=headers)
    check(resp.status_code == 200 and resp.json() == [], "自定义运行不产生提交记录")

    print("7. 提交错误代码（判题失败、隐藏用例脱敏、掌握度编程分项为 0）")
    resp = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": "print('wrong answer')\n"},
    )
    check(resp.status_code == 200, "提交错误代码")
    wrong_out = resp.json()
    wrong_sub = wrong_out["submission"]
    check(wrong_sub["kind"] == "submit", "提交类型为 submit")
    check(wrong_sub["status"] == "failed", "判题状态 failed")
    check(wrong_sub["passed_count"] == 0 and wrong_sub["total_count"] == 4, "0 / 4 通过")
    cases = wrong_sub["result"]["cases"]
    check(len(cases) == 4, "结果包含 4 个用例")
    hidden_cases = [case for case in cases if case["hidden"]]
    visible_cases = [case for case in cases if not case["hidden"]]
    check(len(hidden_cases) == 2 and len(visible_cases) == 2, "2 个隐藏用例 + 2 个可见用例")
    check(
        all(
            case["input"] == "" and case["expected_output"] == "" and case["actual_output"] == "" and case["stderr"] == ""
            for case in hidden_cases
        ),
        "隐藏用例不返回输入 / 期望输出 / 实际输出 / stderr",
    )
    check(all("隐藏用例" in case["message"] for case in hidden_cases), "隐藏用例仅提示通过情况")
    check(all(case["input"] and case["expected_output"] for case in visible_cases), "可见用例返回输入与期望输出")

    briefs = {item["knowledge_point"]: item for item in wrong_out["mastery"]}
    check(bool(briefs), "返回掌握度分项")
    for kp in problem["knowledge_points"]:
        check(kp in briefs, f"掌握度包含知识点「{kp}」")
        brief = briefs[kp]
        check(brief["coding_score"] == 0.0, f"「{kp}」编程分项为 0")
        check(brief["score"] == weighted_score(brief), f"「{kp}」总分符合 40/40/20 加权：{brief['score']}")

    print("8. 提交参考解（全部通过、编程分项 100、40/40/20 生效、通过后不再复用）")
    resp = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": reference_code},
    )
    check(resp.status_code == 200, "提交参考解")
    passed_out = resp.json()
    passed_sub = passed_out["submission"]
    check(passed_sub["status"] == "passed", "判题状态 passed")
    check(passed_sub["passed_count"] == 4 and passed_sub["total_count"] == 4, "4 / 4 通过")
    check(
        all(case["status"] == "passed" and case["passed"] for case in passed_sub["result"]["cases"]),
        "所有用例状态 passed",
    )
    check(
        all(
            case["input"] == "" and case["expected_output"] == ""
            for case in passed_sub["result"]["cases"]
            if case["hidden"]
        ),
        "通过时隐藏用例仍保持脱敏",
    )
    briefs = {item["knowledge_point"]: item for item in passed_out["mastery"]}
    for kp in problem["knowledge_points"]:
        brief = briefs[kp]
        check(brief["coding_score"] == 100.0, f"「{kp}」编程分项 100")
        check(brief["score"] == weighted_score(brief), f"「{kp}」总分符合 40/40/20 加权：{brief['score']}")
        check(brief["score"] >= 40.0, f"「{kp}」总分 ≥ 40（编程占 40%）")

    resp = client.post(
        f"{API}/coding/problems/{func_problem['id']}/submit",
        headers=headers,
        json={"code": func_reference},
    )
    check(resp.status_code == 200 and resp.json()["submission"]["status"] == "passed", "提交函数题参考解通过")

    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"unit_id": unit_id, "count": 1, "reuse": True},
    )
    check(resp.status_code == 201, "通过后再次按单元出题")
    check(resp.json()[0]["id"] != problem_id, "已通过的题目不再被复用")

    meta = client.get(f"{API}/coding/meta", headers=headers).json()
    check(meta["total_problems"] == 3, f"累计题目数 3（实际 {meta['total_problems']}）")
    check(meta["total_submissions"] == 3, f"提交次数 3（实际 {meta['total_submissions']}）")
    check(meta["passed_submissions"] == 2, "通过提交数 2")
    check(meta["solved_problems"] == 2, "已解决题目数 2")
    check(meta["pass_rate"] == 66.7, f"通过率 66.7%（实际 {meta['pass_rate']}）")
    check(meta["last_submission"] is not None and meta["last_submission"]["status"] == "passed", "最近提交为通过")
    kp_meta = {item["name"]: item for item in meta["knowledge_points"]}
    for kp in problem["knowledge_points"]:
        check(kp_meta[kp]["coding_score"] == 100.0, f"元信息「{kp}」编程分项 100")
    check(kp_meta["函数"]["coding_score"] == 100.0, "元信息「函数」编程分项 100")
    check(any(item["name"] == "函数" for item in meta["knowledge_points"]), "知识点列表包含 函数")

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    coding_events = [
        event for event in dashboard["recent_events"] if event["event_type"] == "coding_submitted"
    ]
    check(len(coding_events) == 3, f"仪表盘记录 3 条 coding_submitted 事件（实际 {len(coding_events)}）")
    check(
        any(
            event["payload"].get("problem_id") == problem_id
            and event["payload"].get("status") == "passed"
            and event["payload"].get("score") == 100.0
            for event in coding_events
        ),
        "事件包含通过提交的题目、状态与得分",
    )

    print("9. AI 代码 review（六维度、发现问题、复用同一条记录）")
    resp = client.post(f"{API}/coding/submissions/{wrong_sub['id']}/review", headers=headers)
    check(resp.status_code == 200, "对错误提交请求 review")
    review = resp.json()
    check(review["submission_id"] == wrong_sub["id"], "review 关联对应提交")
    dims = [item["name"] for item in review["dimensions"]]
    check(dims == REVIEW_DIMENSIONS, f"六维度顺序固定：{dims}")
    check(all(0 <= item["score"] <= 100 for item in review["dimensions"]), "各维度分数在 0–100")
    check(0 <= review["overall_score"] <= 100, f"综合分在 0–100：{review['overall_score']}")
    check(bool(review["summary"]), "包含总结")
    check(bool(review["issues"]), f"发现问题 {len(review['issues'])} 条")
    check(
        any("测试用例" in issue["title"] or "测试用例" in issue["detail"] for issue in review["issues"]),
        "指出测试用例未全部通过",
    )
    check(all(issue["severity"] in ("info", "warning", "error") for issue in review["issues"]), "问题级别合法")
    check(bool(review["improved_code"]), "包含改进后参考代码")

    resp = client.post(f"{API}/coding/submissions/{wrong_sub['id']}/review", headers=headers)
    check(resp.status_code == 200 and resp.json()["id"] == review["id"], "重复 review 复用同一条记录")

    resp = client.post(f"{API}/coding/submissions/{passed_sub['id']}/review", headers=headers)
    check(resp.status_code == 200, "对通过提交请求 review")
    passed_review = resp.json()
    check([item["name"] for item in passed_review["dimensions"]] == REVIEW_DIMENSIONS, "通过提交也返回六维度")
    check(passed_review["overall_score"] > review["overall_score"], "通过提交综合分高于错误提交")

    print("10. 提交历史与详情")
    resp = client.get(f"{API}/coding/submissions", headers=headers, params={"problem_id": problem_id})
    check(resp.status_code == 200, "获取提交历史")
    history = resp.json()
    check(len(history) == 2, "该题 2 条提交记录")
    check(all(item["kind"] == "submit" for item in history), "历史仅包含 submit 记录")
    check(history[0]["id"] == passed_sub["id"] and history[0]["status"] == "passed", "最新提交排在最前")

    resp = client.get(f"{API}/coding/submissions/{wrong_sub['id']}", headers=headers)
    check(resp.status_code == 200, "获取提交详情")
    detail = resp.json()
    check(detail["problem_title"] == problem["title"], "详情带题目标题")
    check(detail["review"] is not None and detail["review"]["id"] == review["id"], "详情带 review 报告")
    check(len(detail["submission"]["result"]["cases"]) == 4, "详情带用例结果")

    print("11. 越权与参数校验")
    other = f"{username}_o"
    other_token = client.post(
        f"{API}/auth/register",
        json={"username": other, "email": f"{other}@example.com", "password": "secret123"},
    ).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    check(
        client.get(f"{API}/coding/problems/{problem_id}", headers=other_headers).status_code == 404,
        "其他用户访问题目返回 404",
    )
    check(
        client.post(
            f"{API}/coding/problems/{problem_id}/run",
            headers=other_headers,
            json={"code": "print(1)\n"},
        ).status_code
        == 404,
        "其他用户运行题目返回 404",
    )
    check(
        client.post(
            f"{API}/coding/problems/{problem_id}/submit",
            headers=other_headers,
            json={"code": "print(1)\n"},
        ).status_code
        == 404,
        "其他用户提交题目返回 404",
    )
    check(
        client.get(f"{API}/coding/submissions/{wrong_sub['id']}", headers=other_headers).status_code == 404,
        "其他用户查看提交返回 404",
    )
    check(
        client.post(f"{API}/coding/submissions/{wrong_sub['id']}/review", headers=other_headers).status_code == 404,
        "其他用户 review 提交返回 404",
    )
    check(
        client.post(
            f"{API}/coding/problems/generate",
            headers=other_headers,
            json={"unit_id": unit_id, "count": 1},
        ).status_code
        == 404,
        "其他用户按该单元出题返回 404",
    )
    check(
        client.post(
            f"{API}/coding/problems/{problem_id}/submit",
            headers=headers,
            json={"code": ""},
        ).status_code
        == 422,
        "空代码提交返回 422",
    )
    check(
        client.post(
            f"{API}/coding/problems/generate",
            headers=headers,
            json={"knowledge_point": "函数", "count": 6},
        ).status_code
        == 422,
        "出题数量超限返回 422",
    )
    check(
        client.post(
            f"{API}/coding/problems/generate",
            headers=headers,
            json={"knowledge_point": "函数", "difficulty": "nightmare"},
        ).status_code
        == 422,
        "非法难度返回 422",
    )
    check(
        client.post(
            f"{API}/coding/problems/{problem_id}/run",
            headers=headers,
            json={"code": "x" * 20001},
        ).status_code
        == 422,
        "超长代码运行返回 422",
    )
    check(
        client.post(f"{API}/coding/problems/999999/run", headers=headers, json={"code": "print(1)\n"}).status_code
        == 404,
        "不存在的题目返回 404",
    )
    check(client.get(f"{API}/coding/meta").status_code == 401, "未登录访问 /coding/meta 返回 401")
    check(client.get(f"{API}/coding/submissions").status_code == 401, "未登录访问提交历史返回 401")

    print("12. 前端页面与代理")
    for path in ["/coding", "/src/views/CodingView.vue", "/src/components/CodeEditor.vue", "/src/api/coding.ts"]:
        code = client.get(f"{FRONTEND}{path}").status_code
        check(code == 200, f"前端 {path} 返回 200")
    view_source = client.get(f"{FRONTEND}/src/views/CodingView.vue").text
    check("CodeEditor" in view_source and "monaco-editor" not in view_source.lower(), "CodingView 通过 CodeEditor 组件接入编辑器")
    editor_source = client.get(f"{FRONTEND}/src/components/CodeEditor.vue").text
    check("monaco-editor" in editor_source, "CodeEditor 封装 monaco-editor")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(proxy.status_code == 200 and proxy.json()["version"] == "0.7.0", "前端代理 /api 正常（0.7.0）")

    print("\nM6 端到端验证全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
