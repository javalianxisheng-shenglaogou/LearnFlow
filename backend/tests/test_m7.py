"""后端测试：自适应推荐、学习周报/阶段报告、学习计时与编程提交对比。"""
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai import AIError
from app.core.database import SessionLocal
from app.models.entities import AICallLog, LearningReport
from app.services import report_service
from app.services.coding_library import CATALOG

API = "/api/v1"


def _auth_headers(client: TestClient, username: str) -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "secret123",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _onboard_and_path(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小七",
            "level": "beginner",
            "interests": ["Python", "数据分析"],
            "weekly_hours": 6,
            "learning_style": "mixed",
            "answer_mode": "guided",
            "goal_title": "3 个月入门 Python 数据分析",
            "goal_description": "掌握 pandas 与可视化",
            "target_date": "2027-03-31",
        },
    )
    assert resp.status_code == 201
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _reference_for(problem: dict) -> str:
    base_title = problem["title"].split("（变体")[0]
    library = next(item for item in CATALOG if item.title == base_title)
    return library.reference_code


def test_adaptive_plan_and_generation(client: TestClient) -> None:
    headers = _auth_headers(client, "m7_adapt")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]

    resp = client.get(f"{API}/progress/adaptive", headers=headers)
    assert resp.status_code == 200
    plan = resp.json()
    assert plan["current_unit"]["id"] == unit_id
    assert plan["total_units"] == path["total_units"]
    assert plan["weak_count"] == 0
    assert plan["suggested_exercise"]["knowledge_point"] in unit["knowledge_points"]
    assert 1 <= plan["suggested_exercise"]["count"] <= 5
    assert plan["suggested_exercise"]["difficulty"] in ("easy", "medium", "hard")
    assert plan["suggested_coding"]["unit_id"] == unit_id
    assert plan["suggested_resource"]["unit_id"] == unit_id
    assert plan["suggested_resource"]["difficulty"] == "beginner"
    assert plan["next_steps"], "应给出下一步建议"
    assert all(step["route"] for step in plan["next_steps"])
    assert any(step["type"] == "practice" for step in plan["next_steps"])
    kp_names = [item["name"] for item in plan["knowledge_points"]]
    for kp in unit["knowledge_points"]:
        assert kp in kp_names

    # 自适应出题：未显式指定题量/难度/知识点时使用推荐值（新知识点：3 题 easy）
    resp = client.post(f"{API}/exercises/generate", headers=headers, json={"adaptive": True})
    assert resp.status_code == 201, resp.text
    exercises = resp.json()
    assert len(exercises) == plan["suggested_exercise"]["count"] == 3
    assert all(item["difficulty"] == "easy" for item in exercises)
    assert all(plan["suggested_exercise"]["knowledge_point"] in item["knowledge_points"] for item in exercises)

    # 显式参数优先于自适应推荐
    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"adaptive": True, "count": 2, "difficulty": "hard"},
    )
    assert resp.status_code == 201
    overridden = resp.json()
    assert len(overridden) == 2
    assert all(item["difficulty"] == "hard" for item in overridden)

    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"adaptive": True, "knowledge_point": "函数"},
    )
    assert resp.status_code == 201
    func_exercises = resp.json()
    assert len(func_exercises) == 3
    assert all("函数" in item["knowledge_points"] for item in func_exercises)

    # 答错当前单元知识点 → 变为薄弱 → 推荐 5 题 easy + 复习建议
    focus_kp = plan["suggested_exercise"]["knowledge_point"]
    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={
            "knowledge_point": focus_kp,
            "count": 1,
            "difficulty": "easy",
            "reuse": False,
            "types": ["single"],
        },
    )
    assert resp.status_code == 201
    exercise = resp.json()[0]
    resp = client.post(
        f"{API}/exercises/{exercise['id']}/submit",
        headers=headers,
        json={"answer": "Z"},
    )
    assert resp.status_code == 200 and resp.json()["is_correct"] is False

    plan = client.get(f"{API}/progress/adaptive", headers=headers).json()
    assert plan["weak_count"] >= 1
    assert plan["suggested_exercise"]["knowledge_point"] == focus_kp
    assert plan["suggested_exercise"]["count"] == 5
    assert plan["suggested_exercise"]["difficulty"] == "easy"
    assert plan["next_steps"][0]["type"] == "review"
    assert "薄弱" in plan["summary"]
    weak_item = next(item for item in plan["knowledge_points"] if item["name"] == focus_kp)
    assert weak_item["level"] == "weak" and weak_item["action"] == "remedial"

    # 自适应资源推荐：单元掌握度低 → 优先入门难度并附说明
    resp = client.get(
        f"{API}/units/{unit_id}/resources",
        headers=headers,
        params={"sources": "curated", "adaptive": "true"},
    )
    assert resp.status_code == 200, resp.text
    resources = resp.json()
    assert resources["adaptive_difficulty"] == "beginner"
    assert "掌握度" in resources["adaptive_note"]
    beginner_items = [
        item
        for item in resources["items"]
        if item["source_type"] == "curated" and item["difficulty"] == "beginner"
    ]
    assert beginner_items, "入门资源应被匹配到"
    assert all("已根据掌握度优先推荐" in item["reason"] for item in beginner_items)
    assert resources["items"][0]["difficulty"] == "beginner"
    # 不开启 adaptive 时不返回自适应字段
    plain = client.get(
        f"{API}/units/{unit_id}/resources", headers=headers, params={"sources": "curated"}
    ).json()
    assert plain["adaptive_difficulty"] == "" and plain["adaptive_note"] == ""


def test_adaptive_plan_without_path(client: TestClient) -> None:
    headers = _auth_headers(client, "m7_new")
    plan = client.get(f"{API}/progress/adaptive", headers=headers).json()
    assert plan["current_unit"] is None
    assert plan["suggested_exercise"]["knowledge_point"] == "Python 基础"
    assert plan["suggested_coding"]["unit_id"] is None
    assert any(step["route"] == "/profile" for step in plan["next_steps"])
    assert "还没有学习数据" in plan["summary"]


class _FailingProvider:
    model = "failing-model"

    def complete(self, request):  # noqa: ANN001, ANN201
        raise AIError("模型服务暂时不可用")

    def stream(self, request):  # noqa: ANN001, ANN201
        raise AIError("模型服务暂时不可用")
        yield ""  # pragma: no cover


def test_weekly_and_stage_reports(client: TestClient, monkeypatch) -> None:
    assert client.post(f"{API}/reports/generate", json={}).status_code == 401
    assert client.get(f"{API}/reports").status_code == 401

    headers = _auth_headers(client, "m7_report")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]

    # 空数据周报：仍能生成起步建议
    resp = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"}
    )
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert report["period_type"] == "weekly"
    assert report["model"] == "mock-tutor"
    start = date.fromisoformat(report["period_start"])
    end = date.fromisoformat(report["period_end"])
    assert start.weekday() == 0 and start <= end
    assert "学习总结" in report["summary"]
    assert report["highlights"] and report["suggestions"]
    assert all(item["title"] for item in report["suggestions"])
    stats = report["stats"]
    assert stats["completed_unit_count"] == 0
    assert stats["exercise"]["attempts"] == 0 and stats["coding"]["submissions"] == 0
    report_id = report["id"]

    # 未 refresh 时复用当期报告
    again = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"}
    ).json()
    assert again["id"] == report_id and again["stats"]["completed_unit_count"] == 0

    # 产生学习行为：完成单元 + 计时 30 分钟 + 练习作答 + 编程提交
    assert client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "in_progress"}).status_code == 200
    assert client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "completed"}).status_code == 200
    resp = client.post(
        f"{API}/progress/timer/manual", headers=headers, json={"minutes": 30, "unit_id": unit_id}
    )
    assert resp.status_code == 200
    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={
            "knowledge_point": unit["knowledge_points"][0],
            "count": 1,
            "difficulty": "easy",
            "types": ["single"],
        },
    )
    assert resp.status_code == 201
    exercise = resp.json()[0]
    client.post(
        f"{API}/exercises/{exercise['id']}/submit", headers=headers, json={"answer": "Z"}
    )
    # 编程题按知识点「函数」出题并提交参考解，不影响当前单元知识点的掌握度（保持薄弱）
    resp = client.post(
        f"{API}/coding/problems/generate",
        headers=headers,
        json={"knowledge_point": "函数", "count": 1, "reuse": False},
    )
    assert resp.status_code == 201
    problem = resp.json()[0]
    assert problem["knowledge_points"] == ["函数"]
    submit_resp = client.post(
        f"{API}/coding/problems/{problem['id']}/submit",
        headers=headers,
        json={"code": _reference_for(problem)},
    )
    assert submit_resp.status_code == 200 and submit_resp.json()["submission"]["status"] == "passed"

    # refresh 重新生成：统计数据更新、同一条记录被覆盖
    refreshed = client.post(
        f"{API}/reports/generate",
        headers=headers,
        json={"period_type": "weekly", "refresh": True},
    ).json()
    assert refreshed["id"] == report_id
    stats = refreshed["stats"]
    assert stats["completed_unit_count"] == 1
    assert stats["completed_units"] == [unit["title"]]
    assert stats["study_minutes"] >= unit["estimated_minutes"] + 30
    assert stats["exercise"]["attempts"] == 1 and stats["exercise"]["accuracy"] == 0.0
    assert stats["coding"]["submissions"] == 1 and stats["coding"]["passed"] == 1
    assert stats["coding"]["pass_rate"] == 100.0
    assert stats["mastery"]["weak"], "答错知识点应进入薄弱列表"
    assert any("优先巩固" in item["title"] for item in refreshed["suggestions"])

    # 阶段报告
    resp = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "stage"}
    )
    assert resp.status_code == 200
    stage_report = resp.json()
    assert stage_report["period_type"] == "stage"
    assert stage_report["id"] != report_id
    assert "阶段学习报告" in stage_report["title"]
    assert stage_report["stats"]["stage"]["total_units"] == path["total_units"]
    assert stage_report["stats"]["stage"]["completed_units"] == 1

    # 列表 / 详情 / 筛选
    listing = client.get(f"{API}/reports", headers=headers).json()
    assert len(listing) == 2
    weekly_only = client.get(f"{API}/reports", headers=headers, params={"period_type": "weekly"}).json()
    assert len(weekly_only) == 1 and weekly_only[0]["id"] == report_id
    detail = client.get(f"{API}/reports/{report_id}", headers=headers)
    assert detail.status_code == 200 and detail.json()["id"] == report_id
    assert client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "monthly"}
    ).status_code == 422

    # AI 调用日志
    with SessionLocal() as db:
        logs = db.scalars(
            select(AICallLog).where(
                AICallLog.scene == "weekly_report", AICallLog.status == "ok"
            )
        ).all()
        assert len(logs) >= 3
        assert db.scalars(select(LearningReport)).all()

    # AI 异常降级：仍生成报告，摘要标注原因，日志记为 error
    monkeypatch.setattr(report_service, "get_ai_provider", lambda: _FailingProvider())
    fallback = client.post(
        f"{API}/reports/generate",
        headers=headers,
        json={"period_type": "weekly", "refresh": True},
    )
    assert fallback.status_code == 200
    body = fallback.json()
    assert body["id"] == report_id
    assert "AI 生成暂不可用" in body["summary"] and "模型服务暂时不可用" in body["summary"]
    assert body["model"] == "failing-model"
    with SessionLocal() as db:
        error_logs = db.scalars(
            select(AICallLog).where(
                AICallLog.scene == "weekly_report", AICallLog.status == "error"
            )
        ).all()
        assert len(error_logs) == 1

    # 越权隔离与删除
    other = _auth_headers(client, "m7_report_o")
    assert client.get(f"{API}/reports/{report_id}", headers=other).status_code == 404
    assert client.delete(f"{API}/reports/{report_id}", headers=other).status_code == 404
    assert client.delete(f"{API}/reports/{report_id}", headers=headers).status_code == 204
    assert client.get(f"{API}/reports/{report_id}", headers=headers).status_code == 404


def test_study_timer_flow(client: TestClient) -> None:
    assert client.get(f"{API}/progress/timer").status_code == 401
    assert client.post(f"{API}/progress/timer/start", json={}).status_code == 401

    headers = _auth_headers(client, "m7_timer")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]
    before = client.get(f"{API}/progress/dashboard", headers=headers).json()["week_study_minutes"]

    state = client.get(f"{API}/progress/timer", headers=headers).json()
    assert state["active"] is None
    assert state["today_minutes"] == 0 and state["recent"] == []

    assert client.post(f"{API}/progress/timer/pause", headers=headers).status_code == 404
    assert client.post(f"{API}/progress/timer/finish", headers=headers, json={}).status_code == 404

    # 开始计时（关联单元）
    resp = client.post(f"{API}/progress/timer/start", headers=headers, json={"unit_id": unit_id})
    assert resp.status_code == 200, resp.text
    state = resp.json()
    active = state["active"]
    assert active["status"] == "running" and active["unit_id"] == unit_id
    assert active["unit_title"] == unit["title"]
    assert active["source"] == "timer"
    timer_id = active["id"]

    # 重复开始被拒绝
    resp = client.post(f"{API}/progress/timer/start", headers=headers, json={})
    assert resp.status_code == 400
    assert "进行中" in resp.json()["detail"]

    # 暂停 → 继续
    paused = client.post(f"{API}/progress/timer/pause", headers=headers).json()
    assert paused["active"]["status"] == "paused"
    resumed = client.post(f"{API}/progress/timer/resume", headers=headers).json()
    assert resumed["active"]["status"] == "running"

    # 结束计时：不足 1 分钟按 1 分钟计，记录 study_time 事件
    finished = client.post(
        f"{API}/progress/timer/finish", headers=headers, json={"note": "学习单元"}
    )
    assert finished.status_code == 200, finished.text
    result = finished.json()
    assert result["timer"]["id"] == timer_id
    assert result["timer"]["status"] == "completed"
    assert result["minutes"] >= 1
    assert result["today_minutes"] == result["minutes"]
    assert "已计入学习时长" in result["message"]

    state = client.get(f"{API}/progress/timer", headers=headers).json()
    assert state["active"] is None
    assert state["recent"][0]["id"] == timer_id
    assert state["recent"][0]["note"] == "学习单元"
    assert state["today_minutes"] == result["minutes"]
    assert client.post(f"{API}/progress/timer/finish", headers=headers, json={}).status_code == 404

    # 手动补录 25 分钟
    resp = client.post(
        f"{API}/progress/timer/manual",
        headers=headers,
        json={"minutes": 25, "unit_id": unit_id, "note": "复习笔记"},
    )
    assert resp.status_code == 200, resp.text
    manual = resp.json()
    assert manual["minutes"] == 25
    assert manual["timer"]["source"] == "manual"
    assert manual["timer"]["status"] == "completed"
    assert manual["today_minutes"] == result["minutes"] + 25
    assert "已补录 25 分钟" in manual["message"]

    state = client.get(f"{API}/progress/timer", headers=headers).json()
    assert len(state["recent"]) == 2
    assert state["recent"][0]["source"] == "manual"

    # 仪表盘本周学习时长同步增加
    after = client.get(f"{API}/progress/dashboard", headers=headers).json()
    assert after["week_study_minutes"] == before + result["minutes"] + 25
    events = [
        event
        for event in after["recent_events"]
        if event["event_type"] == "study_time" and event["payload"].get("source") == "manual"
    ]
    assert events and events[0]["payload"]["minutes"] == 25
    assert events[0]["payload"]["unit_id"] == unit_id

    # 参数校验与越权
    assert client.post(
        f"{API}/progress/timer/manual", headers=headers, json={"minutes": 0}
    ).status_code == 422
    assert client.post(
        f"{API}/progress/timer/manual", headers=headers, json={"minutes": 601}
    ).status_code == 422
    assert client.post(
        f"{API}/progress/timer/manual", headers=headers, json={"minutes": 10, "unit_id": 999999}
    ).status_code == 404
    assert client.post(
        f"{API}/progress/timer/start", headers=headers, json={"unit_id": 999999}
    ).status_code == 404

    other = _auth_headers(client, "m7_timer_o")
    assert client.post(
        f"{API}/progress/timer/start", headers=other, json={"unit_id": unit_id}
    ).status_code == 404
    assert client.post(
        f"{API}/progress/timer/manual",
        headers=other,
        json={"minutes": 10, "unit_id": unit_id},
    ).status_code == 404
    other_state = client.get(f"{API}/progress/timer", headers=other).json()
    assert other_state["active"] is None and other_state["today_minutes"] == 0


def test_coding_submission_compare(client: TestClient) -> None:
    headers = _auth_headers(client, "m7_cmp")
    path = _onboard_and_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]
    resp = client.post(
        f"{API}/coding/problems/generate", headers=headers, json={"unit_id": unit_id, "count": 1}
    )
    assert resp.status_code == 201
    problem = resp.json()[0]
    problem_id = problem["id"]
    reference = _reference_for(problem)

    wrong = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": "print('wrong answer')\n"},
    ).json()["submission"]
    passed = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": reference},
    ).json()["submission"]
    assert wrong["status"] == "failed" and passed["status"] == "passed"

    resp = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong["id"], "target_id": passed["id"]},
    )
    assert resp.status_code == 200, resp.text
    cmp = resp.json()
    assert cmp["problem_id"] == problem_id
    assert cmp["problem_title"] == problem["title"]
    assert cmp["base"]["id"] == wrong["id"] and cmp["target"]["id"] == passed["id"]
    assert cmp["status_changed"] is True
    assert cmp["passed_delta"] == 4
    assert cmp["resolved_cases"] == 4 and cmp["regressed_cases"] == 0 and cmp["unchanged_cases"] == 0
    assert cmp["added_lines"] >= 1 and cmp["removed_lines"] >= 1
    types = {line["type"] for line in cmp["diff"]}
    assert {"header", "add", "remove"} <= types
    assert any(line["type"] == "add" and line["text"].startswith("+") for line in cmp["diff"])
    assert len(cmp["cases"]) == 4
    hidden_cases = [case for case in cmp["cases"] if case["hidden"]]
    assert len(hidden_cases) == 2
    assert all(case["target_passed"] and not case["base_passed"] for case in cmp["cases"])
    assert all(case["changed"] for case in cmp["cases"])

    # 反向对比：回退 4 个用例
    reverse = client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": passed["id"], "target_id": wrong["id"]},
    ).json()
    assert reverse["passed_delta"] == -4
    assert reverse["resolved_cases"] == 0 and reverse["regressed_cases"] == 4
    assert reverse["status_changed"] is True

    # 同一提交 / 缺参 / 不存在 / 未登录
    assert client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong["id"], "target_id": wrong["id"]},
    ).status_code == 400
    assert client.post(
        f"{API}/coding/submissions/compare", headers=headers, json={"base_id": wrong["id"]}
    ).status_code == 422
    assert client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong["id"], "target_id": 999999},
    ).status_code == 404
    assert client.post(
        f"{API}/coding/submissions/compare",
        json={"base_id": wrong["id"], "target_id": passed["id"]},
    ).status_code == 401

    # 不同题目不能对比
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
    assert client.post(
        f"{API}/coding/submissions/compare",
        headers=headers,
        json={"base_id": wrong["id"], "target_id": other_sub["id"]},
    ).status_code == 400

    # 越权：其他用户不能对比或查看
    other = _auth_headers(client, "m7_cmp_o")
    assert client.post(
        f"{API}/coding/submissions/compare",
        headers=other,
        json={"base_id": wrong["id"], "target_id": passed["id"]},
    ).status_code == 404
