"""后端测试：答疑会话、SSE 流式对话、上下文注入、联网搜索与降级。"""
import json

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models.entities import AICallLog, SearchCache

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
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _onboard(client: TestClient, headers: dict[str, str]) -> None:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小爱",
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


def _create_conversation(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(f"{API}/conversations", headers=headers, json={})
    assert resp.status_code == 201
    return resp.json()


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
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


def _send_message(
    client: TestClient,
    headers: dict[str, str],
    conversation_id: int,
    content: str,
    *,
    use_search: bool = False,
    answer_mode: str | None = None,
) -> list[tuple[str, dict]]:
    payload: dict = {"content": content, "use_search": use_search}
    if answer_mode is not None:
        payload["answer_mode"] = answer_mode
    resp = client.post(
        f"{API}/conversations/{conversation_id}/messages",
        headers=headers,
        json=payload,
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return _parse_sse(resp.text)


def test_conversation_crud_and_isolation(client: TestClient) -> None:
    assert client.get(f"{API}/conversations").status_code == 401
    assert client.post(f"{API}/conversations", json={}).status_code == 401

    headers = _auth_headers(client)
    conversation = _create_conversation(client, headers)
    assert conversation["title"] == "新对话"
    assert conversation["message_count"] == 0

    listed = client.get(f"{API}/conversations", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [conversation["id"]]

    renamed = client.patch(
        f"{API}/conversations/{conversation['id']}",
        headers=headers,
        json={"title": "Python 答疑"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Python 答疑"

    detail = client.get(f"{API}/conversations/{conversation['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["messages"] == []
    assert detail.json()["title"] == "Python 答疑"

    # 其他用户不可访问
    other = _auth_headers(client, "bob")
    assert client.get(f"{API}/conversations/{conversation['id']}", headers=other).status_code == 404
    assert (
        client.patch(
            f"{API}/conversations/{conversation['id']}", headers=other, json={"title": "越权"}
        ).status_code
        == 404
    )
    assert client.delete(f"{API}/conversations/{conversation['id']}", headers=other).status_code == 404

    deleted = client.delete(f"{API}/conversations/{conversation['id']}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"{API}/conversations/{conversation['id']}", headers=headers).status_code == 404


def test_search_mock_cache_and_failure(client: TestClient) -> None:
    headers = _auth_headers(client)
    assert client.post(f"{API}/search", json={"query": "Python"}).status_code == 401

    first = client.post(
        f"{API}/search", headers=headers, json={"query": "Python 列表推导式", "top_k": 3}
    )
    assert first.status_code == 200
    body = first.json()
    assert body["provider"] == "mock"
    assert body["cached"] is False
    assert body["error"] is None
    assert len(body["results"]) == 3
    assert [item["index"] for item in body["results"]] == [1, 2, 3]
    for item in body["results"]:
        assert item["title"] and item["url"].startswith("http") and item["snippet"]
    urls = [item["url"] for item in body["results"]]
    assert len(set(urls)) == len(urls)

    # 相同 query 命中缓存
    second = client.post(
        f"{API}/search", headers=headers, json={"query": "Python 列表推导式", "top_k": 3}
    )
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert second.json()["results"] == body["results"]

    # 模拟搜索失败：返回空结果与错误信息，不抛 500
    failed = client.post(f"{API}/search", headers=headers, json={"query": "触发搜索失败"})
    assert failed.status_code == 200
    assert failed.json()["results"] == []
    assert failed.json()["error"]

    assert client.post(f"{API}/search", headers=headers, json={"query": "x", "top_k": 0}).status_code == 422


def test_chat_stream_guided_and_title(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)
    conversation = _create_conversation(client, headers)

    events = _send_message(
        client,
        headers,
        conversation["id"],
        "Python 中列表和元组有什么区别？",
        answer_mode="guided",
    )
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert names.count("delta") >= 2

    meta = events[0][1]
    assert meta["answer_mode"] == "guided"
    assert meta["provider"] == "mock"
    assert meta["search"]["enabled"] is False
    assert meta["search"]["used"] is False

    deltas = "".join(data["content"] for name, data in events if name == "delta")
    done = events[-1][1]
    message = done["message"]
    assert message["role"] == "assistant"
    assert message["content"] == deltas
    assert "引导式" in message["content"]
    assert "元组" in message["content"]
    assert message["citations"] == []
    assert message["model"] == "mock-tutor"
    assert message["token_usage"]["completion_tokens"] > 0

    # 会话自动命名、消息落库
    detail = client.get(f"{API}/conversations/{conversation['id']}", headers=headers).json()
    assert detail["title"] != "新对话"
    assert detail["title"].startswith("Python 中列表和元组")
    assert [item["role"] for item in detail["messages"]] == ["user", "assistant"]
    assert detail["message_count"] == 2

    # AI 调用日志
    with SessionLocal() as db:
        logs = db.scalars(select(AICallLog)).all()
        assert len(logs) == 1
        assert logs[0].scene == "chat"
        assert logs[0].model == "mock-tutor"
        assert logs[0].status == "ok"
        assert logs[0].prompt_tokens > 0 and logs[0].completion_tokens > 0


def test_chat_stream_with_search_citations(client: TestClient) -> None:
    headers = _auth_headers(client)
    conversation = _create_conversation(client, headers)

    events = _send_message(
        client,
        headers,
        conversation["id"],
        "Python 中列表和元组有什么区别？",
        use_search=True,
        answer_mode="direct",
    )
    meta = events[0][1]
    assert meta["answer_mode"] == "direct"
    assert meta["search"]["enabled"] is True
    assert meta["search"]["used"] is True
    assert meta["search"]["provider"] == "mock"
    assert len(meta["citations"]) >= 1

    done = events[-1][1]
    message = done["message"]
    assert "[1]" in message["content"]
    assert "联网资料参考" in message["content"]
    assert "分步讲解" in message["content"]
    assert len(message["citations"]) >= 1
    citation = message["citations"][0]
    assert citation["index"] == 1
    assert citation["title"] and citation["url"].startswith("http")

    # 第二次相同问题：命中搜索缓存
    events_again = _send_message(
        client,
        headers,
        conversation["id"],
        "Python 中列表和元组有什么区别？",
        use_search=True,
        answer_mode="direct",
    )
    assert events_again[0][1]["search"]["cached"] is True

    with SessionLocal() as db:
        cache_count = db.scalar(select(func.count(SearchCache.id)))
        assert cache_count == 1


def test_chat_context_injection_and_direct_mode(client: TestClient) -> None:
    headers = _auth_headers(client)
    _onboard(client, headers)
    generated = client.post(f"{API}/paths/generate", headers=headers, json={})
    assert generated.status_code == 201
    path = generated.json()
    current_unit = next(
        unit for stage in path["stages"] for unit in stage["units"] if unit["id"] == path["current_unit_id"]
    )
    conversation = _create_conversation(client, headers)

    events = _send_message(
        client,
        headers,
        conversation["id"],
        "帮我制定这周的学习计划",
        answer_mode="direct",
    )
    done = events[-1][1]["message"]
    assert events[0][1]["answer_mode"] == "direct"
    # 注入当前目标与当前学习单元
    assert "3 个月入门 Python 数据分析" in done["content"]
    assert current_unit["title"] in done["content"]
    assert "分步讲解" in done["content"]
    assert "引导式" not in done["content"]

    # 未指定模式时使用档案默认值（guided）
    events_default = _send_message(client, headers, conversation["id"], "Python 怎么学？")
    assert events_default[0][1]["answer_mode"] == "guided"
    assert "引导式" in events_default[-1][1]["message"]["content"]


def test_chat_search_failure_degrades(client: TestClient) -> None:
    headers = _auth_headers(client)
    conversation = _create_conversation(client, headers)

    events = _send_message(
        client,
        headers,
        conversation["id"],
        "触发搜索失败：Python 怎么学？",
        use_search=True,
        answer_mode="direct",
    )
    meta = events[0][1]
    assert meta["search"]["enabled"] is True
    assert meta["search"]["used"] is False
    assert meta["search"]["error"]
    assert meta["citations"] == []

    names = [name for name, _ in events]
    assert "error" not in names
    assert names[-1] == "done"
    message = events[-1][1]["message"]
    assert "本次联网搜索未成功" in message["content"]
    assert message["citations"] == []
    assert message["content"]


def test_empty_message_rejected(client: TestClient) -> None:
    headers = _auth_headers(client)
    conversation = _create_conversation(client, headers)
    resp = client.post(
        f"{API}/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": "   "},
    )
    assert resp.status_code == 422
    assert client.post(f"{API}/conversations/{conversation['id']}/messages", json={"content": "hi"}).status_code == 401
