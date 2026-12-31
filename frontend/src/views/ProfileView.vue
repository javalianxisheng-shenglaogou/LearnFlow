<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  CircleCheck,
  Delete,
  Download,
  Lock,
  Plus,
  Star,
  SwitchButton,
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { changePassword, deleteAccount, exportAccountData } from '../api/account'
import { createGoal, deleteGoal, updateGoal } from '../api/goals'
import { getErrorMessage } from '../utils/error'
import {
  ANSWER_MODE_LABELS,
  AVATAR_PRESETS,
  GOAL_STATUS_LABELS,
  LEARNING_STYLE_LABELS,
  LEVEL_LABELS,
  type AnswerMode,
  type AvatarKey,
  type Goal,
  type GoalStatus,
  type LearningStyle,
  type Level,
} from '../types'

const auth = useAuthStore()
const router = useRouter()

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

const levelOptions: { value: Level; label: string }[] = [
  { value: 'beginner', label: LEVEL_LABELS.beginner },
  { value: 'intermediate', label: LEVEL_LABELS.intermediate },
  { value: 'advanced', label: LEVEL_LABELS.advanced },
]

const styleOptions: { value: LearningStyle; label: string }[] = [
  { value: 'video', label: LEARNING_STYLE_LABELS.video },
  { value: 'text', label: LEARNING_STYLE_LABELS.text },
  { value: 'practice', label: LEARNING_STYLE_LABELS.practice },
  { value: 'mixed', label: LEARNING_STYLE_LABELS.mixed },
]

const answerOptions: { value: AnswerMode; label: string }[] = [
  { value: 'guided', label: ANSWER_MODE_LABELS.guided },
  { value: 'direct', label: ANSWER_MODE_LABELS.direct },
]

const form = reactive({
  display_name: '',
  avatar: '' as AvatarKey,
  level: 'beginner' as Level,
  interests: [] as string[],
  weekly_hours: 5,
  learning_style: 'mixed' as LearningStyle,
  answer_mode: 'guided' as AnswerMode,
})

const saving = ref(false)

function syncForm() {
  const profile = auth.profile
  if (!profile) {
    return
  }
  form.display_name = profile.display_name
  form.avatar = (profile.avatar ?? '') as AvatarKey
  form.level = profile.level
  form.interests = [...profile.interests]
  form.weekly_hours = profile.weekly_hours
  form.learning_style = profile.learning_style
  form.answer_mode = profile.answer_mode
}

watch(() => auth.profile, syncForm, { immediate: true })

async function saveProfile() {
  saving.value = true
  try {
    await auth.updateProfile({
      display_name: form.display_name.trim(),
      avatar: form.avatar,
      level: form.level,
      interests: form.interests,
      weekly_hours: form.weekly_hours,
      learning_style: form.learning_style,
      answer_mode: form.answer_mode,
    })
    ElMessage.success('学习档案已保存')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存失败，请稍后重试'))
  } finally {
    saving.value = false
  }
}

const goalDialogVisible = ref(false)
const goalSaving = ref(false)
const goalForm = reactive({
  title: '',
  description: '',
  target_date: '' as string | null,
})

function openGoalDialog() {
  goalForm.title = ''
  goalForm.description = ''
  goalForm.target_date = ''
  goalDialogVisible.value = true
}

async function submitGoal() {
  if (goalForm.title.trim().length < 2) {
    ElMessage.warning('目标名称至少 2 个字')
    return
  }
  goalSaving.value = true
  try {
    await createGoal({
      title: goalForm.title.trim(),
      description: goalForm.description.trim(),
      target_date: goalForm.target_date || null,
    })
    await auth.refreshGoals()
    goalDialogVisible.value = false
    ElMessage.success('新目标已创建，并设为当前学习目标')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '创建目标失败'))
  } finally {
    goalSaving.value = false
  }
}

async function setActiveGoal(goal: Goal) {
  try {
    await updateGoal(goal.id, { status: 'active' })
    await auth.refreshGoals()
    ElMessage.success('已设为当前学习目标')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '操作失败'))
  }
}

async function completeGoal(goal: Goal) {
  try {
    await updateGoal(goal.id, { status: 'completed' })
    await auth.refreshGoals()
    ElMessage.success('目标已标记为完成')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '操作失败'))
  }
}

async function removeGoal(goal: Goal) {
  try {
    await ElMessageBox.confirm(`确定删除学习目标「${goal.title}」吗？删除后不可恢复。`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteGoal(goal.id)
    await auth.refreshGoals()
    ElMessage.success('学习目标已删除')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除失败'))
  }
}

const passwordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})
const passwordSaving = ref(false)
const exporting = ref(false)
const deleting = ref(false)

async function submitPasswordChange() {
  if (!passwordForm.old_password) {
    ElMessage.warning('请输入当前密码')
    return
  }
  if (passwordForm.new_password.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  if (passwordForm.new_password === passwordForm.old_password) {
    ElMessage.warning('新密码不能与当前密码相同')
    return
  }
  if (passwordForm.new_password !== passwordForm.confirm_password) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  passwordSaving.value = true
  try {
    await changePassword(passwordForm.old_password, passwordForm.new_password)
    passwordForm.old_password = ''
    passwordForm.new_password = ''
    passwordForm.confirm_password = ''
    ElMessage.success('密码已修改，下次登录请使用新密码')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '修改密码失败，请稍后重试'))
  } finally {
    passwordSaving.value = false
  }
}

async function handleExport() {
  exporting.value = true
  try {
    const { data } = await exportAccountData()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    const today = new Date().toISOString().slice(0, 10)
    link.href = url
    link.download = `学习数据导出-${auth.user?.username ?? 'user'}-${today}.json`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
    ElMessage.success('学习数据已导出为 JSON 文件')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '导出失败，请稍后重试'))
  } finally {
    exporting.value = false
  }
}

async function handleDeleteAccount() {
  let password: string | null = null
  try {
    const result = await ElMessageBox.prompt(
      '注销后将永久删除你的学习档案、学习路径、练习记录、编程提交、对话、资源收藏与学习报告等全部数据，且无法恢复。请输入当前密码确认注销。',
      '注销账号',
      {
        inputType: 'password',
        inputPlaceholder: '当前密码',
        inputValidator: (input: string) => (input ? true : '请输入当前密码'),
        confirmButtonText: '确认注销',
        confirmButtonClass: 'el-button--danger',
        cancelButtonText: '取消',
        type: 'warning',
      },
    )
    password = result.value
  } catch {
    return
  }
  if (!password) return
  deleting.value = true
  try {
    await deleteAccount(password)
    auth.logout()
    ElMessage.success('账号已注销，所有学习数据已删除')
    void router.push('/login')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '注销失败，请稍后重试'))
  } finally {
    deleting.value = false
  }
}

function goalTagType(status: GoalStatus): 'success' | 'primary' | 'info' {
  if (status === 'active') {
    return 'success'
  }
  if (status === 'completed') {
    return 'primary'
  }
  return 'info'
}
</script>

<template>
  <div class="page profile-page">
    <nav class="profile-navigation" aria-label="学习档案分区">
      <a href="#profile-details">档案信息</a>
      <a href="#profile-goals">学习目标</a>
      <a href="#profile-security">账号与安全</a>
      <a href="#profile-privacy">数据与隐私</a>
    </nav>
    <section id="profile-details" class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">学习档案</h2>
          <p class="panel-desc">档案信息会影响后续的学习路径、资源推荐和练习难度</p>
        </div>
        <el-tag type="success" effect="plain" round>
          {{ auth.user?.email }}
        </el-tag>
      </div>

      <el-form label-position="top" class="profile-form">
        <div class="form-grid">
          <el-form-item label="昵称">
            <el-input v-model="form.display_name" maxlength="50" placeholder="怎么称呼你" />
          </el-form-item>
          <el-form-item label="头像" class="span-2">
            <div class="avatar-options">
              <button
                type="button"
                class="avatar-option"
                :class="{ 'is-active': form.avatar === '' }"
                :aria-pressed="form.avatar === ''"
                @click="form.avatar = ''"
              >
                <span class="avatar-option-emoji">{{ (form.display_name || auth.displayName).slice(0, 1) }}</span>
                <span class="avatar-option-label">默认</span>
              </button>
              <button
                v-for="preset in AVATAR_PRESETS"
                :key="preset.value"
                type="button"
                class="avatar-option"
                :class="{ 'is-active': form.avatar === preset.value }"
                :aria-pressed="form.avatar === preset.value"
                :title="preset.label"
                @click="form.avatar = preset.value"
              >
                <span class="avatar-option-emoji">{{ preset.emoji }}</span>
                <span class="avatar-option-label">{{ preset.label }}</span>
              </button>
            </div>
          </el-form-item>
          <el-form-item label="当前水平">
            <el-select v-model="form.level" style="width: 100%">
              <el-option
                v-for="item in levelOptions"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="每周可投入学习时间（小时）">
            <el-input-number v-model="form.weekly_hours" :min="1" :max="80" :step="1" />
          </el-form-item>
          <el-form-item label="偏好学习方式">
            <el-select v-model="form.learning_style" style="width: 100%">
              <el-option
                v-for="item in styleOptions"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="感兴趣的方向" class="span-2">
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
          <el-form-item label="答疑回答风格" class="span-2">
            <el-radio-group v-model="form.answer_mode">
              <el-radio
                v-for="item in answerOptions"
                :key="item.value"
                :value="item.value"
                border
              >
                {{ item.label }}
              </el-radio>
            </el-radio-group>
          </el-form-item>
        </div>

        <div class="form-actions">
          <el-button type="primary" :loading="saving" @click="saveProfile">保存档案</el-button>
          <el-button @click="syncForm">重置</el-button>
        </div>
      </el-form>
    </section>

    <section id="profile-goals" class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">学习目标</h2>
          <p class="panel-desc">同一时间只会有一个「进行中」的主目标，新建主目标会自动归档旧目标</p>
        </div>
        <el-button type="primary" :icon="Plus" round @click="openGoalDialog">新建目标</el-button>
      </div>

      <div v-if="auth.goals.length === 0" class="empty-state">
        还没有学习目标，点击右上角「新建目标」开始吧。
      </div>

      <div
        v-for="goal in auth.goals"
        :key="goal.id"
        class="goal-item"
        :class="{ 'is-active': goal.status === 'active' }"
      >
        <div class="goal-main">
          <div class="goal-title-row">
            <span class="goal-title">{{ goal.title }}</span>
            <el-tag :type="goalTagType(goal.status)" effect="plain" round size="small">
              {{ GOAL_STATUS_LABELS[goal.status] }}
            </el-tag>
          </div>
          <p v-if="goal.description" class="goal-desc">{{ goal.description }}</p>
          <div class="goal-meta">
            <span v-if="goal.target_date">目标日期：{{ goal.target_date }}</span>
            <span>创建于：{{ goal.created_at.slice(0, 10) }}</span>
          </div>
        </div>

        <div class="goal-actions">
          <el-button
            v-if="goal.status !== 'active'"
            size="small"
            :icon="Star"
            round
            @click="setActiveGoal(goal)"
          >
            设为当前
          </el-button>
          <el-button
            v-if="goal.status !== 'completed'"
            size="small"
            :icon="CircleCheck"
            round
            @click="completeGoal(goal)"
          >
            标记完成
          </el-button>
          <el-button
            size="small"
            type="danger"
            plain
            :icon="Delete"
            round
            @click="removeGoal(goal)"
          >
            删除
          </el-button>
        </div>
      </div>
    </section>

    <section id="profile-security" class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">账号与安全</h2>
          <p class="panel-desc">修改登录密码需要验证当前密码，新密码至少 6 位</p>
        </div>
        <el-tag type="info" effect="plain" round>
          <el-icon class="tag-icon"><Lock /></el-icon>
          {{ auth.user?.username }}
        </el-tag>
      </div>

      <el-form label-position="top" class="account-form" @submit.prevent>
        <div class="form-grid">
          <el-form-item label="当前密码">
            <el-input
              v-model="passwordForm.old_password"
              type="password"
              show-password
              autocomplete="current-password"
              placeholder="请输入当前密码"
            />
          </el-form-item>
          <el-form-item label="新密码">
            <el-input
              v-model="passwordForm.new_password"
              type="password"
              show-password
              autocomplete="new-password"
              placeholder="6-64 位新密码"
            />
          </el-form-item>
          <el-form-item label="确认新密码">
            <el-input
              v-model="passwordForm.confirm_password"
              type="password"
              show-password
              autocomplete="new-password"
              placeholder="再次输入新密码"
            />
          </el-form-item>
        </div>
        <div class="form-actions">
          <el-button type="primary" :icon="Lock" :loading="passwordSaving" @click="submitPasswordChange">
            修改密码
          </el-button>
        </div>
      </el-form>
    </section>

    <section id="profile-privacy" class="panel">
      <div class="panel-head">
        <div>
          <h2 class="panel-title">数据与隐私</h2>
          <p class="panel-desc">你可以随时导出全部学习数据，或注销账号并删除所有关联数据</p>
        </div>
      </div>

      <div class="privacy-actions">
        <div class="privacy-item">
          <div class="privacy-item-main">
            <div class="privacy-item-title">导出学习数据</div>
            <p class="privacy-item-desc">
              导出档案、学习目标、路径、掌握度、练习与错题、对话、编程提交、资源收藏、学习报告与计时记录（JSON 格式，不包含密码）。
            </p>
          </div>
          <el-button round :icon="Download" :loading="exporting" @click="handleExport">
            导出数据
          </el-button>
        </div>
        <div class="privacy-item is-danger">
          <div class="privacy-item-main">
            <div class="privacy-item-title">注销账号</div>
            <p class="privacy-item-desc">
              永久删除账号及全部学习数据（需输入密码确认），操作不可恢复，请谨慎使用。
            </p>
          </div>
          <el-button type="danger" plain round :icon="SwitchButton" :loading="deleting" @click="handleDeleteAccount">
            注销账号
          </el-button>
        </div>
      </div>
    </section>

    <el-dialog v-model="goalDialogVisible" title="新建学习目标" width="520px">
      <el-form label-position="top">
        <el-form-item label="目标名称" required>
          <el-input
            v-model="goalForm.title"
            maxlength="120"
            show-word-limit
            placeholder="例如：3 个月入门 Python 数据分析"
          />
        </el-form-item>
        <el-form-item label="补充说明（可选）">
          <el-input
            v-model="goalForm.description"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            placeholder="描述你希望达到的效果"
          />
        </el-form-item>
        <el-form-item label="目标完成日期（可选）">
          <el-date-picker
            v-model="goalForm.target_date"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="选择日期"
            style="width: 100%"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="goalDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="goalSaving" @click="submitGoal">创建目标</el-button>
      </template>
    </el-dialog>
  </div>
</template>
