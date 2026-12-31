"""后端测试：编程题生成与复用、本地受限子进程判题、AI 代码 review、提交历史与掌握度。"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai import AIError
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import AICallLog, CodeReview
from app.sandbox.runner import run_python
from app.services import coding_service
from app.services.coding_library import CATALOG, get_problem_by_slug, match_problems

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
            "display_name": "小码",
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
    resp = client.post(f"{API}/coding/problems/generate", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _reference_for(problem: dict) -> str:
    base_title = problem["title"].split("（变体")[0]
    library = next(item for item in CATALOG if item.title == base_title)
    return library.reference_code


def test_coding_auth_validation_and_isolation(client: TestClient) -> None:
    assert client.get(f"{API}/coding/meta").status_code == 401
    assert client.post(f"{API}/coding/problems/generate", json={}).status_code == 401
    assert client.get(f"{API}/coding/problems/1").status_code == 401
    assert client.get(f"{API}/coding/submissions").status_code == 401

    headers = _auth_headers(client, "c_auth")
    meta = client.get(f"{API}/coding/meta", headers=headers)
    assert meta.status_code == 200
    body = meta.json()
    assert body["units"] == [] and body["current_unit"] is None
    assert body["total_problems"] == 0 and body["total_submissions"] == 0

    assert (
        client.post(f"{API}/coding/problems/generate", headers=headers, json={"count": 0}).status_code
        == 422
    )
    assert (
        client.post(f"{API}/coding/problems/generate", headers=headers, json={"count": 6}).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/coding/problems/generate", headers=headers, json={"unit_id": 99999}
        ).status_code
        == 404
    )

    path = _onboard_and_path(client, headers)
    unit_id = path["stages"][0]["units"][0]["id"]
    problems = _generate(client, headers, unit_id=unit_id, count=1)
    problem_id = problems[0]["id"]

    assert (
        client.post(
            f"{API}/coding/problems/{problem_id}/submit", headers=headers, json={"code": ""}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/coding/problems/{problem_id}/run", headers=headers, json={"code": ""}
        ).status_code
        == 422
    )

    other = _auth_headers(client, "c_other")
    assert client.get(f"{API}/coding/problems/{problem_id}", headers=other).status_code == 404
    assert (
        client.post(
            f"{API}/coding/problems/{problem_id}/submit", headers=other, json={"code": "print(1)"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/coding/problems/{problem_id}/run", headers=other, json={"code": "print(1)"}
        ).status_code
        == 404
    )
    submission_id = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": "print(1)"},
    ).json()["submission"]["id"]
    assert client.get(f"{API}/coding/submissions/{submission_id}", headers=other).status_code == 404
    assert (
        client.post(f"{API}/coding/submissions/{submission_id}/review", headers=other).status_code
        == 404
    )
    assert client.get(f"{API}/coding/meta", headers=other).json()["total_submissions"] == 0


def test_generate_reuse_and_problem_detail(client: TestClient) -> None:
    headers = _auth_headers(client, "c_gen")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]

    meta = client.get(f"{API}/coding/meta", headers=headers).json()
    assert meta["current_unit"]["id"] == unit["id"]
    assert len(meta["units"]) == path["total_units"]

    first = _generate(client, headers, unit_id=unit["id"], count=1)
    assert len(first) == 1
    problem = first[0]
    assert problem["title"]
    assert problem["statement"]
    assert problem["examples"] and problem["constraints"]
    assert problem["template_code"]
    assert problem["language"] == "python"
    assert problem["source"] == "local_template"
    assert problem["knowledge_points"] == unit["knowledge_points"]
    assert problem["unit_id"] == unit["id"]
    assert problem["sample_cases"], "应返回非隐藏样例"
    assert all(case["expected_output"] != "" or case["input"] == "" for case in problem["sample_cases"])
    assert len(problem["sample_cases"]) >= 1

    # 默认复用未通过的同单元旧题
    reused = _generate(client, headers, unit_id=unit["id"], count=1)
    assert [item["id"] for item in reused] == [problem["id"]]

    # 关闭复用会生成新题（标题带变体后缀）
    fresh = _generate(client, headers, unit_id=unit["id"], count=1, reuse=False)
    assert fresh[0]["id"] != problem["id"]
    assert "变体" in fresh[0]["title"]

    # 按知识点出题：函数 → 阶乘
    by_kp = _generate(client, headers, knowledge_point="函数", count=1)
    assert by_kp[0]["knowledge_points"] == ["函数"]
    assert "阶乘" in by_kp[0]["title"]

    detail = client.get(f"{API}/coding/problems/{problem['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["title"] == problem["title"]

    listing = client.get(
        f"{API}/coding/problems", headers=headers, params={"unit_id": unit["id"]}
    ).json()
    assert len(listing) >= 2
    assert all(item["unit_id"] == unit["id"] for item in listing)

    kp_listing = client.get(
        f"{API}/coding/problems", headers=headers, params={"knowledge_point": "函数"}
    ).json()
    assert len(kp_listing) == 1 and "阶乘" in kp_listing[0]["title"]


def test_run_submit_judge_and_mastery(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "sandbox_timeout_seconds", 1)
    headers = _auth_headers(client, "c_judge")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]
    problem = _generate(client, headers, unit_id=unit["id"], count=1)[0]
    problem_id = problem["id"]
    reference = _reference_for(problem)
    kp = unit["knowledge_points"][0]

    # 自定义运行：不计分、不写提交记录
    run_ok = client.post(
        f"{API}/coding/problems/{problem_id}/run",
        headers=headers,
        json={"code": "print(input()[::-1])", "stdin": "abc"},
    )
    assert run_ok.status_code == 200
    run_data = run_ok.json()
    assert run_data["stdout"].strip() == "cba"
    assert run_data["exit_code"] == 0 and run_data["timed_out"] is False
    assert run_data["status"] == "ok"

    run_err = client.post(
        f"{API}/coding/problems/{problem_id}/run",
        headers=headers,
        json={"code": "print(1 / 0)", "stdin": ""},
    ).json()
    assert run_err["status"] == "error"
    assert run_err["exit_code"] not in (0, None)
    assert "ZeroDivisionError" in run_err["stderr"]

    run_timeout = client.post(
        f"{API}/coding/problems/{problem_id}/run",
        headers=headers,
        json={"code": "while True:\n    pass", "stdin": ""},
    ).json()
    assert run_timeout["status"] == "timeout"
    assert run_timeout["timed_out"] is True and run_timeout["exit_code"] is None

    assert client.get(f"{API}/coding/submissions", headers=headers).json() == []

    # 提交错误代码：判题失败、隐藏用例脱敏、学习事件与薄弱点
    wrong = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": "print(0)"},
    )
    assert wrong.status_code == 200, wrong.text
    wrong_body = wrong.json()
    submission = wrong_body["submission"]
    assert submission["status"] == "failed"
    assert submission["passed_count"] == 0
    assert submission["total_count"] == len(problem["sample_cases"]) + 2
    cases = submission["result"]["cases"]
    assert len(cases) == submission["total_count"]
    hidden_cases = [case for case in cases if case["hidden"]]
    assert hidden_cases, "应包含隐藏用例"
    assert all(case["input"] == "" and case["expected_output"] == "" for case in hidden_cases)
    assert all("隐藏用例" in case["message"] for case in hidden_cases)
    assert all(case["message"] != "" for case in cases)
    mastery_brief = {item["knowledge_point"]: item for item in wrong_body["mastery"]}
    assert kp in mastery_brief
    assert mastery_brief[kp]["coding_score"] == 0.0

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    weak_names = {item["knowledge_point"] for item in dashboard["weak_knowledge_points"]}
    assert kp in weak_names
    assert any(event["event_type"] == "coding_submitted" for event in dashboard["recent_events"])

    # 提交参考解：全部通过，编程分项写入掌握度并按 40/40/20 加权
    passed = client.post(
        f"{API}/coding/problems/{problem_id}/submit",
        headers=headers,
        json={"code": reference},
    )
    assert passed.status_code == 200, passed.text
    passed_body = passed.json()
    assert passed_body["submission"]["status"] == "passed"
    assert passed_body["submission"]["passed_count"] == submission["total_count"]
    mastery_before = {item["knowledge_point"]: item for item in passed_body["mastery"]}
    assert mastery_before[kp]["coding_score"] == 100.0
    assert mastery_before[kp]["score"] == round(
        0.4 * mastery_before[kp]["exercise_score"]
        + 0.4 * 100.0
        + 0.2 * mastery_before[kp]["task_score"],
        1,
    )

    meta = client.get(f"{API}/coding/meta", headers=headers).json()
    assert meta["total_problems"] == 1
    assert meta["total_submissions"] == 2
    assert meta["passed_submissions"] == 1
    assert meta["solved_problems"] == 1
    assert meta["pass_rate"] == 50.0
    assert meta["last_submission"]["status"] == "passed"
    kp_meta = next(item for item in meta["knowledge_points"] if item["name"] == kp)
    assert kp_meta["coding_score"] == 100.0
    # 仅编程分项满分、任务分项为 0 时总分 = 40，仍低于 60 视为薄弱
    assert kp_meta["weak"] is True

    # 通过后不再复用该题，会生成新题
    next_round = _generate(client, headers, unit_id=unit["id"], count=1)
    assert next_round[0]["id"] != problem_id

    history = client.get(f"{API}/coding/submissions", headers=headers).json()
    assert [item["status"] for item in history] == ["passed", "failed"]
    filtered = client.get(
        f"{API}/coding/submissions", headers=headers, params={"problem_id": problem_id}
    ).json()
    assert len(filtered) == 2


def test_review_success_and_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _auth_headers(client, "c_review")
    path = _onboard_and_path(client, headers)
    unit = path["stages"][0]["units"][0]
    problem = _generate(client, headers, unit_id=unit["id"], count=1)[0]
    submission_id = client.post(
        f"{API}/coding/problems/{problem['id']}/submit",
        headers=headers,
        json={"code": "print(eval('0'))\n"},
    ).json()["submission"]["id"]

    resp = client.post(f"{API}/coding/submissions/{submission_id}/review", headers=headers)
    assert resp.status_code == 200, resp.text
    review = resp.json()
    assert 0 <= review["overall_score"] <= 100
    assert review["summary"]
    assert [item["name"] for item in review["dimensions"]] == [
        "正确性",
        "边界条件",
        "复杂度",
        "可读性",
        "命名",
        "安全隐患",
    ]
    assert all(0 <= item["score"] <= 100 for item in review["dimensions"])
    titles = [issue["title"] for issue in review["issues"]]
    assert any("测试用例未全部通过" in title for title in titles)
    assert any("不安全的动态执行" in title for title in titles)
    assert review["improved_code"]
    assert review["model"] == "mock-tutor"

    # 同一提交再次 review 复用同一条记录，并追加调用日志
    again = client.post(f"{API}/coding/submissions/{submission_id}/review", headers=headers).json()
    assert again["id"] == review["id"]

    db = SessionLocal()
    try:
        logs = db.scalars(
            select(AICallLog)
            .where(AICallLog.scene == "code_review")
            .order_by(AICallLog.id.asc())
        ).all()
        assert len(logs) == 2
        assert all(log.model == "mock-tutor" and log.status == "ok" for log in logs)
        review_count = len(db.scalars(select(CodeReview)).all())
    finally:
        db.close()
    assert review_count == 1

    detail = client.get(f"{API}/coding/submissions/{submission_id}", headers=headers).json()
    assert detail["problem_title"] == problem["title"]
    assert detail["review"]["id"] == review["id"]

    # AI 失败时降级为本地规则评审，并记录 error 日志
    class BrokenProvider:
        name = "broken"
        model = "broken-model"

        def complete(self, _request) -> str:
            raise AIError("模拟模型故障")

        def stream(self, _request):
            yield ""

    second_id = client.post(
        f"{API}/coding/problems/{problem['id']}/submit",
        headers=headers,
        json={"code": "print(0)"},
    ).json()["submission"]["id"]
    monkeypatch.setattr(coding_service, "get_ai_provider", lambda: BrokenProvider())
    degraded = client.post(f"{API}/coding/submissions/{second_id}/review", headers=headers)
    assert degraded.status_code == 200
    body = degraded.json()
    assert "本地规则评审" in body["summary"]
    assert "模拟模型故障" in body["summary"]
    assert body["model"] == "broken-model"
    assert len(body["dimensions"]) == 6

    db = SessionLocal()
    try:
        last_log = db.scalars(
            select(AICallLog)
            .where(AICallLog.scene == "code_review")
            .order_by(AICallLog.id.desc())
        ).first()
        assert last_log is not None
        assert last_log.status == "error" and last_log.model == "broken-model"
    finally:
        db.close()


def test_sandbox_runner_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    ok = run_python("print('hello')\nprint('中文')")
    assert ok.exit_code == 0 and ok.timed_out is False
    assert "hello" in ok.stdout and "中文" in ok.stdout

    env_check = run_python("import os\nprint(os.environ.get('SECRET_KEY', 'none'))")
    assert "test-secret" not in env_check.stdout

    monkeypatch.setattr(settings, "sandbox_max_output_bytes", 256)
    huge = run_python("print('a' * 5000)")
    assert huge.truncated is True
    assert len(huge.stdout) < 600

    monkeypatch.setattr(settings, "sandbox_timeout_seconds", 1)
    slow = run_python("import time\ntime.sleep(3)")
    assert slow.timed_out is True
    assert slow.exit_code is None
    assert "超时" in slow.stderr

    with pytest.raises(ValueError):
        run_python("")
    with pytest.raises(ValueError):
        run_python("x = 1\n" * 5000)


def test_library_reference_solutions_and_matching() -> None:
    assert len(CATALOG) >= 10
    titles = [item.title for item in CATALOG]
    assert len(titles) == len(set(titles))
    for library_problem in CATALOG:
        assert library_problem.statement and library_problem.template_code
        assert library_problem.examples
        assert any(not case["hidden"] for case in library_problem.test_cases)
        assert any(case["hidden"] for case in library_problem.test_cases)
        status_value, passed, total, runtime_ms, results = coding_service.judge_code(
            library_problem.reference_code, list(library_problem.test_cases)
        )
        assert status_value == "passed", f"{library_problem.slug} 参考解未通过"
        assert passed == total == len(library_problem.test_cases)
        assert len(results) == total and runtime_ms >= 0

    matched = match_problems("函数基础", ["函数"], [], difficulty="easy", limit=2)
    assert matched[0][0].slug == "factorial"
    assert matched[0][2] == ["函数"]

    fallback = match_problems("冷门主题 XYZ", ["未知知识点"], [], limit=3)
    assert len(fallback) == 3
    assert all(score == 30.0 for _item, score, _kps in fallback)

    assert get_problem_by_slug("two_sum") is not None
    assert get_problem_by_slug("not-exist") is None
