"""核心业务实体：用户、学习档案、学习目标、学习路径、学习事件与知识点掌握度。"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    profile: Mapped["UserProfile"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    goals: Mapped[list["LearningGoal"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    paths: Mapped[list["LearningPath"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    events: Mapped[list["LearningEvent"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    mastery: Mapped[list["KnowledgeMastery"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    exercises: Mapped[list["Exercise"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    exercise_attempts: Mapped[list["ExerciseAttempt"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    wrong_questions: Mapped[list["WrongQuestion"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    resource_recommendations: Mapped[list["ResourceRecommendation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    coding_problems: Mapped[list["CodingProblem"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    code_submissions: Mapped[list["CodeSubmission"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    code_reviews: Mapped[list["CodeReview"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    learning_reports: Mapped[list["LearningReport"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    study_timers: Mapped[list["StudyTimer"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    resource_favorites: Mapped[list["ResourceFavorite"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    study_notes: Mapped[list["StudyNote"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserProfile(Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    display_name: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    avatar: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    level: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    interests: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    weekly_hours: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    learning_style: Mapped[str] = mapped_column(String(20), default="mixed", nullable=False)
    answer_mode: Mapped[str] = mapped_column(String(20), default="guided", nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="profile")


class LearningGoal(Base):
    __tablename__ = "learning_goals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="goals")
    paths: Mapped[list["LearningPath"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan"
    )


class LearningPath(Base):
    """学习路径（按版本管理，重新规划会生成新版本并归档旧版本）。"""

    __tablename__ = "learning_paths"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("learning_goals.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="local_template", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="paths")
    goal: Mapped[LearningGoal] = relationship(back_populates="paths")
    stages: Mapped[list["PathStage"]] = relationship(
        back_populates="path",
        cascade="all, delete-orphan",
        order_by="PathStage.order_no",
    )


class PathStage(Base):
    """学习路径中的阶段。"""

    __tablename__ = "path_stages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    path_id: Mapped[int] = mapped_column(
        ForeignKey("learning_paths.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    path: Mapped[LearningPath] = relationship(back_populates="stages")
    units: Mapped[list["PathUnit"]] = relationship(
        back_populates="stage",
        cascade="all, delete-orphan",
        order_by="PathUnit.order_no",
    )


class PathUnit(Base):
    """学习路径中的学习单元（最小可执行任务）。"""

    __tablename__ = "path_units"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    path_id: Mapped[int] = mapped_column(
        ForeignKey("learning_paths.id", ondelete="CASCADE"), index=True, nullable=False
    )
    stage_id: Mapped[int] = mapped_column(
        ForeignKey("path_stages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    objectives: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    knowledge_points: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="not_started", index=True, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    stage: Mapped[PathStage] = relationship(back_populates="units")


class LearningEvent(Base):
    """学习行为事件（路径生成、单元状态流转、学习时长等）。"""

    __tablename__ = "learning_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )

    user: Mapped[User] = relationship(back_populates="events")


class KnowledgeMastery(Base):
    """知识点掌握度：练习 40% + 编程 40% + 任务 20%。"""

    __tablename__ = "knowledge_mastery"
    __table_args__ = (UniqueConstraint("user_id", "knowledge_point", name="uq_mastery_user_kp"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    knowledge_point: Mapped[str] = mapped_column(String(100), nullable=False)
    exercise_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    coding_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    task_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="mastery")


class Conversation(Base):
    """答疑会话。"""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), default="新对话", nullable=False)
    context_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("path_units.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.id",
    )


class Message(Base):
    """会话消息（用户问题 / AI 回答，回答附引用与用量信息）。"""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    citations: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    token_usage: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    suggestions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class SearchCache(Base):
    """联网搜索缓存（相同 query 在 TTL 内复用）。"""

    __tablename__ = "search_cache"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    query_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AICallLog(Base):
    """AI 调用日志（模型、token、耗时、状态）。"""

    __tablename__ = "ai_call_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    scene: Mapped[str] = mapped_column(String(40), default="chat", nullable=False)
    model: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ok", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Exercise(Base):
    """练习题：单选、多选、判断、填空、简答（编程题由后续模块承载）。"""

    __tablename__ = "exercises"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("path_units.id", ondelete="SET NULL"), index=True, nullable=True
    )
    type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    stem: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    answer_aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    rubric: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    knowledge_points: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(10), default="medium", index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="local_template", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="exercises")
    attempts: Mapped[list["ExerciseAttempt"]] = relationship(
        back_populates="exercise", cascade="all, delete-orphan", order_by="ExerciseAttempt.id"
    )
    wrong_questions: Mapped[list["WrongQuestion"]] = relationship(
        back_populates="exercise", cascade="all, delete-orphan"
    )


class ExerciseAttempt(Base):
    """作答记录：客观题规则判分，简答题按评分要点（rubric）打分。"""

    __tablename__ = "exercise_attempts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    feedback: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    graded_by: Mapped[str] = mapped_column(String(30), default="rule", nullable=False)
    appealed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    appeal_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )

    exercise: Mapped[Exercise] = relationship(back_populates="attempts")
    user: Mapped[User] = relationship(back_populates="exercise_attempts")


class WrongQuestion(Base):
    """错题本：自动收录错题，支持重做、移除与简化 SM-2 间隔复习。"""

    __tablename__ = "wrong_questions"
    __table_args__ = (
        UniqueConstraint("user_id", "exercise_id", name="uq_wrong_user_exercise"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True, nullable=False
    )
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wrong_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    next_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_wrong_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="wrong_questions")
    exercise: Mapped[Exercise] = relationship(back_populates="wrong_questions")


class Resource(Base):
    """学习资源元数据：内置精选、联网搜索结果与 AI 生成的知识讲解。"""

    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    recommendations: Mapped[list["ResourceRecommendation"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )
    favorites: Mapped[list["ResourceFavorite"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )


class ResourceRecommendation(Base):
    """按学习单元生成的资源推荐记录与用户反馈。"""

    __tablename__ = "resource_recommendations"
    __table_args__ = (
        UniqueConstraint("user_id", "unit_id", "resource_id", name="uq_rec_user_unit_resource"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    unit_id: Mapped[int] = mapped_column(
        ForeignKey("path_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    feedback: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="resource_recommendations")
    resource: Mapped[Resource] = relationship(back_populates="recommendations")


class CodingProblem(Base):
    """编程练习题：题面、示例、约束、测试用例与初始模板（首版仅 Python）。"""

    __tablename__ = "coding_problems"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("path_units.id", ondelete="SET NULL"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    examples: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    constraints: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    test_cases: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    template_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="python", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(10), default="easy", index=True, nullable=False)
    knowledge_points: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="local_template", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="coding_problems")
    submissions: Mapped[list["CodeSubmission"]] = relationship(
        back_populates="problem", cascade="all, delete-orphan", order_by="CodeSubmission.id"
    )


class CodeSubmission(Base):
    """代码提交记录：kind=run 为自定义运行（不计分），kind=submit 为判题提交。"""

    __tablename__ = "code_submissions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    problem_id: Mapped[int] = mapped_column(
        ForeignKey("coding_problems.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="python", nullable=False)
    kind: Mapped[str] = mapped_column(String(10), default="submit", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="failed", index=True, nullable=False)
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runtime_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )

    problem: Mapped[CodingProblem] = relationship(back_populates="submissions")
    user: Mapped[User] = relationship(back_populates="code_submissions")
    review: Mapped["CodeReview | None"] = relationship(
        back_populates="submission", uselist=False, cascade="all, delete-orphan"
    )


class CodeReview(Base):
    """AI 代码 review 报告：先给测试结果，再从多维度给出评分与修改建议。"""

    __tablename__ = "code_reviews"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("code_submissions.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    overall_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dimensions: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    issues: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    improved_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(60), default="mock-tutor", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    submission: Mapped[CodeSubmission] = relationship(back_populates="review")
    user: Mapped[User] = relationship(back_populates="code_reviews")


class LearningReport(Base):
    """学习周报 / 阶段报告：AI 生成（Mock 或本地规则降级）的学习总结与下周建议。"""

    __tablename__ = "learning_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    period_type: Mapped[str] = mapped_column(String(20), default="weekly", index=True, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    highlights: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    suggestions: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    stats: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    model: Mapped[str] = mapped_column(String(60), default="mock-tutor", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="learning_reports")


class StudyTimer(Base):
    """学习计时：记录单元学习过程（开始/暂停/继续/结束）与手动补录时长。"""

    __tablename__ = "study_timers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("path_units.id", ondelete="SET NULL"), index=True, nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="running", index=True, nullable=False
    )
    source: Mapped[str] = mapped_column(String(20), default="timer", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accumulated_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    note: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="study_timers")
    unit: Mapped["PathUnit | None"] = relationship()


class ResourceFavorite(Base):
    """资源收藏夹：收藏学习资源并按标签管理（M8）。"""

    __tablename__ = "resource_favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "resource_id", name="uq_favorite_user_resource"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    note: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="resource_favorites")
    resource: Mapped[Resource] = relationship(back_populates="favorites")


class StudyNote(Base):
    """学习笔记（M9）：按知识点组织的可复习 Markdown 笔记与不可变统计快照。"""

    __tablename__ = "study_notes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    window_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    options: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    options_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    watermark_hash: Mapped[str] = mapped_column(String(64), default="", index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sections: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stats: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_degraded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    degraded_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(80), default="mock-tutor", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(30), default="note-v1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="study_notes")
