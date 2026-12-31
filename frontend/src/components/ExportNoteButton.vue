<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Download } from '@element-plus/icons-vue'
import { downloadStudyNote, generateStudyNote } from '../api/notes'
import { getErrorMessage } from '../utils/error'
import {
  NOTE_WINDOW_MAX_DAYS,
  NOTE_WINDOW_MIN_DAYS,
  NOTE_WINDOW_PRESETS,
  noteWindowLabel,
  type NoteOptions,
} from '../types'

const DEFAULT_OPTIONS: NoteOptions = {
  include_recent: true,
  include_wrong: true,
  include_weak: true,
  include_chat: false,
  include_favorites: false,
}
const STORAGE_KEY = 'alc.note-window-days'
const QUICK_DAYS = [3, 5, 60, 90, 180]

function clampDays(value: number): number {
  return Math.max(NOTE_WINDOW_MIN_DAYS, Math.min(NOTE_WINDOW_MAX_DAYS, value))
}

function loadSavedWindow(): number {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === null) return 7
    const raw = Number(saved)
    if (Number.isInteger(raw) && raw >= 0 && raw <= NOTE_WINDOW_MAX_DAYS) return raw
  } catch {
    // localStorage 不可用时使用默认窗口
  }
  return 7
}

function saveWindow(days: number) {
  try {
    localStorage.setItem(STORAGE_KEY, String(days))
  } catch {
    // 忽略持久化失败
  }
}

const busy = ref(false)
const lastWindow = ref<number>(loadSavedWindow())
const lastLabel = computed(() => noteWindowLabel(lastWindow.value))

const customVisible = ref(false)
const customDays = ref<number>(clampDays(lastWindow.value || 7))

async function exportNote(windowDays: number, refresh = false) {
  if (busy.value) return
  lastWindow.value = windowDays
  saveWindow(windowDays)
  busy.value = true
  try {
    const { data } = await generateStudyNote({
      window_days: windowDays,
      options: { ...DEFAULT_OPTIONS },
      refresh,
    })
    const filename = await downloadStudyNote(data.id, 'md')
    if (data.is_degraded) {
      ElMessage.warning(`AI 暂不可用，已使用本地模板生成并导出 ${filename}`)
    } else if (data.is_reused) {
      ElMessage.success(`已导出 ${filename}（复用今日快照，可重新生成并导出以刷新）`)
    } else {
      ElMessage.success(`已导出 ${filename}`)
    }
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '导出学习笔记失败，请稍后重试'))
  } finally {
    busy.value = false
  }
}

function handleCommand(command: string) {
  if (busy.value) return
  if (command === 'custom') {
    customDays.value = clampDays(lastWindow.value || 7)
    customVisible.value = true
    return
  }
  if (command === 'refresh') {
    void exportNote(lastWindow.value, true)
    return
  }
  void exportNote(Number(command))
}

function confirmCustom() {
  const days = Number(customDays.value)
  if (!Number.isInteger(days) || days < NOTE_WINDOW_MIN_DAYS || days > NOTE_WINDOW_MAX_DAYS) {
    ElMessage.warning(`请输入 ${NOTE_WINDOW_MIN_DAYS}–${NOTE_WINDOW_MAX_DAYS} 之间的整数天数`)
    return
  }
  customVisible.value = false
  void exportNote(days)
}
</script>

<template>
  <el-dropdown trigger="click" :disabled="busy" @command="handleCommand">
    <el-button round size="small" :icon="Download" :loading="busy">导出学习笔记</el-button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-for="item in NOTE_WINDOW_PRESETS" :key="item" :command="String(item)">
          导出{{ noteWindowLabel(item) }}笔记（.md）
        </el-dropdown-item>
        <el-dropdown-item command="custom">自定义天数…</el-dropdown-item>
        <el-dropdown-item divided command="refresh">
          重新生成并导出（{{ lastLabel }}）
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>

  <el-dialog v-model="customVisible" title="自定义导出范围" width="420px" append-to-body>
    <p class="note-custom-tip">选择要纳入笔记的学习记录时间范围（最近 1–365 天）。</p>
    <div class="note-custom-row">
      <span>最近</span>
      <el-input-number
        v-model="customDays"
        aria-label="近多少天"
        :min="NOTE_WINDOW_MIN_DAYS"
        :max="NOTE_WINDOW_MAX_DAYS"
        :step="1"
        step-strictly
      />
      <span>天的学习记录</span>
    </div>
    <div class="note-custom-quick">
      <el-button
        v-for="day in QUICK_DAYS"
        :key="day"
        size="small"
        round
        :type="customDays === day ? 'primary' : 'default'"
        @click="customDays = day"
      >
        {{ day }} 天
      </el-button>
    </div>
    <template #footer>
      <el-button @click="customVisible = false">取消</el-button>
      <el-button type="primary" :loading="busy" @click="confirmCustom">生成并导出</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.note-custom-tip {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}

.note-custom-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.note-custom-quick {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}

.note-custom-quick .el-button + .el-button {
  margin-left: 0;
}
</style>
