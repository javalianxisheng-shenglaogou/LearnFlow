<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, MagicStick, Monitor, Refresh, RefreshLeft, VideoPlay } from '@element-plus/icons-vue'
import CodeEditor from '../components/CodeEditor.vue'
import {
  compareCodeSubmissions,
  generateCodingProblems,
  getCodingMeta,
  getCodeSubmission,
  listCodeSubmissions,
  reviewCodeSubmission,
  runCodingProblem,
  submitCodingProblem,
} from '../api/coding'
import { getErrorMessage } from '../utils/error'
import {
  CODING_DIFFICULTY_LABELS,
  CODING_DIFFICULTY_OPTIONS,
  REVIEW_SEVERITY_LABELS,
  SUBMISSION_STATUS_LABELS,
  type CodeReview,
  type CodeRunResult,
  type CodeSubmission,
  type CodingDifficultyOption,
  type CodingGeneratePayload,
  type CodingMasteryBrief,
  type CodingMeta,
  type CodingProblem,
  type ReviewSeverity,
  type SubmissionCompare,
  type SubmissionStatus,
} from '../types'

const router = useRouter()

const meta = ref<CodingMeta | null>(null)
const metaLoading = ref(true)
const metaError = ref('')

const scope = ref<string>('__current__')
const difficulty = ref<CodingDifficultyOption>('mixed')
const count = ref(1)
const reuse = ref(true)
const generating = ref(false)

const problems = ref<CodingProblem[]>([])
const problem = ref<CodingProblem | null>(null)
const code = ref('')
const stdin = ref('')
const generatedOnce = ref(false)

const running = ref(false)
const submitting = ref(false)
const reviewing = ref(false)
const runResult = ref<CodeRunResult | null>(null)
const submission = ref<CodeSubmission | null>(null)
const review = ref<CodeReview | null>(null)
const mastery = ref<CodingMasteryBrief[]>([])
const history = ref<CodeSubmission[]>([])

const comparing = ref(false)
const compareBaseId = ref<number | null>(null)
const compareTargetId = ref<number | null>(null)
const compareResult = ref<SubmissionCompare | null>(null)

const currentUnit = computed(() => meta.value?.current_unit ?? null)
const knowledgePointOptions = computed(() => meta.value?.knowledge_points ?? [])
const cases = computed(() => submission.value?.result?.cases ?? [])

function formatDateTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}

function statusTagType(status: SubmissionStatus): 'success' | 'danger' | 'warning' | 'info' {
  if (status === 'passed') return 'success'
  if (status === 'error') return 'danger'
  if (status === 'timeout') return 'warning'
  return 'info'
}

function caseStatusLabel(status: string): string {
  if (status === 'passed') return '通过'
  if (status === 'failed') return '答案错误'
  if (status === 'error') return '运行出错'
  if (status === 'timeout') return '执行超时'
  return status
}

function severityTagType(severity: ReviewSeverity): 'info' | 'warning' | 'danger' {
  if (severity === 'error') return 'danger'
  if (severity === 'warning') return 'warning'
  return 'info'
}

function difficultyTagType(value: string): 'success' | 'warning' | 'danger' | 'info' {
  if (value === 'easy') return 'success'
  if (value === 'hard') return 'danger'
  return 'warning'
}

async function loadMeta(silent = false) {
  if (!silent) {
    metaLoading.value = true
    metaError.value = ''
  }
  try {
    const { data } = await getCodingMeta()
    meta.value = data
    if (!silent) {
      if (
        scope.value !== '__current__' &&
        !data.knowledge_points.some((item) => item.name === scope.value)
      ) {
        scope.value = '__current__'
      }
      if (scope.value === '__current__' && !data.current_unit) {
        const first = data.knowledge_points[0]
        if (first) scope.value = first.name
      }
    }
  } catch (error) {
    if (!silent) {
      metaError.value = getErrorMessage(error, '加载编程练习信息失败，请稍后重试')
    }
  } finally {
    if (!silent) metaLoading.value = false
  }
}

async function loadHistory(problemId: number) {
  try {
    const { data } = await listCodeSubmissions({ problem_id: problemId, limit: 10 })
    history.value = data
  } catch {
    history.value = []
  }
}

function selectProblem(next: CodingProblem) {
  problem.value = next
  code.value = next.template_code
  stdin.value = next.sample_cases[0]?.input ?? ''
  runResult.value = null
  submission.value = null
  review.value = null
  mastery.value = []
  compareBaseId.value = null
  compareTargetId.value = null
  compareResult.value = null
  void loadHistory(next.id)
}

async function handleGenerate() {
  if (generating.value) return
  generating.value = true
  try {
    const payload: CodingGeneratePayload = {
      difficulty: difficulty.value,
      count: count.value,
      reuse: reuse.value,
    }
    if (scope.value === '__current__') {
      if (currentUnit.value) payload.unit_id = currentUnit.value.id
    } else if (scope.value) {
      payload.knowledge_point = scope.value
    }
    const { data } = await generateCodingProblems(payload)
    problems.value = data
    generatedOnce.value = true
    if (!data.length) {
      problem.value = null
      ElMessage.warning('没有生成编程题，请调整条件后重试')
    } else {
      selectProblem(data[0])
      ElMessage.success(`已准备 ${data.length} 道编程题，动手试试吧`)
    }
    void loadMeta(true)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '生成编程题失败，请稍后重试'))
  } finally {
    generating.value = false
  }
}

function restoreTemplate() {
  if (!problem.value) return
  code.value = problem.value.template_code
  ElMessage.info('已恢复初始模板')
}

async function handleRun() {
  if (!problem.value || running.value) return
  if (!code.value.trim()) {
    ElMessage.warning('请先编写代码再运行')
    return
  }
  running.value = true
  try {
    const { data } = await runCodingProblem(problem.value.id, code.value, stdin.value)
    runResult.value = data
    if (data.status === 'timeout') {
      ElMessage.warning('运行超时，请检查循环或输入读取')
    } else if (data.status === 'error') {
      ElMessage.error('运行出错，请查看错误输出')
    }
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '运行代码失败，请稍后重试'))
  } finally {
    running.value = false
  }
}

async function handleSubmit() {
  if (!problem.value || submitting.value) return
  if (!code.value.trim()) {
    ElMessage.warning('请先编写代码再提交')
    return
  }
  submitting.value = true
  try {
    const { data } = await submitCodingProblem(problem.value.id, code.value)
    submission.value = data.submission
    mastery.value = data.mastery
    review.value = null
    runResult.value = null
    compareResult.value = null
    if (data.submission.status === 'passed') {
      ElMessage.success(`全部通过！共 ${data.submission.total_count} 个测试用例`)
    } else {
      ElMessage.warning(
        `通过 ${data.submission.passed_count}/${data.submission.total_count} 个测试用例，继续加油`,
      )
    }
    void loadHistory(problem.value.id)
    void loadMeta(true)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交判题失败，请稍后重试'))
  } finally {
    submitting.value = false
  }
}

async function handleReview() {
  if (!submission.value || reviewing.value) return
  reviewing.value = true
  try {
    const { data } = await reviewCodeSubmission(submission.value.id)
    review.value = data
    ElMessage.success('AI 代码 review 报告已生成')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '生成代码 review 失败，请稍后重试'))
  } finally {
    reviewing.value = false
  }
}

async function viewSubmission(submissionId: number) {
  try {
    const { data } = await getCodeSubmission(submissionId)
    submission.value = data.submission
    review.value = data.review
    mastery.value = []
    runResult.value = null
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载提交详情失败'))
  }
}

function setCompareBase(submissionId: number) {
  compareBaseId.value = compareBaseId.value === submissionId ? null : submissionId
  compareResult.value = null
}

function setCompareTarget(submissionId: number) {
  compareTargetId.value = compareTargetId.value === submissionId ? null : submissionId
  compareResult.value = null
}

function clearCompare() {
  compareBaseId.value = null
  compareTargetId.value = null
  compareResult.value = null
}

function formatDelta(value: number): string {
  return value > 0 ? `+${value}` : String(value)
}

function deltaClass(value: number): string {
  if (value > 0) return 'is-positive'
  if (value < 0) return 'is-negative'
  return 'is-neutral'
}

async function handleCompare() {
  if (comparing.value) return
  if (!compareBaseId.value || !compareTargetId.value) {
    ElMessage.warning('请先在提交历史中选择基准提交和目标提交')
    return
  }
  if (compareBaseId.value === compareTargetId.value) {
    ElMessage.warning('请选择两次不同的提交进行对比')
    return
  }
  comparing.value = true
  try {
    const { data } = await compareCodeSubmissions(compareBaseId.value, compareTargetId.value)
    compareResult.value = data
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '对比提交失败，请稍后重试'))
  } finally {
    comparing.value = false
  }
}

onMounted(() => {
  loadMeta()
})
</script>

<template>
  <div class="page coding-page">
    <section class="hero">
      <h1>编程练习</h1>
      <p>
        按学习单元或知识点生成 Python 编程题，在 Monaco 编辑器中编写代码，提交后在本地受限子进程中逐用例判题，
        并获取从正确性、边界条件、复杂度、可读性、命名到安全隐患的 AI 代码 review。
      </p>
      <div class="hero-actions">
        <el-button
          type="primary"
          round
          :icon="MagicStick"
          :loading="generating"
          @click="handleGenerate"
        >
          {{ problems.length ? '再来一组' : '生成编程题' }}
        </el-button>
        <el-button round @click="router.push('/exercises')">去做练习题</el-button>
      </div>
      <div class="coding-notice">
        本地受限子进程运行器：独立临时目录、最小环境变量、单次超时 5 秒、输出截断 64KB，仅限本机学习使用，非安全沙箱。
      </div>
    </section>

    <el-alert
      v-if="metaError"
      class="dash-alert"
      type="error"
      :closable="false"
      show-icon
      :title="metaError"
    />

    <div class="dash-stats coding-stats">
      <div class="dash-stat-card">
        <span class="dash-stat-label">累计题目</span>
        <div class="dash-stat-value">{{ meta?.total_problems ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">同一单元优先复用未通过的旧题</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">提交次数</span>
        <div class="dash-stat-value">{{ meta?.total_submissions ?? 0 }}<small> 次</small></div>
        <span class="dash-stat-hint">全部通过 {{ meta?.passed_submissions ?? 0 }} 次</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">通过率</span>
        <div class="dash-stat-value">{{ meta?.pass_rate ?? 0 }}<small> %</small></div>
        <span class="dash-stat-hint">按提交记录统计</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">已解决题目</span>
        <div class="dash-stat-value">{{ meta?.solved_problems ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">编程分项占掌握度 40%</span>
      </div>
    </div>

    <section class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">出题设置</h2>
          <p class="panel-desc">选择学习范围、难度与数量，生成后可直接在编辑器中作答</p>
        </div>
        <el-button size="small" round :icon="Refresh" :loading="metaLoading" @click="loadMeta()">
          刷新
        </el-button>
      </div>

      <div class="exercise-form coding-form">
        <div class="exercise-field">
          <label class="exercise-field-label">出题范围</label>
          <el-select v-model="scope" placeholder="选择知识点" :disabled="metaLoading">
            <el-option
              value="__current__"
              :label="currentUnit ? `当前单元：${currentUnit.title}` : '自动选择知识点'"
            />
            <el-option
              v-for="kp in knowledgePointOptions"
              :key="kp.name"
              :value="kp.name"
              :label="`${kp.name}${kp.weak ? ' · 薄弱' : ''}${kp.score > 0 ? ` · ${kp.score} 分` : ''}`"
            />
          </el-select>
        </div>

        <div class="exercise-field">
          <label class="exercise-field-label">难度</label>
          <el-select v-model="difficulty">
            <el-option
              v-for="item in CODING_DIFFICULTY_OPTIONS"
              :key="item.value"
              :value="item.value"
              :label="item.label"
            />
          </el-select>
        </div>

        <div class="exercise-field">
          <label class="exercise-field-label">题目数量</label>
          <el-input-number v-model="count" :min="1" :max="5" controls-position="right" />
        </div>

        <div class="exercise-field coding-reuse-field">
          <label class="exercise-field-label">题目复用</label>
          <el-switch v-model="reuse" active-text="优先复用未通过旧题" />
        </div>
      </div>

      <div class="exercise-form-foot">
        <span class="coding-form-hint">首版仅支持 Python；隐藏用例只展示通过情况，不展示输入与期望输出</span>
        <el-button
          type="primary"
          round
          :icon="MagicStick"
          :loading="generating"
          @click="handleGenerate"
        >
          生成编程题
        </el-button>
      </div>
    </section>

    <section v-if="!problem" class="panel">
      <div class="path-empty">
        <div class="path-empty-icon">
          <el-icon><Monitor /></el-icon>
        </div>
        <h2 class="panel-title">{{ generatedOnce ? '没有生成编程题' : '还没有开始编程练习' }}</h2>
        <p class="panel-desc path-empty-desc">
          {{
            currentUnit
              ? `当前推荐单元「${currentUnit.title}」，知识点：${currentUnit.knowledge_points.join('、')}。点击下方按钮生成编程题。`
              : '还没有学习路径也可以直接按知识点出题；生成路径后会自动匹配当前学习单元。'
          }}
        </p>
        <el-button
          type="primary"
          round
          :icon="MagicStick"
          :loading="generating"
          @click="handleGenerate"
        >
          按当前设置生成 {{ count }} 道编程题
        </el-button>
      </div>
    </section>

    <template v-else>
      <div v-if="problems.length > 1" class="coding-problem-tabs">
        <button
          v-for="(item, index) in problems"
          :key="item.id"
          type="button"
          class="coding-problem-tab"
          :class="{ 'is-active': item.id === problem.id }"
          @click="selectProblem(item)"
        >
          第 {{ index + 1 }} 题 · {{ item.title }}
        </button>
      </div>

      <div class="coding-workspace">
        <section class="panel coding-problem-panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">{{ problem.title }}</h2>
              <div class="coding-problem-tags">
                <el-tag
                  :type="difficultyTagType(problem.difficulty)"
                  effect="light"
                  round
                  size="small"
                >
                  {{ CODING_DIFFICULTY_LABELS[problem.difficulty] ?? problem.difficulty }}
                </el-tag>
                <el-tag effect="plain" round size="small">{{ problem.language }}</el-tag>
                <span v-for="kp in problem.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
              </div>
            </div>
          </div>

          <div class="coding-statement">{{ problem.statement }}</div>

          <div v-if="problem.examples.length" class="coding-block">
            <h3 class="coding-block-title">示例</h3>
            <div v-for="(example, index) in problem.examples" :key="index" class="coding-example">
              <div class="coding-example-row">
                <span class="coding-example-label">输入</span>
                <pre class="coding-pre">{{ example.input }}</pre>
              </div>
              <div class="coding-example-row">
                <span class="coding-example-label">输出</span>
                <pre class="coding-pre">{{ example.output }}</pre>
              </div>
              <div v-if="example.explanation" class="coding-example-explain">
                解释：{{ example.explanation }}
              </div>
            </div>
          </div>

          <div v-if="problem.constraints.length" class="coding-block">
            <h3 class="coding-block-title">约束条件</h3>
            <ul class="coding-constraints">
              <li v-for="item in problem.constraints" :key="item">{{ item }}</li>
            </ul>
          </div>

          <div v-if="problem.sample_cases.length" class="coding-block">
            <h3 class="coding-block-title">样例测试用例（判题时还会运行隐藏用例）</h3>
            <div v-for="item in problem.sample_cases" :key="item.index" class="coding-sample-case">
              <div class="coding-sample-index">样例 {{ item.index + 1 }}</div>
              <div class="coding-sample-row">
                <span>输入</span>
                <code>{{ item.input || '（无输入）' }}</code>
              </div>
              <div class="coding-sample-row">
                <span>期望输出</span>
                <code>{{ item.expected_output }}</code>
              </div>
            </div>
          </div>
        </section>

        <section class="panel coding-editor-panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">代码编辑器</h2>
              <p class="panel-desc">Python 3 · 使用标准输入读取数据，用 print 输出结果</p>
            </div>
            <el-button size="small" round :icon="RefreshLeft" @click="restoreTemplate">
              恢复模板
            </el-button>
          </div>

          <CodeEditor v-model="code" language="python" height="400px" />

          <details class="coding-stdin">
            <summary>自定义运行输入</summary>
            <label for="coding-stdin" class="exercise-field-label">自定义运行输入（不影响判题）</label>
            <el-input
              id="coding-stdin"
              v-model="stdin"
              type="textarea"
              :rows="2"
              resize="none"
              placeholder="运行代码时传给程序的标准输入，默认使用第一个样例输入"
            />
          </details>

          <div class="coding-actions">
            <el-button :icon="VideoPlay" :loading="running" round @click="handleRun">
              运行代码
            </el-button>
            <el-button
              type="primary"
              :icon="Check"
              :loading="submitting"
              round
              @click="handleSubmit"
            >
              提交判题
            </el-button>
            <el-button
              type="warning"
              plain
              :icon="MagicStick"
              :loading="reviewing"
              :disabled="!submission"
              round
              @click="handleReview"
            >
              {{ review ? '重新生成 AI review' : '请求 AI 代码 review' }}
            </el-button>
          </div>
        </section>
      </div>

      <section v-if="runResult" class="panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">运行结果</h2>
            <p class="panel-desc">
              退出码 {{ runResult.exit_code ?? '—' }} · 耗时 {{ runResult.runtime_ms }} ms ·
              {{ runResult.status === 'ok' ? '运行成功' : runResult.status === 'timeout' ? '执行超时' : '运行出错' }}
            </p>
          </div>
        </div>
        <div class="coding-output-block">
          <div class="result-label">标准输出（stdout）</div>
          <pre class="coding-pre coding-output">{{ runResult.stdout || '（无输出）' }}</pre>
        </div>
        <div v-if="runResult.stderr" class="coding-output-block">
          <div class="result-label">错误输出（stderr）</div>
          <pre class="coding-pre coding-output is-error">{{ runResult.stderr }}</pre>
        </div>
        <div v-if="runResult.truncated" class="coding-truncated">输出超过上限，已截断显示。</div>
      </section>

      <section v-if="submission" class="panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">判题结果</h2>
            <p class="panel-desc">
              提交 #{{ submission.id }} · {{ formatDateTime(submission.created_at) }} · 总耗时
              {{ submission.runtime_ms }} ms
            </p>
          </div>
          <el-button
            v-if="!review"
            type="warning"
            plain
            size="small"
            round
            :icon="MagicStick"
            :loading="reviewing"
            @click="handleReview"
          >
            请求 AI review
          </el-button>
        </div>

        <el-alert
          class="coding-result-alert"
          :type="submission.status === 'passed' ? 'success' : submission.status === 'error' ? 'error' : 'warning'"
          :closable="false"
          show-icon
          :title="`${SUBMISSION_STATUS_LABELS[submission.status] ?? submission.status}：通过 ${submission.passed_count}/${submission.total_count} 个测试用例`"
        />

        <div v-if="mastery.length" class="result-mastery">
          <span v-for="item in mastery" :key="item.knowledge_point" class="result-mastery-item">
            {{ item.knowledge_point }} · 编程 {{ item.coding_score }} 分 · 掌握度 {{ item.score }} 分
          </span>
        </div>

        <div class="coding-cases">
          <div
            v-for="item in cases"
            :key="item.index"
            class="coding-case"
            :class="{ 'is-passed': item.passed, 'is-failed': !item.passed }"
          >
            <div class="coding-case-head">
              <span class="coding-case-index">用例 {{ item.index + 1 }}</span>
              <el-tag
                :type="item.passed ? 'success' : 'danger'"
                effect="light"
                round
                size="small"
              >
                {{ item.passed ? '通过' : caseStatusLabel(item.status) }}
              </el-tag>
              <el-tag v-if="item.hidden" type="info" effect="plain" round size="small">
                隐藏用例
              </el-tag>
              <span class="coding-case-runtime">{{ item.runtime_ms }} ms</span>
            </div>
            <template v-if="!item.hidden">
              <div class="coding-case-grid">
                <div>
                  <div class="result-label">输入</div>
                  <pre class="coding-pre">{{ item.input || '（无输入）' }}</pre>
                </div>
                <div>
                  <div class="result-label">期望输出</div>
                  <pre class="coding-pre">{{ item.expected_output }}</pre>
                </div>
                <div>
                  <div class="result-label">实际输出</div>
                  <pre class="coding-pre">{{ item.actual_output || '（无输出）' }}</pre>
                </div>
              </div>
              <pre v-if="item.stderr" class="coding-pre coding-output is-error">{{ item.stderr }}</pre>
              <div v-if="item.message" class="coding-case-message">{{ item.message }}</div>
            </template>
            <div v-else class="coding-case-message">{{ item.message }}</div>
          </div>
        </div>
      </section>

      <section v-if="review" class="panel coding-review-panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">AI 代码 review 报告</h2>
            <p class="panel-desc">
              评审模型 {{ review.model }} · {{ formatDateTime(review.created_at) }} ·
              测试结果优先于 AI 建议
            </p>
          </div>
          <div class="coding-review-score">
            <span class="coding-review-score-value">{{ review.overall_score }}</span>
            <span class="coding-review-score-label">综合得分</span>
          </div>
        </div>

        <p class="coding-review-summary">{{ review.summary }}</p>

        <div class="coding-dimensions">
          <div v-for="dim in review.dimensions" :key="dim.name" class="coding-dimension">
            <div class="coding-dimension-head">
              <span class="coding-dimension-name">{{ dim.name }}</span>
              <span class="coding-dimension-score">{{ dim.score }} 分</span>
            </div>
            <el-progress
              :percentage="Math.round(dim.score)"
              :stroke-width="6"
              :show-text="false"
              :color="dim.score >= 80 ? '#2f9e7a' : dim.score >= 60 ? '#d99a2b' : '#d64545'"
            />
            <div class="coding-dimension-comment">{{ dim.comment }}</div>
          </div>
        </div>

        <div class="coding-issues">
          <h3 class="coding-block-title">改进建议</h3>
          <div v-for="(issue, index) in review.issues" :key="index" class="coding-issue">
            <el-tag :type="severityTagType(issue.severity)" effect="light" round size="small">
              {{ REVIEW_SEVERITY_LABELS[issue.severity] ?? issue.severity }}
            </el-tag>
            <div class="coding-issue-main">
              <div class="coding-issue-title">{{ issue.title }}</div>
              <div v-if="issue.detail" class="coding-issue-detail">{{ issue.detail }}</div>
              <div v-if="issue.suggestion" class="coding-issue-suggestion">
                建议：{{ issue.suggestion }}
              </div>
            </div>
          </div>
        </div>

        <div v-if="review.improved_code" class="coding-block">
          <h3 class="coding-block-title">改进后的参考代码</h3>
          <pre class="coding-pre coding-improved-code">{{ review.improved_code }}</pre>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">提交历史</h2>
            <p class="panel-desc">保存每次提交的代码、判题结果与 review 报告，可随时回看或对比两次提交</p>
          </div>
          <span class="panel-loading">最近 {{ history.length }} 次提交</span>
        </div>

        <div v-if="history.length > 1" class="coding-compare-bar">
          <div class="coding-compare-selection">
            <span class="coding-compare-label">提交对比</span>
            <span class="coding-compare-slot" :class="{ 'is-set': compareBaseId !== null }">
              基准 {{ compareBaseId ? `#${compareBaseId}` : '未选择' }}
            </span>
            <span class="coding-compare-arrow">→</span>
            <span class="coding-compare-slot" :class="{ 'is-set': compareTargetId !== null }">
              目标 {{ compareTargetId ? `#${compareTargetId}` : '未选择' }}
            </span>
          </div>
          <div class="coding-compare-actions">
            <el-button
              size="small"
              type="primary"
              round
              :loading="comparing"
              :disabled="!compareBaseId || !compareTargetId || compareBaseId === compareTargetId"
              @click="handleCompare"
            >
              对比所选提交
            </el-button>
            <el-button size="small" round @click="clearCompare">清空</el-button>
          </div>
        </div>

        <div v-if="!history.length" class="empty-state">还没有提交记录，写完代码后点击「提交判题」。</div>
        <div v-else class="coding-history">
          <div
            v-for="item in history"
            :key="item.id"
            class="coding-history-item"
            :class="{ 'is-active': submission?.id === item.id }"
          >
            <div class="coding-history-main">
              <div class="coding-history-tags">
                <el-tag :type="statusTagType(item.status)" effect="light" round size="small">
                  {{ SUBMISSION_STATUS_LABELS[item.status] ?? item.status }}
                </el-tag>
                <span class="coding-history-count">
                  {{ item.passed_count }}/{{ item.total_count }} 用例
                </span>
                <span class="coding-history-time">
                  #{{ item.id }} · {{ formatDateTime(item.created_at) }} · {{ item.runtime_ms }} ms
                </span>
              </div>
              <pre class="coding-history-code">{{ item.code }}</pre>
            </div>
            <div class="coding-history-actions">
              <el-button
                size="small"
                round
                :type="compareBaseId === item.id ? 'primary' : 'info'"
                :plain="compareBaseId !== item.id"
                @click="setCompareBase(item.id)"
              >
                基准
              </el-button>
              <el-button
                size="small"
                round
                :type="compareTargetId === item.id ? 'primary' : 'info'"
                :plain="compareTargetId !== item.id"
                @click="setCompareTarget(item.id)"
              >
                目标
              </el-button>
              <el-button size="small" round @click="viewSubmission(item.id)">查看</el-button>
            </div>
          </div>
        </div>
      </section>

      <section v-if="compareResult" class="panel coding-compare-panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">提交对比结果</h2>
            <p class="panel-desc">
              {{ compareResult.problem_title }} · 基准 #{{ compareResult.base.id }} → 目标
              #{{ compareResult.target.id }}
            </p>
          </div>
          <el-button size="small" round @click="clearCompare">收起对比</el-button>
        </div>

        <div class="compare-metrics">
          <div class="compare-metric">
            <span class="compare-metric-label">状态变化</span>
            <span
              class="compare-metric-value"
              :class="compareResult.status_changed ? 'is-positive' : 'is-neutral'"
            >
              {{ compareResult.status_changed ? '已变化' : '未变化' }}
            </span>
            <span class="compare-metric-hint">
              {{ SUBMISSION_STATUS_LABELS[compareResult.base.status] }} →
              {{ SUBMISSION_STATUS_LABELS[compareResult.target.status] }}
            </span>
          </div>
          <div class="compare-metric">
            <span class="compare-metric-label">通过用例变化</span>
            <span class="compare-metric-value" :class="deltaClass(compareResult.passed_delta)">
              {{ formatDelta(compareResult.passed_delta) }}
            </span>
            <span class="compare-metric-hint">
              {{ compareResult.base.passed_count }}/{{ compareResult.base.total_count }} →
              {{ compareResult.target.passed_count }}/{{ compareResult.target.total_count }}
            </span>
          </div>
          <div class="compare-metric">
            <span class="compare-metric-label">解决 / 回退用例</span>
            <span class="compare-metric-value">
              <span class="is-positive">+{{ compareResult.resolved_cases }}</span>
              /
              <span class="is-negative">-{{ compareResult.regressed_cases }}</span>
            </span>
            <span class="compare-metric-hint">未变化 {{ compareResult.unchanged_cases }} 个</span>
          </div>
          <div class="compare-metric">
            <span class="compare-metric-label">耗时变化</span>
            <span
              class="compare-metric-value"
              :class="
                compareResult.runtime_delta_ms > 0
                  ? 'is-negative'
                  : compareResult.runtime_delta_ms < 0
                    ? 'is-positive'
                    : 'is-neutral'
              "
            >
              {{ formatDelta(compareResult.runtime_delta_ms) }} ms
            </span>
            <span class="compare-metric-hint">
              {{ compareResult.base.runtime_ms }} ms → {{ compareResult.target.runtime_ms }} ms
            </span>
          </div>
          <div class="compare-metric">
            <span class="compare-metric-label">代码行变化</span>
            <span class="compare-metric-value">
              <span class="is-positive">+{{ compareResult.added_lines }}</span>
              /
              <span class="is-negative">-{{ compareResult.removed_lines }}</span>
            </span>
            <span class="compare-metric-hint">基于两次提交代码的差异统计</span>
          </div>
        </div>

        <div class="compare-cases">
          <h3 class="coding-block-title">逐用例变化</h3>
          <div v-if="!compareResult.cases.length" class="empty-state">
            两次提交都没有测试用例记录。
          </div>
          <div
            v-for="item in compareResult.cases"
            :key="item.index"
            class="compare-case"
            :class="{ 'is-changed': item.changed }"
          >
            <span class="compare-case-index">用例 {{ item.index + 1 }}</span>
            <el-tag v-if="item.hidden" type="info" effect="plain" round size="small">
              隐藏用例
            </el-tag>
            <span class="compare-case-status">{{ caseStatusLabel(item.base_status) }}</span>
            <span class="compare-case-arrow">→</span>
            <span class="compare-case-status">{{ caseStatusLabel(item.target_status) }}</span>
            <el-tag
              v-if="item.changed && item.target_passed"
              type="success"
              effect="light"
              round
              size="small"
            >
              已解决
            </el-tag>
            <el-tag
              v-else-if="item.changed && item.base_passed"
              type="danger"
              effect="light"
              round
              size="small"
            >
              回退
            </el-tag>
            <el-tag
              v-else-if="item.changed"
              type="warning"
              effect="light"
              round
              size="small"
            >
              状态变化
            </el-tag>
            <el-tag v-else type="info" effect="plain" round size="small">未变化</el-tag>
          </div>
        </div>

        <div class="compare-diff">
          <h3 class="coding-block-title">代码差异（基准 → 目标）</h3>
          <div v-if="!compareResult.diff.length" class="empty-state">两次提交的代码完全一致。</div>
          <pre v-else class="diff-view"><code><span v-for="(line, index) in compareResult.diff" :key="index" class="diff-line" :class="`is-${line.type}`">{{ line.text }}</span></code></pre>
        </div>
      </section>
    </template>
  </div>
</template>
