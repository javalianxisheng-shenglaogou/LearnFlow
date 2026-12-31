<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Refresh } from '@element-plus/icons-vue'
import { getHealth, type HealthResponse } from '../api/system'
import { getAdaptivePlan, getDashboard } from '../api/progress'
import StudyTimerCard from '../components/StudyTimerCard.vue'
import { useAuthStore } from '../stores/auth'
import { getErrorMessage } from '../utils/error'
import {
  ADAPTIVE_NEXT_STEP_LABELS,
  ADAPTIVE_RESOURCE_DIFFICULTY_LABELS,
  CODING_DIFFICULTY_LABELS,
  DIFFICULTY_LABELS,
  EVENT_TYPE_LABELS,
  LEARNING_STYLE_LABELS,
  LEVEL_LABELS,
  UNIT_STATUS_LABELS,
  type AdaptivePlan,
  type Dashboard,
  type LearningEvent,
} from '../types'

const router = useRouter()
const auth = useAuthStore()
const exerciseDifficultyLabels: Record<string, string> = DIFFICULTY_LABELS
const codingDifficultyLabels: Record<string, string> = CODING_DIFFICULTY_LABELS

const health = ref<HealthResponse | null>(null)
const healthState = ref<'loading' | 'ok' | 'error'>('loading')
const healthError = ref('')

const dashboard = ref<Dashboard | null>(null)
const dashboardLoading = ref(true)
const dashboardError = ref('')

const plan = ref<AdaptivePlan | null>(null)
const planLoading = ref(false)

function formatMinutes(minutes: number): string {
  if (minutes >= 60) {
    const hours = (minutes / 60).toFixed(1).replace(/\.0$/, '')
    return `${hours} 小时`
  }
  return `${minutes} 分钟`
}

function eventText(event: LearningEvent): string {
  const label = EVENT_TYPE_LABELS[event.event_type] ?? event.event_type
  const payload = event.payload ?? {}
  if (event.event_type === 'study_time') {
    return `${label} ${Number(payload.minutes ?? 0)} 分钟`
  }
  if (event.event_type === 'exercise_submitted') {
    const correct = Boolean(payload.is_correct)
    const score = Number(payload.score ?? 0)
    const kps = Array.isArray(payload.knowledge_points)
      ? payload.knowledge_points.map(String).join('、')
      : ''
    return `${label}：${correct ? '答对' : '答错'}（${score} 分）${kps ? ` · ${kps}` : ''}`
  }
  if (event.event_type === 'resource_feedback') {
    const title = typeof payload.title === 'string' ? payload.title : '学习资源'
    const feedback = String(payload.feedback ?? '')
    const labels: Record<string, string> = {
      useful: '有用',
      useless: '无用',
      too_hard: '太难',
      too_easy: '太简单',
    }
    return `${label}：${title}（${labels[feedback] ?? feedback}）`
  }
  if (event.event_type === 'coding_submitted') {
    const title = typeof payload.title === 'string' ? payload.title : '编程题'
    const statusLabels: Record<string, string> = {
      passed: '全部通过',
      failed: '部分未通过',
      error: '运行出错',
      timeout: '执行超时',
    }
    const statusText = statusLabels[String(payload.status ?? '')] ?? String(payload.status ?? '')
    const passed = Number(payload.passed_count ?? 0)
    const total = Number(payload.total_count ?? 0)
    return `${label}：${title}（${statusText} ${passed}/${total}）`
  }
  if (event.event_type === 'path_generated' || event.event_type === 'path_replanned') {
    return payload.version ? `${label}（第 ${payload.version} 版）` : label
  }
  const title = typeof payload.title === 'string' ? payload.title : ''
  return title ? `${label}：${title}` : label
}

function formatDateTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}

async function loadHealth() {
  healthState.value = 'loading'
  healthError.value = ''
  try {
    const { data } = await getHealth()
    health.value = data
    healthState.value = data.status === 'ok' ? 'ok' : 'error'
  } catch {
    health.value = null
    healthState.value = 'error'
    healthError.value = '无法连接后端服务，请确认后端已启动（默认 http://127.0.0.1:8000）'
  }
}

async function loadDashboard() {
  dashboardLoading.value = true
  dashboardError.value = ''
  try {
    const { data } = await getDashboard()
    dashboard.value = data
  } catch (error) {
    dashboardError.value = getErrorMessage(error, '加载学习数据失败，请稍后重试')
  } finally {
    dashboardLoading.value = false
  }
}

async function loadAdaptive(silent = false) {
  if (!silent) planLoading.value = true
  try {
    const { data } = await getAdaptivePlan()
    plan.value = data
  } catch {
    if (!silent) plan.value = null
  } finally {
    if (!silent) planLoading.value = false
  }
}

function handleTimerChanged() {
  void loadDashboard()
  void loadAdaptive(true)
}

onMounted(() => {
  loadHealth()
  loadDashboard()
  loadAdaptive()
})
</script>

<template>
  <div class="page">
    <section class="hero">
      <h1>你好，{{ auth.displayName }}</h1>
    </section>

    <section v-if="auth.activeGoal" class="goal-banner">
      <div class="goal-banner-main">
        <span class="goal-banner-label">当前学习目标</span>
        <div class="goal-banner-title">{{ auth.activeGoal.title }}</div>
        <p v-if="auth.activeGoal.description" class="goal-banner-desc">
          {{ auth.activeGoal.description }}
        </p>
      </div>
      <div class="goal-banner-meta">
        <el-tag type="success" effect="light" round>进行中</el-tag>
        <span v-if="auth.activeGoal.target_date" class="goal-date">
          目标日期 {{ auth.activeGoal.target_date }}
        </span>
        <el-button type="primary" @click="router.push('/path')">
          {{ dashboard?.path ? '继续学习' : '查看学习路径' }}
        </el-button>
        <el-button link @click="router.push('/profile')">管理目标</el-button>
      </div>
    </section>

    <section v-else class="goal-banner goal-banner-empty">
      <div class="goal-banner-main">
        <span class="goal-banner-label">当前学习目标</span>
        <div class="goal-banner-title">还没有进行中的学习目标</div>
        <p class="goal-banner-desc">去学习档案里新建一个目标，后续的学习路径和练习都会围绕它展开。</p>
      </div>
      <el-button type="primary" plain round @click="router.push('/profile')">去新建目标</el-button>
    </section>

    <el-alert
      v-if="dashboardError"
      class="dash-alert"
      type="error"
      :closable="false"
      show-icon
      :title="dashboardError"
    />

    <section class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">今日任务</h2>
          <p class="panel-desc">
            今天已完成 {{ dashboard?.today_completed ?? 0 }} 个单元，优先从当前推荐单元开始
          </p>
        </div>
        <el-button
          v-if="dashboard?.today_tasks?.length"
          size="small"
          round
          @click="router.push('/path')"
        >
          去学习
        </el-button>
      </div>
       <div v-if="dashboardLoading" class="empty-state">正在加载学习数据…</div>
      <div v-else-if="!dashboard?.today_tasks?.length" class="empty-state">
        {{
          dashboard?.path
            ? '当前路径的单元已全部处理完，可以重新规划下一步。'
            : '生成学习路径后，这里会出现今日推荐任务。'
        }}
      </div>
      <router-link
        v-for="task in dashboard?.today_tasks ?? []"
        :key="task.unit_id"
        class="today-task"
        to="/path"
      >
        <div class="today-task-main">
          <div class="today-task-title">{{ task.title }}</div>
          <div class="today-task-meta">
            <span>{{ task.stage_title }}</span>
            <span>{{ formatMinutes(task.estimated_minutes) }}</span>
            <span v-for="kp in task.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
          </div>
        </div>
        <el-tag
          :type="task.status === 'in_progress' ? 'primary' : 'info'"
          effect="plain"
          round
          size="small"
        >
          {{ UNIT_STATUS_LABELS[task.status] }}
        </el-tag>
      </router-link>
    </section>

    <section class="panel adaptive-panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">自适应学习建议</h2>
          <p class="panel-desc">
            {{
              plan?.summary ||
              (planLoading
                ? '正在根据掌握度与进度生成建议…'
                : '完成学习引导与路径后，这里会给出下一步学习建议。')
            }}
          </p>
        </div>
        <el-button size="small" round :icon="Refresh" :loading="planLoading" @click="loadAdaptive()">
          刷新建议
        </el-button>
      </div>

      <template v-if="plan">
        <div class="adaptive-overview">
          <span class="adaptive-chip">平均掌握度 {{ plan.average_mastery }} 分</span>
          <span class="adaptive-chip">学习进度 {{ plan.progress_percent }}%</span>
          <span class="adaptive-chip">完成 {{ plan.completed_units }}/{{ plan.total_units }} 个单元</span>
          <span class="adaptive-chip">薄弱 {{ plan.weak_count }} 个</span>
          <span class="adaptive-chip">已掌握 {{ plan.mastered_count }} 个</span>
        </div>

        <div class="adaptive-recommend">
          <div class="adaptive-recommend-item">
            <span class="adaptive-recommend-label">推荐练习</span>
            <span class="adaptive-recommend-value">
              {{ plan.suggested_exercise.knowledge_point }} ·
              {{ plan.suggested_exercise.count }} 题 ·
              {{ exerciseDifficultyLabels[plan.suggested_exercise.difficulty] ?? plan.suggested_exercise.difficulty }}
            </span>
          </div>
          <div class="adaptive-recommend-item">
            <span class="adaptive-recommend-label">推荐编程</span>
            <span class="adaptive-recommend-value">
              {{ plan.suggested_coding.unit_title || '综合练习' }} ·
              {{ codingDifficultyLabels[plan.suggested_coding.difficulty] ?? plan.suggested_coding.difficulty }}
            </span>
          </div>
          <div class="adaptive-recommend-item">
            <span class="adaptive-recommend-label">推荐资源</span>
            <span class="adaptive-recommend-value">
              {{ plan.suggested_resource.unit_title || '当前单元' }} ·
              {{ ADAPTIVE_RESOURCE_DIFFICULTY_LABELS[plan.suggested_resource.difficulty] ?? plan.suggested_resource.difficulty }}
            </span>
          </div>
        </div>

        <div class="adaptive-next-steps">
          <button
            v-for="step in plan.next_steps"
            :key="`${step.type}-${step.route}`"
            type="button"
            class="adaptive-step"
            @click="router.push(step.route)"
          >
            <div class="adaptive-step-head">
              <span class="adaptive-step-type">
                {{ ADAPTIVE_NEXT_STEP_LABELS[step.type] ?? step.type }}
              </span>
              <span class="adaptive-step-title">{{ step.title }}</span>
            </div>
            <div class="adaptive-step-desc">{{ step.description }}</div>
          </button>
        </div>
      </template>
      <div v-else-if="planLoading" class="empty-state">正在加载自适应建议…</div>
    </section>

    <div class="dash-grid">
      <div class="dash-col">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">当前学习路径</h2>
              <p v-if="dashboard?.path" class="panel-desc">
                第 {{ dashboard.path.version }} 版 · {{ dashboard.path.goal_title }}
              </p>
              <p v-else class="panel-desc">还没有生成学习路径</p>
            </div>
            <el-button
              v-if="dashboard?.path"
              type="primary"
              plain
              round
              size="small"
              @click="router.push('/path')"
            >
              查看路径
            </el-button>
          </div>

          <template v-if="dashboard?.path">
            <div class="dash-path-progress">
              <el-progress
                :percentage="dashboard.path.progress_percent"
                :stroke-width="10"
                :show-text="false"
              />
              <span class="dash-path-percent">{{ dashboard.path.progress_percent }}%</span>
            </div>
            <div class="dash-path-meta">
              <span>已完成 {{ dashboard.path.completed_units }} / {{ dashboard.path.total_units }} 个单元</span>
              <span>
                累计 {{ formatMinutes(dashboard.path.completed_minutes) }} /
                {{ formatMinutes(dashboard.path.total_minutes) }}
              </span>
            </div>
            <p class="dash-path-summary">{{ dashboard.path.summary }}</p>
          </template>
          <div v-else class="empty-state">
            {{
              dashboard?.active_goal
                ? '还没有为当前目标生成学习路径，去路径页一键生成吧。'
                : '先在「学习档案」里创建一个学习目标，再生成学习路径。'
            }}
            <div class="empty-action">
              <el-button
                type="primary"
                round
                @click="router.push(dashboard?.active_goal ? '/path' : '/profile')"
              >
                {{ dashboard?.active_goal ? '生成学习路径' : '去创建目标' }}
              </el-button>
            </div>
          </div>
        </section>


      </div>

      <div class="dash-col">
        <StudyTimerCard @changed="handleTimerChanged" />

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">知识点掌握度</h2>
              <p class="panel-desc">掌握度 = 练习 40% + 编程 40% + 任务 20%</p>
            </div>
          </div>

          <template v-if="dashboard && dashboard.mastery.length">
            <div
              v-for="item in dashboard.mastery.slice(0, 6)"
              :key="item.knowledge_point"
              class="mastery-item"
            >
              <div class="mastery-row">
                <span class="mastery-name">{{ item.knowledge_point }}</span>
                <span class="mastery-score">{{ item.score }} 分</span>
              </div>
              <el-progress :percentage="Math.round(item.score)" :stroke-width="6" :show-text="false" />
              <div class="mastery-breakdown">
                练习 {{ item.exercise_score }} 分 · 编程 {{ item.coding_score }} 分 · 任务
                {{ item.task_score }} 分
              </div>
            </div>
            <div v-if="dashboard.weak_knowledge_points.length" class="weak-list">
              <div class="weak-title">需要加强的知识点</div>
              <el-tag
                v-for="item in dashboard.weak_knowledge_points"
                :key="item.knowledge_point"
                type="warning"
                effect="light"
                round
                size="small"
              >
                {{ item.knowledge_point }} · {{ item.score }} 分
              </el-tag>
            </div>
          </template>
          <div v-else class="empty-state">生成学习路径并完成单元后，这里会显示各知识点的掌握度。</div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">最近学习动态</h2>
              <p class="panel-desc">记录路径、单元、练习与资源反馈变化</p>
            </div>
          </div>
          <div v-if="!dashboard?.recent_events?.length" class="empty-state">暂无学习动态。</div>
          <div
            v-for="event in dashboard?.recent_events ?? []"
            :key="event.id"
            class="event-item"
          >
            <span class="event-dot" :class="`type-${event.event_type}`"></span>
            <div class="event-main">
              <div class="event-text">{{ eventText(event) }}</div>
              <div class="event-time">{{ formatDateTime(event.created_at) }}</div>
            </div>
          </div>
        </section>
      </div>
    </div>

    <div v-if="dashboard" class="dash-stats">
      <div class="dash-stat-card">
        <span class="dash-stat-label">连续学习</span>
        <div class="dash-stat-value">{{ dashboard?.streak_days ?? 0 }}<small> 天</small></div>
        <span class="dash-stat-hint">完成单元或记录时长即计入</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">本周完成</span>
        <div class="dash-stat-value">{{ dashboard?.week_completed_units ?? 0 }}<small> 个单元</small></div>
        <span class="dash-stat-hint">今日已完成 {{ dashboard?.today_completed ?? 0 }} 个</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">本周学习时长</span>
        <div class="dash-stat-value">{{ formatMinutes(dashboard?.week_study_minutes ?? 0) }}</div>
        <span class="dash-stat-hint">累计完成 {{ dashboard?.total_completed_units ?? 0 }} 个单元</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">平均掌握度</span>
        <div class="dash-stat-value">{{ dashboard?.average_mastery ?? 0 }}<small> 分</small></div>
        <span class="dash-stat-hint">任务 20% + 练习 40% + 编程 40%</span>
      </div>
      <router-link class="dash-stat-card dash-stat-clickable" to="/wrong-questions">
        <span class="dash-stat-label">待复习错题</span>
        <div class="dash-stat-value">{{ dashboard?.due_review_count ?? 0 }}<small> 道待复习</small></div>
        <span class="dash-stat-hint">错题本共 {{ dashboard?.wrong_question_count ?? 0 }} 道待巩固</span>
      </router-link>
    </div>

    <div v-if="auth.profile" class="profile-strip">
      <div class="stat">
        <span class="stat-label">当前水平</span>
        <span class="stat-value">{{ LEVEL_LABELS[auth.profile.level] }}</span>
      </div>
      <div class="stat">
        <span class="stat-label">每周投入</span>
        <span class="stat-value">{{ auth.profile.weekly_hours }} 小时</span>
      </div>
      <div class="stat">
        <span class="stat-label">偏好方式</span>
        <span class="stat-value">{{ LEARNING_STYLE_LABELS[auth.profile.learning_style] }}</span>
      </div>
      <div class="stat stat-wide">
        <span class="stat-label">兴趣方向</span>
        <div class="interest-tags">
          <el-tag
            v-for="item in auth.profile.interests"
            :key="item"
            size="small"
            effect="plain"
            round
          >
            {{ item }}
          </el-tag>
          <span v-if="auth.profile.interests.length === 0" class="stat-value">暂未选择</span>
        </div>
      </div>
    </div>

    <div class="status-card">
      <div class="status-main">
        <span class="status-dot" :class="healthState"></span>
        <div>
          <div class="status-title">
            {{
              healthState === 'ok'
                ? '后端服务已连接'
                : healthState === 'loading'
                  ? '正在检查后端服务…'
                  : '后端服务未连接'
            }}
          </div>
          <div class="status-desc">
            {{
              healthState === 'ok' && health
                ? `${health.app} · 数据库 ${health.database === 'ok' ? '正常' : '异常'}`
                : healthError || '正在请求 /api/v1/health'
            }}
          </div>
        </div>
      </div>

      <div class="status-meta">
        <el-tag v-if="health" type="success" effect="light" round>
          {{ health.app }} v{{ health.version }}
        </el-tag>
        <el-button :icon="Refresh" size="small" round @click="loadHealth">重新检查</el-button>
      </div>
    </div>
  </div>
</template>
