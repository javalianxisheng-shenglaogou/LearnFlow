"""编程练习与代码 review 相关的请求与响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CodingDifficulty = Literal["easy", "medium", "hard"]
CodingDifficultyOption = Literal["easy", "medium", "hard", "mixed"]
SubmissionKind = Literal["run", "submit"]
SubmissionStatus = Literal["passed", "failed", "error", "timeout"]

REVIEW_DIMENSIONS: tuple[str, ...] = (
    "正确性",
    "边界条件",
    "复杂度",
    "可读性",
    "命名",
    "安全隐患",
)


class CodingExample(BaseModel):
    input: str
    output: str
    explanation: str = ""


class SampleCaseOut(BaseModel):
    index: int
    input: str
    expected_output: str


class CodingProblemOut(BaseModel):
    id: int
    unit_id: int | None = None
    title: str
    statement: str
    examples: list[CodingExample] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    template_code: str = ""
    language: str = "python"
    difficulty: str = "easy"
    knowledge_points: list[str] = Field(default_factory=list)
    source: str = "local_template"
    sample_cases: list[SampleCaseOut] = Field(default_factory=list)
    created_at: datetime


class CodingGenerateRequest(BaseModel):
    unit_id: int | None = Field(default=None, gt=0)
    knowledge_point: str | None = Field(default=None, max_length=80)
    difficulty: CodingDifficultyOption = "mixed"
    count: int = Field(default=1, ge=1, le=5)
    language: Literal["python"] = "python"
    reuse: bool = True


class CodeRunRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    stdin: str = Field(default="", max_length=10000)


class CodeRunOut(BaseModel):
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    timed_out: bool = False
    runtime_ms: int = 0
    truncated: bool = False
    status: str = "ok"


class CodeSubmitRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)


class TestCaseResultOut(BaseModel):
    index: int
    passed: bool
    status: str
    input: str = ""
    expected_output: str = ""
    actual_output: str = ""
    stderr: str = ""
    runtime_ms: int = 0
    hidden: bool = False
    message: str = ""


class CodeSubmissionOut(BaseModel):
    id: int
    problem_id: int
    kind: str = "submit"
    status: str
    passed_count: int = 0
    total_count: int = 0
    runtime_ms: int = 0
    result: dict = Field(default_factory=dict)
    code: str = ""
    language: str = "python"
    created_at: datetime


class ReviewDimensionOut(BaseModel):
    name: str
    score: float = Field(ge=0, le=100)
    comment: str = ""


class ReviewIssueOut(BaseModel):
    severity: Literal["info", "warning", "error"] = "info"
    title: str
    detail: str = ""
    suggestion: str = ""


class CodeReviewDraft(BaseModel):
    """AI review 返回的 JSON 结构（Mock 与真实模型共用）。"""

    overall_score: float = Field(ge=0, le=100)
    summary: str = ""
    dimensions: list[ReviewDimensionOut] = Field(default_factory=list)
    issues: list[ReviewIssueOut] = Field(default_factory=list)
    improved_code: str = ""


class CodeReviewOut(BaseModel):
    id: int
    submission_id: int
    overall_score: float
    summary: str
    dimensions: list[dict] = Field(default_factory=list)
    issues: list[dict] = Field(default_factory=list)
    improved_code: str = ""
    model: str = "mock-tutor"
    created_at: datetime


class CodingMasteryBrief(BaseModel):
    knowledge_point: str
    score: float
    coding_score: float
    exercise_score: float
    task_score: float


class CodeSubmitOut(BaseModel):
    submission: CodeSubmissionOut
    mastery: list[CodingMasteryBrief] = Field(default_factory=list)


class CodeSubmissionDetailOut(BaseModel):
    submission: CodeSubmissionOut
    problem_title: str = ""
    review: CodeReviewOut | None = None


class CodingMetaKnowledgePoint(BaseModel):
    name: str
    score: float = 0.0
    coding_score: float = 0.0
    weak: bool = False
    in_path: bool = True


class CodingMetaUnit(BaseModel):
    id: int
    title: str
    status: str
    stage_title: str
    knowledge_points: list[str] = Field(default_factory=list)


class CodingMetaOut(BaseModel):
    units: list[CodingMetaUnit] = Field(default_factory=list)
    current_unit: CodingMetaUnit | None = None
    knowledge_points: list[CodingMetaKnowledgePoint] = Field(default_factory=list)
    total_problems: int = 0
    total_submissions: int = 0
    passed_submissions: int = 0
    solved_problems: int = 0
    pass_rate: float = 0.0
    last_submission: CodeSubmissionOut | None = None


class SubmissionCompareRequest(BaseModel):
    base_id: int = Field(gt=0, description="对比基准提交 ID")
    target_id: int = Field(gt=0, description="对比目标提交 ID")


class CodeDiffLineOut(BaseModel):
    type: Literal["header", "add", "remove", "context"] = "context"
    text: str = ""


class CaseChangeOut(BaseModel):
    index: int
    hidden: bool = False
    base_status: str = ""
    target_status: str = ""
    base_passed: bool = False
    target_passed: bool = False
    changed: bool = False


class SubmissionCompareOut(BaseModel):
    problem_id: int
    problem_title: str = ""
    base: CodeSubmissionOut
    target: CodeSubmissionOut
    status_changed: bool = False
    passed_delta: int = 0
    runtime_delta_ms: int = 0
    resolved_cases: int = 0
    regressed_cases: int = 0
    unchanged_cases: int = 0
    added_lines: int = 0
    removed_lines: int = 0
    diff: list[CodeDiffLineOut] = Field(default_factory=list)
    cases: list[CaseChangeOut] = Field(default_factory=list)
