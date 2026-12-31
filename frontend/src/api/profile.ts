import http from './http'
import type {
  AnswerMode,
  AvatarKey,
  LearningStyle,
  Level,
  OnboardingResponse,
  Profile,
} from '../types'

export interface ProfileUpdatePayload {
  display_name?: string
  avatar?: AvatarKey
  level?: Level
  interests?: string[]
  weekly_hours?: number
  learning_style?: LearningStyle
  answer_mode?: AnswerMode
}

export interface OnboardingPayload {
  display_name: string
  level: Level
  interests: string[]
  weekly_hours: number
  learning_style: LearningStyle
  answer_mode: AnswerMode
  goal_title: string
  goal_description: string
  target_date: string | null
}

export function getProfile() {
  return http.get<Profile>('/profile')
}

export function updateProfile(payload: ProfileUpdatePayload) {
  return http.put<Profile>('/profile', payload)
}

export function completeOnboarding(payload: OnboardingPayload) {
  return http.post<OnboardingResponse>('/profile/onboarding', payload)
}
