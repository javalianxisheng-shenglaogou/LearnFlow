<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowDown,
  ChatDotRound,
  Collection,
  DataAnalysis,
  EditPen,
  Guide,
  House,
  Menu,
  Monitor,
  Reading,
  User,
} from '@element-plus/icons-vue'
import { useAuthStore } from './stores/auth'
import { AVATAR_EMOJI } from './types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const navigationOpen = ref(false)
watch(() => route.fullPath, () => { navigationOpen.value = false })

const isAuthLayout = computed(() => route.meta.layout === 'auth')
const pageTitle = computed(() => {
  const title = route.meta.title
  return typeof title === 'string' ? title : '学习概览'
})
const avatarText = computed(() => auth.displayName.slice(0, 1).toUpperCase())
const avatarEmoji = computed(() => AVATAR_EMOJI[auth.profile?.avatar ?? ''] ?? '')

const menus = [
  { path: '/', label: '学习概览', icon: House, enabled: true },
  { path: '/path', label: '学习路径', icon: Guide, enabled: true },
  { path: '/resources', label: '资源推荐', icon: Reading, enabled: true },
  { path: '/chat', label: '答疑解惑', icon: ChatDotRound, enabled: true },
  { path: '/exercises', label: '练习中心', icon: EditPen, enabled: true },
  { path: '/coding', label: '编程练习', icon: Monitor, enabled: true },
  { path: '/wrong-questions', label: '错题本', icon: Collection, enabled: true },
  { path: '/report', label: '学习报告', icon: DataAnalysis, enabled: true },
  { path: '/profile', label: '学习档案', icon: User, enabled: true },
]
const enabledMenus = menus.filter((item) => item.enabled)

function handleCommand(command: string) {
  if (command === 'profile') {
    router.push('/profile')
    return
  }
  if (command === 'logout') {
    auth.logout()
    ElMessage.success('已退出登录')
    router.push('/login')
  }
}
</script>

<template>
  <router-view v-if="isAuthLayout" />

  <el-container v-else class="app-shell">
    <el-aside width="232px" class="sidebar">
      <div class="brand">
        <div class="brand-logo">学</div>
        <div>
          <div class="brand-name">智能学习伙伴</div>
          <div class="brand-sub">AI Learning Companion</div>
        </div>
      </div>

      <el-menu :default-active="route.path" class="nav-menu" router>
        <el-menu-item
          v-for="item in menus"
          :key="item.path"
          :index="item.path"
          :disabled="!item.enabled"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
          <span v-if="!item.enabled" class="soon">即将开放</span>
        </el-menu-item>
      </el-menu>

      <div class="sidebar-footer">v1.0.2 · 本地开发版</div>
    </el-aside>

    <el-container class="app-workspace">
      <el-header class="topbar">
        <div class="topbar-start">
          <el-button
            class="mobile-menu-button"
            :icon="Menu"
            :aria-expanded="navigationOpen"
            aria-haspopup="dialog"
            @click="navigationOpen = true"
          >导航</el-button>
          <span class="topbar-title">{{ pageTitle }}</span>
        </div>

        <el-dropdown trigger="click" @command="handleCommand">
          <div class="user-chip">
            <span class="user-avatar">{{ avatarEmoji || avatarText }}</span>
            <span class="user-name">{{ auth.displayName }}</span>
            <el-icon><ArrowDown /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">学习档案</el-dropdown-item>
              <el-dropdown-item divided command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>

      <el-drawer
        v-model="navigationOpen"
        title="学习导航"
        direction="ltr"
        size="min(320px, 100vw)"
        append-to-body
      >
        <nav class="mobile-nav" aria-label="学习导航">
          <router-link
            v-for="item in enabledMenus"
            :key="item.path"
            :to="item.path"
            class="mobile-nav-item"
            @click="navigationOpen = false"
          >
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </router-link>
        </nav>
      </el-drawer>

      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>
