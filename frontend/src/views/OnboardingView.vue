<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, ArrowRight, Check } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { getErrorMessage } from '../utils/error'
import type { AnswerMode, LearningStyle, Level } from '../types'

const router = useRouter()
const auth = useAuthStore()

const step = ref(0)
const loading = ref(false)
const stepError = ref('')

const presetInterests = [
  'Python',
  '数据分析',
  '前端开发',
  '后端开发',
  '人工智能',
  '产品设计',
  '英语',
  '考研',
  '阅读写作',
]

const form = reactive({
  goal_title: '',
  goal_description: '',
  target_date: '' as string | null,
  display_name: '',
  level: 'beginner' as Level,
  interests: [] as string[],
  weekly_hours: 5,
  learning_style: 'mixed' as LearningStyle,
  answer_mode: 'guided' as AnswerMode,
})

const levelOptions: { value: Level; label: string; desc: string }[] = [
  { value: 'beginner', label: '零基础', desc: '刚开始接触这个领域' },
  { value: 'intermediate', label: '有一些基础', desc: '了解基本概念，需要系统提升' },
  { value: 'advanced', label: '比较熟练', desc: '希望深入或查漏补缺' },
]

const styleOptions: { value: LearningStyle; label: string }[] = [
  { value: 'video', label: '视频课程' },
  { value: 'text', label: '图文阅读' },
  { value: 'practice', label: '动手实践' },
  { value: 'mixed', label: '混合学习' },
]

function nextStep() {
  stepError.value = ''
  if (step.value === 0) {
    if (form.goal_title.trim().length < 2) {
      stepError.value = '请输入至少 2 个字的学习目标'
      return
    }
  }
  if (step.value === 1) {
    if (!form.weekly_hours || form.weekly_hours < 1 || form.weekly_hours > 80) {
      stepError.value = '每周可投入时间需在 1–80 小时之间'
      return
    }
  }
  step.value += 1
}

function prevStep() {
  if (step.value > 0) {
    stepError.value = ''
    step.value -= 1
  }
}

async function finish() {
  if (loading.value) return
  loading.value = true
  try {
    await auth.completeOnboarding({
      display_name: form.display_name.trim(),
      level: form.level,
      interests: form.interests,
      weekly_hours: form.weekly_hours,
      learning_style: form.learning_style,
      answer_mode: form.answer_mode,
      goal_title: form.goal_title.trim(),
      goal_description: form.goal_description.trim(),
      target_date: form.target_date || null,
    })
    ElMessage.success('学习档案已创建，开始你的学习之旅吧')
    router.push('/')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存失败，请稍后重试'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card onboarding-card">
      <div class="auth-brand">
        <div class="brand-logo">学</div>
        <div>
          <div class="brand-name">智能学习伙伴</div>
          <div class="brand-sub">AI Learning Companion</div>
        </div>
      </div>

      <h1 class="auth-title">完善你的学习档案</h1>
      <p class="auth-sub">这些信息会用于生成学习路径、推荐资源和调整练习难度</p>

      <el-steps :active="step" finish-status="success" align-center class="onboarding-steps">
        <el-step title="学习目标" />
        <el-step title="当前水平" />
        <el-step title="学习偏好" />
      </el-steps>

      <div v-if="step === 0" class="step-panel">
        <el-form label-position="top" size="large">
          <el-form-item label="你想学习什么？" required :error="stepError">
            <el-input
              v-model="form.goal_title"
              @input="stepError = ''"
              maxlength="120"
              show-word-limit
              placeholder="例如：3 个月入门 Python 数据分析"
            />
          </el-form-item>
          <el-form-item label="补充说明（可选）">
            <el-input
              v-model="form.goal_description"
              type="textarea"
              :rows="3"
              maxlength="1000"
              show-word-limit
              placeholder="例如：希望掌握 pandas 和可视化，能独立完成数据分析小项目"
            />
          </el-form-item>
          <el-form-item label="目标完成日期（可选）">
            <el-date-picker
              v-model="form.target_date"
              type="date"
              value-format="YYYY-MM-DD"
              placeholder="选择日期"
              style="width: 100%"
            />
          </el-form-item>
        </el-form>
      </div>

      <div v-else-if="step === 1" class="step-panel">
        <el-form label-position="top" size="large">
          <el-form-item label="怎么称呼你？">
            <el-input
              v-model="form.display_name"
              maxlength="50"
              :placeholder="auth.user?.username || '你的昵称'"
            />
          </el-form-item>
          <el-form-item label="你目前的水平">
            <el-radio-group v-model="form.level" class="level-group">
              <el-radio
                v-for="item in levelOptions"
                :key="item.value"
                :value="item.value"
                border
                class="level-option"
              >
                <div class="level-label">{{ item.label }}</div>
                <div class="level-desc">{{ item.desc }}</div>
              </el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="感兴趣的方向（可多选，也可输入自定义）">
            <el-select
              v-model="form.interests"
              multiple
              filterable
              allow-create
              default-first-option
              placeholder="选择或输入兴趣方向"
              style="width: 100%"
            >
              <el-option
                v-for="item in presetInterests"
                :key="item"
                :label="item"
                :value="item"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="每周可投入学习时间（小时）" :error="stepError">
            <el-input-number v-model="form.weekly_hours" :min="1" :max="80" :step="1" @change="stepError = ''" />
          </el-form-item>
        </el-form>
      </div>

      <div v-else class="step-panel">
        <el-form label-position="top" size="large">
          <el-form-item label="你更喜欢哪种学习方式？">
            <el-radio-group v-model="form.learning_style" class="style-group">
              <el-radio-button
                v-for="item in styleOptions"
                :key="item.value"
                :value="item.value"
              >
                {{ item.label }}
              </el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="答疑时你希望 AI 怎么回答？">
            <el-radio-group v-model="form.answer_mode" class="answer-group">
              <el-radio value="guided" border class="answer-option">
                <div class="level-label">引导式</div>
                <div class="level-desc">先给思路和追问，帮助你自己想明白</div>
              </el-radio>
              <el-radio value="direct" border class="answer-option">
                <div class="level-label">直接解答</div>
                <div class="level-desc">直接给出完整答案和解析</div>
              </el-radio>
            </el-radio-group>
          </el-form-item>
        </el-form>

        <div class="onboarding-summary">
          <div class="summary-title">确认一下你的学习档案</div>
          <div class="summary-row">
            <span>学习目标</span>
            <strong>{{ form.goal_title }}</strong>
          </div>
          <div class="summary-row">
            <span>当前水平</span>
            <strong>{{ levelOptions.find((item) => item.value === form.level)?.label }}</strong>
          </div>
          <div class="summary-row">
            <span>每周投入</span>
            <strong>{{ form.weekly_hours }} 小时</strong>
          </div>
          <div class="summary-row">
            <span>兴趣方向</span>
            <strong>{{ form.interests.length ? form.interests.join('、') : '暂未选择' }}</strong>
          </div>
        </div>
      </div>

      <div class="onboarding-actions">
        <el-button v-if="step > 0" :icon="ArrowLeft" round @click="prevStep">上一步</el-button>
        <span v-else></span>

        <el-button
          v-if="step < 2"
          type="primary"
          round
          @click="nextStep"
        >
          下一步
          <el-icon class="el-icon--right"><ArrowRight /></el-icon>
        </el-button>
        <el-button
          v-else
          type="primary"
          round
          :loading="loading"
          @click="finish"
        >
          <el-icon v-if="!loading" class="el-icon--left"><Check /></el-icon>
          完成并开始
        </el-button>
      </div>
    </div>
  </div>
</template>
