"""编程练习业务逻辑：出题与复用、受限子进程运行与判题、AI 代码 review、提交历史与掌握度写入。"""
from __future__ import annotations

import difflib
import re
import time

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import (
    AIError,
    ChatRequest,
    build_review_messages,
    estimate_tokens,
    get_ai_provider,
)
from app.ai.review_rules import build_review_payload
from app.core.config import settings
from app.models.entities import (
    AICallLog,
    CodeReview,
    CodeSubmission,
    CodingProblem,
    KnowledgeMastery,
    LearningGoal,
    LearningPath,
    PathUnit,
    User,
)
from app.sandbox.runner import run_python
from app.schemas.coding import (
    REVIEW_DIMENSIONS,
    CodeReviewDraft,
    CodeReviewOut,
    CodeRunOut,
    CodeSubmissionDetailOut,
    CodeSubmissionOut,
    CodeSubmitOut,
    CodingExample,
    CodingGenerateRequest,
    CodingMasteryBrief,
    CodingMetaKnowledgePoint,
    CodingMetaOut,
    CodingMetaUnit,
    CodingProblemOut,
    CodeDiffLineOut,
    CaseChangeOut,
    SampleCaseOut,
    SubmissionCompareOut,
)
from app.services.coding_library import match_problems
from app.services.path_service import recompute_mastery, record_event, utcnow

STDERR_PREVIEW_CHARS = 500
DEFAULT_FALLBACK_KPS = ("Python 基础",)


# ---------------------------------------------------------------------------
# 查询辅助
# ---------------------------------------------------------------------------


def _get_owned_problem(db: Session, user_id: int, problem_id: int) -> CodingProblem:
    problem = db.get(CodingProblem, problem_id)
    if problem is None or problem.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="编程题不存在")
    return problem


def _get_owned_submission(db: Session, user_id: int, submission_id: int) -> CodeSubmission:
    submission = db.get(CodeSubmission, submission_id)
    if submission is None or submission.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="提交记录不存在")
    return submission


def _get_owned_unit(db: Session, user_id: int, unit_id: int) -> PathUnit:
    unit = db.scalar(
        select(PathUnit)
        .join(LearningPath, PathUnit.path_id == LearningPath.id)
        .where(PathUnit.id == unit_id, LearningPath.user_id == user_id)
    )
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="学习单元不存在")
    return unit


def _active_path(db: Session, user_id: int) -> LearningPath | None:
    active_goal = db.scalar(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.status == "active")
        .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
        .limit(1)
    )
    path: LearningPath | None = None
    if active_goal is not None:
        path = db.scalar(
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.goal_id == active_goal.id,
                LearningPath.status == "active",
            )
            .order_by(LearningPath.version.desc(), LearningPath.id.desc())
            .limit(1)
        )
    if path is None:
        path = db.scalar(
            select(LearningPath)
            .where(LearningPath.user_id == user_id, LearningPath.status == "active")
            .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
            .limit(1)
        )
    return path


def _ordered_units(db: Session, user_id: int) -> list[tuple[PathUnit, str]]:
    path = _active_path(db, user_id)
    if path is None:
        return []
    ordered: list[tuple[PathUnit, str]] = []
    for stage in sorted(path.stages, key=lambda item: (item.order_no, item.id or 0)):
        for unit in sorted(stage.units, key=lambda item: (item.order_no, item.id or 0)):
            ordered.append((unit, stage.title))
    return ordered


def _current_unit(units: list[tuple[PathUnit, str]]) -> PathUnit | None:
    for unit, _ in units:
        if unit.status == "in_progress":
            return unit
    for unit, _ in units:
        if unit.status == "not_started":
            return unit
    return units[0][0] if units else None


def _unit_kps(unit: PathUnit) -> list[str]:
    kps = [str(kp).strip() for kp in (unit.knowledge_points or []) if str(kp).strip()]
    return kps or [unit.title]


# ---------------------------------------------------------------------------
# 序列化
# ---------------------------------------------------------------------------


def _problem_out(problem: CodingProblem) -> CodingProblemOut:
    sample_cases = [
        SampleCaseOut(
            index=index,
            input=str(case.get("input", "")),
            expected_output=str(case.get("expected_output", "")),
        )
        for index, case in enumerate(problem.test_cases or [])
        if not case.get("hidden")
    ]
    return CodingProblemOut(
        id=problem.id,
        unit_id=problem.unit_id,
        title=problem.title,
        statement=problem.statement,
        examples=[CodingExample(**item) for item in (problem.examples or [])],
        constraints=[str(item) for item in (problem.constraints or [])],
        template_code=problem.template_code,
        language=problem.language,
        difficulty=problem.difficulty,
        knowledge_points=[str(kp) for kp in (problem.knowledge_points or [])],
        source=problem.source,
        sample_cases=sample_cases,
        created_at=problem.created_at,
    )


def _submission_out(submission: CodeSubmission) -> CodeSubmissionOut:
    return CodeSubmissionOut(
        id=submission.id,
        problem_id=submission.problem_id,
        kind=submission.kind,
        status=submission.status,
        passed_count=submission.passed_count,
        total_count=submission.total_count,
        runtime_ms=submission.runtime_ms,
        result=submission.result or {},
        code=submission.code,
        language=submission.language,
        created_at=submission.created_at,
    )


def _review_out(review: CodeReview) -> CodeReviewOut:
    return CodeReviewOut(
        id=review.id,
        submission_id=review.submission_id,
        overall_score=review.overall_score,
        summary=review.summary,
        dimensions=list(review.dimensions or []),
        issues=list(review.issues or []),
        improved_code=review.improved_code,
        model=review.model,
        created_at=review.created_at,
    )


# ---------------------------------------------------------------------------
# 出题
# ---------------------------------------------------------------------------


def _passed_problem_ids(db: Session, user_id: int) -> set[int]:
    rows = db.scalars(
        select(CodeSubmission.problem_id).where(
            CodeSubmission.user_id == user_id,
            CodeSubmission.kind == "submit",
            CodeSubmission.status == "passed",
        )
    ).all()
    return {int(pid) for pid in rows}


def generate_problems(
    db: Session, user: User, payload: CodingGenerateRequest
) -> list[CodingProblemOut]:
    """按单元或知识点出题：默认优先复用未通过的旧题，新题来自本地题库匹配。"""
    unit: PathUnit | None = None
    objectives: list[str] = []
    if payload.unit_id is not None:
        unit = _get_owned_unit(db, user.id, payload.unit_id)
        kps = _unit_kps(unit)
        unit_title = unit.title
        objectives = [str(item) for item in (unit.objectives or [])]
    elif payload.knowledge_point and payload.knowledge_point.strip():
        kp = payload.knowledge_point.strip()
        kps = [kp]
        unit_title = kp
    else:
        units = _ordered_units(db, user.id)
        current = _current_unit(units)
        if current is not None:
            kps = _unit_kps(current)
            unit_title = current.title
            objectives = [str(item) for item in (current.objectives or [])]
        else:
            kps = list(DEFAULT_FALLBACK_KPS)
            unit_title = "Python 基础"

    started = time.perf_counter()
    existing = db.scalars(
        select(CodingProblem)
        .where(CodingProblem.user_id == user.id)
        .order_by(CodingProblem.id.desc())
    ).all()
    passed_ids = _passed_problem_ids(db, user.id)

    selected: list[CodingProblem] = []
    if payload.reuse:
        for problem in existing:
            if len(selected) >= payload.count:
                break
            if problem.id in passed_ids:
                continue
            if unit is not None and problem.unit_id == unit.id:
                selected.append(problem)
                continue
            if set(kps) & set(problem.knowledge_points or []):
                selected.append(problem)

    remaining = payload.count - len(selected)
    created: list[CodingProblem] = []
    if remaining > 0:
        matches = match_problems(
            unit_title,
            kps,
            objectives,
            difficulty=payload.difficulty,
            limit=remaining + 2,
        )
        existing_titles = {problem.title for problem in existing}
        for library_problem, _score, _matched in matches:
            if len(created) >= remaining:
                break
            title = library_problem.title
            if title in existing_titles:
                variant = 2
                while f"{library_problem.title}（变体 {variant}）" in existing_titles:
                    variant += 1
                title = f"{library_problem.title}（变体 {variant}）"
            existing_titles.add(title)
            problem = CodingProblem(
                user_id=user.id,
                unit_id=unit.id if unit is not None else None,
                title=title,
                statement=library_problem.statement,
                examples=[dict(item) for item in library_problem.examples],
                constraints=list(library_problem.constraints),
                test_cases=[dict(item) for item in library_problem.test_cases],
                template_code=library_problem.template_code,
                language=payload.language,
                difficulty=library_problem.difficulty,
                knowledge_points=list(kps),
                source="local_template",
            )
            db.add(problem)
            created.append(problem)
        db.flush()

    selected.extend(created)
    latency_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        AICallLog(
            user_id=user.id,
            scene="coding_generate",
            model="mock-generator",
            prompt_tokens=0,
            completion_tokens=sum(estimate_tokens(problem.statement) for problem in created),
            latency_ms=latency_ms,
            status="ok",
        )
    )
    db.commit()
    for problem in selected:
        db.refresh(problem)
    return [_problem_out(problem) for problem in selected]


def list_problems(
    db: Session,
    user: User,
    *,
    unit_id: int | None = None,
    knowledge_point: str | None = None,
    limit: int = 50,
) -> list[CodingProblemOut]:
    rows = db.scalars(
        select(CodingProblem)
        .where(CodingProblem.user_id == user.id)
        .order_by(CodingProblem.id.desc())
    ).all()
    result: list[CodingProblem] = []
    for problem in rows:
        if unit_id is not None and problem.unit_id != unit_id:
            continue
        if knowledge_point and knowledge_point not in (problem.knowledge_points or []):
            continue
        result.append(problem)
        if len(result) >= limit:
            break
    return [_problem_out(problem) for problem in result]


def get_problem(db: Session, user: User, problem_id: int) -> CodingProblemOut:
    return _problem_out(_get_owned_problem(db, user.id, problem_id))


# ---------------------------------------------------------------------------
# 运行与判题
# ---------------------------------------------------------------------------


def _normalize_output(text: str) -> str:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _truncate(text: str, limit: int = STDERR_PREVIEW_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}…（已截断）"


def _case_status(timed_out: bool, exit_code: int | None, passed: bool) -> str:
    if timed_out:
        return "timeout"
    if exit_code != 0:
        return "error"
    return "passed" if passed else "failed"


def judge_code(code: str, test_cases: list[dict]) -> tuple[str, int, int, int, list[dict]]:
    """逐个测试用例在受限子进程中运行代码并判题，返回 (状态, 通过数, 总数, 耗时, 用例结果)。"""
    results: list[dict] = []
    passed_count = 0
    total_runtime = 0
    cases = list(test_cases or [])
    for index, case in enumerate(cases):
        hidden = bool(case.get("hidden"))
        stdin_data = str(case.get("input", ""))
        expected = str(case.get("expected_output", ""))
        run = run_python(code, stdin_data)
        total_runtime += run.runtime_ms
        matched = (
            not run.timed_out
            and run.exit_code == 0
            and _normalize_output(run.stdout) == _normalize_output(expected)
        )
        case_status = _case_status(run.timed_out, run.exit_code, matched)
        if matched:
            passed_count += 1
        if hidden:
            item = {
                "index": index,
                "passed": matched,
                "status": case_status,
                "input": "",
                "expected_output": "",
                "actual_output": "",
                "stderr": "",
                "runtime_ms": run.runtime_ms,
                "hidden": True,
                "message": "隐藏用例：已通过" if matched else f"隐藏用例：未通过（{case_status}）",
            }
        else:
            message = ""
            if case_status == "timeout":
                message = "执行超时"
            elif case_status == "error":
                message = "运行出错，请查看错误输出"
            elif case_status == "failed":
                message = "输出与预期不一致"
            item = {
                "index": index,
                "passed": matched,
                "status": case_status,
                "input": stdin_data,
                "expected_output": expected,
                "actual_output": _truncate(run.stdout),
                "stderr": _truncate(run.stderr),
                "runtime_ms": run.runtime_ms,
                "hidden": False,
                "message": message,
            }
        results.append(item)

    total = len(cases)
    if total == 0:
        overall = "error"
    elif passed_count == total:
        overall = "passed"
    elif any(item["status"] == "timeout" for item in results):
        overall = "timeout"
    elif (
        passed_count == 0
        and any(item["status"] == "error" for item in results)
        and not any(item["status"] == "failed" for item in results)
    ):
        overall = "error"
    else:
        overall = "failed"
    return overall, passed_count, total, total_runtime, results


def run_code(db: Session, user: User, problem_id: int, code: str, stdin_data: str) -> CodeRunOut:
    """自定义运行：不计分、不写提交记录，仅返回输出与耗时。"""
    problem = _get_owned_problem(db, user.id, problem_id)
    sample_input = stdin_data
    if not sample_input:
        for case in problem.test_cases or []:
            if not case.get("hidden"):
                sample_input = str(case.get("input", ""))
                break
    run = run_python(code, sample_input)
    if run.timed_out:
        run_status = "timeout"
    elif run.exit_code != 0:
        run_status = "error"
    else:
        run_status = "ok"
    return CodeRunOut(
        stdout=run.stdout,
        stderr=run.stderr,
        exit_code=run.exit_code,
        timed_out=run.timed_out,
        runtime_ms=run.runtime_ms,
        truncated=run.truncated,
        status=run_status,
    )


def submit_code(db: Session, user: User, problem_id: int, code: str) -> CodeSubmitOut:
    """提交判题：逐用例运行，保存提交记录、学习事件并重算掌握度（编程分项）。"""
    problem = _get_owned_problem(db, user.id, problem_id)
    started = time.perf_counter()
    overall, passed_count, total_count, _runtime, results = judge_code(
        code, list(problem.test_cases or [])
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    submission = CodeSubmission(
        problem_id=problem.id,
        user_id=user.id,
        code=code,
        language=problem.language,
        kind="submit",
        status=overall,
        passed_count=passed_count,
        total_count=total_count,
        runtime_ms=elapsed_ms,
        result={"cases": results},
    )
    db.add(submission)
    db.flush()

    score = round(passed_count / total_count * 100, 1) if total_count else 0.0
    knowledge_points = [str(kp) for kp in (problem.knowledge_points or [])]
    record_event(
        db,
        user.id,
        "coding_submitted",
        {
            "problem_id": problem.id,
            "title": problem.title,
            "status": overall,
            "passed_count": passed_count,
            "total_count": total_count,
            "score": score,
            "knowledge_points": knowledge_points,
        },
    )
    recompute_mastery(db, user.id)
    db.commit()
    db.refresh(submission)

    mastery_rows = db.scalars(
        select(KnowledgeMastery).where(
            KnowledgeMastery.user_id == user.id,
            KnowledgeMastery.knowledge_point.in_(knowledge_points),
        )
    ).all()
    mastery = [
        CodingMasteryBrief(
            knowledge_point=row.knowledge_point,
            score=row.score,
            coding_score=row.coding_score,
            exercise_score=row.exercise_score,
            task_score=row.task_score,
        )
        for row in mastery_rows
    ]
    return CodeSubmitOut(submission=_submission_out(submission), mastery=mastery)


# ---------------------------------------------------------------------------
# 代码 review
# ---------------------------------------------------------------------------


def _parse_review_draft(text: str) -> CodeReviewDraft:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return CodeReviewDraft.model_validate_json(cleaned)


def _normalize_dimensions(draft: CodeReviewDraft) -> list[dict]:
    by_name = {item.name: item for item in draft.dimensions}
    dimensions: list[dict] = []
    for name in REVIEW_DIMENSIONS:
        item = by_name.get(name)
        if item is None:
            dimensions.append(
                {"name": name, "score": round(draft.overall_score, 1), "comment": "模型未单独评分"}
            )
        else:
            dimensions.append(
                {"name": name, "score": round(float(item.score), 1), "comment": item.comment}
            )
    return dimensions


def review_submission(db: Session, user: User, submission_id: int) -> CodeReviewOut:
    """调用 AI 生成代码 review 报告；模型失败时降级为本地规则评审并记录 error 日志。"""
    submission = _get_owned_submission(db, user.id, submission_id)
    if submission.kind != "submit":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="自定义运行记录不支持代码 review"
        )
    problem = db.get(CodingProblem, submission.problem_id)
    problem_title = problem.title if problem is not None else ""
    statement = problem.statement if problem is not None else ""

    messages = build_review_messages(
        problem_title=problem_title,
        statement=statement,
        language=submission.language,
        code=submission.code,
        status=submission.status,
        passed_count=submission.passed_count,
        total_count=submission.total_count,
    )
    context = {
        "code": submission.code,
        "language": submission.language,
        "problem_title": problem_title,
        "status": submission.status,
        "passed_count": submission.passed_count,
        "total_count": submission.total_count,
    }
    prompt_text = "\n".join(message.content for message in messages)
    provider = get_ai_provider()
    started = time.perf_counter()
    log_status = "ok"
    fallback_reason = ""
    payload: dict
    try:
        text = provider.complete(
            ChatRequest(
                messages=messages,
                scene="code_review",
                answer_mode="direct",
                stream=False,
                context=context,
            )
        )
        draft = _parse_review_draft(text)
        payload = {
            "overall_score": round(float(draft.overall_score), 1),
            "summary": draft.summary,
            "dimensions": _normalize_dimensions(draft),
            "issues": [issue.model_dump() for issue in draft.issues],
            "improved_code": draft.improved_code or submission.code,
        }
    except (AIError, ValidationError, ValueError) as exc:
        fallback_reason = str(exc)
        log_status = "error"
        payload = build_review_payload(
            submission.code,
            language=submission.language,
            problem_title=problem_title,
            status=submission.status,
            passed_count=submission.passed_count,
            total_count=submission.total_count,
        )
        payload["summary"] = (
            f"{payload['summary']}（AI 评审暂不可用，已使用本地规则评审：{fallback_reason}）"
        )
    except Exception as exc:  # noqa: BLE001 Provider 异常统一降级为本地规则评审
        fallback_reason = str(exc)
        log_status = "error"
        payload = build_review_payload(
            submission.code,
            language=submission.language,
            problem_title=problem_title,
            status=submission.status,
            passed_count=submission.passed_count,
            total_count=submission.total_count,
        )
        payload["summary"] = (
            f"{payload['summary']}（AI 评审暂不可用，已使用本地规则评审：{fallback_reason}）"
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    model_name = provider.model or settings.ai_model or "mock-tutor"
    db.add(
        AICallLog(
            user_id=user.id,
            scene="code_review",
            model=model_name,
            prompt_tokens=estimate_tokens(prompt_text),
            completion_tokens=estimate_tokens(str(payload.get("summary", ""))),
            latency_ms=latency_ms,
            status=log_status,
        )
    )

    review = db.scalar(select(CodeReview).where(CodeReview.submission_id == submission.id))
    if review is None:
        review = CodeReview(
            submission_id=submission.id,
            user_id=user.id,
            overall_score=float(payload["overall_score"]),
            summary=str(payload["summary"]),
            dimensions=list(payload["dimensions"]),
            issues=list(payload["issues"]),
            improved_code=str(payload.get("improved_code") or submission.code),
            model=model_name,
        )
        db.add(review)
    else:
        review.overall_score = float(payload["overall_score"])
        review.summary = str(payload["summary"])
        review.dimensions = list(payload["dimensions"])
        review.issues = list(payload["issues"])
        review.improved_code = str(payload.get("improved_code") or submission.code)
        review.model = model_name
        review.created_at = utcnow()
    db.commit()
    db.refresh(review)
    return _review_out(review)


# ---------------------------------------------------------------------------
# 提交历史与元信息
# ---------------------------------------------------------------------------


def list_submissions(
    db: Session, user: User, *, problem_id: int | None = None, limit: int = 20
) -> list[CodeSubmissionOut]:
    statement = (
        select(CodeSubmission)
        .where(CodeSubmission.user_id == user.id, CodeSubmission.kind == "submit")
        .order_by(CodeSubmission.id.desc())
    )
    if problem_id is not None:
        statement = statement.where(CodeSubmission.problem_id == problem_id)
    rows = db.scalars(statement.limit(limit)).all()
    return [_submission_out(row) for row in rows]


def get_submission(db: Session, user: User, submission_id: int) -> CodeSubmissionDetailOut:
    submission = _get_owned_submission(db, user.id, submission_id)
    problem = db.get(CodingProblem, submission.problem_id)
    review = db.scalar(select(CodeReview).where(CodeReview.submission_id == submission.id))
    return CodeSubmissionDetailOut(
        submission=_submission_out(submission),
        problem_title=problem.title if problem is not None else "",
        review=_review_out(review) if review is not None else None,
    )


def compare_submissions(
    db: Session, user: User, base_id: int, target_id: int
) -> SubmissionCompareOut:
    """对比同一道编程题的两次判题提交：指标变化、逐用例变化与代码差异。"""
    if base_id == target_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="请选择两次不同的提交进行对比"
        )
    base = _get_owned_submission(db, user.id, base_id)
    target = _get_owned_submission(db, user.id, target_id)
    if base.kind != "submit" or target.kind != "submit":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="仅判题提交支持对比"
        )
    if base.problem_id != target.problem_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="只能对比同一道编程题的提交"
        )
    problem = db.get(CodingProblem, base.problem_id)

    raw_diff = list(
        difflib.unified_diff(
            base.code.splitlines(),
            target.code.splitlines(),
            fromfile=f"提交 #{base.id}",
            tofile=f"提交 #{target.id}",
            lineterm="",
            n=2,
        )
    )
    diff: list[CodeDiffLineOut] = []
    added = 0
    removed = 0
    for line in raw_diff:
        if line.startswith("+++") or line.startswith("---") or line.startswith("@@"):
            diff.append(CodeDiffLineOut(type="header", text=line))
        elif line.startswith("+"):
            added += 1
            diff.append(CodeDiffLineOut(type="add", text=line))
        elif line.startswith("-"):
            removed += 1
            diff.append(CodeDiffLineOut(type="remove", text=line))
        else:
            diff.append(CodeDiffLineOut(type="context", text=line))

    def _case_map(submission: CodeSubmission) -> dict[int, dict]:
        cases = (submission.result or {}).get("cases") or []
        mapping: dict[int, dict] = {}
        for position, case in enumerate(cases):
            try:
                index = int(case.get("index", position))
            except (TypeError, ValueError):
                index = position
            mapping[index] = case
        return mapping

    base_cases = _case_map(base)
    target_cases = _case_map(target)
    indexes = sorted(set(base_cases) | set(target_cases))
    case_changes: list[CaseChangeOut] = []
    resolved = 0
    regressed = 0
    unchanged = 0
    for index in indexes:
        base_case = base_cases.get(index, {})
        target_case = target_cases.get(index, {})
        base_passed = bool(base_case.get("passed"))
        target_passed = bool(target_case.get("passed"))
        if not base_passed and target_passed:
            resolved += 1
        elif base_passed and not target_passed:
            regressed += 1
        else:
            unchanged += 1
        base_status = str(base_case.get("status", ""))
        target_status = str(target_case.get("status", ""))
        case_changes.append(
            CaseChangeOut(
                index=index,
                hidden=bool(base_case.get("hidden") or target_case.get("hidden")),
                base_status=base_status,
                target_status=target_status,
                base_passed=base_passed,
                target_passed=target_passed,
                changed=(base_status != target_status) or (base_passed != target_passed),
            )
        )

    return SubmissionCompareOut(
        problem_id=base.problem_id,
        problem_title=problem.title if problem is not None else "",
        base=_submission_out(base),
        target=_submission_out(target),
        status_changed=base.status != target.status,
        passed_delta=int(target.passed_count or 0) - int(base.passed_count or 0),
        runtime_delta_ms=int(target.runtime_ms or 0) - int(base.runtime_ms or 0),
        resolved_cases=resolved,
        regressed_cases=regressed,
        unchanged_cases=unchanged,
        added_lines=added,
        removed_lines=removed,
        diff=diff,
        cases=case_changes,
    )


def get_meta(db: Session, user: User) -> CodingMetaOut:
    """编程练习页元信息：可选单元、当前单元、知识点掌握度与提交统计。"""
    ordered = _ordered_units(db, user.id)
    units = [
        CodingMetaUnit(
            id=unit.id,
            title=unit.title,
            status=unit.status,
            stage_title=stage_title,
            knowledge_points=[str(kp) for kp in (unit.knowledge_points or [])],
        )
        for unit, stage_title in ordered
    ]
    current = _current_unit(ordered)
    current_out = next((item for item in units if current is not None and item.id == current.id), None)

    path_kps = {str(kp) for unit, _ in ordered for kp in (unit.knowledge_points or [])}
    mastery_rows = db.scalars(
        select(KnowledgeMastery)
        .where(KnowledgeMastery.user_id == user.id)
        .order_by(KnowledgeMastery.score.asc(), KnowledgeMastery.id.asc())
    ).all()
    knowledge_points = [
        CodingMetaKnowledgePoint(
            name=row.knowledge_point,
            score=row.score,
            coding_score=row.coding_score,
            weak=row.score < 60
            and (row.coding_score > 0 or row.exercise_score > 0 or row.task_score > 0),
            in_path=row.knowledge_point in path_kps,
        )
        for row in mastery_rows
    ]

    total_problems = db.scalar(
        select(func.count(CodingProblem.id)).where(CodingProblem.user_id == user.id)
    ) or 0
    submit_filters = (CodeSubmission.user_id == user.id, CodeSubmission.kind == "submit")
    total_submissions = db.scalar(
        select(func.count(CodeSubmission.id)).where(*submit_filters)
    ) or 0
    passed_submissions = db.scalar(
        select(func.count(CodeSubmission.id)).where(
            *submit_filters, CodeSubmission.status == "passed"
        )
    ) or 0
    solved_problems = db.scalar(
        select(func.count(func.distinct(CodeSubmission.problem_id))).where(
            *submit_filters, CodeSubmission.status == "passed"
        )
    ) or 0
    last_submission = db.scalar(
        select(CodeSubmission)
        .where(*submit_filters)
        .order_by(CodeSubmission.id.desc())
        .limit(1)
    )
    pass_rate = round(passed_submissions / total_submissions * 100, 1) if total_submissions else 0.0
    return CodingMetaOut(
        units=units,
        current_unit=current_out,
        knowledge_points=knowledge_points,
        total_problems=int(total_problems),
        total_submissions=int(total_submissions),
        passed_submissions=int(passed_submissions),
        solved_problems=int(solved_problems),
        pass_rate=pass_rate,
        last_submission=_submission_out(last_submission) if last_submission is not None else None,
    )
