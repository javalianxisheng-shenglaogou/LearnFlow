"""M7 端到端冒烟验证：对运行中的本地服务验证自适应推荐、学习周报/阶段报告、学习计时、编程提交对比与前端代理。

用法（先启动后端 8000 与前端 5173，或运行 scripts/start_dev.py）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m7.py
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"

REFERENCE_CODES: dict[str, str] = {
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
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def base_title(title: str) -> str:
    return re.sub(r"（变体 \d+）$", "", title)


def reference_for(title: str) -> str:
    base = base_title(title)
    if base not in REFERENCE_CODES:
        raise AssertionError(f"本地题库缺少参考解：{title}")
    return REFERENCE_CODES[base]


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m7_{suffix}"
    client = httpx.Client(timeout=90.0)
    today = datetime.now(timezone.utc).date()
    week_start = today - timedelta(days=today.weekday())

    print("1. 健康检查")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.8.0", f"后端版本 0.8.0（实际 {health.get('version')}）")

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
            "display_name": "小七",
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
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]
    unit_title = unit["title"]
    unit_minutes = unit["estimated_minutes"]
    print(f"     当前学习单元：{unit_title}（知识点 {unit['knowledge_points']}）")

    print("3. 初始自适应推荐")
    resp = client.get(f"{API}/progress/adaptive", headers=headers)
    check(resp.status_code == 200, "获取 /progress/adaptive")
    plan = resp.json()
    check(plan["current_unit"] is not None and plan["current_unit"]["id"] == unit_id, "当前单元与路径一致")
    check(plan["average_mastery"] == 0.0 and plan["progress_percent"] == 0.0, "初始掌握度与进度为 0")
    check(plan["completed_units"] == 0 and plan["total_units"] == path["total_units"], "单元统计与路径一致")
    check(plan["weak_count"] == 0 and plan["mastered_count"] == 0, "初始无薄弱/已掌握知识点")
    check(
        plan["suggested_exercise"]["knowledge_point"] in unit["knowledge_points"],
        f"推荐练习知识点属于当前单元：{plan['suggested_exercise']['knowledge_point']}",
    )
    check(
        plan["suggested_exercise"]["count"] == 3 and plan["suggested_exercise"]["difficulty"] == "easy",
        "新知识点推荐 3 题 easy",
    )
    check(plan["suggested_coding"]["unit_id"] == unit_id and plan["suggested_coding"]["difficulty"] == "easy", "推荐编程题为当前单元 easy")
    check(plan["suggested_resource"]["unit_id"] == unit_id and plan["suggested_resource"]["difficulty"] == "beginner", "推荐资源为当前单元 beginner")
    check(bool(plan["next_steps"]), "返回下一步建议")
    check(all(step["route"] for step in plan["next_steps"]), "每条建议都有跳转路由")
    check([step["priority"] for step in plan["next_steps"]] == sorted(step["priority"] for step in plan["next_steps"]), "下一步建议按优先级排序")
    check(any(step["type"] == "practice" for step in plan["next_steps"]), "包含练习建议")
    check("平均掌握度" in plan["summary"], "summary 包含掌握度描述")
    kp_names = [item["name"] for item in plan["knowledge_points"]]
    check(all(kp in kp_names for kp in unit["knowledge_points"]), "知识点列表覆盖当前单元")
    first_kp = plan["suggested_exercise"]["knowledge_point"]
    first_item = next(item for item in plan["knowledge_points"] if item["name"] == first_kp)
    check(first_item["level"] == "new" and first_item["action"] == "learn", "无学习记录知识点分层为 new/learn")

    print("4. 自适应出题（推荐值与显式覆盖）")
    resp = client.post(f"{API}/exercises/generate", headers=headers, json={"adaptive": True})
    check(resp.status_code == 201, "自适应出题")
    exercises = resp.json()
    check(len(exercises) == 3, f"按推荐生成 3 题（实际 {len(exercises)}）")
    check(all(item["difficulty"] == "easy" for item in exercises), "全部为 easy 难度")
    check(all(first_kp in item["knowledge_points"] for item in exercises), f"题目均覆盖推荐知识点「{first_kp}」")

    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"adaptive": True, "count": 2, "difficulty": "hard"},
    )
    check(resp.status_code == 201, "自适应出题 + 显式覆盖题量/难度")
    overridden = resp.json()
    check(len(overridden) == 2 and all(item["difficulty"] == "hard" for item in overridden), "显式 count/difficulty 覆盖推荐值")

    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"adaptive": True, "knowledge_point": "函数"},
    )
    check(resp.status_code == 201, "自适应出题 + 显式知识点")
    func_exercises = resp.json()
    check(len(func_exercises) == 3 and all("函数" in item["knowledge_points"] for item in func_exercises), "显式知识点按「函数」出 3 题")

    print("5. 答错当前单元知识点 → 薄弱 → 推荐 5 题与巩固建议")
    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={
            "knowledge_point": first_kp,
            "count": 1,
            "difficulty": "easy",
            "reuse": False,
            "types": ["single"],
        },
    )
    check(resp.status_code == 201, "生成 1 道单选题")
    exercise = resp.json()[0]
    resp = client.post(
        f"{API}/exercises/{exercise['id']}/submit",
        headers=headers,
        json={"answer": "Z"},
    )
    check(resp.status_code == 200 and resp.json()["is_correct"] is False, "提交错误答案")

    plan = client.get(f"{API}/progress/adaptive", headers=headers).json()
    check(plan["weak_count"] >= 1, f"薄弱知识点数量 {plan['weak_count']}")
    check(plan["suggested_exercise"]["knowledge_point"] == first_kp, "优先推荐薄弱知识点")
    check(plan["suggested_exercise"]["count"] == 5 and plan["suggested_exercise"]["difficulty"] == "easy", "薄弱知识点推荐 5 题 easy")
    check(plan["next_steps"][0]["type"] == "review" and plan["next_steps"][0]["route"] == "/resources", "下一步首项为巩固薄弱知识点（资源）")
    check(plan["next_steps"][1]["type"] == "practice" and "5 道" in plan["next_steps"][1]["title"], "第二步为 5 道基础练习")
    check("薄弱知识点" in plan["summary"], "summary 提示优先巩固薄弱知识点")
    weak_item = next(item for item in plan["knowledge_points"] if item["name"] == first_kp)
    check(weak_item["level"] == "weak" and weak_item["action"] == "remedial", "薄弱知识点分层为 weak/remedial")
    check(weak_item["suggested_resource_difficulty"] == "beginner", "薄弱知识点推荐 beginner 资源")

    resp = client.post(f"{API}/exercises/generate", headers=headers, json={"adaptive": True})
    check(resp.status_code == 201, "薄弱状态下的自适应出题")
    weak_exercises = resp.json()
    check(len(weak_exercises) == 5 and all(item["difficulty"] == "easy" for item in weak_exercises), "薄弱状态下生成 5 题 easy")

    print("6. 自适应资源推荐")
    resp = client.get(
        f"{API}/units/{unit_id}/resources",
        headers=headers,
        params={"sources": "curated", "adaptive": "true"},
    )
    check(resp.status_code == 200, "获取自适应资源推荐")
    resources = resp.json()
    check(resources["adaptive_difficulty"] == "beginner", f"推荐难度 beginner（实际 {resources['adaptive_difficulty']}）")
    print(f"     adaptive_note: {resources['adaptive_note']!r}")
    check("掌握度" in resources["adaptive_note"] and "入门" in resources["adaptive_note"], "返回自适应说明")
    beginner_items = [
        item for item in resources["items"] if item["source_type"] == "curated" and item["difficulty"] == "beginner"
    ]
    check(bool(beginner_items), "匹配到入门难度精选资源")
    check(all("已根据掌握度优先推荐" in item["reason"] for item in beginner_items), "入门资源 reason 追加掌握度说明")
    check(all(item["score"] <= 100.0 for item in resources["items"]), "加分后分数不超过 100")
    check(resources["items"][0]["difficulty"] == "beginner", "排序首位为入门资源")
    plain = client.get(
        f"{API}/units/{unit_id}/resources", headers=headers, params={"sources": "curated"}
    ).json()
    check(plain["adaptive_difficulty"] == "" and plain["adaptive_note"] == "", "未开启 adaptive 时不返回自适应字段")

    print("7. 学习计时：开始 / 暂停 / 继续 / 结束 / 手动补录")
    state = client.get(f"{API}/progress/timer", headers=headers).json()
    check(state["active"] is None and state["today_minutes"] == 0 and state["week_minutes"] == 0, "初始计时状态为空")
    check(client.post(f"{API}/progress/timer/pause", headers=headers).status_code == 404, "无计时时暂停返回 404")
    check(client.post(f"{API}/progress/timer/finish", headers=headers, json={}).status_code == 404, "无计时时结束返回 404")

    resp = client.post(f"{API}/progress/timer/start", headers=headers, json={"unit_id": unit_id})
    check(resp.status_code == 200, "开始计时")
    active = resp.json()["active"]
    check(active["status"] == "running" and active["unit_id"] == unit_id, "计时状态 running 且关联单元")
    check(active["unit_title"] == unit_title and active["source"] == "timer", "返回单元标题与来源 timer")
    timer_id = active["id"]

    resp = client.post(f"{API}/progress/timer/start", headers=headers, json={})
    check(resp.status_code == 400 and "进行中" in resp.json()["detail"], "重复开始计时返回 400")

    paused = client.post(f"{API}/progress/timer/pause", headers=headers).json()
    check(paused["active"]["status"] == "paused", "暂停后状态 paused")
    resumed = client.post(f"{API}/progress/timer/resume", headers=headers).json()
    check(resumed["active"]["status"] == "running", "继续后状态 running")

    resp = client.post(
        f"{API}/progress/timer/finish", headers=headers, json={"note": "学习基础语法"}
    )
    check(resp.status_code == 200, "结束计时")
    finished = resp.json()
    check(finished["timer"]["id"] == timer_id and finished["timer"]["status"] == "completed", "计时完成并返回同一条记录")
    check(finished["minutes"] >= 1, f"不足 1 分钟按 1 分钟计（{finished['minutes']} 分钟）")
    check(finished["today_minutes"] == finished["minutes"], "今日时长等于本次分钟数")
    check("已计入学习时长" in finished["message"], "返回计入提示")
    timer_minutes = finished["minutes"]

    state = client.get(f"{API}/progress/timer", headers=headers).json()
    check(state["active"] is None, "结束后无进行中计时")
    check(state["recent"][0]["id"] == timer_id and state["recent"][0]["note"] == "学习基础语法", "最近记录包含本次计时与备注")

    resp = client.post(
        f"{API}/progress/timer/manual",
        headers=headers,
        json={"minutes": 30, "unit_id": unit_id, "note": "复习笔记"},
    )
    check(resp.status_code == 200, "手动补录 30 分钟")
    manual = resp.json()
    check(manual["minutes"] == 30 and manual["timer"]["source"] == "manual", "补录来源 manual")
    check(manual["today_minutes"] == timer_minutes + 30, "今日时长累加 30 分钟")
    check("已补录 30 分钟" in manual["message"], "返回补录提示")

    state = client.get(f"{API}/progress/timer", headers=headers).json()
    check(len(state["recent"]) == 2 and state["recent"][0]["source"] == "manual", "最近记录按时间倒序且包含补录")
    check(state["week_minutes"] == timer_minutes + 30, f"本周时长 {state['week_minutes']} 分钟")

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    check(dashboard["week_study_minutes"] == timer_minutes + 30, "仪表盘本周学习时长同步计时与补录")
    study_events = [event for event in dashboard["recent_events"] if event["event_type"] == "study_time"]
    check(
        any(
            event["payload"].get("source") == "manual" and event["payload"].get("minutes") == 30
            for event in study_events
        ),
        "仪表盘动态包含手动补录的 study_time 事件",
    )
    check(
        any(
            event["payload"].get("source") == "timer" and event["payload"].get("unit_id") == unit_id
            for event in study_events
        ),
        "仪表盘动态包含计时器写入的 study_time 事件",
    )

    print("8. 学习周报：生成 / 复用 / refresh 覆盖更新")
    resp = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "weekly", "refresh": False}
    )
    check(resp.status_code == 200, "生成学习周报")
    report = resp.json()
    report_id = report["id"]
    check(report["period_type"] == "weekly", "报告类型 weekly")
    check(report["period_start"] == week_start.isoformat(), f"周报起始日为本周一 {week_start}")
    check(report["period_end"] == today.isoformat(), f"周报结束日为今天 {today}")
    check(report["title"] == f"本周学习报告（{week_start} 至 {today}）", f"周报标题：{report['title']}")
    check(report["model"] == "mock-tutor", "Mock 导师生成（model=mock-tutor）")
    check("学习总结" in report["summary"] and "练习：" in report["summary"] and "编程：" in report["summary"], "summary 含总结与练习/编程段落")
    check(bool(report["highlights"]), f"亮点 {len(report['highlights'])} 条")
    check(bool(report["suggestions"]) and all(item["title"] for item in report["suggestions"]), "建议包含标题")
    stats = report["stats"]
    check(stats["completed_unit_count"] == 0, "完成单元数 0")
    check(stats["study_minutes"] >= timer_minutes + 30, f"学习时长包含计时与补录（{stats['study_minutes']} 分钟）")
    check(stats["exercise"]["attempts"] == 1 and stats["exercise"]["accuracy"] == 0.0, "练习作答 1 次且正确率 0")
    check(stats["exercise"]["wrong_questions"] >= 1, "错题本记录待巩固错题")
    check(stats["coding"]["submissions"] == 0, "尚未提交编程题")
    check(first_kp in stats["mastery"]["weak"], f"薄弱列表包含「{first_kp}」")
    check(any(item["name"] == first_kp for item in stats["weak_details"]), "weak_details 包含薄弱知识点与分数")
    check(bool(stats["next_focus"]), "返回下一步重点 next_focus")
    check(any("优先巩固" in item["title"] for item in report["suggestions"]), "薄弱时建议优先巩固")

    resp = client.post(f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"})
    check(resp.status_code == 200 and resp.json()["id"] == report_id, "未 refresh 时复用当期报告（同 ID）")
    check(resp.json()["stats"]["completed_unit_count"] == 0, "复用报告统计保持不变")

    print("9. 完成单元、提交编程题并对比两次提交")
    check(client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "in_progress"}).status_code == 200, "单元置为进行中")
    check(client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "completed"}).status_code == 200, "完成当前单元")

    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"knowledge_point": "函数", "count": 1, "reuse": False},
    )
    check(resp.status_code == 201, "按知识点「函数」生成编程题")
    problem = resp.json()[0]
    check(problem["title"].startswith("阶乘计算") and problem["knowledge_points"] == ["函数"], f"命中题目：{problem['title']}")
    problem_id = problem["id"]
    reference_code = reference_for(problem["title"])

    resp = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": "print('wrong answer')\n"},
    )
    check(resp.status_code == 200, "提交错误代码")
    wrong_sub = resp.json()["submission"]
    check(wrong_sub["status"] == "failed" and wrong_sub["passed_count"] == 0 and wrong_sub["total_count"] == 4, "错误提交 0/4 failed")

    resp = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": reference_code},
    )
    check(resp.status_code == 200, "提交参考解")
    passed_sub = resp.json()["submission"]
    check(passed_sub["status"] == "passed" and passed_sub["passed_count"] == 4, "参考解 4/4 passed")

    resp = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong_sub["id"], "target_id": passed_sub["id"]},
    )
    check(resp.status_code == 200, "对比两次提交（错误 → 参考解）")
    cmp = resp.json()
    check(cmp["problem_id"] == problem_id and cmp["problem_title"] == problem["title"], "对比结果带题目信息")
    check(cmp["base"]["id"] == wrong_sub["id"] and cmp["target"]["id"] == passed_sub["id"], "基准与目标提交正确")
    check(cmp["status_changed"] is True, "状态发生变化")
    check(cmp["passed_delta"] == 4, f"通过用例 +4（实际 {cmp['passed_delta']}）")
    check(cmp["resolved_cases"] == 4 and cmp["regressed_cases"] == 0 and cmp["unchanged_cases"] == 0, "解决 4 个用例、无回退")
    check(cmp["added_lines"] >= 1 and cmp["removed_lines"] >= 1, f"代码增删行：+{cmp['added_lines']} / -{cmp['removed_lines']}")
    check(cmp["runtime_delta_ms"] == passed_sub["runtime_ms"] - wrong_sub["runtime_ms"], "耗时差值与提交记录一致")
    diff_types = {line["type"] for line in cmp["diff"]}
    check({"header", "add", "remove"} <= diff_types, f"diff 包含 header/add/remove：{sorted(diff_types)}")
    check(diff_types <= {"header", "add", "remove", "context"}, "diff 类型合法")
    check(any(line["type"] == "add" and line["text"].startswith("+") for line in cmp["diff"]), "新增行保留 + 前缀")
    check(any(line["type"] == "remove" and line["text"].startswith("-") for line in cmp["diff"]), "删除行保留 - 前缀")
    check(len(cmp["cases"]) == 4, "逐用例对比 4 个用例")
    check(len([case for case in cmp["cases"] if case["hidden"]]) == 2, "2 个隐藏用例仅标记 hidden")
    check(all(case["changed"] and case["target_passed"] and not case["base_passed"] for case in cmp["cases"]), "4 个用例均由未通过变为通过")
    check(all("input" not in case and "expected_output" not in case for case in cmp["cases"]), "逐用例变化不泄露隐藏用例内容")

    reverse = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": passed_sub["id"], "target_id": wrong_sub["id"]},
    ).json()
    check(reverse["passed_delta"] == -4 and reverse["resolved_cases"] == 0 and reverse["regressed_cases"] == 4, "反向对比回退 4 个用例")
    check(reverse["status_changed"] is True, "反向对比状态变化")

    other_problem = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"knowledge_point": "函数", "count": 1, "reuse": False},
    ).json()[0]
    other_sub = client.post(
        f"{API}/coding/problems/{other_problem['id']}/submit",
        headers=headers,
        json={"code": "print(1)\n"},
    ).json()["submission"]
    resp = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong_sub["id"], "target_id": other_sub["id"]},
    )
    check(resp.status_code == 400 and "同一道" in resp.json()["detail"], "不同题目的提交对比返回 400")
    resp = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong_sub["id"], "target_id": wrong_sub["id"]},
    )
    check(resp.status_code == 400 and "不同" in resp.json()["detail"], "同一提交对比返回 400")
    check(
        client.post(
            f"{API}/coding/submissions/compare", headers=headers, json={"base_id": wrong_sub["id"]}
        ).status_code
        == 422,
        "缺少 target_id 返回 422",
    )
    check(
        client.post(
            f"{API}/coding/submissions/compare",
            headers=headers,
            json={"base_id": wrong_sub["id"], "target_id": 999999},
        ).status_code
        == 404,
        "目标提交不存在返回 404",
    )

    print("10. refresh 周报更新统计与阶段报告")
    resp = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "weekly", "refresh": True}
    )
    check(resp.status_code == 200, "重新生成本期周报")
    refreshed = resp.json()
    check(refreshed["id"] == report_id, "refresh 覆盖同一条周报记录")
    stats = refreshed["stats"]
    check(stats["completed_unit_count"] == 1 and stats["completed_units"] == [unit_title], f"完成单元统计更新：{stats['completed_units']}")
    check(stats["study_minutes"] >= unit_minutes + timer_minutes + 30, f"学习时长含单元预计时长与计时补录（{stats['study_minutes']} 分钟）")
    check(stats["exercise"]["attempts"] == 1 and stats["exercise"]["accuracy"] == 0.0, "练习统计保持不变")
    check(stats["coding"]["submissions"] == 3 and stats["coding"]["passed"] == 1, "编程提交 3 次、通过 1 次")
    check(stats["coding"]["pass_rate"] == 33.3 and stats["coding"]["solved"] == 1, f"编程通过率 33.3%、解决 1 题（实际 {stats['coding']['pass_rate']}）")
    check(stats["coding"]["problems"] >= 2, "累计题目数包含生成的编程题")
    check(first_kp in stats["mastery"]["weak"], "完成单元后薄弱知识点仍保留")
    check("完成 1 个学习单元" in refreshed["highlights"], "亮点包含完成单元")
    check(any("复盘编程提交" in item["title"] for item in refreshed["suggestions"]), "有编程提交后建议复盘提交")

    resp = client.post(f"{API}/reports/generate", headers=headers, json={"period_type": "stage"})
    check(resp.status_code == 200, "生成阶段报告")
    stage_report = resp.json()
    stage_id = stage_report["id"]
    check(stage_report["period_type"] == "stage" and stage_id != report_id, "阶段报告为独立记录")
    check("阶段学习报告" in stage_report["title"], f"阶段报告标题：{stage_report['title']}")
    check(stage_report["period_start"] == today.isoformat(), "阶段报告起始日为路径创建日")
    check(stage_report["stats"]["completed_unit_count"] == 1, "阶段报告完成单元数 1")
    check(stage_report["stats"]["stage"]["total_units"] == path["total_units"], "阶段报告单元总数与路径一致")
    check(stage_report["stats"]["stage"]["completed_units"] == 1, "阶段进度 completed_units=1")
    check(bool(stage_report["stats"]["stage"].get("current_unit")), "阶段报告返回当前推荐单元")

    print("11. 报告列表 / 筛选 / 详情 / 删除")
    listing = client.get(f"{API}/reports", headers=headers)
    check(listing.status_code == 200 and len(listing.json()) == 2, "报告列表共 2 份")
    weekly_only = client.get(f"{API}/reports", headers=headers, params={"period_type": "weekly"}).json()
    check(len(weekly_only) == 1 and weekly_only[0]["id"] == report_id, "按 weekly 筛选仅返回周报")
    stage_only = client.get(f"{API}/reports", headers=headers, params={"period_type": "stage"}).json()
    check(len(stage_only) == 1 and stage_only[0]["id"] == stage_id, "按 stage 筛选仅返回阶段报告")
    detail = client.get(f"{API}/reports/{report_id}", headers=headers)
    check(detail.status_code == 200 and detail.json()["id"] == report_id, "获取周报详情")
    check(len(detail.json()["stats"]["completed_units"]) == 1, "详情包含完整统计")
    resp = client.delete(f"{API}/reports/{stage_id}", headers=headers)
    check(resp.status_code == 204, "删除阶段报告返回 204")
    check(client.get(f"{API}/reports/{stage_id}", headers=headers).status_code == 404, "删除后详情返回 404")
    check(len(client.get(f"{API}/reports", headers=headers).json()) == 1, "删除后列表剩 1 份")

    print("12. 越权与参数校验")
    other = f"{username}_o"
    other_token = client.post(
        f"{API}/auth/register",
        json={"username": other, "email": f"{other}@example.com", "password": "secret123"},
    ).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    check(client.get(f"{API}/reports/{report_id}", headers=other_headers).status_code == 404, "其他用户查看报告返回 404")
    check(client.delete(f"{API}/reports/{report_id}", headers=other_headers).status_code == 404, "其他用户删除报告返回 404")
    check(
        client.post(
            f"{API}/coding/submissions/compare",
            headers=other_headers,
            json={"base_id": wrong_sub["id"], "target_id": passed_sub["id"]},
        ).status_code
        == 404,
        "其他用户对比提交返回 404",
    )
    check(
        client.post(f"{API}/progress/timer/start", headers=other_headers, json={"unit_id": unit_id}).status_code == 404,
        "其他用户关联该单元开始计时返回 404",
    )
    check(
        client.post(
            f"{API}/progress/timer/manual", headers=other_headers, json={"minutes": 10, "unit_id": unit_id}
        ).status_code
        == 404,
        "其他用户为该单元补录时长返回 404",
    )
    other_state = client.get(f"{API}/progress/timer", headers=other_headers).json()
    check(other_state["active"] is None and other_state["today_minutes"] == 0, "其他用户计时状态隔离")
    check(
        client.post(f"{API}/reports/generate", headers=headers, json={"period_type": "monthly"}).status_code == 422,
        "非法报告周期返回 422",
    )
    check(
        client.post(f"{API}/progress/timer/manual", headers=headers, json={"minutes": 0}).status_code == 422,
        "补录 0 分钟返回 422",
    )
    check(
        client.post(f"{API}/progress/timer/manual", headers=headers, json={"minutes": 601}).status_code == 422,
        "补录超过 600 分钟返回 422",
    )
    check(
        client.post(f"{API}/progress/timer/manual", headers=headers, json={"minutes": 10, "unit_id": 999999}).status_code == 404,
        "补录关联不存在的单元返回 404",
    )
    check(
        client.post(f"{API}/progress/timer/start", headers=headers, json={"unit_id": 999999}).status_code == 404,
        "关联不存在的单元开始计时返回 404",
    )
    check(client.get(f"{API}/progress/adaptive").status_code == 401, "未登录访问自适应推荐返回 401")
    check(client.get(f"{API}/progress/timer").status_code == 401, "未登录访问学习计时返回 401")
    check(client.post(f"{API}/progress/timer/start", json={}).status_code == 401, "未登录开始计时返回 401")
    check(client.get(f"{API}/reports").status_code == 401, "未登录访问报告列表返回 401")
    check(client.post(f"{API}/reports/generate", json={}).status_code == 401, "未登录生成报告返回 401")
    check(
        client.post(
            f"{API}/coding/submissions/compare",
            json={"base_id": wrong_sub["id"], "target_id": passed_sub["id"]},
        ).status_code
        == 401,
        "未登录对比提交返回 401",
    )

    print("13. 前端页面、源码与代理")
    for path in [
        "/report",
        "/src/views/ReportsView.vue",
        "/src/components/StudyTimerCard.vue",
        "/src/api/reports.ts",
        "/src/api/progress.ts",
        "/src/api/coding.ts",
        "/src/api/resources.ts",
        "/src/views/HomeView.vue",
        "/src/views/ExercisesView.vue",
        "/src/views/ResourcesView.vue",
        "/src/views/CodingView.vue",
        "/src/router/index.ts",
        "/src/App.vue",
    ]:
        code = client.get(f"{FRONTEND}{path}").status_code
        check(code == 200, f"前端 {path} 返回 200")

    reports_source = client.get(f"{FRONTEND}/src/views/ReportsView.vue").text
    check("generateReport" in reports_source and "MarkdownView" in reports_source, "ReportsView 接入报告接口与 Markdown 渲染")
    timer_source = client.get(f"{FRONTEND}/src/components/StudyTimerCard.vue").text
    check("startTimer" in timer_source and "manualStudyTime" in timer_source and "finishTimer" in timer_source, "StudyTimerCard 接入计时与补录接口")
    home_source = client.get(f"{FRONTEND}/src/views/HomeView.vue").text
    check("StudyTimerCard" in home_source and "getAdaptivePlan" in home_source, "HomeView 接入计时卡片与自适应建议")
    exercises_source = client.get(f"{FRONTEND}/src/views/ExercisesView.vue").text
    check("adaptive" in exercises_source and "getAdaptivePlan" in exercises_source, "ExercisesView 接入自适应出题")
    resources_source = client.get(f"{FRONTEND}/src/views/ResourcesView.vue").text
    check("adaptive" in resources_source and "adaptive_note" in resources_source, "ResourcesView 接入按掌握度推荐")
    coding_source = client.get(f"{FRONTEND}/src/views/CodingView.vue").text
    check("compareCodeSubmissions" in coding_source and "diff-view" in coding_source, "CodingView 接入提交对比与 diff 视图")
    app_source = client.get(f"{FRONTEND}/src/App.vue").text
    check("v0.8.0" in app_source and "/report" in app_source and "mobile-nav" in app_source, "App.vue 启用学习报告菜单、0.8.0 版本与移动端导航")
    router_source = client.get(f"{FRONTEND}/src/router/index.ts").text
    check('"/report"' in router_source and "ReportsView" in router_source, "路由注册 /report")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(proxy.status_code == 200 and proxy.json()["version"] == "0.8.0", "前端代理 /api 正常（0.8.0）")

    print("\nM7 端到端验证全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
