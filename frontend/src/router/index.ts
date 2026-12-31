import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import HomeView from '../views/HomeView.vue'
import LoginView from '../views/LoginView.vue'
import RegisterView from '../views/RegisterView.vue'
import OnboardingView from '../views/OnboardingView.vue'
import ProfileView from '../views/ProfileView.vue'
import PathView from '../views/PathView.vue'
import ChatView from '../views/ChatView.vue'
import ResourcesView from '../views/ResourcesView.vue'
import ExercisesView from '../views/ExercisesView.vue'
import WrongQuestionsView from '../views/WrongQuestionsView.vue'
import ReportsView from '../views/ReportsView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: { layout: 'auth', public: true, title: '登录' },
    },
    {
      path: '/register',
      name: 'register',
      component: RegisterView,
      meta: { layout: 'auth', public: true, title: '注册' },
    },
    {
      path: '/onboarding',
      name: 'onboarding',
      component: OnboardingView,
      meta: { layout: 'auth', title: '开始使用' },
    },
    {
      path: '/',
      name: 'home',
      component: HomeView,
      meta: { title: '学习概览' },
    },
    {
      path: '/path',
      name: 'path',
      component: PathView,
      meta: { title: '学习路径' },
    },
    {
      path: '/chat',
      name: 'chat',
      component: ChatView,
      meta: { title: '答疑解惑' },
    },
    {
      path: '/resources',
      name: 'resources',
      component: ResourcesView,
      meta: { title: '资源推荐' },
    },
    {
      path: '/exercises',
      name: 'exercises',
      component: ExercisesView,
      meta: { title: '练习中心' },
    },
    {
      path: '/coding',
      name: 'coding',
      // 编程页含 Monaco 编辑器，按需加载以减小首屏体积
      component: () => import('../views/CodingView.vue'),
      meta: { title: '编程练习' },
    },
    {
      path: '/wrong-questions',
      name: 'wrong-questions',
      component: WrongQuestionsView,
      meta: { title: '错题本' },
    },
    {
      path: '/report',
      name: 'report',
      component: ReportsView,
      meta: { title: '学习报告' },
    },
    {
      path: '/profile',
      name: 'profile',
      component: ProfileView,
      meta: { title: '学习档案' },
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.loaded) {
    await auth.loadSession()
  }

  if (to.meta.public) {
    if (auth.isAuthenticated) {
      return { name: 'home' }
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (to.name === 'onboarding') {
    if (auth.profile?.onboarding_completed) {
      return { name: 'home' }
    }
    return true
  }

  if (auth.profile && !auth.profile.onboarding_completed) {
    return { name: 'onboarding' }
  }

  return true
})

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · 智能学习伙伴` : '智能学习伙伴'
})

export default router
