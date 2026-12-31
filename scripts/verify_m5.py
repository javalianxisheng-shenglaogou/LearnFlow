"""M5 端到端冒烟验证：对运行中的本地服务验证资源推荐（精选 / 搜索 / AI 讲解）、反馈排序与前端代理。

用法（先启动后端 8000 与前端 5173）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m5.py
"""
from __future__ import annotations

import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m5_{suffix}"
    client = httpx.Client(timeout=60.0)

    print("1. 健康检查")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.6.0", f"后端版本 0.6.0（实际 {health.get('version')}）")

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
    check(resp.status_code == 201, "完成学习引导")

    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    check(resp.status_code in (200, 201), f"生成学习路径（{resp.status_code}）")
    path = resp.json()
    first_unit = path["stages"][0]["units"][0]
    print(f"     当前学习单元：{first_unit['title']}")

    print("3. 资源推荐元信息")
    resp = client.get(f"{API}/resources/meta", headers=headers)
    check(resp.status_code == 200, "获取 /resources/meta")
    meta = resp.json()
    check(meta["current_unit"] is not None, "返回当前推荐单元")
    check(len(meta["units"]) == path["total_units"], f"可选单元数 {len(meta['units'])} 与路径一致")
    check(
        meta["current_unit"]["id"] == first_unit["id"],
        f"当前单元为「{meta['current_unit']['title']}」",
    )
    check(meta["total_recommendations"] == 0, "首次进入时推荐数为 0")

    print("4. 首次获取单元资源推荐（精选 + 联网搜索 + AI 讲解）")
    unit_id = meta["current_unit"]["id"]
    resp = client.get(f"{API}/units/{unit_id}/resources", headers=headers)
    check(resp.status_code == 200, "获取单元资源推荐")
    data = resp.json()
    check(data["sources"] == ["curated", "search", "ai"], "来源为 curated/search/ai")
    check(data["total"] == len(data["items"]) >= 4, f"共返回 {data['total']} 条推荐")
    check(data["search_used"] is True and data["search_error"] is None, "联网搜索成功")
    check(data["ai_used"] is True and data["ai_error"] is None, "AI 讲解生成成功")
    source_types = {item["source_type"] for item in data["items"]}
    check(
        {"curated", "search", "ai"} <= source_types,
        f"覆盖三类来源：{sorted(source_types)}",
    )
    for item in data["items"]:
        check(bool(item["reason"]), f"推荐理由非空：{item['title'][:20]}")
        check(bool(item["tags"]), f"标签非空：{item['title'][:20]}")
        check(
            item["ai_generated"] is (item["source_type"] == "ai"),
            f"ai_generated 标记正确：{item['title'][:20]}",
        )
        if item["source_type"] == "ai":
            check(item["url"] == "", "AI 讲解无外链")
            check("AI" in item["summary"] or len(item["summary"]) > 30, "AI 讲解内容非空")
        else:
            check(item["url"].startswith("http"), f"外链合法：{item['url'][:40]}")
    first_ids = [item["recommendation_id"] for item in data["items"]]

    print("5. 同单元再次获取复用已有推荐")
    again = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    check(
        [item["recommendation_id"] for item in again["items"]] == first_ids,
        "复用同一批推荐记录，不重复生成",
    )

    print("6. 来源筛选：只请求精选资源")
    curated = client.get(
        f"{API}/units/{unit_id}/resources", headers=headers, params={"sources": "curated"}
    ).json()
    check(curated["sources"] == ["curated"], "sources 仅 curated")
    check(curated["search_used"] is False and curated["ai_used"] is False, "未触发搜索与 AI")
    check(all(item["source_type"] == "curated" for item in curated["items"]), "结果全部为精选")
    check(len(curated["items"]) >= 2, f"精选资源 {len(curated['items'])} 条")

    print("7. 资源反馈：有用 / 无用 / 清除")
    target = data["items"][-1]
    resp = client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": "useful"},
    )
    check(resp.status_code == 200, "提交「有用」反馈")
    check(resp.json()["feedback"] == "useful", "反馈值为 useful")
    promoted = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    check(
        promoted["items"][0]["recommendation_id"] == target["recommendation_id"],
        "标记有用的资源排到第一位",
    )
    check(promoted["items"][0]["feedback"] == "useful", "返回中带 feedback 字段")

    resp = client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": "useless"},
    )
    check(resp.json()["feedback"] == "useless", "改为「无用」")
    demoted = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    check(
        demoted["items"][-1]["recommendation_id"] == target["recommendation_id"],
        "标记无用的资源排到最后",
    )

    resp = client.post(
        f"{API}/resources/feedback",
        headers=headers,
        json={"recommendation_id": target["recommendation_id"], "feedback": ""},
    )
    check(resp.status_code == 200 and resp.json()["feedback"] == "", "清除反馈成功")

    print("8. 推荐统计与学习动态")
    meta = client.get(f"{API}/resources/meta", headers=headers).json()
    check(meta["total_recommendations"] == len(first_ids), "推荐总数与列表一致")
    check(sum(meta["source_counts"].values()) == len(first_ids), "来源计数求和一致")
    check(meta["source_counts"]["ai"] == 1, "AI 讲解计数 1")
    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    feedback_events = [
        event for event in dashboard["recent_events"] if event["event_type"] == "resource_feedback"
    ]
    check(bool(feedback_events), "仪表盘记录 resource_feedback 事件")
    check(
        any(event["payload"].get("feedback") == "useful" for event in feedback_events),
        "事件包含 useful 反馈",
    )

    print("9. 刷新 AI 讲解（refresh=true）")
    refreshed = client.get(
        f"{API}/units/{unit_id}/resources",
        headers=headers,
        params={"sources": "ai", "refresh": "true"},
    ).json()
    check(len(refreshed["items"]) == 1, "只返回 1 条 AI 讲解")
    ai_id = next(item["recommendation_id"] for item in data["items"] if item["source_type"] == "ai")
    check(refreshed["items"][0]["recommendation_id"] == ai_id, "刷新复用同一条推荐记录")
    check(refreshed["items"][0]["source_type"] == "ai", "来源为标准化的 ai")

    print("10. 越权与参数校验")
    other = f"{username}_o"
    other_token = client.post(
        f"{API}/auth/register",
        json={"username": other, "email": f"{other}@example.com", "password": "secret123"},
    ).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    check(
        client.get(f"{API}/units/{unit_id}/resources", headers=other_headers).status_code == 404,
        "其他用户访问该单元资源返回 404",
    )
    check(
        client.post(
            f"{API}/resources/feedback",
            headers=other_headers,
            json={"recommendation_id": target["recommendation_id"], "feedback": "useful"},
        ).status_code
        == 404,
        "其他用户提交反馈返回 404",
    )
    check(
        client.get(
            f"{API}/units/{unit_id}/resources", headers=headers, params={"sources": "unknown"}
        ).status_code
        == 422,
        "非法来源返回 422",
    )
    check(
        client.get(f"{API}/resources/meta").status_code == 401,
        "未登录访问返回 401",
    )

    print("11. 前端页面与代理")
    for path in ["/resources", "/src/views/ResourcesView.vue", "/src/components/ResourceCard.vue"]:
        code = client.get(f"{FRONTEND}{path}").status_code
        check(code == 200, f"前端 {path} 返回 200")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(proxy.status_code == 200 and proxy.json()["version"] == "0.6.0", "前端代理 /api 正常")

    print("\nM5 端到端验证全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
