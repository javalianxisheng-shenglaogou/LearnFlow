<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Collection, EditPen, MagicStick, Refresh } from '@element-plus/icons-vue'
import ExerciseCard from '../components/ExerciseCard.vue'
import { generateExercises, getExerciseMeta } from '../api/exercises'
import { getAdaptivePlan } from '../api/progress'
import { getErrorMessage } from '../utils/error'
import {
  DIFFICULTY_OPTIONS,
  EXERCISE_TYPES,
  EXERCISE_TYPE_LABELS,
  type AdaptivePlan,
  type AttemptResult,
  type DifficultyOption,
  type Exercise,
  type ExerciseGeneratePayload,
  type ExerciseMeta,
  type ExerciseType,
} from '../types'

const router = useRouter()

const meta = ref<ExerciseMeta | null>(null)
const metaLoading = ref(true)
const metaError = ref('')

const scope = ref<string>('__current__')
const difficulty = ref<DifficultyOption>('mixed')
const types = ref<ExerciseType[]>([])
const count = ref(5)
const reuse = ref(true)
const adaptive = ref(false)
const plan = ref<AdaptivePlan | null>(null)
const generating = ref(false)

const exercises = ref<Exercise[]>([])
const answered = ref<Record<number, AttemptResult>>({})
const generatedOnce = ref(false)

const currentUnit = computed(() => meta.value?.current_unit ?? null)
const knowledgePointOptions = computed(() => meta.value?.knowledge_points ?? [])
const answeredCount = computed(
  () => exercises.value.filter((item) => answered.value[item.id]).length,
)
const correctCount = computed(
  () => exercises.value.filter((item) => answered.value[item.id]?.is_correct).length,
)

async function loadMeta(silent = false) {
  if (!silent) {
    metaLoading.value = true
    metaError.value = ''
  }
  try {
    const { data } = await getExerciseMeta()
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
      metaError.value = getErrorMessage(error, '加载练习信息失败，请稍后重试')
    }
  } finally {
    if (!silent) metaLoading.value = false
  }
}

async function handleGenerate() {
  if (generating.value) return
  generating.value = true
  try {
    const payload: ExerciseGeneratePayload = {
      reuse: reuse.value,
    }
    if (types.value.length) {
      payload.types = [...types.value]
    }
    if (adaptive.value) {
      payload.adaptive = true
    } else {
      payload.difficulty = difficulty.value
      payload.count = count.value
      if (scope.value === '__current__') {
        if (currentUnit.value) payload.unit_id = currentUnit.value.id
      } else if (scope.value) {
        payload.knowledge_point = scope.value
      }
    }
    const { data } = await generateExercises(payload)
    exercises.value = data
    answered.value = {}
    generatedOnce.value = true
    if (data.length === 0) {
      ElMessage.warning('没有生成题目，请调整条件后重试')
    } else {
      ElMessage.success(`已准备 ${data.length} 道题，开始作答吧`)
    }
    void loadMeta(true)
    void loadPlan()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '生成练习失败，请稍后重试'))
  } finally {
    generating.value = false
  }
}

function difficultyText(value: string): string {
  const labels: Record<string, string> = {
    easy: '简单',
    medium: '中等',
    hard: '困难',
    mixed: '混合',
  }
  return labels[value] ?? value
}

async function loadPlan() {
  try {
    const { data } = await getAdaptivePlan()
    plan.value = data
  } catch {
    plan.value = null
  }
}

async function applyRecommendation() {
  if (!plan.value) await loadPlan()
  if (!plan.value) {
    ElMessage.warning('暂时无法获取自适应推荐，请稍后重试')
    return
  }
  adaptive.value = true
  ElMessage.success('已开启自适应出题，将按掌握度推荐知识点、题量与难度')
}

function handleSubmitted(result: AttemptResult) {
  answered.value = { ...answered.value, [result.exercise_id]: result }
  void loadMeta(true)
}

onMounted(() => {
  loadMeta()
  loadPlan()
})
</script>

<template>
  <div class="page exercise-page">
    <section class="hero">
      <h1>练习中心</h1>
      <p>
        按当前学习单元或指定知识点出题，覆盖单选、多选、判断、填空与简答。客观题即时判分，
        简答题按评分要点给出反馈，错题自动进入错题本并安排复习。
      </p>
      <div class="hero-actions">
        <el-button
          type="primary"
          round
          :icon="MagicStick"
          :loading="generating"
          @click="handleGenerate"
        >
          {{ exercises.length ? '再来一组' : '生成练习' }}
        </el-button>
        <el-button round :icon="Collection" @click="router.push('/wrong-questions')">
          错题本（{{ meta?.wrong_count ?? 0 }}）
        </el-button>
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

    <section class="panel exercise-config-panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">出题设置</h2>
          <p class="panel-desc">选择出题范围、难度、题型与数量，生成后逐题作答并查看解析</p>
        </div>
        <el-button size="small" round :icon="Refresh" :loading="metaLoading" @click="loadMeta()">
          刷新
        </el-button>
      </div>

      <div class="adaptive-hint">
        <div class="adaptive-hint-main">
          <div class="adaptive-hint-title">自适应推荐</div>
          <div class="adaptive-hint-text">
            <template v-if="plan">
              推荐练习「{{ plan.suggested_exercise.knowledge_point }}」：
              {{ plan.suggested_exercise.count }} 题 ·
              {{ difficultyText(plan.suggested_exercise.difficulty) }}难度。
              {{ plan.suggested_exercise.reason }}
            </template>
            <template v-else>
              正在根据掌握度生成推荐，也可以直接开启下方「自适应出题」。
            </template>
          </div>
        </div>
        <el-button size="small" round type="primary" plain @click="applyRecommendation">
          应用推荐
        </el-button>
      </div>

      <div class="exercise-form">
        <div class="exercise-field">
          <label class="exercise-field-label">出题范围</label>
          <el-select
            v-model="scope"
            placeholder="选择知识点"
            :disabled="adaptive || metaLoading"
          >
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
          <el-select v-model="difficulty" :disabled="adaptive">
            <el-option
              v-for="item in DIFFICULTY_OPTIONS"
              :key="item.value"
              :value="item.value"
              :label="item.label"
            />
          </el-select>
        </div>

        <div class="exercise-field">
          <label class="exercise-field-label">题型（不选为全部）</label>
          <el-select v-model="types" multiple collapse-tags placeholder="全部题型">
            <el-option
              v-for="item in EXERCISE_TYPES"
              :key="item"
              :value="item"
              :label="EXERCISE_TYPE_LABELS[item]"
            />
          </el-select>
        </div>

        <div class="exercise-field">
          <label class="exercise-field-label">题目数量</label>
          <el-input-number
            v-model="count"
            :min="1"
            :max="10"
            controls-position="right"
            :disabled="adaptive"
          />
        </div>
      </div>

      <div class="exercise-form-foot">
        <div class="exercise-foot-switches">
          <div class="exercise-reuse">
            <el-switch v-model="adaptive" size="small" />
            <span>自适应出题：按掌握度推荐知识点、题量与难度（开启后忽略上方手动设置）</span>
          </div>
          <div class="exercise-reuse">
            <el-switch v-model="reuse" size="small" />
            <span>优先复用该知识点下尚未作答的旧题</span>
          </div>
        </div>
        <el-button type="primary" round :icon="MagicStick" :loading="generating" @click="handleGenerate">
          生成练习
        </el-button>
      </div>
    </section>

    <section v-if="generatedOnce" class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">本次练习</h2>
          <p class="panel-desc">
            共 {{ exercises.length }} 题 · 已答 {{ answeredCount }} 题 · 答对 {{ correctCount }} 题
          </p>
        </div>
        <el-progress
          v-if="exercises.length"
          class="exercise-progress"
          :percentage="Math.round((answeredCount / exercises.length) * 100)"
          :stroke-width="8"
          :show-text="false"
        />
      </div>

      <div v-if="!exercises.length" class="empty-state">
        没有生成题目，请调整出题条件后重试。
      </div>
      <div v-else class="exercise-list">
        <div v-for="(exercise, index) in exercises" :key="exercise.id" class="exercise-item">
          <div class="exercise-index">第 {{ index + 1 }} 题</div>
          <ExerciseCard :exercise="exercise" @submitted="handleSubmitted" />
        </div>
      </div>
    </section>

    <section v-else class="panel">
      <div class="path-empty">
        <div class="path-empty-icon">
          <el-icon><EditPen /></el-icon>
        </div>
        <h2 class="panel-title">还没有开始练习</h2>
        <p class="panel-desc path-empty-desc">
          {{
            currentUnit
              ? `当前推荐单元「${currentUnit.title}」，知识点：${currentUnit.knowledge_points.join('、')}。点击下方按钮即可生成练习。`
              : '还没有学习路径也可以直接按知识点练习；生成路径后会自动匹配当前学习单元。'
          }}
        </p>
        <el-button type="primary" round :icon="MagicStick" :loading="generating" @click="handleGenerate">
          {{ adaptive ? '按自适应推荐生成题目' : `按当前设置生成 ${count} 道题` }}
        </el-button>
      </div>
    </section>

    <div v-if="meta" class="dash-stats exercise-stats">
      <div class="dash-stat-card">
        <span class="dash-stat-label">累计题目</span>
        <div class="dash-stat-value">{{ meta?.total_exercises ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">同一知识点会优先复用未作答旧题</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">作答次数</span>
        <div class="dash-stat-value">{{ meta?.total_attempts ?? 0 }}<small> 次</small></div>
        <span class="dash-stat-hint">答对 {{ meta?.correct_attempts ?? 0 }} 次</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">正确率</span>
        <div class="dash-stat-value">{{ meta?.accuracy ?? 0 }}<small> %</small></div>
        <span class="dash-stat-hint">按全部作答记录统计</span>
      </div>
      <router-link class="dash-stat-card dash-stat-clickable" to="/wrong-questions">
        <span class="dash-stat-label">待复习错题</span>
        <div class="dash-stat-value">{{ meta?.due_count ?? 0 }}<small> 道</small></div>
        <span class="dash-stat-hint">错题本共 {{ meta?.wrong_count ?? 0 }} 道待巩固</span>
      </router-link>
    </div>
  </div>
</template>
