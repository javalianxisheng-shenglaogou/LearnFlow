<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { appealAttempt, submitAnswer } from '../api/exercises'
import { getErrorMessage } from '../utils/error'
import {
  DIFFICULTY_LABELS,
  EXERCISE_TYPE_LABELS,
  type AttemptResult,
  type Exercise,
} from '../types'

const props = defineProps<{ exercise: Exercise }>()
const emit = defineEmits<{ (e: 'submitted', result: AttemptResult): void }>()

const choice = ref('')
const multiChoice = ref<string[]>([])
const judgeChoice = ref('')
const textAnswer = ref('')
const submitting = ref(false)
const result = ref<AttemptResult | null>(null)
const appealed = ref(false)
const appealing = ref(false)

const typeLabel = computed(() => EXERCISE_TYPE_LABELS[props.exercise.type] ?? props.exercise.type)
const difficultyLabel = computed(
  () => DIFFICULTY_LABELS[props.exercise.difficulty] ?? props.exercise.difficulty,
)
const difficultyTagType = computed<'success' | 'warning' | 'danger' | 'info'>(() => {
  if (props.exercise.difficulty === 'easy') return 'success'
  if (props.exercise.difficulty === 'hard') return 'danger'
  return 'warning'
})

const answerText = computed(() => {
  switch (props.exercise.type) {
    case 'single':
      return choice.value
    case 'multiple':
      return [...multiChoice.value].sort().join(',')
    case 'judgment':
      return judgeChoice.value
    default:
      return textAnswer.value.trim()
  }
})

const canSubmit = computed(() => !result.value && !submitting.value && Boolean(answerText.value))

async function handleSubmit() {
  if (result.value || submitting.value) return
  if (!answerText.value) {
    ElMessage.warning('请先作答再提交')
    return
  }
  submitting.value = true
  try {
    const { data } = await submitAnswer(props.exercise.id, answerText.value)
    result.value = data
    appealed.value = false
    emit('submitted', data)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交答案失败，请稍后重试'))
  } finally {
    submitting.value = false
  }
}

async function handleAppeal() {
  if (!result.value || appealing.value || appealed.value) return
  appealing.value = true
  try {
    await appealAttempt(result.value.attempt_id, '用户认为评分不准确')
    appealed.value = true
    ElMessage.success('已记录反馈，我们会持续优化评分')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交反馈失败'))
  } finally {
    appealing.value = false
  }
}

function formatReviewTime(value: string | null): string {
  if (!value) return '近期'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}
</script>

<template>
  <div
    class="exercise-card"
    :class="{
      'is-correct': result?.is_correct,
      'is-wrong': result && !result.is_correct,
    }"
  >
    <div class="exercise-head">
      <div class="exercise-tags">
        <el-tag size="small" effect="plain" round>{{ typeLabel }}</el-tag>
        <el-tag size="small" :type="difficultyTagType" effect="light" round>
          {{ difficultyLabel }}
        </el-tag>
        <span v-for="kp in exercise.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
      </div>
      <span
        v-if="result"
        class="exercise-score"
        :class="result.is_correct ? 'is-ok' : 'is-bad'"
      >
        {{ result.is_correct ? '回答正确' : '回答有误' }} · {{ result.score }} 分
      </span>
    </div>

    <div class="exercise-stem">{{ exercise.stem }}</div>

    <div v-if="!result" class="exercise-answer">
      <template v-if="exercise.type === 'single'">
        <el-radio-group v-model="choice" class="exercise-options">
          <el-radio
            v-for="option in exercise.options"
            :key="option.key"
            :value="option.key"
            class="exercise-option"
          >
            <span class="option-key">{{ option.key }}.</span> {{ option.text }}
          </el-radio>
        </el-radio-group>
      </template>

      <template v-else-if="exercise.type === 'multiple'">
        <div class="exercise-hint">多选题：请选出所有正确选项</div>
        <el-checkbox-group v-model="multiChoice" class="exercise-options">
          <el-checkbox
            v-for="option in exercise.options"
            :key="option.key"
            :value="option.key"
            class="exercise-option"
          >
            <span class="option-key">{{ option.key }}.</span> {{ option.text }}
          </el-checkbox>
        </el-checkbox-group>
      </template>

      <template v-else-if="exercise.type === 'judgment'">
        <el-radio-group v-model="judgeChoice">
          <el-radio-button value="true">正确</el-radio-button>
          <el-radio-button value="false">错误</el-radio-button>
        </el-radio-group>
      </template>

      <template v-else-if="exercise.type === 'fill'">
        <el-input
          v-model="textAnswer"
          placeholder="请输入答案"
          maxlength="200"
          @keydown.enter.prevent="handleSubmit"
        />
      </template>

      <template v-else>
        <el-input
          v-model="textAnswer"
          type="textarea"
          :autosize="{ minRows: 3, maxRows: 8 }"
          maxlength="2000"
          show-word-limit
          placeholder="请写出你的理解，评分会参考要点关键词"
        />
      </template>

      <div class="exercise-actions">
        <el-button
          type="primary"
          round
          :loading="submitting"
          :disabled="!canSubmit"
          @click="handleSubmit"
        >
          提交答案
        </el-button>
      </div>
    </div>

    <div v-else class="exercise-result">
      <el-alert
        :type="result.is_correct ? 'success' : 'error'"
        :closable="false"
        show-icon
        :title="result.feedback.summary || (result.is_correct ? '回答正确' : '回答有误')"
      />

      <div
        v-if="result.feedback.matched_points.length || result.feedback.missing_points.length"
        class="feedback-points"
      >
        <div v-if="result.feedback.matched_points.length" class="feedback-group">
          <div class="feedback-title is-ok">已覆盖要点</div>
          <div
            v-for="(point, index) in result.feedback.matched_points"
            :key="`matched-${index}`"
            class="feedback-item is-ok"
          >
            <span>{{ point.point }}</span>
            <span class="feedback-weight">+{{ point.weight }} 分</span>
          </div>
        </div>
        <div v-if="result.feedback.missing_points.length" class="feedback-group">
          <div class="feedback-title is-miss">待补充要点</div>
          <div
            v-for="(point, index) in result.feedback.missing_points"
            :key="`missing-${index}`"
            class="feedback-item is-miss"
          >
            <span>{{ point.point }}</span>
            <span class="feedback-weight">{{ point.weight }} 分</span>
          </div>
        </div>
      </div>

      <p v-if="result.feedback.suggestion" class="feedback-suggestion">
        {{ result.feedback.suggestion }}
      </p>

      <div class="result-block">
        <div class="result-label">参考答案</div>
        <div class="result-text">{{ result.correct_answer }}</div>
      </div>
      <div class="result-block">
        <div class="result-label">解析</div>
        <div class="result-text">{{ result.explanation }}</div>
      </div>

      <div v-if="result.mastery.length" class="result-mastery">
        <span
          v-for="item in result.mastery"
          :key="item.knowledge_point"
          class="result-mastery-item"
        >
          {{ item.knowledge_point }}：掌握度 {{ item.score }} 分（练习分项 {{ item.exercise_score }} 分）
        </span>
      </div>

      <div v-if="result.wrong_question" class="result-wrong">
        <template v-if="result.wrong_question.mastered">
          已掌握这道错题，将从错题本默认列表中移出。
        </template>
        <template v-else>
          已加入错题本（累计答错 {{ result.wrong_question.wrong_count }} 次），建议在
          {{ formatReviewTime(result.wrong_question.next_review_at) }} 前复习。
        </template>
      </div>

      <div v-if="exercise.type === 'short_answer'" class="exercise-actions">
        <el-button link size="small" :disabled="appealed || appealing" @click="handleAppeal">
          {{ appealed ? '已反馈评分不准' : '评分不准？点此反馈' }}
        </el-button>
      </div>
    </div>
  </div>
</template>
