import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { getMe, login as loginApi, register as registerApi } from '../api/auth'
import { completeOnboarding as completeOnboardingApi, getProfile } from '../api/profile'
import { listGoals } from '../api/goals'
import { TOKEN_KEY } from '../api/http'
import type {
  Goal,
  OnboardingResponse,
  Profile,
  User,
} from '../types'
import type { OnboardingPayload, ProfileUpdatePayload } from '../api/profile'
import { updateProfile as updateProfileApi } from '../api/profile'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref<User | null>(null)
  const profile = ref<Profile | null>(null)
  const goals = ref<Goal[]>([])
  const loaded = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value))
  const activeGoal = computed(() => goals.value.find((goal) => goal.status === 'active') ?? null)
  const displayName = computed(
    () => profile.value?.display_name || user.value?.username || '同学',
  )

  function setToken(value: string) {
    token.value = value
    if (value) {
      localStorage.setItem(TOKEN_KEY, value)
    } else {
      localStorage.removeItem(TOKEN_KEY)
    }
  }

  async function refreshProfile() {
    const { data } = await getProfile()
    profile.value = data
    return data
  }

  async function refreshGoals() {
    const { data } = await listGoals()
    goals.value = data
    return data
  }

  async function loadSession() {
    if (!token.value) {
      loaded.value = true
      return
    }
    try {
      const [{ data: me }, { data: profileData }] = await Promise.all([
        getMe(),
        getProfile(),
      ])
      user.value = me
      profile.value = profileData
      await refreshGoals()
    } catch {
      logout()
    } finally {
      loaded.value = true
    }
  }

  async function login(account: string, password: string) {
    const { data } = await loginApi({ account, password })
    setToken(data.access_token)
    user.value = data.user
    await loadSession()
  }

  async function register(username: string, email: string, password: string) {
    const { data } = await registerApi({ username, email, password })
    setToken(data.access_token)
    user.value = data.user
    await loadSession()
  }

  function logout() {
    setToken('')
    user.value = null
    profile.value = null
    goals.value = []
    loaded.value = true
  }

  async function updateProfile(payload: ProfileUpdatePayload) {
    const { data } = await updateProfileApi(payload)
    profile.value = data
    return data
  }

  async function completeOnboarding(payload: OnboardingPayload): Promise<OnboardingResponse> {
    const { data } = await completeOnboardingApi(payload)
    profile.value = data.profile
    await refreshGoals()
    return data
  }

  return {
    token,
    user,
    profile,
    goals,
    loaded,
    isAuthenticated,
    activeGoal,
    displayName,
    loadSession,
    login,
    register,
    logout,
    refreshProfile,
    refreshGoals,
    updateProfile,
    completeOnboarding,
  }
})
