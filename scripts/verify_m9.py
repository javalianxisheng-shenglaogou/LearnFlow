"""M9 端到端冒烟验证：学习笔记采集、配额截断、水位线复用、脱敏、按 ID 导出与鉴权。

用法（先启动后端 8000 与前端 5173，或运行 scripts/start_dev.py）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m9.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote

import httpx
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(ROOT / 'backend' / 'learning_companion.db').as_posix()}")

from app.core.database import SessionLocal  # noqa: E402
from app.models.entities import (  # noqa: E402
    KnowledgeMastery,
    LearningEvent,
    StudyNote,
    User,
)
from app.services.path_service import utcnow  # noqa: E402

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def register(client: httpx.Client, username: str, password: str = "secret123") -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    check(resp.status_code == 201, f"注册用户 {username} 成功")
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def onboard(client: httpx.Client, headers: dict[str, str]) -> None:
    resp = client.post(
        f"{API}/profile/onboarding",
        headers=headers,
        json={
            "display_name": "小九",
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


def main() -> None:
    with httpx.Client(timeout=30.0) as client:
        print("1. 服务健康与 M9 路由")
        health = client.get(f"{API}/health").json()
        check(health["version"] == "1.0.2", f"后端版本 1.0.2（{health['version']}）")
        proxy = client.get(f"{FRONTEND}/api/v1/health").json()
        check(proxy["version"] == "1.0.2", "前端 /api 代理指向 1.0.2")
        openapi = client.get("http://127.0.0.1:8000/openapi.json").json()
        note_paths = [p for p in openapi["paths"] if p.startswith("/api/v1/notes")]
        check(
            len(note_paths) >= 5
            and "/api/v1/notes/{note_id}/export" in note_paths
            and "/api/v1/notes/export" in note_paths,
            f"OpenAPI 已注册笔记接口 {len(note_paths)} 个（含按 ID 导出与最新快捷口）",
        )

        print("2. 构造真实学习记录（路径、错题、编程失败提交）")
        stamp = str(int(time.time()))[-6:]
        username = f"m9verify_{stamp}"
        headers = register(client, username)
        onboard(client, headers)
        path_resp = client.post(f"{API}/paths/generate", headers=headers, json={})
        check(path_resp.status_code == 201, "生成学习路径")
        gen_resp = client.post(
            f"{API}/exercises/generate",
            headers=headers,
            json={"count": 4, "reuse_first": True},
        )
        check(gen_resp.status_code == 201, "生成练习题")
        exercises = gen_resp.json()
        for item in exercises:
            sub = client.post(
                f"{API}/exercises/{item['id']}/submit",
                headers=headers,
                json={"answer": "肯定不对的答案"},
            )
            check(sub.status_code == 200, f"提交练习 #{item['id']}")
        prob_resp = client.post(f"{API}/coding/problems/generate", headers=headers, json={"count": 1})
        check(prob_resp.status_code == 201, "生成编程题")
        prob = prob_resp.json()[0]
        code_resp = client.post(
            f"{API}/coding/problems/{prob['id']}/submit",
            headers=headers,
            json={"code": "print('WRONG_SUBMISSION_SENTINEL')\n" + "\x1b[31m# debug\x1b[0m\n" + "x = 1/0\n"},
        )
        check(code_resp.status_code == 200, "提交失败代码形成编程错题")

        print("3. 生成学习笔记与结构校验")
        gen = client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 7})
        check(gen.status_code == 200, "生成学习笔记返回 200")
        note = gen.json()
        stats = note["stats"]
        check(stats["stats_version"] == "note-stats-v1" and stats["prompt_version"] == "note-v1", "统计快照版本与提示词版本正确")
        check(stats["selected_knowledge_points"] > 0, f"收录知识点 {stats['selected_knowledge_points']} 个")
        check(note["is_degraded"] is False and note["is_reused"] is False, "首次生成非降级且非复用")
        check("## 一、学习概览" in note["markdown"] and "## 二、高频易错复盘" in note["markdown"], "笔记包含学习概览与高频易错复盘")
        check("## 三、最近学习知识点" in note["markdown"] and "## 四、薄弱与复习清单" in note["markdown"], "笔记包含最近学习与复习清单")
        check("- [ ]" in note["markdown"] and "`薄弱`" in note["markdown"], "复习清单含勾选框与薄弱标签")
        check(
            "\x1b[" not in note["markdown"] and "WRONG_SUBMISSION_SENTINEL" not in note["markdown"],
            "失败提交输出 ANSI 清洗且不写入完整代码",
        )
        check(
            "隐藏用例：未通过" not in note["markdown"] and "隐藏用例：已通过" not in note["markdown"],
            "隐藏测试用例未写入笔记",
        )
        check("提交引用 #" in note["markdown"], "编程失败提交保留 submission_id 引用")

        print("4. 水位线复用、新活动触发重新生成与强制刷新")
        reused_resp = client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 7})
        reused = reused_resp.json()
        check(reused["id"] == note["id"] and reused["is_reused"] is True, "同水位线复用历史快照")
        check(reused["reused_from"]["id"] == note["id"], "复用返回 reused_from 快照信息")
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == username))
            assert user is not None
            db.add(
                LearningEvent(
                    user_id=user.id,
                    event_type="study_time",
                    payload={"minutes": 20},
                    created_at=utcnow(),
                )
            )
            db.commit()
        fresh = client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 7}).json()
        check(fresh["is_reused"] is False and fresh["id"] != note["id"], "新增学习事件改变水位线并生成新笔记")
        check(fresh["stats"]["watermark_hash"] != stats["watermark_hash"], "水位线哈希已变化")
        refreshed = client.post(
            f"{API}/notes/generate", headers=headers, json={"window_days": 7, "refresh": True}
        ).json()
        check(refreshed["is_reused"] is False and refreshed["id"] == fresh["id"], "refresh=true 覆盖更新同一条记录")

        print("5. 配额截断与统计披露")
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == username))
            assert user is not None
            now = utcnow()
            for index in range(25):
                name = f"补充知识点{index:02d}"
                db.add(
                    KnowledgeMastery(
                        user_id=user.id,
                        knowledge_point=name,
                        exercise_score=70.0,
                        coding_score=0.0,
                        task_score=100.0,
                        score=70.0,
                        updated_at=now - timedelta(minutes=index),
                    )
                )
                db.add(
                    LearningEvent(
                        user_id=user.id,
                        event_type="exercise_submitted",
                        payload={"knowledge_points": [name]},
                        created_at=now - timedelta(minutes=index),
                    )
                )
            db.commit()
        quota = client.post(
            f"{API}/notes/generate", headers=headers, json={"window_days": 7, "refresh": True}
        ).json()
        qstats = quota["stats"]
        check(qstats["selected_knowledge_points"] <= 20, f"收录知识点不超过 20（{qstats['selected_knowledge_points']}）")
        check(qstats["truncated_knowledge_points"] > 0, f"披露已截断知识点 {qstats['truncated_knowledge_points']} 个")
        check("已截断" in quota["markdown"], "笔记元信息写明截断数量")
        check(all(len(s["wrong_examples"]) <= 3 for s in quota["sections"]), "每个知识点错题不超过 3 条")

        print("6. 按 ID 导出与历史快照")
        note_id = quota["id"]
        md = client.get(f"{API}/notes/{note_id}/export?format=md", headers=headers)
        check(md.status_code == 200 and "text/markdown" in md.headers["content-type"], "按 ID 导出 Markdown")
        check(md.text == quota["markdown"], "导出内容与详情一致")
        disposition = unquote(md.headers["content-disposition"])
        check(
            f"学习笔记-7d-" in disposition and f"-{note_id}.md" in disposition,
            f"文件名包含窗口/日期/ID（{disposition.split('filename*=UTF-8\'\'')[-1]}）",
        )
        js = client.get(f"{API}/notes/{note_id}/export?format=json", headers=headers)
        check(js.status_code == 200 and js.json()["id"] == note_id, "按 ID 导出 JSON 快照")
        latest = client.get(f"{API}/notes/export?format=md", headers=headers)
        check(latest.status_code == 200 and latest.text == quota["markdown"], "最新快捷导出与按 ID 导出一致")
        listing = client.get(f"{API}/notes", headers=headers)
        check(listing.status_code == 200 and len(listing.json()) >= 3, f"历史列表 {len(listing.json())} 份")
        detail = client.get(f"{API}/notes/{note_id}", headers=headers)
        check(detail.status_code == 200 and detail.json()["id"] == note_id, "笔记详情返回 200")

        print("7. 小按钮导出流程（与学习报告页导出按钮同款请求）")
        button_options = {
            "include_recent": True,
            "include_wrong": True,
            "include_weak": True,
            "include_chat": False,
            "include_favorites": False,
        }
        for window_days, suffix in ((7, "7d"), (14, "14d"), (30, "30d"), (0, "all"), (5, "5d"), (90, "90d")):
            btn_gen = client.post(
                f"{API}/notes/generate",
                headers=headers,
                json={"window_days": window_days, "options": button_options, "refresh": False},
            )
            check(btn_gen.status_code == 200, f"按钮导出：生成 {suffix} 窗口笔记")
            btn_note = btn_gen.json()
            check(
                btn_note["stats"]["window_label"] == ("全部时间" if window_days == 0 else f"近 {window_days} 天"),
                f"按钮导出：{suffix} 窗口标签正确（{btn_note['stats']['window_label']}）",
            )
            btn_md = client.get(f"{API}/notes/{btn_note['id']}/export?format=md", headers=headers)
            btn_disposition = unquote(btn_md.headers.get("content-disposition", ""))
            check(
                btn_md.status_code == 200
                and "attachment" in btn_disposition
                and f"学习笔记-{suffix}-" in btn_disposition
                and f"-{btn_note['id']}.md" in btn_disposition,
                f"按钮导出：{suffix} 窗口下载 .md 成功（中文文件名）",
            )
        btn_refresh = client.post(
            f"{API}/notes/generate",
            headers=headers,
            json={"window_days": 0, "options": button_options, "refresh": True},
        ).json()
        check(
            btn_refresh["is_reused"] is False and btn_refresh["window_days"] == 0,
            "按钮「重新生成并导出」强制刷新成功",
        )

        print("8. 越权、参数校验与账号数据清理")
        other = register(client, f"m9other_{stamp}")
        check(client.get(f"{API}/notes/{note_id}", headers=other).status_code == 404, "越权详情返回 404")
        check(client.get(f"{API}/notes/{note_id}/export", headers=other).status_code == 404, "越权导出返回 404")
        check(client.delete(f"{API}/notes/{note_id}", headers=other).status_code == 404, "越权删除返回 404")
        check(client.get(f"{API}/notes/export", headers=other).status_code == 404, "无笔记快捷导出返回 404")
        check(client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 366}).status_code == 422, "超过 365 天 422")
        check(client.post(f"{API}/notes/generate", headers=headers, json={"window_days": -1}).status_code == 422, "负数窗口 422")
        check(client.get(f"{API}/notes/{note_id}/export?format=txt", headers=headers).status_code == 422, "非法格式 422")
        check(client.post(f"{API}/notes/generate", json={"window_days": 7}).status_code == 401, "未登录 401")
        exported = client.get(f"{API}/account/export", headers=headers)
        check(exported.status_code == 200 and len(exported.json()["study_notes"]) >= 3, "账号导出包含学习笔记")
        with SessionLocal() as db:
            u = db.scalar(select(User).where(User.username == username))
            assert u is not None
            notes_before_user_id = u.id
            notes_before = db.query(StudyNote).filter(StudyNote.user_id == u.id).count()
        check(client.delete(f"{API}/notes/{note_id}", headers=headers).status_code == 204, "删除指定笔记 204")
        with SessionLocal() as db:
            u = db.scalar(select(User).where(User.username == username))
            assert u is not None
            notes_after = db.query(StudyNote).filter(StudyNote.user_id == u.id).count()
        check(notes_after == notes_before - 1, "删除后笔记数减少 1")
        check(
            client.request("DELETE", f"{API}/account", headers=headers, json={"password": "secret123"}).status_code == 200,
            "账号注销成功",
        )
        with SessionLocal() as db:
            u = db.scalar(select(User).where(User.username == username))
            check(u is None, "账号注销后用户记录已删除")
            check(
                db.query(StudyNote).filter(StudyNote.user_id == notes_before_user_id).count() == 0,
                "账号注销后学习笔记已级联清理",
            )

        print("9. 前端页面与源码检查")
        for path in ("/", "/report"):
            page = client.get(f"{FRONTEND}{path}")
            check(page.status_code == 200, f"前端 {path} 页面返回 200")
        sources = {
            "ExportNoteButton.vue": f"{FRONTEND}/src/components/ExportNoteButton.vue",
            "ReportsView.vue": f"{FRONTEND}/src/views/ReportsView.vue",
            "api/notes.ts": f"{FRONTEND}/src/api/notes.ts",
            "types/index.ts": f"{FRONTEND}/src/types/index.ts",
            "App.vue": f"{FRONTEND}/src/App.vue",
            "router/index.ts": f"{FRONTEND}/src/router/index.ts",
        }
        for name, url in sources.items():
            resp = client.get(url)
            check(resp.status_code == 200, f"模块 {name} 可访问")
            if name == "ExportNoteButton.vue":
                check(
                    all(
                        token in resp.text
                        for token in (
                            "generateStudyNote",
                            "downloadStudyNote",
                            "NOTE_WINDOW_PRESETS",
                            "自定义",
                            "重新生成并导出",
                        )
                    ),
                    "导出按钮包含生成、下载、预设/自定义窗口与重新生成",
                )
            if name == "ReportsView.vue":
                check("ExportNoteButton" in resp.text, "学习报告页已放置导出学习笔记小按钮")
            if name == "App.vue":
                check(
                    "v1.0.2" in resp.text and '"/notes"' not in resp.text,
                    "App.vue 版本 v1.0.2 且已移除笔记菜单",
                )
            if name == "router/index.ts":
                check(
                    '"/notes"' not in resp.text and "NotesView" not in resp.text,
                    "路由已移除独立 /notes 页面",
                )
        types_source = client.get(sources["types/index.ts"]).text
        check(
            "noteWindowLabel" in types_source and "NOTE_WINDOW_PRESETS" in types_source,
            "types 包含笔记窗口预设与标签函数",
        )
        check(
            not (ROOT / "frontend" / "src" / "views" / "NotesView.vue").exists(),
            "独立笔记页面 NotesView.vue 已删除",
        )

    print("\nM9 端到端验证全部通过。")


if __name__ == "__main__":
    main()
