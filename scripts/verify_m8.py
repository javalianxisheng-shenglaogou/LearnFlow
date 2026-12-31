"""M8 端到端冒烟验证：对运行中的本地服务验证账号设置（头像/改密/导出/注销）、答疑增强（搜索/自动联网/追问/重新生成）与资源收藏夹。

用法（先启动后端 8000 与前端 5173，或运行 scripts/start_dev.py）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m8.py
"""
from __future__ import annotations

import json
import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def parse_sse(text_body: str) -> list[tuple[str, dict]]:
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


def register(client: httpx.Client, username: str, password: str = "secret123") -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    check(resp.status_code == 201, f"注册用户 {username} 成功")
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def onboard(client: httpx.Client, headers: dict[str, str], display_name: str) -> None:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": display_name,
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
    check(resp.status_code == 201, f"完成 {display_name} 的学习引导")


def send(
    client: httpx.Client,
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
    check(resp.status_code == 200, f"发送消息「{content[:16]}」返回 200")
    return parse_sse(resp.text)


def regenerate(
    client: httpx.Client,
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
    check(resp.status_code == 200, f"重新生成消息 #{message_id} 返回 200")
    return parse_sse(resp.text)


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m8_{suffix}"
    keep_username = f"m8k_{suffix}"
    client = httpx.Client(timeout=90.0)

    print("1. 健康检查与前端代理")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.9.0", f"后端版本 0.9.0（实际 {health.get('version')}）")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(
        proxy.status_code == 200 and proxy.json().get("version") == "0.9.0",
        "前端代理 /api 正常（0.9.0）",
    )

    print("2. 注册、引导与生成学习路径")
    headers = register(client, username)
    onboard(client, headers, "小八")
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    check(resp.status_code == 201, f"生成学习路径（{resp.status_code}）")
    path = resp.json()
    unit = path["stages"][0]["units"][0]
    unit_id = unit["id"]
    unit_title = unit["title"]

    print("3. 头像与修改密码")
    profile = client.get(f"{API}/profile", headers=headers).json()
    check(profile["avatar"] == "", "新用户默认头像为空")
    resp = client.put(f"{API}/profile", headers=headers, json={"avatar": "rocket"})
    check(resp.status_code == 200 and resp.json()["avatar"] == "rocket", "更新头像为 rocket")
    check(
        client.put(f"{API}/profile", headers=headers, json={"avatar": "unknown"}).status_code == 422,
        "非法头像值返回 422",
    )
    resp = client.put(f"{API}/profile", headers=headers, json={"display_name": "小八同学"})
    check(
        resp.status_code == 200 and resp.json()["avatar"] == "rocket",
        "只更新昵称时保留头像",
    )
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "wrong-pass", "new_password": "newpass456"},
    )
    check(resp.status_code == 400 and "当前密码不正确" in resp.json()["detail"], "旧密码错误返回 400")
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "secret123"},
    )
    check(
        resp.status_code == 400 and "新密码不能与当前密码相同" in resp.json()["detail"],
        "新旧密码相同返回 400",
    )
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "123"},
    )
    check(resp.status_code == 422, "新密码过短返回 422")
    resp = client.post(
        f"{API}/auth/change-password",
        headers=headers,
        json={"old_password": "secret123", "new_password": "newpass456"},
    )
    check(resp.status_code == 200 and resp.json()["detail"] == "密码已修改", "修改密码成功")
    check(
        client.post(
            f"{API}/auth/login", json={"account": username, "password": "secret123"}
        ).status_code
        == 401,
        "旧密码登录失败",
    )
    login = client.post(
        f"{API}/auth/login", json={"account": username, "password": "newpass456"}
    )
    check(login.status_code == 200, "新密码登录成功")
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    print("4. 答疑增强：会话搜索、自动联网与追问建议")
    conv_a = client.post(f"{API}/conversations", headers=headers, json={}).json()
    events = send(client, headers, conv_a["id"], "Python 中列表和元组有什么区别？")
    meta = events[0][1]
    check(
        meta["search"]["enabled"] is False
        and meta["search"]["auto"] is False
        and meta["search"]["requested"] is False,
        "普通问题默认不联网",
    )
    plain_suggestions = events[-1][1]["message"]["suggestions"]
    check(
        len(plain_suggestions) == 3 and plain_suggestions[0] == "能用表格对比一下它们的适用场景吗？",
        "普通问题返回 3 条追问建议",
    )
    check(unit_title in plain_suggestions[2], "第三条追问结合当前学习单元")

    conv_b = client.post(
        f"{API}/conversations", headers=headers, json={"title": "数据库索引笔记"}
    ).json()
    send(client, headers, conv_b["id"], "什么是 B 树索引？")

    def search(keyword: str | None) -> list[dict]:
        params = {"q": keyword} if keyword is not None else None
        resp = client.get(f"{API}/conversations", headers=headers, params=params)
        check(resp.status_code == 200, f"会话搜索 q={keyword!r} 返回 200")
        return resp.json()

    check({item["id"] for item in search(None)} == {conv_a["id"], conv_b["id"]}, "无关键词返回全部会话")
    check([item["id"] for item in search("索引")] == [conv_b["id"]], "按标题/消息内容搜索命中「索引」")
    check([item["id"] for item in search("列表和元组")] == [conv_a["id"]], "按消息内容搜索命中「列表和元组」")
    check([item["id"] for item in search("PYTHON 中列表")] == [conv_a["id"]], "搜索不区分大小写")
    check([item["id"] for item in search("  索引  ")] == [conv_b["id"]], "搜索忽略首尾空白")
    check(search("不存在的关键词") == [], "无匹配返回空列表")
    check(search("索引%") == [], "通配符 % 被转义")
    check(search("索引_") == [], "通配符 _ 被转义")

    events = send(client, headers, conv_a["id"], "Python 最新版本是什么？")
    meta = events[0][1]
    check(
        meta["search"]["enabled"] is True
        and meta["search"]["auto"] is True
        and meta["search"]["requested"] is False,
        "时效性问题自动触发联网搜索",
    )
    check("最新" in meta["search"]["auto_reason"], "自动联网说明包含关键词「最新」")
    check(
        meta["search"]["used"] is True and len(meta["citations"]) > 0,
        "自动联网返回引用来源",
    )
    auto_suggestions = events[-1][1]["message"]["suggestions"]
    check(
        len(auto_suggestions) == 3 and unit_title in auto_suggestions[2],
        "自动联网回答同样返回 3 条追问建议",
    )

    events = send(client, headers, conv_a["id"], "如何学习 FastAPI？", use_search=True)
    meta = events[0][1]
    check(
        meta["search"]["enabled"] is True
        and meta["search"]["requested"] is True
        and meta["search"]["auto"] is False,
        "手动开启联网时 auto 为 False",
    )

    print("5. 重新生成 AI 回答")
    detail = client.get(f"{API}/conversations/{conv_a['id']}", headers=headers).json()
    roles = [item["role"] for item in detail["messages"]]
    check(roles == ["user", "assistant", "user", "assistant", "user", "assistant"], "会话 A 有 3 轮消息")
    first_assistant = detail["messages"][1]
    latest_assistant = detail["messages"][-1]

    events = regenerate(client, headers, conv_a["id"], latest_assistant["id"])
    meta = events[0][1]
    done = events[-1][1]
    new_message = done["message"]
    check(meta["regenerate_of"] == latest_assistant["id"], "meta 标注被替换的旧回答 ID")
    check(new_message["id"] != latest_assistant["id"], "重新生成返回新的回答 ID")
    check(new_message["role"] == "assistant" and bool(new_message["content"]), "新回答内容非空")
    check(len(new_message["suggestions"]) == 3, "新回答附带 3 条追问建议")
    detail = client.get(f"{API}/conversations/{conv_a['id']}", headers=headers).json()
    check(len(detail["messages"]) == 6, "重新生成后消息总数不变")
    check(detail["messages"][-1]["id"] == new_message["id"], "旧回答被新回答替换")
    resp = client.post(
        f"{API}/conversations/{conv_a['id']}/messages/{latest_assistant['id']}/regenerate",
        headers=headers,
        json={},
    )
    check(resp.status_code == 404, "对已被替换的旧回答重新生成返回 404")
    resp = client.post(
        f"{API}/conversations/{conv_a['id']}/messages/{detail['messages'][0]['id']}/regenerate",
        headers=headers,
        json={},
    )
    check(
        resp.status_code == 400 and "只能重新生成 AI 回答" in resp.json()["detail"],
        "对用户消息重新生成返回 400",
    )
    resp = client.post(
        f"{API}/conversations/{conv_a['id']}/messages/{first_assistant['id']}/regenerate",
        headers=headers,
        json={},
    )
    check(
        resp.status_code == 400 and "只能重新生成最近一条回答" in resp.json()["detail"],
        "对非最近一条回答重新生成返回 400",
    )

    print("6. 资源收藏夹")
    resources = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    items = resources["items"]
    check(len(items) >= 2, f"单元推荐返回 {len(items)} 条资源")
    check(all(item["favorited"] is False for item in items), "未收藏时 favorited 均为 False")
    first, second = items[0], items[1]
    r1, r2 = first["resource_id"], second["resource_id"]

    resp = client.put(
        f"{API}/resources/favorites/{r1}",
        headers=headers,
        json={"tags": ["重点", "入门", "重点"], "note": " 先看这篇 "},
    )
    check(resp.status_code == 200, "收藏资源返回 200")
    fav = resp.json()
    check(fav["tags"] == ["重点", "入门"], "收藏标签去重保序")
    check(fav["note"] == "先看这篇", "收藏备注去除首尾空白")
    check(fav["title"] == first["title"] and fav["url"] == first["url"], "收藏返回资源标题与链接")
    check(fav["source_type"] == first["source_type"] and fav["resource_tags"] == first["tags"], "收藏返回来源与资源标签")

    refreshed = client.get(f"{API}/units/{unit_id}/resources", headers=headers).json()
    flagged = {item["resource_id"]: item["favorited"] for item in refreshed["items"]}
    check(flagged[r1] is True and flagged[r2] is False, "推荐列表回显收藏状态")

    resp = client.put(
        f"{API}/resources/favorites/{r1}", headers=headers, json={"tags": ["复习"], "note": ""}
    )
    check(resp.json()["tags"] == ["复习"], "再次收藏即更新标签")
    resp = client.put(
        f"{API}/resources/favorites/{r2}",
        headers=headers,
        json={"tags": ["入门", "重点"], "note": "第二条"},
    )
    check(resp.status_code == 200, "收藏第二条资源")

    listing = client.get(f"{API}/resources/favorites", headers=headers).json()
    check(listing["total"] == 2, "收藏夹共 2 条")
    check(set(listing["tags"]) == {"入门", "复习", "重点"}, "收藏夹返回全部标签")
    by_tag = client.get(
        f"{API}/resources/favorites", headers=headers, params={"tag": "复习"}
    ).json()
    check([item["resource_id"] for item in by_tag["items"]] == [r1], "按标签筛选命中 1 条")
    check(
        client.get(
            f"{API}/resources/favorites", headers=headers, params={"tag": "不存在"}
        ).json()["total"]
        == 0,
        "不存在的标签返回 0 条",
    )
    curated = client.get(
        f"{API}/resources/favorites", headers=headers, params={"source_type": "curated"}
    ).json()
    check(all(item["source_type"] == "curated" for item in curated["items"]), "按来源筛选 curated")
    check(
        client.get(
            f"{API}/resources/favorites", headers=headers, params={"source_type": "bad"}
        ).status_code
        == 422,
        "非法来源筛选返回 422",
    )
    matched = client.get(
        f"{API}/resources/favorites", headers=headers, params={"q": first["title"][:2]}
    ).json()
    check(any(item["resource_id"] == r1 for item in matched["items"]), "按关键词搜索收藏夹")
    meta = client.get(f"{API}/resources/meta", headers=headers).json()
    check(meta["favorite_count"] == 2, "资源元信息收藏数为 2")
    check(
        client.put(
            f"{API}/resources/favorites/999999", headers=headers, json={"tags": []}
        ).status_code
        == 404,
        "收藏不存在的资源返回 404",
    )
    check(
        client.put(
            f"{API}/resources/favorites/{r1}",
            headers=headers,
            json={"tags": [f"t{i}" for i in range(11)]},
        ).status_code
        == 422,
        "收藏标签超过 10 个返回 422",
    )
    resp = client.delete(f"{API}/resources/favorites/{r1}", headers=headers)
    check(resp.status_code == 204, "取消收藏返回 204")
    check(client.get(f"{API}/resources/favorites", headers=headers).json()["total"] == 1, "取消后收藏夹剩 1 条")
    check(
        client.delete(f"{API}/resources/favorites/{r1}", headers=headers).status_code == 404,
        "重复取消收藏返回 404",
    )

    print("7. 数据导出")
    resp = client.post(f"{API}/progress/timer/manual", headers=headers, json={"minutes": 20})
    check(resp.status_code == 200, "手动补录学习时长 20 分钟")
    resp = client.post(f"{API}/reports/generate", headers=headers, json={"period_type": "weekly"})
    check(resp.status_code in (200, 201), "生成学习周报")
    keep_headers = register(client, keep_username)
    onboard(client, keep_headers, "保留用户")
    keep_path = client.post(f"{API}/paths/generate", headers=keep_headers, json={})
    check(keep_path.status_code == 201, "第二个用户生成学习路径")

    resp = client.get(f"{API}/account/export", headers=headers)
    check(resp.status_code == 200, "导出学习数据返回 200")
    data = resp.json()
    raw = json.dumps(data, ensure_ascii=False)
    check(data["user"]["username"] == username, "导出包含当前用户信息")
    check(data["profile"]["avatar"] == "rocket" and data["profile"]["display_name"] == "小八同学", "导出包含头像与昵称")
    check(len(data["goals"]) == 1, "导出包含 1 个学习目标")
    check(len(data["paths"]) == 1 and len(data["paths"][0]["stages"]) > 0, "导出包含学习路径与阶段")
    check(len(data["conversations"]) == 2, "导出包含 2 个会话")
    exported_messages = sum(len(item["messages"]) for item in data["conversations"])
    check(exported_messages == 8, f"导出包含全部消息（{exported_messages} 条）")
    check(
        all(len(msg["suggestions"]) == 3 for conv in data["conversations"] for msg in conv["messages"] if msg["role"] == "assistant"),
        "导出消息包含追问建议",
    )
    check(len(data["resource_favorites"]) == 1, "导出包含 1 条资源收藏")
    check(len(data["reports"]) == 1, "导出包含 1 份学习报告")
    check(any(item["source"] == "manual" for item in data["study_timers"]), "导出包含手动补录计时")
    check(any(event["event_type"] == "study_time" for event in data["events"]), "导出包含学习时长事件")
    check(data["stats"]["conversations"] == 2 and data["stats"]["messages"] == exported_messages, "导出统计与会话消息一致")
    check(data["stats"]["resource_favorites"] == 1 and data["stats"]["reports"] == 1, "导出统计与收藏/报告一致")
    check("password" not in raw.lower(), "导出内容不包含密码字段")
    check(keep_username not in raw and "保留用户" not in raw, "导出不包含其他用户数据")

    print("8. 账号注销与数据清理")
    resp = client.request("DELETE", f"{API}/account", headers=headers, json={"password": "wrong-pass"})
    check(resp.status_code == 400 and "密码不正确" in resp.json()["detail"], "注销时密码错误返回 400")
    resp = client.request("DELETE", f"{API}/account", headers=headers, json={})
    check(resp.status_code == 422, "注销缺少密码返回 422")
    check(
        client.request("DELETE", f"{API}/account", json={"password": "newpass456"}).status_code == 401,
        "未登录注销返回 401",
    )
    resp = client.request(
        "DELETE", f"{API}/account", headers=headers, json={"password": "newpass456"}
    )
    check(resp.status_code == 200 and "注销" in resp.json()["detail"], "注销账号成功")
    check(client.get(f"{API}/auth/me", headers=headers).status_code == 401, "注销后旧令牌失效")
    check(client.get(f"{API}/profile", headers=headers).status_code == 401, "注销后无法访问档案")
    check(client.get(f"{API}/account/export", headers=headers).status_code == 401, "注销后无法导出数据")
    check(
        client.post(
            f"{API}/auth/login", json={"account": username, "password": "newpass456"}
        ).status_code
        == 401,
        "注销后无法登录",
    )
    again = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "secret123"},
    )
    check(again.status_code == 201, "注销后同一用户名与邮箱可重新注册")
    check(
        client.get(f"{API}/profile", headers=keep_headers).json()["display_name"] == "保留用户",
        "其他用户数据不受影响",
    )
    keep_export = client.get(f"{API}/account/export", headers=keep_headers).json()
    check(len(keep_export["paths"]) == 1, "其他用户导出数据完好")
    check(
        client.get(f"{API}/account/export").status_code == 401
        and client.get(f"{API}/resources/favorites").status_code == 401,
        "未登录访问导出与收藏夹返回 401",
    )

    print("9. 前端页面、源码与代理")
    for path in [
        "/profile",
        "/chat",
        "/resources",
        "/src/views/ProfileView.vue",
        "/src/views/ChatView.vue",
        "/src/views/ResourcesView.vue",
        "/src/components/ResourceCard.vue",
        "/src/api/account.ts",
        "/src/api/chat.ts",
        "/src/api/resources.ts",
        "/src/types/index.ts",
        "/src/App.vue",
        "/src/style.css",
    ]:
        code = client.get(f"{FRONTEND}{path}").status_code
        check(code == 200, f"前端 {path} 返回 200")

    profile_source = client.get(f"{FRONTEND}/src/views/ProfileView.vue").text
    check(
        all(
            token in profile_source
            for token in (
                "AVATAR_PRESETS",
                "changePassword",
                "exportAccountData",
                "deleteAccount",
                "修改密码",
                "导出学习数据",
                "注销账号",
            )
        ),
        "ProfileView 接入头像、修改密码、导出与注销",
    )
    chat_source = client.get(f"{FRONTEND}/src/views/ChatView.vue").text
    check(
        all(
            token in chat_source
            for token in (
                "regenerateMessage",
                "chat-followup",
                "你可能还想问",
                "搜索会话标题或消息内容",
                "自动联网搜索",
            )
        ),
        "ChatView 接入会话搜索、重新生成、追问建议与自动联网提示",
    )
    resources_source = client.get(f"{FRONTEND}/src/views/ResourcesView.vue").text
    check(
        all(
            token in resources_source
            for token in ("listFavorites", "saveFavorite", "removeFavorite", "我的收藏", "编辑标签")
        ),
        "ResourcesView 接入收藏夹、标签筛选与编辑",
    )
    card_source = client.get(f"{FRONTEND}/src/components/ResourceCard.vue").text
    check("StarFilled" in card_source and "已收藏" in card_source, "ResourceCard 提供收藏按钮")
    app_source = client.get(f"{FRONTEND}/src/App.vue").text
    check("AVATAR_EMOJI" in app_source and "v0.9.0" in app_source, "App.vue 展示头像并更新为 v0.9.0")
    chat_api_source = client.get(f"{FRONTEND}/src/api/chat.ts").text
    check(
        "regenerateMessage" in chat_api_source and "params.q" in chat_api_source,
        "api/chat.ts 支持会话搜索参数与重新生成",
    )
    account_api_source = client.get(f"{FRONTEND}/src/api/account.ts").text
    check(
        all(token in account_api_source for token in ("changePassword", "exportAccountData", "deleteAccount")),
        "api/account.ts 封装改密、导出与注销",
    )
    types_source = client.get(f"{FRONTEND}/src/types/index.ts").text
    check(
        "AVATAR_PRESETS" in types_source
        and "AVATAR_EMOJI" in types_source
        and "RESOURCE_FEEDBACK_OPTIONS" in types_source,
        "types 包含头像预设与常量定义（类型在转换后被擦除）",
    )
    style_source = client.get(f"{FRONTEND}/src/style.css").text
    check(
        all(token in style_source for token in (".avatar-option", ".chat-followup", ".favorite-item")),
        "style.css 包含 M8 样式",
    )

    print("\nM8 端到端验证全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
