import http from './http'
import type { Goal, GoalStatus } from '../types'

export interface GoalCreatePayload {
  title: string
  description?: string
  target_date?: string | null
}

export interface GoalUpdatePayload {
  title?: string
  description?: string
  target_date?: string | null
  status?: GoalStatus
}

export function listGoals(status?: GoalStatus) {
  return http.get<Goal[]>('/goals', { params: status ? { status } : undefined })
}

export function createGoal(payload: GoalCreatePayload) {
  return http.post<Goal>('/goals', payload)
}

export function updateGoal(goalId: number, payload: GoalUpdatePayload) {
  return http.patch<Goal>(`/goals/${goalId}`, payload)
}

export function deleteGoal(goalId: number) {
  return http.delete<{ detail: string }>(`/goals/${goalId}`)
}
