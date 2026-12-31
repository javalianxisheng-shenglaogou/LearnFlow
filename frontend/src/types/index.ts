export interface User {
  id: number
  username: string
  email: string
  created_at: string
}

export type Level = 'beginner' | 'intermediate' | 'advanced'
export type LearningStyle = 'video' | 'text' | 'practice' | 'mixed'
export type AnswerMode = 'guided' | 'direct'
export type GoalStatus = 'active' | 'archived' | 'completed'

export interface Profile {
  user_id: number
  display_name: string
  avatar: string
  level: Level
  interests: string[]
  weekly_hours: number
  learning_style: LearningStyle
  answer_mode: AnswerMode
  onboarding_completed: boolean
  updated_at: string
}

export interface Goal {
  id: number
  title: string
  description: string
  target_date: string | null
  status: GoalStatus
  created_at: string
  updated_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: User
}

export interface OnboardingResponse {
  profile: Profile
  goal: Goal
}

export const LEVEL_LABELS: Record<Level, string> = {
  beginner: '零基础',
  intermediate: '有一些基础',
  advanced: '比较熟练',
}

export const LEARNING_STYLE_LABELS: Record<LearningStyle, string> = {
  video: '视频课程',
  text: '图文阅读',
  practice: '动手实践',
  mixed: '混合学习',
}

export const ANSWER_MODE_LABELS: Record<AnswerMode, string> = {
  guided: '引导式（先启发思考）',
  direct: '直接解答',
}

export const GOAL_STATUS_LABELS: Record<GoalStatus, string> = {
  active: '进行中',
  archived: '已归档',
  completed: '已完成',
}

/* ---------- M8：头像与账号设置 ---------- */

export type AvatarKey = '' | 'sprout' | 'rocket' | 'book' | 'star' | 'bulb' | 'target' | 'compass' | 'pencil'

export const AVATAR_PRESETS: Array<{ value: AvatarKey; emoji: string; label: string }> = [
  { value: 'sprout', emoji: '🌱', label: '新芽' },
  { value: 'rocket', emoji: '🚀', label: '火箭' },
  { value: 'book', emoji: '📚', label: '书本' },
  { value: 'star', emoji: '⭐', label: '星星' },
  { value: 'bulb', emoji: '💡', label: '灯泡' },
  { value: 'target', emoji: '🎯', label: '目标' },
  { value: 'compass', emoji: '🧭', label: '指南针' },
  { value: 'pencil', emoji: '✏️', label: '铅笔' },
]

export const AVATAR_EMOJI: Record<string, string> = Object.fromEntries(
  AVATAR_PRESETS.map((item) => [item.value, item.emoji]),
)

export type UnitStatus = 'not_started' | 'in_progress' | 'completed' | 'skipped'
export type PathStatus = 'active' | 'archived'

export interface PathUnit {
  id: number
  stage_id: number
  path_id: number
  order_no: number
  title: string
  objectives: string[]
  knowledge_points: string[]
  estimated_minutes: number
  status: UnitStatus
  started_at: string | null
  completed_at: string | null
}

export interface PathStage {
  id: number
  path_id: number
  order_no: number
  title: string
  objective: string
  acceptance_criteria: string
  estimated_minutes: number
  units: PathUnit[]
}

export interface PathSummary {
  id: number
  goal_id: number
  goal_title: string
  version: number
  summary: string
  status: PathStatus
  source: string
  total_units: number
  completed_units: number
  skipped_units: number
  progress_percent: number
  total_minutes: number
  completed_minutes: number
  created_at: string
  updated_at: string
}

export interface PathDetail extends PathSummary {
  stages: PathStage[]
  current_unit_id: number | null
}

export interface Mastery {
  knowledge_point: string
  score: number
  exercise_score: number
  coding_score: number
  task_score: number
  updated_at: string
}

export interface TodayTask {
  unit_id: number
  path_id: number
  title: string
  stage_title: string
  knowledge_points: string[]
  estimated_minutes: number
  status: UnitStatus
}

export interface LearningEvent {
  id: number
  event_type: string
  payload: Record<string, unknown>
  created_at: string
}

export interface Dashboard {
  active_goal: Goal | null
  path: PathSummary | null
  today_tasks: TodayTask[]
  today_completed: number
  week_completed_units: number
  week_study_minutes: number
  streak_days: number
  total_completed_units: number
  average_mastery: number
  mastery: Mastery[]
  weak_knowledge_points: Mastery[]
  wrong_question_count: number
  due_review_count: number
  recent_events: LearningEvent[]
}

export const UNIT_STATUS_LABELS: Record<UnitStatus, string> = {
  not_started: '未开始',
  in_progress: '进行中',
  completed: '已完成',
  skipped: '已跳过',
}

export const PATH_STATUS_LABELS: Record<PathStatus, string> = {
  active: '当前版本',
  archived: '历史版本',
}

export const EVENT_TYPE_LABELS: Record<string, string> = {
  path_generated: '生成了学习路径',
  path_replanned: '重新规划了学习路径',
  unit_started: '开始学习单元',
  unit_completed: '完成学习单元',
  unit_skipped: '跳过学习单元',
  unit_reopened: '重新打开学习单元',
  study_time: '记录学习时长',
  exercise_submitted: '完成练习作答',
  resource_feedback: '评价学习资源',
  coding_submitted: '提交编程题',
}

/* ---------- M3：答疑与联网搜索 ---------- */

export interface Citation {
  index: number
  title: string
  url: string
  snippet: string
  source: string
  published_at?: string | null
}

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant' | string
  content: string
  citations: Citation[]
  model?: string | null
  token_usage: Record<string, number>
  suggestions?: string[]
  created_at: string
}

export interface Conversation {
  id: number
  title: string
  context_unit_id: number | null
  message_count: number
  created_at: string
  updated_at: string
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[]
}

export interface SearchInfo {
  enabled: boolean
  provider: string
  cached: boolean
  used: boolean
  error: string | null
  requested?: boolean
  auto?: boolean
  auto_reason?: string
}

export interface SearchResponse {
  query: string
  provider: string
  cached: boolean
  results: Citation[]
  error: string | null
}

export interface StreamMeta {
  conversation_id: number
  user_message_id: number
  answer_mode: AnswerMode
  provider: string
  model: string
  prompt_version: string
  search: SearchInfo
  citations: Citation[]
}

export interface StreamDone {
  conversation_id: number
  answer_mode: AnswerMode
  search: SearchInfo
  message: ChatMessage
}

export type ChatStreamEvent =
  | { event: 'meta'; data: StreamMeta }
  | { event: 'delta'; data: { content: string } }
  | { event: 'done'; data: StreamDone }
  | { event: 'error'; data: { detail: string } }

export const CHAT_ANSWER_MODE_LABELS: Record<AnswerMode, string> = {
  guided: '引导式',
  direct: '直接解答',
}

/* ---------- M4：练习题与错题本 ---------- */

export type ExerciseType = 'single' | 'multiple' | 'judgment' | 'fill' | 'short_answer'
export type ExerciseDifficulty = 'easy' | 'medium' | 'hard'
export type DifficultyOption = ExerciseDifficulty | 'mixed'

export interface ExerciseOption {
  key: string
  text: string
}

export interface Exercise {
  id: number
  unit_id: number | null
  type: ExerciseType
  stem: string
  options: ExerciseOption[]
  difficulty: ExerciseDifficulty
  knowledge_points: string[]
  source: string
  created_at: string
}

export interface ExerciseGeneratePayload {
  unit_id?: number | null
  knowledge_point?: string | null
  knowledge_points?: string[]
  types?: ExerciseType[]
  difficulty?: DifficultyOption
  count?: number
  reuse?: boolean
  adaptive?: boolean
}

export interface AttemptFeedback {
  summary: string
  matched_points: Array<{
    point: string
    weight: number
    matched_keywords?: string[]
  }>
  missing_points: Array<{
    point: string
    weight: number
  }>
  suggestion: string
}

export interface MasteryBrief {
  knowledge_point: string
  score: number
  exercise_score: number
  task_score: number
}

export interface WrongQuestion {
  id: number
  exercise: Exercise
  review_count: number
  wrong_count: number
  mastered: boolean
  next_review_at: string | null
  last_wrong_at: string
  due: boolean
  created_at: string
}

export interface AttemptResult {
  attempt_id: number
  exercise_id: number
  is_correct: boolean
  score: number
  correct_answer: string
  explanation: string
  feedback: AttemptFeedback
  knowledge_points: string[]
  mastery: MasteryBrief[]
  wrong_question: WrongQuestion | null
}

export interface ExerciseMetaKnowledgePoint {
  name: string
  score: number
  exercise_score: number
  task_score: number
  weak: boolean
  in_path: boolean
}

export interface ExerciseMetaUnit {
  id: number
  title: string
  status: UnitStatus
  knowledge_points: string[]
}

export interface ExerciseMeta {
  knowledge_points: ExerciseMetaKnowledgePoint[]
  units: ExerciseMetaUnit[]
  current_unit: ExerciseMetaUnit | null
  total_exercises: number
  total_attempts: number
  correct_attempts: number
  accuracy: number
  wrong_count: number
  due_count: number
}

export const EXERCISE_TYPE_LABELS: Record<ExerciseType, string> = {
  single: '单选题',
  multiple: '多选题',
  judgment: '判断题',
  fill: '填空题',
  short_answer: '简答题',
}

export const EXERCISE_TYPES: ExerciseType[] = [
  'single',
  'multiple',
  'judgment',
  'fill',
  'short_answer',
]

export const DIFFICULTY_LABELS: Record<ExerciseDifficulty, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
}

export const DIFFICULTY_OPTIONS: Array<{ value: DifficultyOption; label: string }> = [
  { value: 'mixed', label: '混合难度' },
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' },
]

/* ---------- M5：学习资源推荐 ---------- */

export type ResourceSource = 'curated' | 'search' | 'ai'
export type ResourceFeedback = '' | 'useful' | 'useless' | 'too_hard' | 'too_easy'

export interface ResourceItem {
  recommendation_id: number
  resource_id: number
  title: string
  url: string
  source_type: ResourceSource
  summary: string
  difficulty: ExerciseDifficulty
  duration_minutes: number
  tags: string[]
  reason: string
  score: number
  feedback: ResourceFeedback
  ai_generated: boolean
  favorited: boolean
  created_at: string
}

export interface ResourceUnit {
  id: number
  title: string
  status: UnitStatus
  stage_title: string
  knowledge_points: string[]
  estimated_minutes: number
}

export interface UnitResources {
  unit: ResourceUnit
  items: ResourceItem[]
  sources: ResourceSource[]
  search_used: boolean
  search_cached: boolean
  search_error: string | null
  ai_used: boolean
  ai_error: string | null
  total: number
  adaptive_difficulty: string
  adaptive_note: string
}

export interface ResourceFeedbackResult {
  recommendation_id: number
  resource_id: number
  feedback: ResourceFeedback
  updated_at: string
}

export interface ResourceMetaUnit {
  id: number
  title: string
  status: UnitStatus
  stage_title: string
  knowledge_points: string[]
}

export interface ResourceMeta {
  units: ResourceMetaUnit[]
  current_unit: ResourceMetaUnit | null
  total_recommendations: number
  rated_count: number
  useful_count: number
  favorite_count: number
  source_counts: Record<ResourceSource, number>
}

export const RESOURCE_SOURCE_LABELS: Record<ResourceSource, string> = {
  curated: '精选资源',
  search: '联网搜索',
  ai: 'AI 讲解',
}

export const RESOURCE_SOURCE_OPTIONS: Array<{ value: ResourceSource; label: string }> = [
  { value: 'curated', label: '精选资源库' },
  { value: 'search', label: '联网搜索' },
  { value: 'ai', label: 'AI 讲解' },
]

export const RESOURCE_FEEDBACK_LABELS: Record<Exclude<ResourceFeedback, ''>, string> = {
  useful: '有用',
  useless: '无用',
  too_hard: '太难',
  too_easy: '太简单',
}

export const RESOURCE_FEEDBACK_OPTIONS: Array<{
  value: Exclude<ResourceFeedback, ''>
  label: string
}> = [
  { value: 'useful', label: '有用' },
  { value: 'useless', label: '无用' },
  { value: 'too_easy', label: '太简单' },
  { value: 'too_hard', label: '太难' },
]

/* ---------- M8：资源收藏夹 ---------- */

export interface FavoritePayload {
  tags: string[]
  note: string
}

export interface FavoriteItem {
  resource_id: number
  title: string
  url: string
  source_type: ResourceSource
  summary: string
  difficulty: ExerciseDifficulty
  duration_minutes: number
  resource_tags: string[]
  tags: string[]
  note: string
  ai_generated: boolean
  created_at: string
  updated_at: string
}

export interface FavoriteList {
  items: FavoriteItem[]
  tags: string[]
  total: number
}

/* ---------- M6：编程练习与代码 review ---------- */

export type CodingDifficulty = 'easy' | 'medium' | 'hard'
export type CodingDifficultyOption = CodingDifficulty | 'mixed'
export type SubmissionStatus = 'passed' | 'failed' | 'error' | 'timeout'
export type ReviewSeverity = 'info' | 'warning' | 'error'

export interface CodingExample {
  input: string
  output: string
  explanation: string
}

export interface SampleCase {
  index: number
  input: string
  expected_output: string
}

export interface CodingProblem {
  id: number
  unit_id: number | null
  title: string
  statement: string
  examples: CodingExample[]
  constraints: string[]
  template_code: string
  language: string
  difficulty: CodingDifficulty
  knowledge_points: string[]
  source: string
  sample_cases: SampleCase[]
  created_at: string
}

export interface CodingGeneratePayload {
  unit_id?: number | null
  knowledge_point?: string | null
  difficulty?: CodingDifficultyOption
  count?: number
  reuse?: boolean
}

export interface CodeRunResult {
  stdout: string
  stderr: string
  exit_code: number | null
  timed_out: boolean
  runtime_ms: number
  truncated: boolean
  status: string
}

export interface TestCaseResult {
  index: number
  passed: boolean
  status: string
  input: string
  expected_output: string
  actual_output: string
  stderr: string
  runtime_ms: number
  hidden: boolean
  message: string
}

export interface CodeSubmission {
  id: number
  problem_id: number
  kind: string
  status: SubmissionStatus
  passed_count: number
  total_count: number
  runtime_ms: number
  result: { cases?: TestCaseResult[] }
  code: string
  language: string
  created_at: string
}

export interface CodingMasteryBrief {
  knowledge_point: string
  score: number
  coding_score: number
  exercise_score: number
  task_score: number
}

export interface CodeSubmitResult {
  submission: CodeSubmission
  mastery: CodingMasteryBrief[]
}

export interface ReviewDimension {
  name: string
  score: number
  comment: string
}

export interface ReviewIssue {
  severity: ReviewSeverity
  title: string
  detail: string
  suggestion: string
}

export interface CodeReview {
  id: number
  submission_id: number
  overall_score: number
  summary: string
  dimensions: ReviewDimension[]
  issues: ReviewIssue[]
  improved_code: string
  model: string
  created_at: string
}

export interface CodeSubmissionDetail {
  submission: CodeSubmission
  problem_title: string
  review: CodeReview | null
}

export interface CodingMetaKnowledgePoint {
  name: string
  score: number
  coding_score: number
  weak: boolean
  in_path: boolean
}

export interface CodingMetaUnit {
  id: number
  title: string
  status: UnitStatus
  stage_title: string
  knowledge_points: string[]
}

export interface CodingMeta {
  units: CodingMetaUnit[]
  current_unit: CodingMetaUnit | null
  knowledge_points: CodingMetaKnowledgePoint[]
  total_problems: number
  total_submissions: number
  passed_submissions: number
  solved_problems: number
  pass_rate: number
  last_submission: CodeSubmission | null
}

export const CODING_DIFFICULTY_LABELS: Record<CodingDifficulty, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
}

export const CODING_DIFFICULTY_OPTIONS: Array<{
  value: CodingDifficultyOption
  label: string
}> = [
  { value: 'mixed', label: '混合难度' },
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' },
]

export const SUBMISSION_STATUS_LABELS: Record<SubmissionStatus, string> = {
  passed: '全部通过',
  failed: '部分未通过',
  error: '运行出错',
  timeout: '执行超时',
}

export const REVIEW_SEVERITY_LABELS: Record<ReviewSeverity, string> = {
  info: '建议',
  warning: '注意',
  error: '问题',
}

/* ---------- M7：自适应推荐、学习报告、学习计时与提交对比 ---------- */

export type AdaptiveLevel = 'weak' | 'new' | 'consolidating' | 'mastered'
export type AdaptiveAction = 'remedial' | 'learn' | 'practice' | 'advance'
export type ReportPeriodType = 'weekly' | 'stage'
export type TimerStatus = 'running' | 'paused' | 'completed'
export type TimerSource = 'timer' | 'manual'
export type CodeDiffType = 'header' | 'add' | 'remove' | 'context'

export interface AdaptiveUnit {
  id: number
  title: string
  stage_title: string
  status: UnitStatus
  knowledge_points: string[]
  mastery: number
}

export interface AdaptiveKnowledgePoint {
  name: string
  score: number
  level: AdaptiveLevel
  action: AdaptiveAction
  reason: string
  suggested_exercise_count: number
  suggested_difficulty: string
  suggested_coding_difficulty: string
  suggested_resource_difficulty: string
  in_path: boolean
}

export interface SuggestedExercise {
  knowledge_point: string
  knowledge_points: string[]
  count: number
  difficulty: string
  reason: string
}

export interface SuggestedCoding {
  unit_id: number | null
  unit_title: string
  difficulty: string
  count: number
  reason: string
}

export interface SuggestedResource {
  unit_id: number | null
  unit_title: string
  difficulty: string
  note: string
}

export interface AdaptiveNextStep {
  type: string
  title: string
  description: string
  route: string
  priority: number
}

export interface AdaptivePlan {
  average_mastery: number
  progress_percent: number
  completed_units: number
  total_units: number
  weak_count: number
  mastered_count: number
  current_unit: AdaptiveUnit | null
  knowledge_points: AdaptiveKnowledgePoint[]
  suggested_exercise: SuggestedExercise
  suggested_coding: SuggestedCoding
  suggested_resource: SuggestedResource
  next_steps: AdaptiveNextStep[]
  summary: string
}

export const ADAPTIVE_LEVEL_LABELS: Record<AdaptiveLevel, string> = {
  weak: '薄弱',
  new: '待学习',
  consolidating: '巩固中',
  mastered: '已掌握',
}

export const ADAPTIVE_ACTION_LABELS: Record<AdaptiveAction, string> = {
  remedial: '补基础',
  learn: '打基础',
  practice: '巩固练习',
  advance: '进阶挑战',
}

export const ADAPTIVE_NEXT_STEP_LABELS: Record<string, string> = {
  review: '巩固',
  practice: '练习',
  coding: '编程',
  resource: '资源',
  unit: '单元',
  goal: '目标',
}

export const ADAPTIVE_RESOURCE_DIFFICULTY_LABELS: Record<string, string> = {
  beginner: '入门',
  intermediate: '进阶',
  advanced: '高阶',
}

export interface ReportSuggestion {
  title: string
  detail: string
}

export interface ReportExerciseStats {
  attempts: number
  correct: number
  accuracy: number
  wrong_questions: number
  due_review: number
}

export interface ReportCodingStats {
  problems: number
  submissions: number
  passed: number
  pass_rate: number
  solved: number
}

export interface ReportMasteryStats {
  average: number
  weak: string[]
  mastered: string[]
  weak_count: number
  mastered_count: number
}

export interface ReportStageStats {
  stage_title?: string
  current_unit?: string
  total_units?: number
  completed_units?: number
}

export interface ReportStats {
  period_type?: string
  period_start?: string
  period_end?: string
  display_name?: string
  goal_title?: string
  completed_units?: string[]
  completed_unit_count?: number
  study_minutes?: number
  active_days?: number
  streak_days?: number
  exercise?: ReportExerciseStats
  coding?: ReportCodingStats
  resources?: { rated: number; useful: number }
  mastery?: ReportMasteryStats
  weak_details?: Array<{ name: string; score: number }>
  next_focus?: string[]
  stage?: ReportStageStats
}

export interface Report {
  id: number
  period_type: ReportPeriodType
  period_start: string
  period_end: string
  title: string
  summary: string
  highlights: string[]
  suggestions: ReportSuggestion[]
  stats: ReportStats
  model: string
  created_at: string
  updated_at: string
}

export interface ReportListItem {
  id: number
  period_type: ReportPeriodType
  period_start: string
  period_end: string
  title: string
  model: string
  created_at: string
}

export interface ReportGeneratePayload {
  period_type?: ReportPeriodType
  refresh?: boolean
}

export const REPORT_PERIOD_LABELS: Record<ReportPeriodType, string> = {
  weekly: '学习周报',
  stage: '阶段报告',
}

export interface TimerInfo {
  id: number
  unit_id: number | null
  unit_title: string
  status: TimerStatus
  source: TimerSource
  started_at: string
  ended_at: string | null
  elapsed_seconds: number
  duration_seconds: number
  minutes: number
  note: string
  created_at: string
}

export interface TimerState {
  active: TimerInfo | null
  today_minutes: number
  week_minutes: number
  recent: TimerInfo[]
}

export interface TimerFinishResult {
  timer: TimerInfo
  minutes: number
  today_minutes: number
  week_minutes: number
  message: string
}

export const TIMER_STATUS_LABELS: Record<TimerStatus, string> = {
  running: '计时中',
  paused: '已暂停',
  completed: '已完成',
}

export const TIMER_SOURCE_LABELS: Record<TimerSource, string> = {
  timer: '计时器',
  manual: '手动补录',
}

export interface CodeDiffLine {
  type: CodeDiffType
  text: string
}

export interface CaseChange {
  index: number
  hidden: boolean
  base_status: string
  target_status: string
  base_passed: boolean
  target_passed: boolean
  changed: boolean
}

export interface SubmissionCompare {
  problem_id: number
  problem_title: string
  base: CodeSubmission
  target: CodeSubmission
  status_changed: boolean
  passed_delta: number
  runtime_delta_ms: number
  resolved_cases: number
  regressed_cases: number
  unchanged_cases: number
  added_lines: number
  removed_lines: number
  diff: CodeDiffLine[]
  cases: CaseChange[]
}

export type NoteWindowDays = number // 最近 N 天（1–365），0 表示全部时间

export interface NoteOptions {
  include_recent: boolean
  include_wrong: boolean
  include_weak: boolean
  include_chat: boolean
  include_favorites: boolean
}

export interface NoteGeneratePayload {
  window_days: NoteWindowDays
  options: NoteOptions
  refresh?: boolean
}

export interface NoteDraftExample {
  source: string
  question_id: number
  submission_id: number | null
  type: string
  stem: string
  your_answer: string
  correct_answer: string
  explanation: string
  hint: string
  wrong_count: number
  last_wrong_at: string
}

export interface NoteDraftSection {
  knowledge_point: string
  category: string
  score: number | null
  is_weak: boolean
  error_count: number
  wrong_question_count: number
  units: string[]
  summary: string
  review_item: string
  pitfalls: string[]
  wrong_examples: NoteDraftExample[]
}

export interface StudyNoteStats {
  stats_version: string
  prompt_version: string
  window_days: number
  window_label: string
  generated_at: string
  matched_knowledge_points?: number
  selected_knowledge_points?: number
  truncated_knowledge_points?: number
  matched_wrong_questions?: number
  selected_wrong_examples?: number
  truncated_wrong_questions?: number
  repair_count?: number
  weak_count?: number
  high_freq_count?: number
  is_degraded?: boolean
  degraded_reason?: string
  model?: string
  knowledge_points?: Array<{
    name: string
    category: string
    score: number | null
    is_weak: boolean
    error_count: number
    wrong_question_count: number
    wrong_examples_count: number
  }>
  [key: string]: unknown
}

export interface StudyNote {
  id: number
  window_days: number
  options: NoteOptions
  title: string
  markdown: string
  sections: NoteDraftSection[]
  stats: StudyNoteStats
  is_degraded: boolean
  degraded_reason: string
  model: string
  prompt_version: string
  is_reused: boolean
  reused_from: { id: number; created_at: string } | null
  created_at: string
  updated_at: string
}

export const NOTE_WINDOW_PRESETS: number[] = [7, 14, 30, 0]
export const NOTE_WINDOW_MIN_DAYS = 1
export const NOTE_WINDOW_MAX_DAYS = 365

export function noteWindowLabel(days: number): string {
  return days === 0 ? '全部时间' : `近 ${days} 天`
}
