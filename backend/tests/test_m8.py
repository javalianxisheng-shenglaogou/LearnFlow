"""后端测试：M8 账号设置（头像/改密/导出/注销）、答疑增强（搜索/自动联网/追问/重新生成）与资源收藏夹。"""
import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text

from app.ai.followups import suggest_followups
from app.core.database import SessionLocal
from app.core.migrations import ensure_schema_updates
from app.models.entities import (
    CodeReview,
    CodeSubmission,
    CodingProblem,
    Conversation,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    LearningReport,
    Message,
    PathStage,
    PathUnit,
    ResourceFavorite,
    ResourceRecommendation,
    StudyTimer,
    User,
    UserProfile,
    WrongQuestion,
)
from app.search.auto import detect_auto_search

API = "/api/v1"


def _register(client: TestClient, username: str, password: str = "secret123") -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _onboard(client: TestClient, headers: dict[str, str], display_name: str = "小八") -> None:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": display_name,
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
    assert resp.status_code == 201, resp.text


def _create_path(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _parse_sse(text_body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text_body.replace("\r\n", "\n").split("\n\n"):
        if not block.strip():
            continue
        event = "message"
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if data_lines:
            events.append((event, json.loads("\n".join(data_lines))))
    return events


def _send(
    client: TestClient,
    headers: dict[str, str],
    conversation_id: int,
    content: str,
    *,
    use_search: bool = False,
) -> list[tuple[str, dict]]:
    resp = client.post(
        f"{API}/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": content, "use_search": use_search},
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return _parse_sse(resp.text)


def _regenerate(
    client: TestClient,
    headers: dict[str, str],
    conversation_id: int,
    message_id: int,
    payload: dict | None = None,
) -> list[tuple[str, dict]]:
    resp = client.post(
        f"{API}/conversations/{conversation_id}/messages/{message_id}/regenerate",
        headers=headers,
        json=payload or {},
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return _parse_sse(resp.text)


def test_avatar_and_password_change(client: TestClient) -> None:
    headers = _register(client, "m8_profile")

    profile = client.get(f"{API}/profile", headers=headers).json()
    assert profile["avatar"] == ""
    assert profile["display_name"] == "m8_profile"

    resp = client.put(f"{API}/profile", headers=headers, json={"avatar": "rocket"})
    assert resp.status_code == 200
    assert resp.json()["avatar"] == "rocket"
    assert resp.json()["display_name"] == "m8_profile"

    # 非法头像值被拒绝
    resp = client.put(f"{API}/profile", headers=headers, json={"avatar": "unknown"})
    assert resp.status_code == 422

    # 只更新昵称时保留头像
    resp = client.put(f"{API}/profile", headers=headers, json={"display_name": "小八"})
    assert resp.status_code == 200
    assert resp.json()["avatar"] == "rocket"
    assert resp.json()["display_name"] == "小八"

    # 未登录
    assert (
        client.post(
            f"{API}/auth/change-password",
            json={"old_password": "secret123", "new_password": "newpass456"},
        ).status_code
        == 401
    )

    # 当前密码错误
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "wrong-pass", "new_password": "newpass456"},
    )
    assert resp.status_code == 400
    assert "当前密码不正确" in resp.json()["detail"]

    # 新旧密码相同
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "secret123"},
    )
    assert resp.status_code == 400
    assert "新密码不能与当前密码相同" in resp.json()["detail"]

    # 新密码长度校验
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "123"},
    )
    assert resp.status_code == 422

    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "newpass456"},
    )
    assert resp.status_code == 200
    assert resp.json()["detail"] == "密码已修改"

    old_login = client.post(
        f"{API}/auth/login", json={"account": "m8_profile", "password": "secret123"}
    )
    assert old_login.status_code == 401
    new_login = client.post(
        f"{API}/auth/login", json={"account": "m8_profile", "password": "newpass456"}
    )
    assert new_login.status_code == 200
    # 原令牌仍可访问（JWT 无状态）
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200


def test_conversation_search(client: TestClient) -> None:
    headers = _register(client, "m8_search")
    _onboard(client, headers)

    conv_a = client.post(f"{API}/conversations", headers=headers, json={}).json()
    _send(client, headers, conv_a["id"], "Python 列表推导式怎么写？")

    conv_b = client.post(
        f"{API}/conversations", headers=headers, json={"title": "数据库索引笔记"}
    ).json()
    _send(client, headers, conv_b["id"], "什么是 B 树索引？")

    def search(keyword: str | None) -> list[dict]:
        params = {"q": keyword} if keyword is not None else None
        resp = client.get(f"{API}/conversations", headers=headers, params=params)
        assert resp.status_code == 200, resp.text
        return resp.json()

    # 无关键词返回全部（按更新时间倒序）
    assert {item["id"] for item in search(None)} == {conv_a["id"], conv_b["id"]}

    # 按标题与消息内容命中
    assert [item["id"] for item in search("索引")] == [conv_b["id"]]
    assert [item["id"] for item in search("推导式")] == [conv_a["id"]]
    # 大小写不敏感（Mock 回答里也可能出现 Python，因此带上更具体的关键词）
    assert [item["id"] for item in search("PYTHON 列表")] == [conv_a["id"]]
    # 前后空白忽略
    assert [item["id"] for item in search("  索引  ")] == [conv_b["id"]]
    # 无匹配与通配符转义（未转义时「索引%」会匹配到「索引」）
    assert search("不存在的关键词") == []
    assert search("索引%") == []
    assert search("索引_") == []
    assert search("B 树%") == []
    # 未登录
    assert client.get(f"{API}/conversations", params={"q": "索引"}).status_code == 401


def test_auto_search_and_followups(client: TestClient) -> None:
    headers = _register(client, "m8_auto")
    _onboard(client, headers)
    path = _create_path(client, headers)
    unit_title = path["stages"][0]["units"][0]["title"]
    conversation = client.post(f"{API}/conversations", headers=headers, json={}).json()

    # 时效性问题：未手动开启也会自动联网
    events = _send(client, headers, conversation["id"], "Python 最新版本是什么？")
    meta = events[0][1]
    assert meta["search"]["enabled"] is True
    assert meta["search"]["auto"] is True
    assert meta["search"]["requested"] is False
    assert "最新" in meta["search"]["auto_reason"]
    assert meta["search"]["provider"] == "mock"
    assert meta["search"]["used"] is True
    assert len(meta["citations"]) > 0

    done = events[-1][1]
    message = done["message"]
    suggestions = message["suggestions"]
    assert isinstance(suggestions, list) and len(suggestions) == 3
    assert all(isinstance(item, str) and 0 < len(item) <= 60 for item in suggestions)
    assert len(set(suggestions)) == 3
    # 第三条结合当前学习单元
    assert unit_title in suggestions[2]
    assert done["search"]["auto"] is True

    detail = client.get(f"{API}/conversations/{conversation['id']}", headers=headers).json()
    assert detail["messages"][1]["suggestions"] == suggestions

    # 普通问题：默认不联网
    events = _send(client, headers, conversation["id"], "Python 中列表和元组有什么区别？")
    meta = events[0][1]
    assert meta["search"]["enabled"] is False
    assert meta["search"]["auto"] is False
    assert meta["search"]["requested"] is False
    assert meta["search"]["auto_reason"] == ""
    assert events[-1][1]["message"]["suggestions"][0] == "能用表格对比一下它们的适用场景吗？"

    # 手动开启联网：requested=True，auto=False
    events = _send(
        client, headers, conversation["id"], "如何学习 FastAPI？", use_search=True
    )
    meta = events[0][1]
    assert meta["search"]["enabled"] is True
    assert meta["search"]["requested"] is True
    assert meta["search"]["auto"] is False
    assert meta["search"]["used"] is True


def test_regenerate_answer(client: TestClient) -> None:
    headers = _register(client, "m8_regen")
    _onboard(client, headers)
    conversation = client.post(f"{API}/conversations", headers=headers, json={}).json()
    cid = conversation["id"]

    events = _send(client, headers, cid, "什么是 Python 装饰器？")
    first_assistant = events[-1][1]["message"]
    first_id = first_assistant["id"]

    # 重新生成最近一条回答：替换旧回答，消息数量不变
    events = _regenerate(client, headers, cid, first_id)
    meta = events[0][1]
    assert meta["regenerate_of"] == first_id
    assert meta["search"]["enabled"] is False
    done = events[-1][1]
    assert done["regenerate_of"] == first_id
    new_message = done["message"]
    assert new_message["id"] != first_id
    assert new_message["role"] == "assistant"
    assert new_message["content"]
    assert len(new_message["suggestions"]) == 3

    detail = client.get(f"{API}/conversations/{cid}", headers=headers).json()
    assert [item["role"] for item in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["id"] == new_message["id"]
    with SessionLocal() as db:
        assert db.get(Message, first_id) is None
        assert db.get(Message, new_message["id"]) is not None

    # 旧回答已不存在
    resp = client.post(
        f"{API}/conversations/{cid}/messages/{first_id}/regenerate",
        headers=headers,
        json={},
    )
    assert resp.status_code == 404

    # 不能对用户消息重新生成
    user_message_id = detail["messages"][0]["id"]
    resp = client.post(
        f"{API}/conversations/{cid}/messages/{user_message_id}/regenerate",
        headers=headers,
        json={},
    )
    assert resp.status_code == 400
    assert "只能重新生成 AI 回答" in resp.json()["detail"]

    # 两轮对话后，不能重新生成非最近一条回答
    events = _send(client, headers, cid, "Python 中列表和元组有什么区别？")
    latest_assistant_id = events[-1][1]["message"]["id"]
    resp = client.post(
        f"{API}/conversations/{cid}/messages/{new_message['id']}/regenerate",
        headers=headers,
        json={},
    )
    assert resp.status_code == 400
    assert "只能重新生成最近一条回答" in resp.json()["detail"]

    # 最近一条可重新生成，且支持手动联网
    events = _regenerate(
        client, headers, cid, latest_assistant_id, {"use_search": True}
    )
    meta = events[0][1]
    assert meta["search"]["requested"] is True
    assert meta["search"]["auto"] is False
    assert meta["regenerate_of"] == latest_assistant_id
    detail = client.get(f"{API}/conversations/{cid}", headers=headers).json()
    assert len(detail["messages"]) == 4
    assert detail["messages"][-1]["role"] == "assistant"
    assert detail["messages"][-1]["id"] != latest_assistant_id

    # 越权与未登录
    other = _register(client, "m8_regen_other")
    resp = client.post(
        f"{API}/conversations/{cid}/messages/{detail['messages'][-1]['id']}/regenerate",
        headers=other,
        json={},
    )
    assert resp.status_code == 404
    assert (
        client.post(
            f"{API}/conversations/{cid}/messages/{detail['messages'][-1]['id']}/regenerate",
            json={},
        ).status_code
        == 401
    )


def test_resource_favorites(client: TestClient) -> None:
    headers = _register(client, "m8_fav")
    _onboard(client, headers)
    path = _create_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]

    resources = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    items = resources["items"]
    assert len(items) >= 2
    assert all(item["favorited"] is False for item in items)
    first, second = items[0], items[1]
    r1, r2 = first["resource_id"], second["resource_id"]

    # 收藏并清理标签、去除备注空白
    resp = client.put(
        f"{API}/resources/favorites/{r1}",
        headers=headers,
        json={"tags": ["重点", "入门", "重点"], "note": " 先看这篇 "},
    )
    assert resp.status_code == 200, resp.text
    fav = resp.json()
    assert fav["resource_id"] == r1
    assert fav["tags"] == ["重点", "入门"]
    assert fav["note"] == "先看这篇"
    assert fav["title"] == first["title"]
    assert fav["url"] == first["url"]
    assert fav["source_type"] == first["source_type"]
    assert fav["resource_tags"] == first["tags"]
    assert fav["ai_generated"] is False

    # 单元推荐结果带收藏状态
    refreshed = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    flagged = {item["resource_id"]: item["favorited"] for item in refreshed["items"]}
    assert flagged[r1] is True
    assert flagged[r2] is False

    # 再次收藏即更新标签与备注
    resp = client.put(
        f"{API}/resources/favorites/{r1}", headers=headers, json={"tags": ["复习"], "note": ""}
    )
    assert resp.json()["tags"] == ["复习"]
    assert resp.json()["note"] == ""

    resp = client.put(
        f"{API}/resources/favorites/{r2}",
        headers=headers,
        json={"tags": ["入门", "重点"], "note": "第二条"},
    )
    assert resp.status_code == 200

    listing = client.get(f"{API}/resources/favorites", headers=headers).json()
    assert listing["total"] == 2
    assert {item["resource_id"] for item in listing["items"]} == {r1, r2}
    assert set(listing["tags"]) == {"入门", "复习", "重点"}
    assert {item["resource_id"]: item["tags"] for item in listing["items"]}[r1] == ["复习"]

    # 按标签筛选
    by_tag = client.get(
        f"{API}/resources/favorites", headers=headers, params={"tag": "复习"}
    ).json()
    assert [item["resource_id"] for item in by_tag["items"]] == [r1]
    assert set(by_tag["tags"]) == {"入门", "复习", "重点"}
    assert (
        client.get(
            f"{API}/resources/favorites", headers=headers, params={"tag": "不存在"}
        ).json()["total"]
        == 0
    )

    # 按来源筛选与非法来源
    curated = client.get(
        f"{API}/resources/favorites", headers=headers, params={"source_type": "curated"}
    ).json()
    assert all(item["source_type"] == "curated" for item in curated["items"])
    assert (
        client.get(
            f"{API}/resources/favorites", headers=headers, params={"source_type": "bad"}
        ).status_code
        == 422
    )

    # 关键词搜索
    keyword = first["title"][:2]
    matched = client.get(
        f"{API}/resources/favorites", headers=headers, params={"q": keyword}
    ).json()
    assert any(item["resource_id"] == r1 for item in matched["items"])
    assert (
        client.get(
            f"{API}/resources/favorites", headers=headers, params={"q": "zzzz-无结果"}
        ).json()["total"]
        == 0
    )

    # 元信息收藏数
    meta = client.get(f"{API}/resources/meta", headers=headers).json()
    assert meta["favorite_count"] == 2

    # 不存在的资源 / 标签上限 / 标签截断
    assert (
        client.put(
            f"{API}/resources/favorites/999999", headers=headers, json={"tags": []}
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"{API}/resources/favorites/{r1}",
            headers=headers,
            json={"tags": [f"t{i}" for i in range(11)]},
        ).status_code
        == 422
    )
    long_tag = client.put(
        f"{API}/resources/favorites/{r1}",
        headers=headers,
        json={"tags": ["超长标签" * 10]},
    ).json()
    assert len(long_tag["tags"][0]) == 20

    # 取消收藏
    resp = client.delete(f"{API}/resources/favorites/{r1}", headers=headers)
    assert resp.status_code == 204
    assert client.get(f"{API}/resources/favorites", headers=headers).json()["total"] == 1
    assert client.delete(f"{API}/resources/favorites/{r1}", headers=headers).status_code == 404

    # 用户隔离
    other = _register(client, "m8_fav_other")
    assert client.get(f"{API}/resources/favorites", headers=other).json()["total"] == 0
    assert (
        client.put(
            f"{API}/resources/favorites/{r2}", headers=other, json={"tags": ["别人的"]}
        ).status_code
        == 200
    )
    assert client.get(f"{API}/resources/favorites", headers=headers).json()["total"] == 1
    assert client.get(f"{API}/resources/favorites", headers=other).json()["total"] == 1

    # 未登录
    assert client.get(f"{API}/resources/favorites").status_code == 401
    assert (
        client.put(f"{API}/resources/favorites/{r1}", json={"tags": []}).status_code == 401
    )
    assert client.delete(f"{API}/resources/favorites/{r1}").status_code == 401


def test_account_export(client: TestClient) -> None:
    headers = _register(client, "m8_export")
    _onboard(client, headers, display_name="导出用户")
    client.put(f"{API}/profile", headers=headers, json={"avatar": "book"})
    path = _create_path(client, headers)
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]

    # 完成第一个单元、补录时长、对话、收藏、生成周报
    assert (
        client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "completed"})
        .status_code
        == 200
    )
    assert (
        client.post(
            f"{API}/progress/events",
            headers=headers,
            json={"minutes": 25, "note": "导出测试"},
        ).status_code
        == 201
    )
    conversation = client.post(f"{API}/conversations", headers=headers, json={}).json()
    _send(client, headers, conversation["id"], "Python 中列表和元组有什么区别？")
    resources = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    resource_id = resources["items"][0]["resource_id"]
    client.put(
        f"{API}/resources/favorites/{resource_id}",
        headers=headers,
        json={"tags": ["收藏"], "note": "导出收藏"},
    )
    report = client.post(
        f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"}
    )
    assert report.status_code in (200, 201)

    # 另一个用户的数据不应出现在导出结果中
    other = _register(client, "m8_export_other")
    other_goal = client.post(
        f"{API}/goals", headers=other, json={"title": "另一个用户的专属目标"}
    )
    assert other_goal.status_code == 201

    resp = client.get(f"{API}/account/export", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["app"]["version"]
    assert data["user"]["username"] == "m8_export"
    assert "password" not in json.dumps(data, ensure_ascii=False).lower()
    assert data["profile"]["display_name"] == "导出用户"
    assert data["profile"]["avatar"] == "book"
    assert len(data["goals"]) == 1
    assert data["goals"][0]["title"] == "3 个月入门 Python 数据分析"
    assert len(data["paths"]) == 1
    assert data["paths"][0]["stages"][0]["units"][0]["id"] == unit_id
    assert data["paths"][0]["stages"][0]["units"][0]["status"] == "completed"
    assert len(data["conversations"]) == 1
    messages = data["conversations"][0]["messages"]
    assert [item["role"] for item in messages] == ["user", "assistant"]
    assert len(messages[1]["suggestions"]) == 3
    assert len(data["resource_favorites"]) == 1
    assert data["resource_favorites"][0]["tags"] == ["收藏"]
    assert data["resource_favorites"][0]["note"] == "导出收藏"
    assert len(data["reports"]) == 1
    assert any(event["event_type"] == "study_time" for event in data["events"])
    assert data["stats"]["paths"] == 1
    assert data["stats"]["conversations"] == 1
    assert data["stats"]["messages"] == 2
    assert data["stats"]["resource_favorites"] == 1
    assert data["stats"]["reports"] == 1
    assert "另一个用户的专属目标" not in json.dumps(data, ensure_ascii=False)
    assert "m8_export_other" not in json.dumps(data, ensure_ascii=False)

    assert client.get(f"{API}/account/export").status_code == 401


def test_account_delete(client: TestClient) -> None:
    headers = _register(client, "m8_delete")
    _onboard(client, headers)
    path = _create_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]
    client.patch(f"{API}/units/{unit_id}", headers=headers, json={"status": "completed"})
    client.post(f"{API}/progress/events", headers=headers, json={"minutes": 10})
    conversation = client.post(f"{API}/conversations", headers=headers, json={}).json()
    _send(client, headers, conversation["id"], "Python 中列表和元组有什么区别？")
    resources = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    resource_id = resources["items"][0]["resource_id"]
    client.put(
        f"{API}/resources/favorites/{resource_id}",
        headers=headers,
        json={"tags": ["收藏"], "note": ""},
    )
    client.post(f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"})
    client.post(f"{API}/progress/timer/manual", headers=headers, json={"minutes": 15})
    # 练习题与错题，确保子表数据也被清理
    ex = client.post(
        f"{API}/exercises/generate", headers=headers, json={"count": 1, "reuse": False}
    )
    assert ex.status_code == 201, ex.text
    question = ex.json()[0]
    attempt = client.post(
        f"{API}/exercises/{question['id']}/submit",
        headers=headers,
        json={"answer": "Z"},
    )
    assert attempt.status_code == 200, attempt.text

    with SessionLocal() as db:
        user_row = db.scalar(select(User).where(User.username == "m8_delete"))
        assert user_row is not None
        user_id = user_row.id

    # 另一个用户保留
    keep = _register(client, "m8_keep")
    _onboard(client, keep, display_name="保留用户")
    _create_path(client, keep)

    # 密码错误 / 缺少密码 / 未登录
    assert (
        client.request(
            "DELETE", f"{API}/account", headers=headers, json={"password": "wrong-pass"}
        ).status_code
        == 400
    )
    assert (
        client.request("DELETE", f"{API}/account", headers=headers, json={}).status_code == 422
    )
    assert client.request("DELETE", f"{API}/account", json={"password": "secret123"}).status_code == 401

    resp = client.request(
        "DELETE", f"{API}/account", headers=headers, json={"password": "secret123"}
    )
    assert resp.status_code == 200, resp.text
    assert "注销" in resp.json()["detail"]

    # 令牌失效、无法登录、无法再访问受保护接口
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401
    assert client.get(f"{API}/profile", headers=headers).status_code == 401
    assert client.get(f"{API}/account/export", headers=headers).status_code == 401
    assert (
        client.post(
            f"{API}/auth/login", json={"account": "m8_delete", "password": "secret123"}
        ).status_code
        == 401
    )

    # 数据库层关联数据全部清除
    with SessionLocal() as db:
        assert db.get(User, user_id) is None
        assert db.scalar(select(UserProfile).where(UserProfile.user_id == user_id)) is None
        assert db.scalar(select(LearningGoal).where(LearningGoal.user_id == user_id)) is None
        assert db.scalar(select(LearningPath).where(LearningPath.user_id == user_id)) is None
        assert db.scalar(select(PathStage).where(PathStage.path_id == path["id"])) is None
        assert db.scalar(select(PathUnit).where(PathUnit.path_id == path["id"])) is None
        assert db.scalar(select(Conversation).where(Conversation.user_id == user_id)) is None
        assert (
            db.scalar(
                select(Message).where(Message.conversation_id == conversation["id"])
            )
            is None
        )
        assert db.scalar(select(LearningReport).where(LearningReport.user_id == user_id)) is None
        assert db.scalar(select(StudyTimer).where(StudyTimer.user_id == user_id)) is None
        assert (
            db.scalar(select(ResourceFavorite).where(ResourceFavorite.user_id == user_id))
            is None
        )
        assert (
            db.scalar(
                select(ResourceRecommendation).where(
                    ResourceRecommendation.user_id == user_id
                )
            )
            is None
        )
        assert db.scalar(select(LearningEvent).where(LearningEvent.user_id == user_id)) is None
        assert (
            db.scalar(select(KnowledgeMastery).where(KnowledgeMastery.user_id == user_id))
            is None
        )
        assert db.scalar(select(Exercise).where(Exercise.user_id == user_id)) is None
        assert (
            db.scalar(select(ExerciseAttempt).where(ExerciseAttempt.user_id == user_id))
            is None
        )
        assert (
            db.scalar(select(WrongQuestion).where(WrongQuestion.user_id == user_id)) is None
        )
        assert db.scalar(select(CodeReview).where(CodeReview.user_id == user_id)) is None
        assert db.scalar(select(CodeSubmission).where(CodeSubmission.user_id == user_id)) is None
        assert db.scalar(select(CodingProblem).where(CodingProblem.user_id == user_id)) is None

    # 同一用户名与邮箱可重新注册
    again = client.post(
        f"{API}/auth/register",
        json={"username": "m8_delete", "email": "m8_delete@example.com", "password": "secret123"},
    )
    assert again.status_code == 201
    again_headers = {"Authorization": f"Bearer {again.json()['access_token']}"}
    assert client.get(f"{API}/profile", headers=again_headers).json()["display_name"] == "m8_delete"

    # 另一个用户的数据完好
    assert client.get(f"{API}/profile", headers=keep).json()["display_name"] == "保留用户"
    keep_export = client.get(f"{API}/account/export", headers=keep).json()
    assert len(keep_export["paths"]) == 1
    assert keep_export["user"]["username"] == "m8_keep"


def test_followup_rules_and_auto_detection() -> None:
    # 自动联网判定
    assert detect_auto_search("Python 最新版本是多少？")[0] is True
    assert "最新" in detect_auto_search("Python 最新版本是多少？")[1]
    assert detect_auto_search("2026 年 Python 有什么趋势")[0] is True
    assert "2026" in detect_auto_search("2026 年 Python 有什么趋势")[1]
    assert detect_auto_search("今天天气怎么样")[0] is True
    assert detect_auto_search("How to learn FastAPI")[0] is False
    assert detect_auto_search("Python 中列表和元组的区别")[0] is False
    assert detect_auto_search("")[0] is False
    assert detect_auto_search("   ")[0] is False

    # 追问建议：固定 3 条、去重、长度受限
    diff = suggest_followups("列表和元组有什么区别？")
    assert len(diff) == 3
    assert diff[0] == "能用表格对比一下它们的适用场景吗？"
    assert len(set(diff)) == 3
    assert all(0 < len(item) <= 60 for item in diff)

    how = suggest_followups("如何安装 FastAPI？")
    assert how[0] == "能给出一个完整的操作示例吗？"

    why = suggest_followups("为什么会内存泄漏？")
    assert why[0] == "能结合一个具体场景解释吗？"

    with_context = suggest_followups(
        "什么是装饰器？",
        context={"current_unit": {"title": "函数进阶"}, "weak_knowledge_points": ["闭包"]},
    )
    assert len(with_context) == 3
    assert "函数进阶" in with_context[2]

    weak_only = suggest_followups(
        "什么是装饰器？", context={"current_unit": None, "weak_knowledge_points": ["闭包"]}
    )
    assert "闭包" in weak_only[2]

    no_context = suggest_followups("Python 异步编程")
    assert len(no_context) == 3
    assert all(no_context)


def test_schema_patch_adds_missing_columns(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE user_profiles (user_id INTEGER PRIMARY KEY, "
                "display_name VARCHAR(50) NOT NULL DEFAULT '')"
            )
        )
        conn.execute(text("CREATE TABLE messages (id INTEGER PRIMARY KEY, content TEXT)"))
        conn.execute(text("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO messages (content) VALUES ('hi')"))

    applied = ensure_schema_updates(engine)
    assert set(applied) == {"user_profiles.avatar", "messages.suggestions"}
    inspector = inspect(engine)
    assert "avatar" in {col["name"] for col in inspector.get_columns("user_profiles")}
    assert "suggestions" in {col["name"] for col in inspector.get_columns("messages")}
    # 幂等
    assert ensure_schema_updates(engine) == []
    with engine.begin() as conn:
        row = conn.execute(text("SELECT content, suggestions FROM messages")).one()
        assert row[0] == "hi"
        assert json.loads(row[1]) == []
    engine.dispose()
