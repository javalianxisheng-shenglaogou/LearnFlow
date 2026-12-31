<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, EditPen, Refresh } from '@element-plus/icons-vue'
import ExerciseCard from '../components/ExerciseCard.vue'
import {
  deleteWrongQuestion,
  getExerciseMeta,
  listWrongQuestions,
  updateWrongQuestion,
} from '../api/exercises'
import { getErrorMessage } from '../utils/error'
import {
  DIFFICULTY_LABELS,
  EXERCISE_TYPE_LABELS,
  type AttemptResult,
  type ExerciseMeta,
  type WrongQuestion,
} from '../types'

const router = useRouter()

const meta = ref<ExerciseMeta | null>(null)
const items = ref<WrongQuestion[]>([])
const loading = ref(true)
const error = ref('')

const kpFilter = ref('')
const dueOnly = ref(false)
const includeMastered = ref(false)
const expandedId = ref<number | null>(null)

const kpOptions = computed(() => {
  const names: string[] = []
  for (const kp of meta.value?.knowledge_points ?? []) {
    if (!names.includes(kp.name)) names.push(kp.name)
  }
  for (const item of items.value) {
    for (const kp of item.exercise.knowledge_points ?? []) {
      if (!names.includes(kp)) names.push(kp)
    }
  }
  return names
})

function resetFilters() {
  kpFilter.value = ''
  dueOnly.value = false
  includeMastered.value = false
  void load()
}

async function refreshMeta() {
  try {
    const { data } = await getExerciseMeta()
    meta.value = data
  } catch {
    // 后台刷新统计失败不影响列表展示
  }
}

async function load(silent = false) {
  if (!silent) {
    loading.value = true
    error.value = ''
  }
  try {
    const params: { knowledge_point?: string; include_mastered?: boolean; due_only?: boolean } = {}
    if (kpFilter.value) params.knowledge_point = kpFilter.value
    if (includeMastered.value) params.include_mastered = true
    if (dueOnly.value) params.due_only = true
    const [listRes, metaRes] = await Promise.all([listWrongQuestions(params), getExerciseMeta()])
    items.value = listRes.data
    meta.value = metaRes.data
    if (expandedId.value !== null && !listRes.data.some((item) => item.id === expandedId.value)) {
      expandedId.value = null
    }
  } catch (err) {
    if (!silent) {
      error.value = getErrorMessage(err, '加载错题本失败，请稍后重试')
    }
  } finally {
    if (!silent) loading.value = false
  }
}

function toggleExpand(id: number) {
  expandedId.value = expandedId.value === id ? null : id
}

function handleItemSubmitted(item: WrongQuestion, result: AttemptResult) {
  const updated = result.wrong_question
  if (updated) {
    const index = items.value.findIndex((entry) => entry.id === item.id)
    if (index >= 0) {
      items.value[index] = {
        ...items.value[index],
        review_count: updated.review_count,
        wrong_count: updated.wrong_count,
        mastered: updated.mastered,
        next_review_at: updated.next_review_at,
        last_wrong_at: updated.last_wrong_at,
        due: updated.due,
      }
    }
  }
  void refreshMeta()
}

async function toggleMastered(item: WrongQuestion) {
  try {
    const { data } = await updateWrongQuestion(item.id, !item.mastered)
    if (data.mastered && !includeMastered.value) {
      items.value = items.value.filter((entry) => entry.id !== item.id)
      if (expandedId.value === item.id) expandedId.value = null
      ElMessage.success('已标记为掌握，移出错题本默认列表')
    } else {
      const index = items.value.findIndex((entry) => entry.id === item.id)
      if (index >= 0) items.value[index] = { ...items.value[index], ...data }
      ElMessage.success(data.mastered ? '已标记为掌握' : '已重新加入复习')
    }
    void refreshMeta()
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '更新错题状态失败'))
  }
}

async function removeItem(item: WrongQuestion) {
  try {
    await ElMessageBox.confirm('确定从错题本移除这道题吗？移除后不影响已生成的题目与作答记录。', '移除错题', {
      type: 'warning',
      confirmButtonText: '移除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return
  }
  try {
    await deleteWrongQuestion(item.id)
    items.value = items.value.filter((entry) => entry.id !== item.id)
    if (expandedId.value === item.id) expandedId.value = null
    ElMessage.success('错题已移除')
    void refreshMeta()
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '移除错题失败'))
  }
}

function formatDate(value: string | null): string {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}

onMounted(() => {
  load()
})
</script>

<template>
  <div class="page wrong-page">
    <section class="hero">
      <h1>错题本</h1>
      <p>
        答错的题目会自动收录到这里。重做并连续答对 3 次后标记为已掌握；
        也可以按知识点筛选、只看今日待复习，或手动移除已经不需要再练的题目。
      </p>
      <div class="hero-actions">
        <el-button type="primary" round :icon="EditPen" @click="router.push('/exercises')">
          去练习中心
        </el-button>
        <el-button round :icon="Refresh" :loading="loading" @click="load()">刷新错题本</el-button>
      </div>
    </section>

    <div v-if="meta" class="dash-stats wrong-stats">
      <div class="dash-stat-card">
        <span class="dash-stat-label">待巩固错题</span>
        <div class="dash-stat-value">{{ meta?.wrong_count ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">已掌握的错题默认不显示</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">今日待复习</span>
        <div class="dash-stat-value">{{ meta?.due_count ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">到期题目优先复习</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">当前筛选结果</span>
        <div class="dash-stat-value">{{ items.length }}<small> 道</small></div>
        <span class="dash-stat-hint">可按知识点与复习状态筛选</span>
      </div>
    </div>

    <el-alert
      v-if="error"
      class="dash-alert"
      type="error"
      :closable="false"
      show-icon
      :title="error"
    />

    <section class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">错题列表</h2>
          <p class="panel-desc">点击「重做」可原地重新作答，提交后立即更新复习计划与掌握度</p>
        </div>
        <div class="wrong-filters">
          <el-select
            v-model="kpFilter"
            placeholder="全部知识点"
            clearable
            size="small"
            class="wrong-filter-select"
            @change="load()"
          >
            <el-option v-for="name in kpOptions" :key="name" :value="name" :label="name" />
          </el-select>
          <el-switch v-model="dueOnly" size="small" active-text="只看今日待复习" @change="load()" />
          <el-switch
            v-model="includeMastered"
            size="small"
            active-text="显示已掌握"
            @change="load()"
          />
        </div>
      </div>

      <div v-if="loading" class="empty-state">正在加载错题…</div>
      <div v-else-if="error && !items.length" class="empty-state">
        <el-button @click="load()">重试加载错题</el-button>
      </div>
      <div v-else-if="!items.length" class="empty-state">
        <template v-if="kpFilter || dueOnly || includeMastered">
          当前筛选条件下没有错题，试试切换筛选条件。
        </template>
        <template v-else>
          错题本还是空的。去练习中心做几道题，答错的题目会自动收录到这里。
        </template>
        <div class="empty-action">
          <el-button v-if="kpFilter || dueOnly || includeMastered" @click="resetFilters">清除筛选</el-button>
          <el-button v-else type="primary" round @click="router.push('/exercises')">去练习</el-button>
        </div>
      </div>

      <div v-else class="wrong-list">
        <div
          v-for="item in items"
          :key="item.id"
          class="wrong-item"
          :class="{ 'is-mastered': item.mastered, 'is-due': item.due && !item.mastered }"
        >
          <div class="wrong-head">
            <div class="wrong-tags">
              <el-tag v-if="item.due && !item.mastered" type="danger" size="small" effect="dark" round>
                今日待复习
              </el-tag>
              <el-tag v-if="item.mastered" type="success" size="small" effect="light" round>
                已掌握
              </el-tag>
              <el-tag size="small" effect="plain" round>
                {{ EXERCISE_TYPE_LABELS[item.exercise.type] ?? item.exercise.type }}
              </el-tag>
              <el-tag size="small" effect="light" round>
                {{ DIFFICULTY_LABELS[item.exercise.difficulty] ?? item.exercise.difficulty }}
              </el-tag>
              <span v-for="kp in item.exercise.knowledge_points" :key="kp" class="kp-tag">
                {{ kp }}
              </span>
            </div>
            <div class="wrong-actions">
              <el-button
                size="small"
                round
                type="primary"
                plain
                :icon="EditPen"
                @click="toggleExpand(item.id)"
              >
                {{ expandedId === item.id ? '收起' : '重做' }}
              </el-button>
              <el-button size="small" round @click="toggleMastered(item)">
                {{ item.mastered ? '重新加入复习' : '标记已掌握' }}
              </el-button>
              <el-button
                size="small"
                round
                type="danger"
                plain
                :icon="Delete"
                @click="removeItem(item)"
              >
                移除
              </el-button>
            </div>
          </div>

          <div class="wrong-stem">{{ item.exercise.stem }}</div>

          <div class="wrong-meta">
            <span>答错 {{ item.wrong_count }} 次</span>
            <span>已复习答对 {{ item.review_count }} 次</span>
            <span v-if="item.mastered">已掌握，无需复习</span>
            <span v-else-if="item.next_review_at">下次复习：{{ formatDate(item.next_review_at) }}</span>
            <span v-else>可随时复习</span>
          </div>

          <div v-if="expandedId === item.id" class="wrong-redo">
            <ExerciseCard
              :key="item.id"
              :exercise="item.exercise"
              @submitted="handleItemSubmitted(item, $event)"
            />
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
