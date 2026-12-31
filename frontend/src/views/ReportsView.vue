<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, Delete, Refresh, TrendCharts } from '@element-plus/icons-vue'
import MarkdownView from '../components/MarkdownView.vue'
import ExportNoteButton from '../components/ExportNoteButton.vue'
import { deleteReport, generateReport, getReport, listReports } from '../api/reports'
import { getErrorMessage } from '../utils/error'
import {
  REPORT_PERIOD_LABELS,
  type Report,
  type ReportListItem,
  type ReportPeriodType,
} from '../types'

type FilterValue = 'all' | ReportPeriodType
type BusyAction = '' | ReportPeriodType | 'refresh'

const router = useRouter()

const filter = ref<FilterValue>('all')
const reports = ref<ReportListItem[]>([])
const listLoading = ref(true)
const listError = ref('')

const detail = ref<Report | null>(null)
const detailLoading = ref(false)
const listHeading = ref<HTMLElement | null>(null)
const detailHeading = ref<HTMLElement | null>(null)

async function focusDetail() {
  await nextTick()
  if (window.matchMedia('(max-width: 1080px)').matches) detailHeading.value?.focus()
}
const busyAction = ref<BusyAction>('')

const stats = computed(() => detail.value?.stats ?? {})

function formatMinutes(minutes: number): string {
  if (minutes >= 60) {
    const hours = (minutes / 60).toFixed(1).replace(/\.0$/, '')
    return `${hours} 小时`
  }
  return `${minutes} 分钟`
}

function formatDateTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}

function periodLabel(value: string): string {
  return REPORT_PERIOD_LABELS[value as ReportPeriodType] ?? value
}

async function loadList(silent = false) {
  if (!silent) {
    listLoading.value = true
    listError.value = ''
  }
  try {
    const { data } = await listReports(filter.value === 'all' ? undefined : filter.value)
    reports.value = data
  } catch (error) {
    if (!silent) {
      listError.value = getErrorMessage(error, '加载学习报告列表失败，请稍后重试')
    }
  } finally {
    if (!silent) listLoading.value = false
  }
}

async function handleFilterChange() {
  detail.value = null
  await loadList()
}

async function selectReport(reportId: number) {
  if (detailLoading.value) return
  detailLoading.value = true
  try {
    const { data } = await getReport(reportId)
    detail.value = data
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载学习报告失败，请稍后重试'))
  } finally {
    detailLoading.value = false
  }
  if (detail.value?.id === reportId) await focusDetail()
}

async function handleGenerate(periodType: ReportPeriodType, refresh = false) {
  if (busyAction.value) return
  busyAction.value = refresh ? 'refresh' : periodType
  try {
    const { data } = await generateReport({ period_type: periodType, refresh })
    detail.value = data
    ElMessage.success(refresh ? '已重新生成本期报告' : `${periodLabel(periodType)}已生成`)
    await loadList(true)
    if (!refresh) await focusDetail()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '生成学习报告失败，请稍后重试'))
  } finally {
    busyAction.value = ''
  }
}

async function handleRefreshCurrent() {
  if (!detail.value) return
  await handleGenerate(detail.value.period_type, true)
}

async function handleDelete(item: ReportListItem) {
  try {
    await ElMessageBox.confirm(
      `确定删除「${item.title}」吗？删除后不可恢复。`,
      '删除学习报告',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  try {
    await deleteReport(item.id)
    if (detail.value?.id === item.id) {
      detail.value = null
    }
    ElMessage.success('学习报告已删除')
    await loadList(true)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除学习报告失败，请稍后重试'))
  }
}

onMounted(() => {
  void loadList()
})
</script>

<template>
  <div class="page report-page">
    <section class="hero">
      <h1>学习报告</h1>
      <p>
        汇总完成单元、学习时长、练习正确率、编程通过率与知识点掌握度，由 AI 生成总结与下一步建议。
        当期报告默认复用，也可以随时重新生成以刷新数据。
      </p>
      <div class="hero-actions">
        <el-button
          type="primary"
          round
          :icon="TrendCharts"
          :loading="busyAction === 'weekly'"
          :disabled="Boolean(busyAction)"
          @click="handleGenerate('weekly')"
        >
          生成本周周报
        </el-button>
        <el-button
          round
          :icon="DataAnalysis"
          :loading="busyAction === 'stage'"
          :disabled="Boolean(busyAction)"
          @click="handleGenerate('stage')"
        >
          生成阶段报告
        </el-button>
        <ExportNoteButton />
        <el-button round :icon="Refresh" @click="router.push('/path')">返回学习路径</el-button>
      </div>
    </section>

    <el-alert
      v-if="listError"
      class="dash-alert"
      type="error"
      :closable="false"
      show-icon
      :title="listError"
    />

    <div class="report-layout">
      <section class="panel report-list-panel">
        <div class="panel-head">
          <div>
            <h2 ref="listHeading" class="panel-title" tabindex="-1">历史报告</h2>
            <p class="panel-desc">共 {{ reports.length }} 份 · 最多保留最近 30 份</p>
          </div>
          <el-button size="small" round :icon="Refresh" :loading="listLoading" @click="loadList()">
            刷新
          </el-button>
        </div>

        <el-radio-group v-model="filter" size="small" class="report-filter" @change="handleFilterChange">
          <el-radio-button value="all">全部</el-radio-button>
          <el-radio-button value="weekly">学习周报</el-radio-button>
          <el-radio-button value="stage">阶段报告</el-radio-button>
        </el-radio-group>

        <div v-if="listLoading" class="empty-state">正在加载报告列表…</div>
        <div v-else-if="!reports.length" class="empty-state">
          还没有学习报告，点击上方按钮生成第一份周报或阶段报告。
        </div>
        <div v-else class="report-list">
          <div
            v-for="item in reports"
            :key="item.id"
            class="report-list-item"
            :class="{ 'is-active': detail?.id === item.id }"
          >
            <button type="button" class="report-list-main" :aria-current="detail?.id === item.id ? 'true' : undefined" @click="selectReport(item.id)">
              <span class="report-list-title">{{ item.title }}</span>
              <span class="report-list-meta">
                <el-tag effect="plain" round size="small">
                  {{ periodLabel(item.period_type) }}
                </el-tag>
                <span>{{ item.period_start }} ~ {{ item.period_end }}</span>
              </span>
              <span class="report-list-time">{{ formatDateTime(item.created_at) }}</span>
            </button>
            <el-button
              size="small"
              round
              text
              type="danger"
              :icon="Delete"
              @click.stop="handleDelete(item)"
            >
              删除
            </el-button>
          </div>
        </div>
      </section>

      <section class="panel report-detail-panel">
        <div v-if="detailLoading" class="empty-state">正在加载报告详情…</div>
        <template v-else-if="detail">
          <button type="button" class="report-back" @click="listHeading?.focus()">返回历史报告</button>
          <div class="panel-head">
            <div>
              <h2 ref="detailHeading" class="panel-title" tabindex="-1">{{ detail.title }}</h2>
              <p class="panel-desc">
                {{ periodLabel(detail.period_type) }} · {{ detail.period_start }} ~
                {{ detail.period_end }} · 生成模型 {{ detail.model }}
              </p>
            </div>
            <el-button
              size="small"
              round
              :icon="Refresh"
              :loading="busyAction === 'refresh'"
              :disabled="Boolean(busyAction)"
              @click="handleRefreshCurrent"
            >
              重新生成本期
            </el-button>
          </div>

          <div class="report-stats">
            <div class="report-stat-card">
              <span class="report-stat-label">完成单元</span>
              <div class="report-stat-value">
                {{ stats.completed_unit_count ?? 0 }}<small> 个</small>
              </div>
              <span class="report-stat-hint">
                阶段进度 {{ stats.stage?.completed_units ?? 0 }}/{{ stats.stage?.total_units ?? 0 }}
                个单元
              </span>
            </div>
            <div class="report-stat-card">
              <span class="report-stat-label">学习时长</span>
              <div class="report-stat-value">{{ formatMinutes(stats.study_minutes ?? 0) }}</div>
              <span class="report-stat-hint">
                活跃 {{ stats.active_days ?? 0 }} 天 · 连续学习 {{ stats.streak_days ?? 0 }} 天
              </span>
            </div>
            <div class="report-stat-card">
              <span class="report-stat-label">练习正确率</span>
              <div class="report-stat-value">
                {{ stats.exercise?.accuracy ?? 0 }}<small> %</small>
              </div>
              <span class="report-stat-hint">
                作答 {{ stats.exercise?.attempts ?? 0 }} 次 · 答对
                {{ stats.exercise?.correct ?? 0 }} 次
              </span>
            </div>
            <div class="report-stat-card">
              <span class="report-stat-label">编程通过率</span>
              <div class="report-stat-value">
                {{ stats.coding?.pass_rate ?? 0 }}<small> %</small>
              </div>
              <span class="report-stat-hint">
                提交 {{ stats.coding?.submissions ?? 0 }} 次 · 通过
                {{ stats.coding?.passed ?? 0 }} 次 · 解决 {{ stats.coding?.solved ?? 0 }} 题
              </span>
            </div>
            <div class="report-stat-card">
              <span class="report-stat-label">平均掌握度</span>
              <div class="report-stat-value">
                {{ stats.mastery?.average ?? 0 }}<small> 分</small>
              </div>
              <span class="report-stat-hint">
                薄弱 {{ stats.mastery?.weak_count ?? 0 }} 个 · 已掌握
                {{ stats.mastery?.mastered_count ?? 0 }} 个
              </span>
            </div>
            <div class="report-stat-card">
              <span class="report-stat-label">资源评价</span>
              <div class="report-stat-value">
                {{ stats.resources?.rated ?? 0 }}<small> 条</small>
              </div>
              <span class="report-stat-hint">
                其中有用 {{ stats.resources?.useful ?? 0 }} 条 · 待复习错题
                {{ stats.exercise?.due_review ?? 0 }} 道
              </span>
            </div>
          </div>

          <div class="report-section">
            <h3 class="report-section-title">学习总结</h3>
            <div class="report-summary">
              <MarkdownView :content="detail.summary" />
            </div>
          </div>

          <div v-if="detail.highlights.length" class="report-section">
            <h3 class="report-section-title">本期亮点</h3>
            <div class="report-tags">
              <el-tag
                v-for="(item, index) in detail.highlights"
                :key="index"
                type="success"
                effect="light"
                round
              >
                {{ item }}
              </el-tag>
            </div>
          </div>

          <div v-if="detail.suggestions.length" class="report-section">
            <h3 class="report-section-title">下一步建议</h3>
            <div class="report-suggestions">
              <div
                v-for="(item, index) in detail.suggestions"
                :key="index"
                class="report-suggestion"
              >
                <div class="report-suggestion-title">{{ item.title }}</div>
                <div v-if="item.detail" class="report-suggestion-detail">{{ item.detail }}</div>
              </div>
            </div>
          </div>

          <div
            v-if="(stats.weak_details?.length ?? 0) || (stats.next_focus?.length ?? 0)"
            class="report-section"
          >
            <h3 class="report-section-title">薄弱知识点与下一步重点</h3>
            <div class="report-tags">
              <el-tag
                v-for="item in stats.weak_details ?? []"
                :key="item.name"
                type="warning"
                effect="light"
                round
                size="small"
              >
                {{ item.name }} · {{ item.score }} 分
              </el-tag>
              <el-tag
                v-for="name in stats.next_focus ?? []"
                :key="`focus-${name}`"
                type="primary"
                effect="plain"
                round
                size="small"
              >
                重点：{{ name }}
              </el-tag>
            </div>
          </div>

          <div v-if="stats.completed_units?.length" class="report-section">
            <h3 class="report-section-title">本期完成单元</h3>
            <div class="report-tags">
              <el-tag
                v-for="name in stats.completed_units"
                :key="name"
                effect="plain"
                round
                size="small"
              >
                {{ name }}
              </el-tag>
            </div>
          </div>
        </template>

        <div v-else class="report-empty">
          <div class="path-empty">
            <div class="path-empty-icon">
              <el-icon><DataAnalysis /></el-icon>
            </div>
            <h2 class="panel-title">选择一份报告查看详情</h2>
            <p class="panel-desc path-empty-desc">
              还没有报告的话，可以先「生成本周周报」或「生成阶段报告」。报告会汇总周期内的学习数据，并给出亮点与下一步建议。
            </p>
            <el-button
              type="primary"
              round
              :icon="TrendCharts"
              :loading="busyAction === 'weekly'"
              :disabled="Boolean(busyAction)"
              @click="handleGenerate('weekly')"
            >
              生成本周周报
            </el-button>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
