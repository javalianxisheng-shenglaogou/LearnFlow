"""后端测试：练习题生成与复用、自动判分、简答 rubric 评分、错题本、复习计划与掌握度。"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.entities import AICallLog, Exercise, WrongQuestion
from app.services.exercise_generator import ALL_TYPES, QuestionDraft, build_question_drafts
from app.services.path_service import utcnow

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
            "display_name": "小练",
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


def _generate(client: TestClient, headers: dict[str, str], **payload) -> list[dict]:
    resp = client.post(f"{API}/exercises/generate", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _exercise_row(exercise_id: int) -> Exercise:
    db = SessionLocal()
    try:
        row = db.get(Exercise, exercise_id)
        assert row is not None
        return row
    finally:
        db.close()


def test_exercise_auth_and_validation(client: TestClient) -> None:
    assert client.get(f"{API}/exercises/meta").status_code == 401
    assert client.post(f"{API}/exercises/generate", json={}).status_code == 401
    assert client.get(f"{API}/wrong-questions").status_code == 401

    headers = _auth_headers(client)
    assert client.post(f"{API}/exercises/generate", headers=headers, json={"count": 0}).status_code == 422
    assert (
        client.post(
            f"{API}/exercises/generate", headers=headers, json={"types": ["essay"]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/exercises/generate", headers=headers, json={"unit_id": 99999}
        ).status_code
        == 404
    )
    # 未生成路径时按通用知识点兜底出题
    items = _generate(client, headers, count=5)
    assert len(items) == 5
    for item in items:
        assert "answer" not in item and "explanation" not in item
        assert item["knowledge_points"] == ["Python 基础"]


def test_meta_generate_by_unit_and_all_types(client: TestClient) -> None:
    headers = _auth_headers(client, "bob")
    path = _onboard_and_path(client, headers)

    meta = client.get(f"{API}/exercises/meta", headers=headers)
    assert meta.status_code == 200
    data = meta.json()
    assert data["current_unit"] is not None
    assert len(data["units"]) == path["total_units"]
    unit = data["current_unit"]
    kp_names = [item["name"] for item in data["knowledge_points"]]
    for kp in unit["knowledge_points"]:
        assert kp in kp_names
    assert data["total_exercises"] == 0 and data["accuracy"] == 0.0
    assert data["wrong_count"] == 0 and data["due_count"] == 0

    items = _generate(client, headers, unit_id=unit["id"], count=5)
    assert len(items) == 5
    assert {item["type"] for item in items} == set(ALL_TYPES)
    assert all(item["unit_id"] == unit["id"] for item in items)
    assert all(set(item["knowledge_points"]) <= set(unit["knowledge_points"]) for item in items)
    assert len({item["stem"] for item in items}) == 5

    # 同条件再次生成：复用尚未作答的旧题
    again = _generate(client, headers, unit_id=unit["id"], count=5)
    assert [item["id"] for item in again] == [item["id"] for item in items]

    # 指定知识点、题型与难度
    targeted = _generate(
        client,
        headers,
        knowledge_point="推导式",
        types=["single"],
        difficulty="hard",
        count=2,
    )
    assert len(targeted) == 2
    assert all(item["type"] == "single" and item["difficulty"] == "hard" for item in targeted)
    assert all(item["knowledge_points"] == ["推导式"] for item in targeted)
    assert len({item["stem"] for item in targeted}) == 2


def test_objective_grading_wrong_book_and_mastery(client: TestClient) -> None:
    headers = _auth_headers(client, "carol")

    single = _generate(
        client, headers, knowledge_point="字典", types=["single"], count=1, difficulty="medium"
    )[0]
    answer = _exercise_row(single["id"]).answer

    wrong = client.post(
        f"{API}/exercises/{single['id']}/submit", headers=headers, json={"answer": "Z"}
    )
    assert wrong.status_code == 200
    result = wrong.json()
    assert result["is_correct"] is False and result["score"] == 0.0
    assert result["correct_answer"] == answer
    assert result["explanation"]
    assert result["wrong_question"] is not None
    assert result["wrong_question"]["wrong_count"] == 1
    assert result["wrong_question"]["mastered"] is False
    assert result["wrong_question"]["due"] is False
    assert result["mastery"][0]["knowledge_point"] == "字典"
    assert result["mastery"][0]["exercise_score"] == 0.0
    assert result["mastery"][0]["score"] == 0.0

    # 仪表盘：错题统计与薄弱知识点（有作答记录且掌握度 < 60）
    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    assert dashboard["wrong_question_count"] == 1
    assert dashboard["due_review_count"] == 0
    weak_names = [item["knowledge_point"] for item in dashboard["weak_knowledge_points"]]
    assert "字典" in weak_names

    # 到期后计入待复习
    db = SessionLocal()
    try:
        row = db.scalar(select(WrongQuestion).where(WrongQuestion.exercise_id == single["id"]))
        assert row is not None
        row.next_review_at = utcnow() - timedelta(hours=1)
        db.commit()
    finally:
        db.close()
    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    assert dashboard["due_review_count"] == 1

    # 答对后进入复习计划：3 次答对标记已掌握
    for expected_reviews in (1, 2):
        ok = client.post(
            f"{API}/exercises/{single['id']}/submit", headers=headers, json={"answer": answer}
        ).json()
        assert ok["is_correct"] is True and ok["score"] == 100.0
        assert ok["wrong_question"]["review_count"] == expected_reviews
        assert ok["wrong_question"]["mastered"] is False
        assert ok["mastery"][0]["exercise_score"] == 100.0
        assert ok["mastery"][0]["score"] == 40.0
    third = client.post(
        f"{API}/exercises/{single['id']}/submit", headers=headers, json={"answer": answer}
    ).json()
    assert third["wrong_question"]["mastered"] is True
    assert third["wrong_question"]["next_review_at"] is None

    listed = client.get(f"{API}/wrong-questions", headers=headers).json()
    assert all(item["exercise"]["id"] != single["id"] for item in listed)
    all_wrong = client.get(
        f"{API}/wrong-questions", headers=headers, params={"include_mastered": True}
    ).json()
    assert any(item["exercise"]["id"] == single["id"] and item["mastered"] for item in all_wrong)

    # 多选：忽略顺序与大小写
    multi = _generate(client, headers, knowledge_point="字典", types=["multiple"], count=1)[0]
    multi_answer = _exercise_row(multi["id"]).answer  # 如 "A,B,C"
    shuffled = ",".join(reversed(multi_answer.lower().split(",")))
    multi_result = client.post(
        f"{API}/exercises/{multi['id']}/submit", headers=headers, json={"answer": shuffled}
    ).json()
    assert multi_result["is_correct"] is True
    partial = client.post(
        f"{API}/exercises/{multi['id']}/submit",
        headers=headers,
        json={"answer": multi_answer.split(",")[0]},
    ).json()
    assert partial["is_correct"] is False
    assert partial["wrong_question"] is not None

    # 判断：支持「对/错」「true/false」等写法
    judge = _generate(client, headers, knowledge_point="字典", types=["judgment"], count=1)[0]
    judge_answer = _exercise_row(judge["id"]).answer
    judge_text = "对" if judge_answer == "true" else "错"
    judge_result = client.post(
        f"{API}/exercises/{judge['id']}/submit", headers=headers, json={"answer": judge_text}
    ).json()
    assert judge_result["is_correct"] is True
    assert judge_result["correct_answer"] in ("正确", "错误")

    # 填空：忽略大小写，支持别名
    fill = _generate(client, headers, knowledge_point="字典", types=["fill"], count=1)[0]
    fill_row = _exercise_row(fill["id"])
    fill_result = client.post(
        f"{API}/exercises/{fill['id']}/submit",
        headers=headers,
        json={"answer": fill_row.answer.lower()},
    ).json()
    assert fill_result["is_correct"] is True
    alias = (fill_row.answer_aliases or ["计数器"])[0]
    alias_result = client.post(
        f"{API}/exercises/{fill['id']}/submit", headers=headers, json={"answer": alias}
    ).json()
    assert alias_result["is_correct"] is True


def test_short_answer_rubric_grading_and_appeal(client: TestClient) -> None:
    headers = _auth_headers(client, "dave")
    exercise = _generate(
        client, headers, knowledge_point="函数", types=["short_answer"], count=1
    )[0]
    row = _exercise_row(exercise["id"])
    assert row.rubric and row.type == "short_answer"

    good_answer = "；".join(item["keywords"][0] for item in row.rubric)
    good = client.post(
        f"{API}/exercises/{exercise['id']}/submit", headers=headers, json={"answer": good_answer}
    ).json()
    assert good["is_correct"] is True
    assert good["score"] == 100.0
    assert len(good["feedback"]["matched_points"]) == len(row.rubric)
    assert good["feedback"]["missing_points"] == []
    assert good["wrong_question"] is None

    bad = client.post(
        f"{API}/exercises/{exercise['id']}/submit", headers=headers, json={"answer": "不知道"}
    ).json()
    assert bad["is_correct"] is False
    assert bad["score"] < 60.0
    assert bad["feedback"]["missing_points"]
    assert bad["wrong_question"] is not None

    # 简答判分写入 AI 调用日志
    db = SessionLocal()
    try:
        logs = db.scalars(
            select(AICallLog).where(AICallLog.scene == "exercise_grade")
        ).all()
        assert len(logs) >= 2
        assert logs[-1].model == "mock-grader"
    finally:
        db.close()

    appeal = client.post(
        f"{API}/exercises/attempts/{bad['attempt_id']}/appeal",
        headers=headers,
        json={"reason": "我认为已经答到核心要点"},
    )
    assert appeal.status_code == 200
    assert appeal.json()["appealed"] is True
    assert "核心要点" in appeal.json()["appeal_reason"]

    # 越权隔离
    other = _auth_headers(client, "erin")
    assert (
        client.post(
            f"{API}/exercises/{exercise['id']}/submit", headers=other, json={"answer": "x"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/exercises/attempts/{bad['attempt_id']}/appeal", headers=other, json={}
        ).status_code
        == 404
    )
    assert client.get(f"{API}/exercises/{exercise['id']}", headers=other).status_code == 404


def test_wrong_book_filters_update_delete_and_isolation(client: TestClient) -> None:
    headers = _auth_headers(client, "frank")
    ex1 = _generate(client, headers, knowledge_point="字典", types=["single"], count=1)[0]
    ex2 = _generate(client, headers, knowledge_point="推导式", types=["judgment"], count=1)[0]
    assert (
        client.post(
            f"{API}/exercises/{ex1['id']}/submit", headers=headers, json={"answer": "Z"}
        ).status_code
        == 200
    )
    wrong2 = client.post(
        f"{API}/exercises/{ex2['id']}/submit", headers=headers, json={"answer": "unknown"}
    ).json()
    assert wrong2["wrong_question"] is not None

    listed = client.get(f"{API}/wrong-questions", headers=headers).json()
    assert len(listed) == 2
    filtered = client.get(
        f"{API}/wrong-questions", headers=headers, params={"knowledge_point": "字典"}
    ).json()
    assert len(filtered) == 1 and filtered[0]["exercise"]["knowledge_points"] == ["字典"]

    wrong_id = wrong2["wrong_question"]["id"]
    # 到期筛选
    db = SessionLocal()
    try:
        row = db.get(WrongQuestion, wrong_id)
        row.next_review_at = utcnow() - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()
    due = client.get(f"{API}/wrong-questions", headers=headers, params={"due_only": True}).json()
    assert [item["id"] for item in due] == [wrong_id]

    # 标记已掌握 / 恢复复习
    mastered = client.patch(
        f"{API}/wrong-questions/{wrong_id}", headers=headers, json={"mastered": True}
    ).json()
    assert mastered["mastered"] is True and mastered["next_review_at"] is None
    default_list = client.get(f"{API}/wrong-questions", headers=headers).json()
    assert all(item["id"] != wrong_id for item in default_list)
    restored = client.patch(
        f"{API}/wrong-questions/{wrong_id}", headers=headers, json={"mastered": False}
    ).json()
    assert restored["mastered"] is False and restored["next_review_at"] is not None

    # 移除与越权隔离
    other = _auth_headers(client, "grace")
    assert (
        client.patch(
            f"{API}/wrong-questions/{wrong_id}", headers=other, json={"mastered": True}
        ).status_code
        == 404
    )
    assert client.delete(f"{API}/wrong-questions/{wrong_id}", headers=other).status_code == 404
    assert client.get(f"{API}/wrong-questions", headers=other).json() == []

    deleted = client.delete(f"{API}/wrong-questions/{wrong_id}", headers=headers)
    assert deleted.status_code == 200
    remaining = client.get(f"{API}/wrong-questions", headers=headers).json()
    assert all(item["id"] != wrong_id for item in remaining)


def test_generator_schema_and_reuse_after_attempt(client: TestClient) -> None:
    for qtype in ALL_TYPES:
        drafts = build_question_drafts("完全未知的知识点", types=[qtype], count=1)
        assert len(drafts) == 1
        draft = drafts[0]
        assert draft.type == qtype
        assert draft.knowledge_points == ["完全未知的知识点"]
        if qtype in ("single", "multiple"):
            assert len(draft.options) >= 2
        if qtype == "short_answer":
            assert draft.rubric

    with pytest.raises(ValidationError):
        QuestionDraft.model_validate(
            {
                "type": "single",
                "stem": "选项不足的题目",
                "options": [{"key": "A", "text": "唯一选项"}],
                "answer": "A",
                "explanation": "至少需要两个选项",
                "knowledge_points": ["测试"],
            }
        )
    with pytest.raises(ValidationError):
        QuestionDraft.model_validate(
            {
                "type": "short_answer",
                "stem": "没有评分要点的简答题",
                "answer": "参考答案",
                "explanation": "必须提供 rubric",
                "knowledge_points": ["测试"],
            }
        )

    headers = _auth_headers(client, "henry")
    first = _generate(
        client, headers, knowledge_point="推导式", types=["single"], count=1, difficulty="easy"
    )[0]
    client.post(f"{API}/exercises/{first['id']}/submit", headers=headers, json={"answer": "Z"})

    reused = _generate(
        client, headers, knowledge_point="推导式", types=["single"], count=1, difficulty="easy"
    )
    assert reused[0]["id"] != first["id"]

    fresh = _generate(
        client,
        headers,
        knowledge_point="推导式",
        types=["single"],
        count=2,
        difficulty="easy",
        reuse=False,
    )
    ids = {first["id"], reused[0]["id"], *(item["id"] for item in fresh)}
    assert len(ids) == 4
    stems = {item["stem"] for item in [*fresh, reused[0]]}
    assert len(stems) == len(fresh) + 1
