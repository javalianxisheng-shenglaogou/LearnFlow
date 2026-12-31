"""M3 端到端冒烟验证：对运行中的本地服务验证答疑、SSE 流式、联网搜索与前端代理。

用法（先启动后端 8000 与前端 5173）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m3.py
"""
from __future__ import annotations

import json
import sys
import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"


def parse_sse(text: str) -> list[tuple[str, dict]]:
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


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m3_{suffix}"
    client = httpx.Client(timeout=60.0)

    print("1. 健康检查")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.4.0", f"后端版本 0.4.0（实际 {health.get('version')}）")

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
            "display_name": "小测",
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

    print("3. 会话 CRUD 与自动命名")
    resp = client.post(f"{API}/conversations", headers=headers, json={})
    check(resp.status_code == 201, "新建会话")
    conversation = resp.json()
    conv_id = conversation["id"]
    check(conversation["title"] == "新对话", "默认标题为「新对话」")

    print("4. 引导式流式对话 + 联网搜索 + 上下文注入")
    question = "Python 列表推导式怎么用？"
    resp = client.post(
        f"{API}/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": question, "use_search": True},
    )
    check(resp.status_code == 200, "消息接口返回 200")
    check(resp.headers["content-type"].startswith("text/event-stream"), "响应为 text/event-stream")
    events = parse_sse(resp.text)
    names = [name for name, _ in events]
    check(names[0] == "meta" and names[-1] == "done", "事件顺序 meta → delta… → done")
    meta = events[0][1]
    answer = "".join(data["content"] for name, data in events if name == "delta")
    done = events[-1][1]
    check(meta["answer_mode"] == "guided", "回答模式为引导式")
    check(meta["provider"] == "mock" and meta["model"] == "mock-tutor", "使用 Mock 导师")
    check(meta["search"]["enabled"] and meta["search"]["used"], "联网搜索已生效")
    check(len(meta["citations"]) >= 1, f"返回引用 {len(meta['citations'])} 条")
    check("引导式" in answer and "联网资料参考" in answer, "回答包含引导式与联网资料标记")
    check(first_unit["title"] in answer, "上下文注入当前学习单元")
    check(done["message"]["content"] == answer, "done 事件与流式内容一致")
    check(done["message"]["id"] > 0 and done["message"]["citations"], "助手消息已保存且带引用")

    detail = client.get(f"{API}/conversations/{conv_id}", headers=headers).json()
    check(detail["title"] == question, "首条问题自动作为会话标题")
    check(len(detail["messages"]) == 2 and detail["messages"][0]["role"] == "user", "会话保存 2 条消息")

    print("4b. 学习计划类问题注入当前目标")
    resp = client.post(
        f"{API}/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "帮我制定本周学习计划", "use_search": False},
    )
    events = parse_sse(resp.text)
    plan_answer = "".join(data["content"] for name, data in events if name == "delta")
    check("3 个月入门 Python 数据分析" in plan_answer, "上下文注入当前学习目标")
    check(first_unit["title"] in plan_answer, "学习计划结合当前学习单元")
    check(events[-1][0] == "done", "学习计划回答完成并保存")

    print("5. 直接解答 + 搜索失败降级")
    resp = client.post(
        f"{API}/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "触发搜索失败 请解释元组", "use_search": True, "answer_mode": "direct"},
    )
    events = parse_sse(resp.text)
    meta = events[0][1]
    answer = "".join(data["content"] for name, data in events if name == "delta")
    check(meta["answer_mode"] == "direct", "回答模式为直接解答")
    check(meta["search"]["error"] is not None and not meta["search"]["used"], "搜索失败被标记且降级")
    check(meta["citations"] == [], "搜索失败时无引用")
    check("分步讲解" in answer and "本次联网搜索未成功" in answer, "降级为基于上下文的直接解答")

    print("6. 搜索缓存命中")
    resp = client.post(
        f"{API}/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": question, "use_search": True, "answer_mode": "direct"},
    )
    events = parse_sse(resp.text)
    meta = events[0][1]
    check(meta["search"]["cached"] is True and meta["search"]["used"], "重复查询命中搜索缓存")
    check(len(meta["citations"]) >= 1, "缓存结果仍带引用")

    print("7. 独立搜索接口")
    resp = client.post(f"{API}/search", headers=headers, json={"query": "FastAPI 路由", "top_k": 3})
    check(resp.status_code == 200, "搜索接口 200")
    data = resp.json()
    check(data["provider"] == "mock" and len(data["results"]) >= 1, "Mock 搜索返回结果")
    cached_resp = client.post(f"{API}/search", headers=headers, json={"query": "FastAPI 路由", "top_k": 3})
    check(cached_resp.json()["cached"] is True, "搜索接口缓存命中")
    failed = client.post(f"{API}/search", headers=headers, json={"query": "触发搜索失败", "top_k": 3}).json()
    check(failed["error"] is not None and failed["results"] == [], "搜索接口失败时返回错误并降级")

    print("8. 列表、重命名与删除")
    listed = client.get(f"{API}/conversations", headers=headers).json()
    item = next(entry for entry in listed if entry["id"] == conv_id)
    check(item["message_count"] == 8, f"会话消息计数为 8（实际 {item['message_count']}）")
    renamed = client.patch(
        f"{API}/conversations/{conv_id}", headers=headers, json={"title": "Python 答疑记录"}
    )
    check(renamed.status_code == 200 and renamed.json()["title"] == "Python 答疑记录", "重命名会话")
    deleted = client.delete(f"{API}/conversations/{conv_id}", headers=headers)
    check(deleted.status_code == 200, "删除会话")
    check(
        client.get(f"{API}/conversations/{conv_id}", headers=headers).status_code == 404,
        "删除后访问返回 404",
    )

    print("9. 前端页面与代理")
    page = client.get(f"{FRONTEND}/chat")
    check(page.status_code == 200, "前端 /chat 页面 200")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(proxy.status_code == 200 and proxy.json()["version"] == "0.4.0", "前端代理 /api 正常")

    print("\nM3 端到端验证全部通过")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"\n[FAILED] {exc}")
        sys.exit(1)
