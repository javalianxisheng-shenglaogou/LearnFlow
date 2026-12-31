<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Check,
  Clock,
  Guide,
  Reading,
  Refresh,
  RefreshRight,
  VideoPlay,
  Warning,
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { generatePath, getPath, listPaths, replanPath, updateUnitStatus } from '../api/paths'
import { getErrorMessage } from '../utils/error'
import {
  LEVEL_LABELS,
  PATH_STATUS_LABELS,
  UNIT_STATUS_LABELS,
  type PathDetail,
  type PathSummary,
  type PathUnit,
  type UnitStatus,
} from '../types'

const router = useRouter()
const auth = useAuthStore()

const loading = ref(true)
const loadError = ref('')
const generating = ref(false)
const replanning = ref(false)
const updatingUnitId = ref<number | null>(null)
const detail = ref<PathDetail | null>(null)
const paths = ref<PathSummary[]>([])
const expandedUnits = ref<number[]>([])

const viewingArchived = computed(() => detail.value?.status === 'archived')

function formatMinutes(minutes: number): string {
  if (minutes >= 60) {
    const hours = (minutes / 60).toFixed(1).replace(/\.0$/, '')
    return `${hours} 小时`
  }
  return `${minutes} 分钟`
}

function unitTagType(status: UnitStatus): 'success' | 'primary' | 'info' {
  if (status === 'completed') {
    return 'success'
  }
  if (status === 'in_progress') {
    return 'primary'
  }
  return 'info'
}

function toggleUnit(unitId: number) {
  if (expandedUnits.value.includes(unitId)) {
    expandedUnits.value = expandedUnits.value.filter((id) => id !== unitId)
  } else {
    expandedUnits.value = [...expandedUnits.value, unitId]
  }
}

function goUnitResources(unitId: number) {
  router.push({ path: '/resources', query: { unit: String(unitId) } })
}

async function refreshList() {
  const { data } = await listPaths()
  paths.value = data
}

async function loadDetail(pathId: number) {
  const { data } = await getPath(pathId)
  detail.value = data
  expandedUnits.value = []
}

async function loadPage() {
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await listPaths()
    paths.value = data
    const active =
      data.find((item) => item.status === 'active' && item.goal_id === auth.activeGoal?.id) ??
      data.find((item) => item.status === 'active') ??
      data[0]
    if (active) {
      await loadDetail(active.id)
    } else {
      detail.value = null
    }
  } catch (error) {
    loadError.value = getErrorMessage(error, '加载学习路径失败')
  } finally {
    loading.value = false
  }
}

async function handleGenerate() {
  if (!auth.activeGoal) {
    ElMessage.warning('请先在学习档案中创建学习目标')
    router.push('/profile')
    return
  }
  generating.value = true
  try {
    const { data } = await generatePath(auth.activeGoal.id)
    detail.value = data
    expandedUnits.value = []
    await refreshList()
    ElMessage.success(`已生成第 ${data.version} 版学习路径`)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '生成学习路径失败'))
  } finally {
    generating.value = false
  }
}

async function handleReplan() {
  if (!detail.value) {
    return
  }
  try {
    await ElMessageBox.confirm(
      '重新规划会基于当前进度生成新版本路径：旧版本归档保留，已完成单元会被保留，并为薄弱知识点增加复习阶段。',
      '重新规划学习路径',
      { type: 'info', confirmButtonText: '开始重新规划', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  replanning.value = true
  try {
    const { data } = await replanPath(detail.value.id)
    detail.value = data
    expandedUnits.value = []
    await refreshList()
    ElMessage.success(`已生成第 ${data.version} 版学习路径`)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重新规划失败'))
  } finally {
    replanning.value = false
  }
}

async function backToActive() {
  const active = paths.value.find((item) => item.status === 'active')
  if (active) {
    await loadDetail(active.id)
  } else {
    await loadPage()
  }
}

async function changeUnitStatus(unit: PathUnit, status: UnitStatus) {
  if (!detail.value) {
    return
  }
  updatingUnitId.value = unit.id
  try {
    await updateUnitStatus(unit.id, status)
    const { data } = await getPath(detail.value.id)
    detail.value = data
    await refreshList()
    const tips: Record<UnitStatus, string> = {
      not_started: '已重置为未开始',
      in_progress: '已开始学习',
      completed: '太棒了，单元已完成',
      skipped: '已跳过该单元',
    }
    ElMessage.success(tips[status])
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '更新单元状态失败'))
  } finally {
    updatingUnitId.value = null
  }
}

onMounted(loadPage)
</script>

<template>
  <div class="page">
    <section v-if="!auth.activeGoal" class="panel">
      <div class="empty-state">
        还没有进行中的学习目标，先到学习档案创建一个目标，再回来生成学习路径。
        <div class="empty-action">
          <el-button type="primary" round @click="router.push('/profile')">去创建目标</el-button>
        </div>
      </div>
    </section>

    <template v-else>
      <section v-if="loading" class="panel">
        <div class="empty-state">正在加载学习路径…</div>
      </section>

      <section v-else-if="loadError" class="panel">
        <el-alert type="error" :title="loadError" :closable="false" show-icon />
        <div class="empty-action"><el-button @click="loadPage">重试</el-button></div>
      </section>

      <section v-else-if="!detail" class="panel path-empty">
        <div class="path-empty-icon">
          <el-icon><Guide /></el-icon>
        </div>
        <h2 class="panel-title">为「{{ auth.activeGoal.title }}」生成学习路径</h2>
        <p class="panel-desc path-empty-desc">
          根据你的学习目标、当前水平（{{ LEVEL_LABELS[auth.profile?.level ?? 'beginner'] }}）和每周
          {{ auth.profile?.weekly_hours ?? 5 }} 小时的投入，生成 3–6 个阶段的学习路线，每个单元都带知识点标签和预计时长。
        </p>
        <el-button type="primary" round size="large" :loading="generating" @click="handleGenerate">
          生成学习路径
        </el-button>
      </section>

      <template v-else>
        <section class="panel path-head">
          <div class="panel-head">
            <div>
              <div class="path-head-tags">
                <el-tag
                  :type="detail.status === 'active' ? 'success' : 'info'"
                  effect="plain"
                  round
                  size="small"
                >
                  {{ PATH_STATUS_LABELS[detail.status] }}
                </el-tag>
                <el-tag effect="plain" round size="small">第 {{ detail.version }} 版</el-tag>
                <span class="path-goal-title">{{ detail.goal_title }}</span>
              </div>
              <p class="path-summary">{{ detail.summary }}</p>
            </div>
            <div class="path-head-actions">
              <el-button v-if="viewingArchived" type="primary" plain round @click="backToActive">
                回到当前版本
              </el-button>
              <template v-else>
                <el-button :icon="Refresh" :loading="generating" round @click="handleGenerate">
                  重新生成
                </el-button>
                <el-button
                  type="primary"
                  :icon="RefreshRight"
                  :loading="replanning"
                  round
                  @click="handleReplan"
                >
                  重新规划
                </el-button>
              </template>
            </div>
          </div>

          <div class="path-progress-row">
            <el-progress
              :percentage="detail.progress_percent"
              :stroke-width="10"
              :show-text="false"
            />
            <span class="path-progress-text">{{ detail.progress_percent }}%</span>
          </div>

          <div class="path-stats">
            <div class="path-stat">
              <span class="path-stat-value">{{ detail.completed_units }} / {{ detail.total_units }}</span>
              <span class="path-stat-label">已完成单元</span>
            </div>
            <div class="path-stat">
              <span class="path-stat-value">
                {{ formatMinutes(detail.completed_minutes) }} / {{ formatMinutes(detail.total_minutes) }}
              </span>
              <span class="path-stat-label">学习时长</span>
            </div>
            <div class="path-stat">
              <span class="path-stat-value">{{ detail.stages.length }}</span>
              <span class="path-stat-label">学习阶段</span>
            </div>
            <div class="path-stat">
              <span class="path-stat-value">{{ detail.skipped_units }}</span>
              <span class="path-stat-label">已跳过单元</span>
            </div>
          </div>

          <el-alert
            v-if="viewingArchived"
            class="path-alert"
            type="info"
            :closable="false"
            show-icon
            title="正在查看历史版本，仅可浏览，不能修改单元状态"
          />
          <el-alert
            v-else
            class="path-alert"
            type="info"
            :closable="false"
            show-icon
            title="进度按未跳过单元计算；完成单元后掌握度与学习仪表盘会自动更新"
          />
        </section>

        <section class="path-stages">
          <article v-for="(stage, sIndex) in detail.stages" :key="stage.id" class="stage-card">
            <div class="stage-head">
              <div class="stage-index">{{ sIndex + 1 }}</div>
              <div class="stage-main">
                <div class="stage-title-row">
                  <h3 class="stage-title">{{ stage.title }}</h3>
                  <span class="stage-meta">
                    {{ stage.units.filter((u) => u.status === 'completed').length }}/{{ stage.units.length }}
                    单元 · {{ formatMinutes(stage.estimated_minutes) }}
                  </span>
                </div>
                <p class="stage-objective">{{ stage.objective }}</p>
                <p class="stage-acceptance">
                  <span>验收标准</span>{{ stage.acceptance_criteria }}
                </p>
              </div>
            </div>

            <div class="unit-list">
              <div
                v-for="unit in stage.units"
                :key="unit.id"
                class="unit-row"
                :class="[`is-${unit.status}`, { 'is-current': unit.id === detail.current_unit_id }]"
              >
                <div class="unit-status-dot" :class="`is-${unit.status}`">
                  <el-icon v-if="unit.status === 'completed'"><Check /></el-icon>
                  <el-icon v-else-if="unit.status === 'in_progress'"><VideoPlay /></el-icon>
                  <el-icon v-else-if="unit.status === 'skipped'"><Warning /></el-icon>
                  <span v-else>{{ sIndex + 1 }}.{{ unit.order_no }}</span>
                </div>

                <div class="unit-main">
                  <div class="unit-title-row">
                    <span class="unit-title">{{ unit.title }}</span>
                    <el-tag
                      v-if="unit.id === detail.current_unit_id"
                      type="primary"
                      effect="light"
                      round
                      size="small"
                    >
                      当前推荐
                    </el-tag>
                    <el-tag :type="unitTagType(unit.status)" effect="plain" round size="small">
                      {{ UNIT_STATUS_LABELS[unit.status] }}
                    </el-tag>
                  </div>
                  <div class="unit-meta">
                    <span class="unit-minutes">
                      <el-icon><Clock /></el-icon>{{ formatMinutes(unit.estimated_minutes) }}
                    </span>
                    <span v-for="kp in unit.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
                  </div>
                  <ul v-if="expandedUnits.includes(unit.id)" class="unit-objectives">
                    <li v-for="objective in unit.objectives" :key="objective">{{ objective }}</li>
                  </ul>
                  <button type="button" class="unit-toggle" @click="toggleUnit(unit.id)">
                    {{ expandedUnits.includes(unit.id) ? '收起学习目标' : '查看学习目标' }}
                  </button>
                </div>

                <div class="unit-actions">
                  <el-button size="small" text :icon="Reading" @click="goUnitResources(unit.id)">
                    资源
                  </el-button>
                  <template v-if="!viewingArchived">
                    <template v-if="unit.status === 'not_started'">
                      <el-button
                        size="small"
                        type="primary"
                        round
                        :loading="updatingUnitId === unit.id"
                        @click="changeUnitStatus(unit, 'in_progress')"
                      >
                        开始学习
                      </el-button>
                      <el-button size="small" text @click="changeUnitStatus(unit, 'skipped')">
                        跳过
                      </el-button>
                    </template>
                    <template v-else-if="unit.status === 'in_progress'">
                      <el-button
                        size="small"
                        type="success"
                        round
                        :loading="updatingUnitId === unit.id"
                        @click="changeUnitStatus(unit, 'completed')"
                      >
                        完成单元
                      </el-button>
                      <el-button size="small" text @click="changeUnitStatus(unit, 'skipped')">
                        跳过
                      </el-button>
                    </template>
                    <template v-else-if="unit.status === 'completed'">
                      <el-button
                        size="small"
                        round
                        :loading="updatingUnitId === unit.id"
                        @click="changeUnitStatus(unit, 'in_progress')"
                      >
                        重新打开
                      </el-button>
                    </template>
                    <template v-else>
                      <el-button
                        size="small"
                        round
                        :loading="updatingUnitId === unit.id"
                        @click="changeUnitStatus(unit, 'in_progress')"
                      >
                        恢复学习
                      </el-button>
                    </template>
                  </template>
                </div>
              </div>
            </div>
          </article>
        </section>

        <section v-if="paths.length > 1" class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">版本历史</h2>
              <p class="panel-desc">重新规划不会删除历史记录，旧版本会归档保留</p>
            </div>
          </div>
          <div
            v-for="item in paths"
            :key="item.id"
            class="version-item"
            :class="{ 'is-current': item.id === detail.id }"
          >
            <div class="version-main">
              <div class="version-title-row">
                <span class="version-title">第 {{ item.version }} 版</span>
                <el-tag
                  :type="item.status === 'active' ? 'success' : 'info'"
                  effect="plain"
                  round
                  size="small"
                >
                  {{ PATH_STATUS_LABELS[item.status] }}
                </el-tag>
              </div>
              <p class="version-summary">{{ item.summary }}</p>
              <div class="version-meta">
                完成 {{ item.completed_units }}/{{ item.total_units }} 单元 · 进度
                {{ item.progress_percent }}% · 创建于 {{ item.created_at.slice(0, 10) }}
              </div>
            </div>
            <el-button v-if="item.id !== detail.id" size="small" round @click="loadDetail(item.id)">
              查看
            </el-button>
            <el-tag v-else effect="plain" round size="small">正在查看</el-tag>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>
