"""后端测试：资源推荐（精选 / 搜索 / AI 讲解）、反馈排序、缓存复用与失败降级。"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.ai import AIError
from app.core.database import SessionLocal
from app.models.entities import AICallLog, PathUnit, Resource, ResourceRecommendation
from app.services import resource_service
from app.services.resource_library import CATALOG, match_curated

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


def _onboard_and_path(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小资",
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


def _get_resources(
    client: TestClient, headers: dict[str, str], unit_id: int, **params
) -> dict:
    resp = client.get(f"{API}/units/{unit_id}/resources", headers=headers, params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_resource_auth_validation_and_isolation(client: TestClient) -> None:
    assert client.get(f"{API}/resources/meta").status_code == 401
    assert client.get(f"{API}/units/1/resources").status_code == 401
    assert client.post(f"{API}/resources/feedback", json={"recommendation_id": 1}).status_code == 401

    headers = _auth_headers(client, "r_auth")
    meta = client.get(f"{API}/resources/meta", headers=headers)
    assert meta.status_code == 200
    assert meta.json()["units"] == [] and meta.json()["current_unit"] is None
    assert meta.json()["total_recommendations"] == 0

    assert client.get(f"{API}/units/99999/resources", headers=headers).status_code == 404
    assert (
        client.get(
            f"{API}/units/1/resources", headers=headers, params={"sources": "unknown"}
        ).status_code
        == 422
    )
    assert (
        client.get(f"{API}/units/1/resources", headers=headers, params={"limit": 0}).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/resources/feedback",
            headers=headers,
            json={"recommendation_id": 1, "feedback": "great"},
        ).status_code
        == 422
    )

    path = _onboard_and_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]
    other = _auth_headers(client, "r_other")
    assert client.get(f"{API}/units/{unit_id}/resources", headers=other).status_code == 404


def test_generate_all_sources_and_reuse(client: TestClient) -> None:
    headers = _auth_headers(client, "r_all")
    path = _onboard_and_path(client, headers)
    meta = client.get(f"{API}/resources/meta", headers=headers).json()
    assert meta["current_unit"] is not None
    assert len(meta["units"]) == path["total_units"]
    unit = meta["current_unit"]

    data = _get_resources(client, headers, unit["id"])
    assert data["sources"] == ["curated", "search", "ai"]
    assert data["total"] == len(data["items"]) >= 4
    assert data["unit"]["id"] == unit["id"]
    assert data["unit"]["knowledge_points"] == unit["knowledge_points"]
    source_types = {item["source_type"] for item in data["items"]}
    assert {"curated", "search", "ai"} <= source_types
    assert data["search_used"] is True and data["search_error"] is None
    assert data["ai_used"] is True and data["ai_error"] is None
    for item in data["items"]:
        assert item["reason"]
        assert item["recommendation_id"] > 0 and item["resource_id"] > 0
        assert item["tags"]
        assert item["ai_generated"] is (item["source_type"] == "ai")
        if item["source_type"] == "ai":
            assert item["url"] == ""
            assert "AI 生成" in item["summary"]
        else:
            assert item["url"].startswith("http")

    first_ids = [item["recommendation_id"] for item in data["items"]]
    again = _get_resources(client, headers, unit["id"])
    assert [item["recommendation_id"] for item in again["items"]] == first_ids

    db = SessionLocal()
    try:
        ai_logs = db.scalars(
            select(AICallLog).where(AICallLog.scene == "resource_explain")
        ).all()
        assert len(ai_logs) == 1
        assert ai_logs[0].model == "mock-tutor" and ai_logs[0].status == "ok"
        resource_count = db.scalar(select(func.count(Resource.id)))
        rec_count = db.scalar(select(func.count(ResourceRecommendation.id)))
    finally:
        db.close()
    assert resource_count == len(first_ids)
    assert rec_count == len(first_ids)

    # 只请求精选来源：复用已有推荐，不触发搜索与 AI
    curated_only = _get_resources(client, headers, unit["id"], sources="curated")
    assert curated_only["sources"] == ["curated"]
    assert all(item["source_type"] == "curated" for item in curated_only["items"])
    assert curated_only["search_used"] is False and curated_only["ai_used"] is False

    # 刷新 AI 讲解：复用同一条推荐记录并重新生成内容、追加调用日志
    refreshed = _get_resources(client, headers, unit["id"], sources="ai", refresh=True)
    assert len(refreshed["items"]) == 1
    assert refreshed["items"][0]["recommendation_id"] == next(
        item["recommendation_id"] for item in data["items"] if item["source_type"] == "ai"
    )
    db = SessionLocal()
    try:
        ai_logs = db.scalars(
            select(AICallLog).where(AICallLog.scene == "resource_explain")
        ).all()
        assert len(ai_logs) == 2
    finally:
        db.close()


def test_feedback_sorting_meta_and_isolation(client: TestClient) -> None:
    headers = _auth_headers(client, "r_fb")
    path = _onboard_and_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]
    data = _get_resources(client, headers, unit_id)
    items = data["items"]
    assert len(items) >= 3

    target = items[-1]
    resp = client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": "useful"},
    )
    assert resp.status_code == 200
    assert resp.json()["feedback"] == "useful"

    promoted = _get_resources(client, headers, unit_id)
    assert promoted["items"][0]["recommendation_id"] == target["recommendation_id"]
    assert promoted["items"][0]["feedback"] == "useful"

    meta = client.get(f"{API}/resources/meta", headers=headers).json()
    assert meta["total_recommendations"] == len(items)
    assert meta["rated_count"] == 1 and meta["useful_count"] == 1
    assert sum(meta["source_counts"].values()) == len(items)
    assert meta["source_counts"]["ai"] == 1

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    feedback_events = [
        event for event in dashboard["recent_events"] if event["event_type"] == "resource_feedback"
    ]
    assert feedback_events and feedback_events[0]["payload"]["feedback"] == "useful"

    client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": "useless"},
    )
    demoted = _get_resources(client, headers, unit_id)
    assert demoted["items"][-1]["recommendation_id"] == target["recommendation_id"]
    assert demoted["items"][-1]["feedback"] == "useless"

    cleared = client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": ""},
    )
    assert cleared.status_code == 200 and cleared.json()["feedback"] == ""

    other = _auth_headers(client, "r_fb_other")
    assert (
        client.post(
            f"{API}/resources/feedback",
            headers=other,
            json={"recommendation_id": target["recommendation_id"], "feedback": "useful"},
        ).status_code
        == 404
    )
    other_meta = client.get(f"{API}/resources/meta", headers=other).json()
    assert other_meta["total_recommendations"] == 0


def test_search_failure_and_ai_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _auth_headers(client, "r_fail")
    path = _onboard_and_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]

    db = SessionLocal()
    try:
        unit = db.get(PathUnit, unit_id)
        assert unit is not None
        unit.title = "触发搜索失败 环境搭建"
        db.commit()
    finally:
        db.close()

    failed = _get_resources(client, headers, unit_id, sources="search", refresh=True)
    assert failed["search_error"] is not None
    assert failed["search_used"] is False
    assert failed["items"] == []

    class BrokenProvider:
        name = "broken"
        model = "broken-model"

        def complete(self, _request) -> str:
            raise AIError("模拟模型故障")

        def stream(self, _request):
            yield ""

    monkeypatch.setattr(resource_service, "get_ai_provider", lambda: BrokenProvider())
    degraded = _get_resources(client, headers, unit_id, sources="ai", refresh=True)
    assert degraded["ai_used"] is False
    assert degraded["ai_error"] is not None and "模拟模型故障" in degraded["ai_error"]
    assert len(degraded["items"]) == 1
    assert "本地模板生成" in degraded["items"][0]["summary"]

    db = SessionLocal()
    try:
        log = db.scalars(
            select(AICallLog)
            .where(AICallLog.scene == "resource_explain")
            .order_by(AICallLog.id.desc())
        ).first()
        assert log is not None and log.status == "error" and log.model == "broken-model"
    finally:
        db.close()


def test_curated_matcher_and_catalog_dedupe() -> None:
    urls = [item.url for item in CATALOG]
    assert len(urls) == len(set(urls))

    matches = match_curated("字典与集合", ["字典", "集合"], [], "beginner", 4)
    assert matches
    top_resource, score, reason = matches[0]
    assert score > 40
    assert any(tag in ("字典", "集合", "数据类型", "数据结构") for tag in top_resource.tags)
    assert "知识点" in reason and "分钟" in reason

    fallback = match_curated("冷门主题 XYZ", ["未知知识点"], [], "beginner", 4)
    assert fallback
    assert "通用" in fallback[0][2]
