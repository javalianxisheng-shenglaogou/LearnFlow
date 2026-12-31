"""编程练习接口：出题、自定义运行、提交判题、AI 代码 review 与提交历史。"""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.coding import (
    CodeReviewOut,
    CodeRunOut,
    CodeRunRequest,
    CodeSubmissionDetailOut,
    CodeSubmissionOut,
    CodeSubmitOut,
    CodeSubmitRequest,
    CodingGenerateRequest,
    CodingMetaOut,
    CodingProblemOut,
    SubmissionCompareOut,
    SubmissionCompareRequest,
)
from app.services import coding_service

router = APIRouter(tags=["编程练习"])


@router.get("/coding/meta", response_model=CodingMetaOut, summary="编程练习元信息")
def get_coding_meta(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodingMetaOut:
    return coding_service.get_meta(db, current_user)


@router.post(
    "/coding/problems/generate",
    response_model=list[CodingProblemOut],
    status_code=status.HTTP_201_CREATED,
    summary="按学习单元或知识点生成编程题（默认复用未通过的旧题）",
)
def generate_coding_problems(
    payload: CodingGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodingProblemOut]:
    return coding_service.generate_problems(db, current_user, payload)


@router.get("/coding/problems", response_model=list[CodingProblemOut], summary="编程题列表")
def list_coding_problems(
    unit_id: int | None = Query(default=None, description="按学习单元筛选"),
    knowledge_point: str | None = Query(default=None, description="按知识点筛选"),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodingProblemOut]:
    return coding_service.list_problems(
        db, current_user, unit_id=unit_id, knowledge_point=knowledge_point, limit=limit
    )


@router.get("/coding/problems/{problem_id}", response_model=CodingProblemOut, summary="编程题详情")
def get_coding_problem(
    problem_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodingProblemOut:
    return coding_service.get_problem(db, current_user, problem_id)


@router.post(
    "/coding/problems/{problem_id}/run",
    response_model=CodeRunOut,
    summary="自定义运行（不计分）",
)
def run_coding_problem(
    problem_id: int,
    payload: CodeRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeRunOut:
    return coding_service.run_code(db, current_user, problem_id, payload.code, payload.stdin)


@router.post(
    "/coding/problems/{problem_id}/submit",
    response_model=CodeSubmitOut,
    summary="提交判题（逐测试用例在本地受限子进程中运行）",
)
def submit_coding_problem(
    problem_id: int,
    payload: CodeSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeSubmitOut:
    return coding_service.submit_code(db, current_user, problem_id, payload.code)


@router.get("/coding/submissions", response_model=list[CodeSubmissionOut], summary="提交历史")
def list_coding_submissions(
    problem_id: int | None = Query(default=None, description="按编程题筛选"),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodeSubmissionOut]:
    return coding_service.list_submissions(db, current_user, problem_id=problem_id, limit=limit)


@router.post(
    "/coding/submissions/compare",
    response_model=SubmissionCompareOut,
    summary="对比同一道题的两次判题提交（指标、用例与代码差异）",
)
def compare_coding_submissions(
    payload: SubmissionCompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubmissionCompareOut:
    return coding_service.compare_submissions(
        db, current_user, payload.base_id, payload.target_id
    )


@router.get(
    "/coding/submissions/{submission_id}",
    response_model=CodeSubmissionDetailOut,
    summary="提交详情（含 AI review 报告）",
)
def get_coding_submission(
    submission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeSubmissionDetailOut:
    return coding_service.get_submission(db, current_user, submission_id)


@router.post(
    "/coding/submissions/{submission_id}/review",
    response_model=CodeReviewOut,
    summary="请求 AI 代码 review（先给测试结果，再给多维度建议）",
)
def review_coding_submission(
    submission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeReviewOut:
    return coding_service.review_submission(db, current_user, submission_id)
