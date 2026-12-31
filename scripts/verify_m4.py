"""M4 端到端冒烟验证：对运行中的本地服务验证出题、判分、错题本、复习计划与掌握度。

用法（先启动后端 8000 与前端 5173）：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/verify_m4.py
"""
from __future__ import annotations

import sys
import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
FRONTEND = "http://127.0.0.1:5173"
ALL_TYPES = {"single", "multiple", "judgment", "fill", "short_answer"}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  [OK] {message}")


def main() -> int:
    suffix = str(int(time.time()))[-6:]
    username = f"m4_{suffix}"
    client = httpx.Client(timeout=60.0)

    print("1. 健康检查")
    health = client.get(f"{API}/health").json()
    check(health.get("version") == "0.5.0", f"后端版本 0.5.0（实际 {health.get('version')}）")

    print("2. 注册、引导与生成学习路径")
    resp = client.post(
        f"{API}/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "secret123"},
    )
    check(resp.status_code == 201, "注册成功")
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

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
    check(resp.status_code == 201, "完成学习引导")
    resp = client.post(f"{API}/paths/generate", headers=headers, json={})
    check(resp.status_code in (200, 201), f"生成学习路径（{resp.status_code}）")
    path = resp.json()

    print("3. 练习中心元信息")
    meta = client.get(f"{API}/exercises/meta", headers=headers).json()
    unit = meta["current_unit"]
    check(unit is not None, f"当前学习单元：{unit['title'] if unit else None}")
    check(len(meta["units"]) == path["total_units"], "返回全部路径单元")
    kp_names = [item["name"] for item in meta["knowledge_points"]]
    check(all(kp in kp_names for kp in unit["knowledge_points"]), "知识点列表覆盖当前单元")
    check(
        meta["total_exercises"] == 0 and meta["total_attempts"] == 0 and meta["accuracy"] == 0.0,
        "初始练习统计为 0",
    )
    check(meta["wrong_count"] == 0 and meta["due_count"] == 0, "初始错题统计为 0")

    print("4. 按当前单元生成 5 题（覆盖 5 种题型、不泄露答案）")
    resp = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"unit_id": unit["id"], "count": 5, "difficulty": "mixed"},
    )
    check(resp.status_code == 201, "生成接口返回 201")
    items = resp.json()
    check(len(items) == 5, "生成 5 道题")
    check({item["type"] for item in items} == ALL_TYPES, "覆盖单选/多选/判断/填空/简答 5 种题型")
    check(all("answer" not in item and "explanation" not in item for item in items), "题目不含答案与解析")
    check(all(item["unit_id"] == unit["id"] for item in items), "题目绑定当前单元")
    check(len({item["stem"] for item in items}) == 5, "题干互不重复")
    for item in items:
        print(f"     [{item['type']}] {item['stem'][:36]}")

    print("5. 同条件再次生成：优先复用未作答旧题")
    again = client.post(
        f"{API}/exercises/generate",
        headers=headers,
        json={"unit_id": unit["id"], "count": 5, "difficulty": "mixed"},
    ).json()
    check([item["id"] for item in again] == [item["id"] for item in items], "复用同一批未作答题目")

    print("6. 全部答错：判分、错题本、薄弱知识点与申诉")
    by_type = {item["type"]: item for item in items}
    correct_answers: dict[str, str] = {}
    wrong_ids: dict[str, int] = {}
    short_result: dict = {}
    for qtype in ("single", "multiple", "judgment", "fill", "short_answer"):
        exercise = by_type[qtype]
        result = client.post(
            f"{API}/exercises/{exercise['id']}/submit",
            headers=headers,
            json={"answer": "不知道"},
        ).json()
        check(result["is_correct"] is False and result["score"] < 60.0, f"{qtype} 答错判分正确")
        check(bool(result["correct_answer"]) and bool(result["explanation"]), f"{qtype} 返回参考答案与解析")
        check(result["wrong_question"] is not None, f"{qtype} 答错进入错题本")
        check(
            result["wrong_question"]["wrong_count"] == 1
            and result["wrong_question"]["mastered"] is False
            and result["wrong_question"]["due"] is False,
            f"{qtype} 错题初始状态正确（1 次答错、未掌握、未到期）",
        )
        correct_answers[qtype] = result["correct_answer"]
        wrong_ids[qtype] = result["wrong_question"]["id"]
        if qtype == "short_answer":
            short_result = result
        if qtype == "single":
            first_mastery = result["mastery"][0]
    check(len(short_result["feedback"]["missing_points"]) >= 1, "简答题返回待补充要点")
    check(bool(short_result["feedback"]["suggestion"]), "简答题返回改进建议")
    appeal = client.post(
        f"{API}/exercises/attempts/{short_result['attempt_id']}/appeal",
        headers=headers,
        json={"reason": "我认为已经答到核心要点"},
    )
    check(
        appeal.status_code == 200
        and appeal.json()["appealed"] is True
        and "核心要点" in appeal.json()["appeal_reason"],
        "简答题评分申诉已记录",
    )

    print("7. 错题本列表、筛选与仪表盘联动")
    listed = client.get(f"{API}/wrong-questions", headers=headers).json()
    check(len(listed) == 5, "错题本包含 5 道错题")
    first_kp = unit["knowledge_points"][0]
    filtered = client.get(
        f"{API}/wrong-questions", headers=headers, params={"knowledge_point": first_kp}
    ).json()
    check(len(filtered) >= 1 and all(first_kp in item["exercise"]["knowledge_points"] for item in filtered),
          f"按知识点「{first_kp}」筛选错题")
    due = client.get(f"{API}/wrong-questions", headers=headers, params={"due_only": True}).json()
    check(due == [], "新错题次日才到期，今日待复习为空")

    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    check(dashboard["wrong_question_count"] == 5, "仪表盘未掌握错题数为 5")
    check(dashboard["due_review_count"] == 0, "仪表盘今日待复习数为 0")
    weak_names = [item["knowledge_point"] for item in dashboard["weak_knowledge_points"]]
    check(first_mastery["knowledge_point"] in weak_names, "有作答且得分低的进入薄弱知识点")
    check(
        any(event["event_type"] == "exercise_submitted" for event in dashboard["recent_events"]),
        "学习事件记录 exercise_submitted",
    )

    print("8. 错题重做答对：复习计划推进与掌握度写入")
    single = by_type["single"]
    reviews = []
    for _ in range(3):
        result = client.post(
            f"{API}/exercises/{single['id']}/submit",
            headers=headers,
            json={"answer": correct_answers["single"]},
        ).json()
        check(result["is_correct"] is True and result["score"] == 100.0, "单选答对得 100 分")
        reviews.append(result["wrong_question"]["review_count"])
    check(reviews == [1, 2, 3], f"复习次数依次递增 {reviews}")
    check(result["wrong_question"]["mastered"] is True, "连续答对 3 次标记已掌握")
    check(result["wrong_question"]["next_review_at"] is None, "已掌握错题不再安排复习")
    mastery = result["mastery"][0]
    check(mastery["exercise_score"] > 0 and mastery["score"] > 0, "练习分项写入掌握度")
    check(
        abs(mastery["score"] - (0.4 * mastery["exercise_score"] + 0.2 * mastery["task_score"])) < 0.2,
        f"掌握度按 40/40/20 加权（当前 {mastery['score']}）",
    )

    print("9. 其他题型答对：多选忽略顺序、判断/填空等价写法")
    multi_ans = correct_answers["multiple"].replace("、", ",").split(",")
    multi_letters = [item.strip().lower() for item in multi_ans if item.strip()]
    multi_input = ",".join(reversed(multi_letters))
    multi_ok = client.post(
        f"{API}/exercises/{by_type['multiple']['id']}/submit",
        headers=headers,
        json={"answer": multi_input},
    ).json()
    check(multi_ok["is_correct"] is True, "多选忽略顺序与大小写")
    judge_ok = client.post(
        f"{API}/exercises/{by_type['judgment']['id']}/submit",
        headers=headers,
        json={"answer": correct_answers["judgment"]},
    ).json()
    check(judge_ok["is_correct"] is True, "判断题按「正确/错误」判分")
    fill_ok = client.post(
        f"{API}/exercises/{by_type['fill']['id']}/submit",
        headers=headers,
        json={"answer": correct_answers["fill"].lower()},
    ).json()
    check(fill_ok["is_correct"] is True, "填空题忽略大小写判分")
    check(fill_ok["wrong_question"]["review_count"] == 1, "答对后错题进入 3 天复习间隔")

    print("10. 错题本标记掌握/恢复、移除与越权隔离")
    judgment_wrong_id = wrong_ids["judgment"]
    mastered = client.patch(
        f"{API}/wrong-questions/{judgment_wrong_id}", headers=headers, json={"mastered": True}
    ).json()
    check(mastered["mastered"] is True and mastered["next_review_at"] is None, "手动标记已掌握")
    default_list = client.get(f"{API}/wrong-questions", headers=headers).json()
    check(
        all(item["id"] != judgment_wrong_id for item in default_list)
        and all(item["id"] != wrong_ids["single"] for item in default_list),
        "默认列表隐藏已掌握错题",
    )
    all_wrong = client.get(
        f"{API}/wrong-questions", headers=headers, params={"include_mastered": True}
    ).json()
    check(any(item["id"] == judgment_wrong_id and item["mastered"] for item in all_wrong), "含已掌握筛选可见")
    restored = client.patch(
        f"{API}/wrong-questions/{judgment_wrong_id}", headers=headers, json={"mastered": False}
    ).json()
    check(restored["mastered"] is False and restored["next_review_at"] is not None, "重新加入复习计划")

    other = httpx.Client(timeout=30.0)
    other_name = f"m4o_{suffix}"
    other_token = other.post(
        f"{API}/auth/register",
        json={"username": other_name, "email": f"{other_name}@example.com", "password": "secret123"},
    ).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    check(
        other.post(
            f"{API}/exercises/{single['id']}/submit", headers=other_headers, json={"answer": "A"}
        ).status_code
        == 404,
        "越权作答返回 404",
    )
    check(
        other.patch(
            f"{API}/wrong-questions/{judgment_wrong_id}", headers=other_headers, json={"mastered": True}
        ).status_code
        == 404,
        "越权修改错题返回 404",
    )
    check(other.get(f"{API}/wrong-questions", headers=other_headers).json() == [], "错题本按用户隔离")

    fill_wrong_id = wrong_ids["fill"]
    deleted = client.delete(f"{API}/wrong-questions/{fill_wrong_id}", headers=headers)
    check(deleted.status_code == 200, "移除错题")
    remaining = client.get(f"{API}/wrong-questions", headers=headers).json()
    check(all(item["id"] != fill_wrong_id for item in remaining), "移除后错题列表不再包含")
    check(len(remaining) == 3, f"默认错题剩余 3 条（实际 {len(remaining)}）")

    print("11. 练习元信息与仪表盘最终状态")
    meta = client.get(f"{API}/exercises/meta", headers=headers).json()
    check(meta["total_exercises"] == 5 and meta["total_attempts"] == 11, "练习统计累计正确")
    check(meta["wrong_count"] == 3 and meta["due_count"] == 0, "练习中心错题统计与错题本一致")
    check(0 < meta["accuracy"] < 100, f"正确率 {meta['accuracy']}%")
    dashboard = client.get(f"{API}/progress/dashboard", headers=headers).json()
    check(dashboard["wrong_question_count"] == 3, "仪表盘错题数同步为 3")
    listed_exercises = client.get(f"{API}/exercises", headers=headers).json()
    check(len(listed_exercises) == 5, "题目列表返回 5 道题")

    print("12. 前端页面与代理")
    for path_name in ("/exercises", "/wrong-questions"):
        page = client.get(f"{FRONTEND}{path_name}")
        check(page.status_code == 200, f"前端 {path_name} 页面 200")
    for module in (
        "/src/views/ExercisesView.vue",
        "/src/views/WrongQuestionsView.vue",
        "/src/components/ExerciseCard.vue",
        "/src/api/exercises.ts",
    ):
        module_resp = client.get(f"{FRONTEND}{module}")
        check(module_resp.status_code == 200, f"Vite 模块 {module} 转换 200")
    proxy = client.get(f"{FRONTEND}/api/v1/health")
    check(proxy.status_code == 200 and proxy.json()["version"] == "0.5.0", "前端代理 /api 正常")

    print("\nM4 端到端验证全部通过")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"\n[FAILED] {exc}")
        sys.exit(1)
