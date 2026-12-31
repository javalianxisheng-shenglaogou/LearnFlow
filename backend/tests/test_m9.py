"""后端测试：M9 学习笔记导出（水位线复用、配额截断、字段修复与整单降级、脱敏、硬超时、按 ID 导出与鉴权）。"""
from __future__ import annotations

import json
import time
from datetime import timedelta
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import (
    AICallLog,
    CodeSubmission,
    CodingProblem,
    Exercise,
    ExerciseAttempt,
    KnowledgeMastery,
    LearningEvent,
    LearningGoal,
    LearningPath,
    PathStage,
    PathUnit,
    StudyNote,
    User,
    WrongQuestion,
)
from app.services.path_service import utcnow

API = "/api/v1"


def _register(client: TestClient, username: str, password: str = "secret123") -> dict[str, str]:
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _onboard(client: TestClient, headers: dict[str, str], display_name: str = "小九") -> None:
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


def _seed_data(client: TestClient, headers: dict[str, str], username: str, kp_count: int = 25) -> int:
    """构造确定性的学习数据：前 10 个为高频错薄弱点，其余为最近学习点。"""
    _onboard(client, headers)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        uid = user.id
        now = utcnow()
        db.add(LearningEvent(user_id=uid, event_type="path_generated", payload={}, created_at=now))
        for index in range(kp_count):
            name = f"知识点{index:02d}"
            weak = index < 10
            db.add(
                KnowledgeMastery(
                    user_id=uid,
                    knowledge_point=name,
                    exercise_score=20.0 if weak else 80.0,
                    coding_score=0.0 if weak else 80.0,
                    task_score=100.0 if weak else 60.0,
                    score=30.0 if weak else 75.0,
                    updated_at=now - timedelta(minutes=index),
                )
            )
            db.add(
                LearningEvent(
                    user_id=uid,
                    event_type="exercise_submitted",
                    payload={"knowledge_points": [name]},
                    created_at=now - timedelta(minutes=index),
                )
            )
            exercise = Exercise(
                user_id=uid,
                type="single_choice",
                stem=f"关于{name}的单选题题干" + ("极其冗长的内容" * 40 if index == 0 else ""),
                options=[],
                answer="A",
                explanation=f"{name}的标准解析" + ("详细推导" * 80 if index == 0 else ""),
                knowledge_points=[name],
                difficulty="easy",
                source="local_template",
                created_at=now - timedelta(minutes=index),
            )
            db.add(exercise)
            db.flush()
            if weak:
                wrong = WrongQuestion(
                    user_id=uid,
                    exercise_id=exercise.id,
                    wrong_count=5,
                    last_wrong_at=now - timedelta(minutes=index),
                )
                db.add(wrong)
                for attempt_no in range(5):
                    db.add(
                        ExerciseAttempt(
                            user_id=uid,
                            exercise_id=exercise.id,
                            answer="B" + ("\x1b[31m红色日志\x1b[0m" if index == 0 else ""),
                            score=0.0,
                            is_correct=False,
                            feedback={"suggestion": f"重新复习{name}的定义"},
                            created_at=now - timedelta(minutes=index),
                        )
                    )
        # 编程失败提交：含 ANSI、隐藏用例、长堆栈，验证脱敏
        problem = CodingProblem(
            user_id=uid,
            title="偶数求和",
            statement="求偶数和",
            examples=[],
            constraints=[],
            test_cases=[],
            knowledge_points=["知识点01"],
            source="local_template",
        )
        db.add(problem)
        db.flush()
        db.add(
            CodeSubmission(
                user_id=uid,
                problem_id=problem.id,
                code="print('SENSITIVE CODE MARKER')",
                kind="submit",
                status="failed",
                passed_count=1,
                total_count=4,
                result={
                    "cases": [
                        {
                            "index": 0,
                            "hidden": True,
                            "passed": False,
                            "status": "failed",
                            "input": "HIDDEN_INPUT",
                            "expected_output": "HIDDEN_EXPECTED",
                            "actual_output": "HIDDEN_ACTUAL",
                            "stderr": "HIDDEN_STACK",
                            "message": "隐藏用例：未通过（failed）",
                        },
                        {
                            "index": 1,
                            "hidden": False,
                            "passed": False,
                            "status": "failed",
                            "expected_output": "\x1b[32m12\x1b[0m",
                            "actual_output": "Traceback (most recent call last): " + "x" * 500,
                            "stderr": "ZeroDivisionError: " + "y" * 800,
                            "message": "输出与预期不一致",
                        },
                    ]
                },
                created_at=now,
            )
        )
        db.commit()
        return uid


def _generate(client: TestClient, headers: dict[str, str], **payload) -> dict:
    resp = client.post(f"{API}/notes/generate", headers=headers, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_generate_quota_watermark_reuse_and_redaction(client: TestClient) -> None:
    headers = _register(client, "m9_first")
    uid = _seed_data(client, headers, "m9_first", kp_count=25)

    note = _generate(client, headers, window_days=7)
    stats = note["stats"]
    assert stats["stats_version"] == "note-stats-v1"
    assert stats["prompt_version"] == "note-v1"
    assert stats["matched_knowledge_points"] == 25
    assert stats["selected_knowledge_points"] == 18  # 10 个主槽位 + 8 个副槽位
    assert stats["truncated_knowledge_points"] == 7
    assert stats["matched_high_freq_weak"] == 10
    assert stats["selected_wrong_examples"] <= 20 * 3
    assert stats["truncated_wrong_questions"] >= 0
    assert note["is_degraded"] is False
    assert note["is_reused"] is False
    assert len(note["sections"]) == 18
    assert sum(1 for s in note["sections"] if s["category"] in ("high_freq", "weak")) <= 12
    assert sum(1 for s in note["sections"] if s["category"] == "recent") <= 8
    assert all(len(s["wrong_examples"]) <= 3 for s in note["sections"])
    assert note["sections"][0]["knowledge_point"] == "知识点01"  # 含编程失败，错误次数最高
    assert note["sections"][0]["is_weak"] is True
    kp00 = next(s for s in note["sections"] if s["knowledge_point"] == "知识点00")
    assert kp00["is_weak"] is True
    assert len(kp00["wrong_examples"][0]["stem"]) <= 240 + 6
    assert len(kp00["wrong_examples"][0]["explanation"]) <= 400 + 6
    assert "共命中 25 个知识点，收录 18 个，已截断 7 个" in note["markdown"]
    assert "## 一、学习概览" in note["markdown"]
    assert "## 二、高频易错复盘" in note["markdown"]
    assert "## 三、最近学习知识点" in note["markdown"]
    assert "## 四、薄弱与复习清单" in note["markdown"]
    assert "- [ ]" in note["markdown"]
    assert "`薄弱`" in note["markdown"]
    assert "#" in note["markdown"]  # 提交引用
    assert "\x1b[" not in note["markdown"]
    assert "SENSITIVE CODE MARKER" not in note["markdown"]
    assert "HIDDEN_INPUT" not in note["markdown"]
    assert "HIDDEN_EXPECTED" not in note["markdown"]
    assert "HIDDEN_STACK" not in note["markdown"]
    assert "已截断" in note["markdown"]
    assert "期望 12" in note["markdown"]
    with SessionLocal() as db:
        log = db.scalar(
            select(AICallLog)
            .where(AICallLog.user_id == uid, AICallLog.scene == "study_note")
            .order_by(AICallLog.id.desc())
            .limit(1)
        )
        assert log is not None and log.status == "ok"

    # 同水位线复用
    reused = _generate(client, headers, window_days=7)
    assert reused["id"] == note["id"]
    assert reused["is_reused"] is True
    assert reused["reused_from"]["id"] == note["id"]
    assert "created_at" in reused["reused_from"]

    # 新活动改变水位线 → 不复用
    with SessionLocal() as db:
        db.add(
            LearningEvent(
                user_id=uid,
                event_type="study_time",
                payload={"minutes": 25},
                created_at=utcnow(),
            )
        )
        db.commit()
    fresh = _generate(client, headers, window_days=7)
    assert fresh["is_reused"] is False
    assert fresh["id"] != note["id"]
    assert fresh["stats"]["watermark_hash"] != note["stats"]["watermark_hash"]

    # refresh=true 覆盖更新同一条记录
    refreshed = _generate(client, headers, window_days=7, refresh=True)
    assert refreshed["is_reused"] is False
    assert refreshed["id"] == fresh["id"]
    assert refreshed["updated_at"] != fresh["updated_at"] or refreshed["markdown"] == fresh["markdown"]

    # 不同选项哈希不同
    chat_note = _generate(client, headers, window_days=7, options={"include_chat": True})
    assert chat_note["stats"]["options_hash"] != note["stats"]["options_hash"]


def test_field_repair_vs_whole_order_degradation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _register(client, "m9_repair")
    _seed_data(client, headers, "m9_repair", kp_count=3)

    import app.services.note_service as note_service

    real_provider = note_service.get_ai_provider()

    class FaultyProvider:
        model = "mock-tutor"

        def complete(self, request):
            base = real_provider.build_answer(request)
            payload = json.loads(base)
            # 仅局部字段缺失（失效占比 <30%）：首个小节缺要点与复习建议，所有错题缺解析
            for index, section in enumerate(payload["sections"]):
                if index == 0:
                    section.pop("summary", None)
                    section.pop("review_item", None)
                for example in section.get("wrong_examples", []):
                    example.pop("explanation", None)
            return json.dumps(payload, ensure_ascii=False)

    monkeypatch.setattr(note_service, "get_ai_provider", lambda: FaultyProvider())
    repaired = _generate(client, headers, window_days=7)
    assert repaired["is_degraded"] is False
    assert repaired["stats"]["repair_count"] > 0
    assert "字段级自动修复" in repaired["markdown"]
    assert all(s["summary"] and s["review_item"] for s in repaired["sections"])
    assert all(
        ex["explanation"] and "标准解析" in ex["explanation"]
        for s in repaired["sections"]
        for ex in s["wrong_examples"]
        if ex["source"] == "exercise"
    )
    assert any(
        ex["explanation"] for s in repaired["sections"] for ex in s["wrong_examples"]
        if ex["source"] == "coding"
    )

    class BrokenJsonProvider:
        model = "mock-tutor"

        def complete(self, request):
            return "not-a-json"

    monkeypatch.setattr(note_service, "get_ai_provider", lambda: BrokenJsonProvider())
    degraded = _generate(client, headers, window_days=7, refresh=True)
    assert degraded["is_degraded"] is True
    assert "AI 生成暂不可用" in degraded["degraded_reason"]
    assert "本地模板降级生成" in degraded["markdown"]
    assert degraded["stats"]["is_degraded"] is True

    # 降级记录不参与复用
    still_degraded = _generate(client, headers, window_days=7)
    assert still_degraded["is_reused"] is False
    assert still_degraded["id"] != degraded["id"]

    class InvalidRatioProvider:
        model = "mock-tutor"

        def complete(self, request):
            base = real_provider.build_answer(request)
            payload = json.loads(base)
            for section in payload["sections"]:
                section["summary"] = ""
                section["review_item"] = ""
            return json.dumps(payload, ensure_ascii=False)

    monkeypatch.setattr(note_service, "get_ai_provider", lambda: InvalidRatioProvider())
    over_limit = _generate(client, headers, window_days=7, refresh=True)
    assert over_limit["is_degraded"] is True
    assert "超过 30%" in over_limit["degraded_reason"]


def test_hard_timeout_degradation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert settings.note_ai_timeout_seconds == 8.0
    headers = _register(client, "m9_timeout")
    _seed_data(client, headers, "m9_timeout", kp_count=2)

    import app.services.note_service as note_service

    class SlowProvider:
        model = "mock-tutor"

        def complete(self, request):
            time.sleep(0.4)
            return "{}"

    monkeypatch.setattr(note_service, "get_ai_provider", lambda: SlowProvider())
    monkeypatch.setattr(settings, "note_ai_timeout_seconds", 0.05)
    started = time.perf_counter()
    note = _generate(client, headers, window_days=7)
    elapsed = time.perf_counter() - started
    assert elapsed < 1.0
    assert note["is_degraded"] is True
    assert "生成超时" in note["degraded_reason"]
    assert "本地模板降级生成" in note["markdown"]
    with SessionLocal() as db:
        log = db.scalar(
            select(AICallLog)
            .where(AICallLog.scene == "study_note")
            .order_by(AICallLog.id.desc())
            .limit(1)
        )
        assert log is not None and log.status == "error"


def test_export_list_delete_ownership_and_validation(client: TestClient) -> None:
    headers = _register(client, "m9_export")
    _seed_data(client, headers, "m9_export", kp_count=4)
    other_headers = _register(client, "m9_other")

    note = _generate(client, headers, window_days=14)
    note_id = note["id"]

    md_resp = client.get(f"{API}/notes/{note_id}/export?format=md", headers=headers)
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "filename*=UTF-8''" in md_resp.headers["content-disposition"]
    disposition = unquote(md_resp.headers["content-disposition"])
    assert "学习笔记-14d-" in disposition
    assert f"-{note_id}.md" in disposition
    assert md_resp.text == note["markdown"]

    json_resp = client.get(f"{API}/notes/{note_id}/export?format=json", headers=headers)
    assert json_resp.status_code == 200
    assert "application/json" in json_resp.headers["content-type"]
    assert f"-{note_id}.json" in json_resp.headers["content-disposition"]
    data = json_resp.json()
    assert data["id"] == note_id
    assert data["stats"]["stats_version"] == "note-stats-v1"
    assert data["stats"]["prompt_version"] == "note-v1"

    latest_resp = client.get(f"{API}/notes/export?format=md", headers=headers)
    assert latest_resp.status_code == 200
    assert latest_resp.text == note["markdown"]

    # 自定义窗口（1–365 天）
    custom = _generate(client, headers, window_days=5)
    assert custom["window_days"] == 5
    assert custom["stats"]["window_label"] == "近 5 天"
    assert "近 5 天" in custom["markdown"]
    custom_md = client.get(f"{API}/notes/{custom['id']}/export?format=md", headers=headers)
    assert custom_md.status_code == 200
    assert "学习笔记-5d-" in unquote(custom_md.headers["content-disposition"])
    boundary = _generate(client, headers, window_days=365)
    assert boundary["window_days"] == 365 and boundary["stats"]["window_label"] == "近 365 天"

    listing = client.get(f"{API}/notes", headers=headers)
    assert listing.status_code == 200
    assert note_id in [item["id"] for item in listing.json()]
    assert client.get(f"{API}/notes/{note_id}", headers=headers).json()["id"] == note_id

    # 越权与参数校验
    assert client.get(f"{API}/notes/{note_id}", headers=other_headers).status_code == 404
    assert client.get(f"{API}/notes/{note_id}/export", headers=other_headers).status_code == 404
    assert client.delete(f"{API}/notes/{note_id}", headers=other_headers).status_code == 404
    assert client.get(f"{API}/notes/export", headers=other_headers).status_code == 404
    assert client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 366}).status_code == 422
    assert client.post(f"{API}/notes/generate", headers=headers, json={"window_days": -1}).status_code == 422
    assert client.get(f"{API}/notes/{note_id}/export?format=txt", headers=headers).status_code == 422
    assert client.post(f"{API}/notes/generate", json={"window_days": 7}).status_code == 401

    # 账号导出与注销包含并清理学习笔记
    exported = client.get(f"{API}/account/export", headers=headers)
    assert exported.status_code == 200
    assert len(exported.json()["study_notes"]) >= 1
    assert exported.json()["stats"]["study_notes"] >= 1

    assert client.request(
        "DELETE", f"{API}/account", headers=headers, json={"password": "secret123"}
    ).status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(StudyNote)).all() == []

    # 无笔记导出 404
    assert client.get(f"{API}/notes/export", headers=other_headers).status_code == 404


def test_empty_data_note(client: TestClient) -> None:
    headers = _register(client, "m9_empty")
    note = _generate(client, headers, window_days=30)
    assert note["stats"]["matched_knowledge_points"] == 0
    assert note["stats"]["selected_knowledge_points"] == 0
    assert "暂无学习记录" in note["markdown"]
    assert "- [ ]" in note["markdown"]


def test_all_time_window_with_path_units(client: TestClient) -> None:
    """回归：全部时间窗口下，带知识点的学习单元应正常归因（units 为集合而非列表）。"""
    username = "m9_alltime"
    headers = _register(client, username)
    _onboard(client, headers)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        goal = db.scalar(select(LearningGoal).where(LearningGoal.user_id == user.id))
        assert goal is not None
        path = LearningPath(user_id=user.id, goal_id=goal.id, version=1, summary="", status="active")
        db.add(path)
        db.flush()
        stage = PathStage(path_id=path.id, order_no=1, title="阶段一")
        db.add(stage)
        db.flush()
        old = utcnow() - timedelta(days=40)
        db.add(
            PathUnit(
                path_id=path.id,
                stage_id=stage.id,
                order_no=1,
                title="Python 基础单元",
                objectives=[],
                knowledge_points=["变量与数据类型", "条件语句", "跨模块综合复盘"],
                estimated_minutes=30,
                status="completed",
                started_at=old,
                completed_at=old,
            )
        )
        db.commit()
    resp = client.post(f"{API}/notes/generate", headers=headers, json={"window_days": 0})
    assert resp.status_code == 200, resp.text
    note = resp.json()
    names = {section["knowledge_point"] for section in note["sections"]}
    assert {"变量与数据类型", "条件语句", "跨模块综合复盘"} <= names
    assert note["window_days"] == 0
    assert "全部时间" in note["title"]
