"""后端测试：学习档案、首次引导与学习目标。"""
from fastapi.testclient import TestClient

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


def test_profile_read_and_update(client: TestClient) -> None:
    headers = _auth_headers(client)

    resp = client.get(f"{API}/profile", headers=headers)
    assert resp.status_code == 200
    profile = resp.json()
    assert profile["display_name"] == "alice"
    assert profile["onboarding_completed"] is False

    updated = client.put(
        f"{API}/profile",
        headers=headers,
        json={
            "display_name": "爱丽丝",
            "level": "intermediate",
            "interests": ["Python", "数据分析", "Python"],
            "weekly_hours": 8,
            "learning_style": "practice",
            "answer_mode": "direct",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["display_name"] == "爱丽丝"
    assert body["level"] == "intermediate"
    assert body["interests"] == ["Python", "数据分析"]
    assert body["weekly_hours"] == 8
    assert body["answer_mode"] == "direct"

    # 未登录不可访问
    assert client.get(f"{API}/profile").status_code == 401


def test_onboarding_creates_goal(client: TestClient) -> None:
    headers = _auth_headers(client)

    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小爱",
            "level": "beginner",
            "interests": ["Python"],
            "weekly_hours": 6,
            "learning_style": "mixed",
            "answer_mode": "guided",
            "goal_title": "3 个月入门 Python 数据分析",
            "goal_description": "掌握 pandas 与可视化",
            "target_date": "2027-03-31",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["profile"]["onboarding_completed"] is True
    assert body["profile"]["display_name"] == "小爱"
    assert body["goal"]["title"] == "3 个月入门 Python 数据分析"
    assert body["goal"]["status"] == "active"
    assert body["goal"]["target_date"] == "2027-03-31"

    goals = client.get(f"{API}/goals", headers=headers)
    assert goals.status_code == 200
    assert len(goals.json()) == 1


def test_goals_crud_and_single_active(client: TestClient) -> None:
    headers = _auth_headers(client)

    first = client.post(
        f"{API}/goals",
        headers=headers,
        json={"title": "学习 Python 基础", "description": "语法与数据结构"},
    )
    assert first.status_code == 201
    first_id = first.json()["id"]

    second = client.post(
        f"{API}/goals",
        headers=headers,
        json={"title": "学习 FastAPI"},
    )
    assert second.status_code == 201
    second_id = second.json()["id"]

    # 新建 active 目标后，旧目标应自动归档
    all_goals = {g["id"]: g for g in client.get(f"{API}/goals", headers=headers).json()}
    assert all_goals[first_id]["status"] == "archived"
    assert all_goals[second_id]["status"] == "active"

    # 更新目标
    patched = client.patch(
        f"{API}/goals/{first_id}",
        headers=headers,
        json={"status": "completed", "description": "已完成"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "completed"
    assert patched.json()["description"] == "已完成"

    # 按状态筛选
    active = client.get(f"{API}/goals", headers=headers, params={"status": "active"}).json()
    assert [g["id"] for g in active] == [second_id]

    # 其他用户不能访问
    other_headers = _auth_headers(client, username="bob")
    assert client.patch(
        f"{API}/goals/{first_id}", headers=other_headers, json={"title": "越权修改"}
    ).status_code == 404
    assert client.delete(f"{API}/goals/{first_id}", headers=other_headers).status_code == 404

    # 删除
    deleted = client.delete(f"{API}/goals/{second_id}", headers=headers)
    assert deleted.status_code == 200
    remaining = client.get(f"{API}/goals", headers=headers).json()
    assert [g["id"] for g in remaining] == [first_id]
