"""后端测试：学习路径生成、单元状态流转、重新规划、仪表盘与掌握度。"""
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.services.path_planner import PathPlan, build_path_plan

API = "/api/v1"


def _auth_headers(client: TestClient, username: str = "alice") -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "secret123",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _onboard(
    client: TestClient,
    headers: dict[str, str],
    *,
    goal_title: str = "3 个月入门 Python 数据分析",
    level: str = "beginner",
    weekly_hours: float = 6,
) -> None:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小爱",
            "level": level,
            "interests": ["Python", "数据分析"],
            "weekly_hours": weekly_hours,
            "learning_style": "mixed",
            "answer_mode": "guided",
            "goal_title": goal_title,
            "goal_description": "掌握 pandas 与可视化",
            "target_date": "2027-03-31",
        },
    )
    assert resp.status_code == 201


def _generate(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _first_unit(path: dict) -> dict:
    return path["stages"][0]["units"][0]


def test_generate_requires_auth_and_goal(client: TestClient) -> None:
    assert client.post(f"{API}/paths/generate", json={}).status_code == 401
    assert client.get(f"{API}/paths").status_code == 401
    assert client.get(f"{API}/progress/dashboard").status_code == 401

    headers = _auth_headers(client)
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    assert resp.status_code == 400
    assert "学习目标" in resp.json()["detail"]


def test_generate_path_detail_and_versioning(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)

    path = _generate(client, headers)
    assert path["version"] == 1
    assert path["status"] == "active"
    assert 3 <= len(path["stages"]) <= 6
    assert path["total_units"] == sum(len(stage["units"]) for stage in path["stages"])
    assert path["completed_units"] == 0
    assert path["progress_percent"] == 0
    assert path["current_unit_id"] == _first_unit(path)["id"]
    assert path["goal_title"] == "3 个月入门 Python 数据分析"

    for stage in path["stages"]:
        assert stage["objective"]
        assert stage["acceptance_criteria"]
        assert stage["estimated_minutes"] == sum(unit["estimated_minutes"] for unit in stage["units"])
        for unit in stage["units"]:
            assert unit["knowledge_points"]
            assert unit["objectives"]
            assert unit["estimated_minutes"] >= 15
            assert unit["status"] == "not_started"

    listed = client.get(f"{API}/paths", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == path["id"]

    detail = client.get(f"{API}/paths/{path['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == path["id"]

    # 再次生成：同目标版本递增，旧路径归档
    second = _generate(client, headers)
    assert second["version"] == 2
    old = client.get(f"{API}/paths/{path['id']}", headers=headers).json()
    assert old["status"] == "archived"
    active = client.get(f"{API}/paths", headers=headers, params={"status": "active"}).json()
    assert [item["id"] for item in active] == [second["id"]]


def test_unit_status_flow_updates_progress_and_mastery(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)
    path = _generate(client, headers)
    first = _first_unit(path)
    second = path["stages"][0]["units"][1]

    # 开始
    started = client.patch(f"{API}/units/{first['id']}", headers=headers, json={"status": "in_progress"})
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert started.json()["started_at"] is not None
    assert started.json()["completed_at"] is None

    # 完成
    done = client.patch(f"{API}/units/{first['id']}", headers=headers, json={"status": "completed"})
    assert done.status_code == 200
    assert done.json()["completed_at"] is not None

    detail = client.get(f"{API}/paths/{path['id']}", headers=headers).json()
    assert detail["completed_units"] == 1
    assert detail["progress_percent"] == round(1 / detail["total_units"] * 100, 1)
    assert detail["completed_minutes"] == first["estimated_minutes"]
    assert detail["current_unit_id"] != first["id"]

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers)
    assert dashboard.status_code == 200
    data = dashboard.json()
    assert data["active_goal"]["title"] == "3 个月入门 Python 数据分析"
    assert data["path"]["id"] == path["id"]
    assert data["today_completed"] == 1
    assert data["week_completed_units"] == 1
    assert data["week_study_minutes"] == first["estimated_minutes"]
    assert data["streak_days"] == 1
    assert data["total_completed_units"] == 1
    assert len(data["today_tasks"]) == 3
    assert data["today_tasks"][0]["unit_id"] == detail["current_unit_id"]

    mastery = {item["knowledge_point"]: item for item in data["mastery"]}
    for kp in first["knowledge_points"]:
        assert mastery[kp]["task_score"] == 100.0
        assert mastery[kp]["score"] == 20.0  # 任务权重 20%
    assert data["average_mastery"] > 0

    # 跳过第二个单元：进度分母不计入已跳过单元
    skipped = client.patch(f"{API}/units/{second['id']}", headers=headers, json={"status": "skipped"})
    assert skipped.status_code == 200
    detail = client.get(f"{API}/paths/{path['id']}", headers=headers).json()
    assert detail["skipped_units"] == 1
    expected = round(1 / (detail["total_units"] - 1) * 100, 1)
    assert detail["progress_percent"] == expected

    # 重新打开已完成单元：完成记录与掌握度回退
    reopened = client.patch(
        f"{API}/units/{first['id']}", headers=headers, json={"status": "in_progress"}
    )
    assert reopened.status_code == 200
    assert reopened.json()["completed_at"] is None
    detail = client.get(f"{API}/paths/{path['id']}", headers=headers).json()
    assert detail["completed_units"] == 0
    mastery = {item["knowledge_point"]: item for item in client.get(f"{API}/progress/mastery", headers=headers).json()}
    for kp in first["knowledge_points"]:
        assert mastery[kp]["task_score"] == 0.0


def test_replan_creates_new_version_and_keeps_history(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)
    path = _generate(client, headers)
    first = path["stages"][0]["units"][0]
    second = path["stages"][0]["units"][1]

    assert client.patch(f"{API}/units/{first['id']}", headers=headers, json={"status": "completed"}).status_code == 200
    assert client.patch(f"{API}/units/{second['id']}", headers=headers, json={"status": "in_progress"}).status_code == 200

    replanned = client.post(f"{API}/paths/{path['id']}/replan", headers=headers)
    assert replanned.status_code == 201, replanned.text
    new_path = replanned.json()
    assert new_path["version"] == 2
    assert new_path["status"] == "active"
    assert new_path["goal_id"] == path["goal_id"]
    assert new_path["id"] != path["id"]
    assert "第 2 版路径" in new_path["summary"]
    assert new_path["stages"][0]["title"] == "复习与补基础"
    assert new_path["completed_units"] >= 1  # 已完成单元被保留
    assert new_path["progress_percent"] > 0

    # 旧版本归档但记录完整保留
    old = client.get(f"{API}/paths/{path['id']}", headers=headers).json()
    assert old["status"] == "archived"
    old_first = old["stages"][0]["units"][0]
    assert old_first["id"] == first["id"]
    assert old_first["status"] == "completed"

    # 归档路径不可再次重新规划
    again = client.post(f"{API}/paths/{path['id']}/replan", headers=headers)
    assert again.status_code == 400

    # 重新规划后掌握度只按新 active 路径统计，不重复计算
    mastery = {item["knowledge_point"]: item for item in client.get(f"{API}/progress/mastery", headers=headers).json()}
    for kp in first["knowledge_points"]:
        assert mastery[kp]["task_score"] == 100.0


def test_study_time_event(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)

    resp = client.post(
        f"{API}/progress/events", headers=headers, json={"minutes": 30, "note": "阅读文档"}
    )
    assert resp.status_code == 201
    event = resp.json()
    assert event["event_type"] == "study_time"
    assert event["payload"]["minutes"] == 30

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    assert dashboard["week_study_minutes"] == 30
    assert dashboard["streak_days"] == 1
    assert dashboard["recent_events"][0]["event_type"] == "study_time"

    assert client.post(f"{API}/progress/events", headers=headers, json={"minutes": 0}).status_code == 422


def test_ownership_isolation(client: TestClient) -> None:
    headers = _auth_headers(client, "alice")
    _onboard(client, headers)
    path = _generate(client, headers)
    unit = _first_unit(path)

    other = _auth_headers(client, "bob")
    assert client.get(f"{API}/paths/{path['id']}", headers=other).status_code == 404
    assert client.post(f"{API}/paths/{path['id']}/replan", headers=other).status_code == 404
    assert (
        client.patch(f"{API}/units/{unit['id']}", headers=other, json={"status": "completed"}).status_code
        == 404
    )


def test_planner_templates_and_validation() -> None:
    today = date(2026, 12, 29)
    plan, key = build_path_plan(
        goal_title="3 个月入门 Python 数据分析",
        level="beginner",
        weekly_hours=6,
        target_date=today + timedelta(days=90),
        today=today,
    )
    assert key == "data_analysis"
    assert 3 <= len(plan.stages) <= 6
    assert all(stage.units for stage in plan.stages)
    assert all(unit.knowledge_points for stage in plan.stages for unit in stage.units)

    # 水平越高阶段越精简
    advanced, _ = build_path_plan(
        goal_title="3 个月入门 Python 数据分析", level="advanced", weekly_hours=6, today=today
    )
    assert len(advanced.stages) < len(plan.stages)

    # 通用模板兜底
    generic, key = build_path_plan(goal_title="提升摄影构图能力", level="beginner", weekly_hours=4, today=today)
    assert key == "generic"
    assert len(generic.stages) == 5

    # 薄弱知识点会生成复习阶段
    with_review, _ = build_path_plan(
        goal_title="学习 Python 编程",
        level="beginner",
        weekly_hours=5,
        today=today,
        weak_kps=["函数", "列表"],
    )
    assert with_review.stages[0].title == "复习与补基础"

    # Schema 校验：阶段过少会被拒绝
    try:
        PathPlan(summary="无效路径", stages=[])
    except Exception as exc:  # pydantic.ValidationError
        assert "stages" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("PathPlan 应拒绝空阶段列表")
