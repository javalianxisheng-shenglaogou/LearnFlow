<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Clock, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import {
  finishTimer,
  getTimerState,
  manualStudyTime,
  pauseTimer,
  resumeTimer,
  startTimer,
} from '../api/progress'
import { getResourceMeta } from '../api/resources'
import { getErrorMessage } from '../utils/error'
import {
  TIMER_SOURCE_LABELS,
  TIMER_STATUS_LABELS,
  type ResourceMetaUnit,
  type TimerState,
} from '../types'

const emit = defineEmits<{ (e: 'changed'): void }>()

const state = ref<TimerState | null>(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const units = ref<ResourceMetaUnit[]>([])
const selectedUnitId = ref<number | null>(null)
const note = ref('')
const manualMinutes = ref(25)
const manualNote = ref('')
const nowMs = ref(Date.now())
const fetchedAt = ref(Date.now())
let tickHandle: number | null = null

const active = computed(() => state.value?.active ?? null)
const activeElapsed = computed(() => {
  const item = active.value
  if (!item) return 0
  if (item.status === 'running') {
    return item.elapsed_seconds + Math.max(0, Math.floor((nowMs.value - fetchedAt.value) / 1000))
  }
  return item.elapsed_seconds
})
const elapsedText = computed(() => formatClock(activeElapsed.value))

function formatClock(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  const pad = (num: number) => String(num).padStart(2, '0')
  return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(rest)}` : `${pad(minutes)}:${pad(rest)}`
}

function formatDateTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}

function applyState(next: TimerState) {
  state.value = next
  fetchedAt.value = Date.now()
  nowMs.value = fetchedAt.value
}

async function loadState(silent = false) {
  if (!silent) {
    loading.value = true
    error.value = ''
  }
  try {
    const { data } = await getTimerState()
    applyState(data)
  } catch (err) {
    if (!silent) {
      error.value = getErrorMessage(err, '加载学习计时失败，请稍后重试')
    }
  } finally {
    if (!silent) loading.value = false
  }
}

async function loadUnits() {
  try {
    const { data } = await getResourceMeta()
    units.value = data.units
    if (selectedUnitId.value == null && data.current_unit) {
      selectedUnitId.value = data.current_unit.id
    }
  } catch {
    units.value = []
  }
}

async function handleStart() {
  if (busy.value) return
  busy.value = true
  try {
    const { data } = await startTimer(selectedUnitId.value)
    applyState(data)
    ElMessage.success('开始计时，专注学习吧')
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '开始计时失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

async function handlePause() {
  if (busy.value) return
  busy.value = true
  try {
    const { data } = await pauseTimer()
    applyState(data)
    ElMessage.success('已暂停计时')
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '暂停计时失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

async function handleResume() {
  if (busy.value) return
  busy.value = true
  try {
    const { data } = await resumeTimer()
    applyState(data)
    ElMessage.success('继续计时')
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '继续计时失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

async function handleFinish() {
  if (busy.value) return
  busy.value = true
  try {
    const { data } = await finishTimer(note.value.trim())
    note.value = ''
    await loadState(true)
    ElMessage.success(data.message)
    emit('changed')
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '结束计时失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

async function handleManual() {
  if (busy.value) return
  const minutes = Math.round(Number(manualMinutes.value) || 0)
  if (minutes < 1 || minutes > 600) {
    ElMessage.warning('补录时长需在 1–600 分钟之间')
    return
  }
  busy.value = true
  try {
    const { data } = await manualStudyTime(minutes, selectedUnitId.value, manualNote.value.trim())
    manualNote.value = ''
    await loadState(true)
    ElMessage.success(data.message)
    emit('changed')
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '补录学习时长失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void loadState()
  void loadUnits()
  tickHandle = window.setInterval(() => {
    nowMs.value = Date.now()
  }, 1000)
})

onBeforeUnmount(() => {
  if (tickHandle != null) {
    window.clearInterval(tickHandle)
    tickHandle = null
  }
})
</script>

<template>
  <section class="panel timer-panel">
    <div class="panel-head">
      <div>
        <h2 class="panel-title">学习计时</h2>
        <p class="panel-desc">开始计时或手动补录，学习时长会同步到仪表盘与学习报告</p>
      </div>
      <div class="timer-totals">
        <span class="timer-total-chip">今日 {{ state?.today_minutes ?? 0 }} 分钟</span>
        <span class="timer-total-chip">本周 {{ state?.week_minutes ?? 0 }} 分钟</span>
      </div>
    </div>

    <el-alert
      v-if="error"
      type="error"
      :closable="false"
      show-icon
      :title="error"
    />

    <div class="timer-body">
      <div
        class="timer-display"
        :class="{
          'is-running': active?.status === 'running',
          'is-paused': active?.status === 'paused',
        }"
      >
        <div class="timer-clock">{{ active ? elapsedText : '00:00' }}</div>
        <div class="timer-status">
          <template v-if="active">
            <el-tag
              :type="active.status === 'running' ? 'success' : 'warning'"
              effect="light"
              round
              size="small"
            >
              {{ TIMER_STATUS_LABELS[active.status] }}
            </el-tag>
            <span v-if="active.unit_title" class="timer-unit">{{ active.unit_title }}</span>
          </template>
          <span v-else class="timer-idle">还没有进行中的计时</span>
        </div>
      </div>

      <div class="timer-controls">
        <div class="exercise-field">
          <label class="exercise-field-label">关联学习单元（可选）</label>
          <el-select
            v-model="selectedUnitId"
            placeholder="不关联具体单元"
            clearable
            :disabled="Boolean(active) || loading"
          >
            <el-option
              v-for="unit in units"
              :key="unit.id"
              :value="unit.id"
              :label="unit.title"
            />
          </el-select>
        </div>
        <div v-if="active" class="exercise-field">
          <label class="exercise-field-label">结束备注（可选）</label>
          <el-input
            v-model="note"
            maxlength="200"
            placeholder="例如：学习循环与条件判断"
            :disabled="busy"
          />
        </div>
        <div class="timer-actions">
          <template v-if="!active">
            <el-button
              type="primary"
              round
              :icon="VideoPlay"
              :loading="busy"
              :disabled="loading"
              @click="handleStart"
            >
              开始学习
            </el-button>
          </template>
          <template v-else>
            <el-button
              v-if="active.status === 'running'"
              round
              :icon="VideoPause"
              :loading="busy"
              @click="handlePause"
            >
              暂停
            </el-button>
            <el-button
              v-else
              type="primary"
              round
              :icon="VideoPlay"
              :loading="busy"
              @click="handleResume"
            >
              继续
            </el-button>
            <el-button
              type="danger"
              plain
              round
              :icon="Clock"
              :loading="busy"
              @click="handleFinish"
            >
              结束并记录
            </el-button>
          </template>
        </div>
      </div>
    </div>

    <details class="timer-manual">
      <summary class="timer-manual-title">手动补录学习时长</summary>
      <div class="timer-manual-form">
        <el-input-number
          v-model="manualMinutes"
          :min="1"
          :max="600"
          controls-position="right"
        />
        <el-input
          v-model="manualNote"
          maxlength="200"
          placeholder="备注（可选），如：复习错题本"
        />
        <el-button round :loading="busy" @click="handleManual">补录</el-button>
      </div>
    </details>

    <div v-if="state?.recent?.length" class="timer-recent">
      <div class="timer-recent-title">最近记录</div>
      <div v-for="item in state.recent" :key="item.id" class="timer-recent-item">
        <span class="timer-recent-dot" :class="`is-${item.source}`"></span>
        <div class="timer-recent-main">
          <div class="timer-recent-text">
            {{ item.unit_title || '自主学习' }} · {{ item.minutes }} 分钟
            <span class="timer-recent-source">
              {{ TIMER_SOURCE_LABELS[item.source] ?? item.source }}
            </span>
          </div>
          <div class="timer-recent-meta">
            {{ formatDateTime(item.ended_at || item.created_at) }}
            <template v-if="item.note"> · {{ item.note }}</template>
          </div>
        </div>
      </div>
    </div>
    <div v-else class="empty-state">还没有学习记录，点击「开始学习」或手动补录。</div>
  </section>
</template>
