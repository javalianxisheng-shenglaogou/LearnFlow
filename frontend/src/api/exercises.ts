import http from './http'
import type {
  AttemptResult,
  Exercise,
  ExerciseGeneratePayload,
  ExerciseMeta,
  WrongQuestion,
} from '../types'

export function getExerciseMeta() {
  return http.get<ExerciseMeta>('/exercises/meta')
}

export function generateExercises(payload: ExerciseGeneratePayload) {
  return http.post<Exercise[]>('/exercises/generate', payload)
}

export function listExercises(params?: {
  knowledge_point?: string
  type?: string
  difficulty?: string
  unit_id?: number
  limit?: number
}) {
  return http.get<Exercise[]>('/exercises', { params })
}

export function getExercise(exerciseId: number) {
  return http.get<Exercise>(`/exercises/${exerciseId}`)
}

export function submitAnswer(exerciseId: number, answer: string) {
  return http.post<AttemptResult>(`/exercises/${exerciseId}/submit`, { answer })
}

export function appealAttempt(attemptId: number, reason = '') {
  return http.post<{ attempt_id: number; appealed: boolean; appeal_reason: string }>(
    `/exercises/attempts/${attemptId}/appeal`,
    { reason },
  )
}

export function listWrongQuestions(params?: {
  knowledge_point?: string
  include_mastered?: boolean
  due_only?: boolean
}) {
  return http.get<WrongQuestion[]>('/wrong-questions', { params })
}

export function updateWrongQuestion(wrongId: number, mastered: boolean) {
  return http.patch<WrongQuestion>(`/wrong-questions/${wrongId}`, { mastered })
}

export function deleteWrongQuestion(wrongId: number) {
  return http.delete<{ detail: string }>(`/wrong-questions/${wrongId}`)
}
