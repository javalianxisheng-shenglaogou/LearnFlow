import http from './http'
import type {
  AdaptivePlan,
  Dashboard,
  LearningEvent,
  Mastery,
  TimerFinishResult,
  TimerState,
} from '../types'

export function getDashboard() {
  return http.get<Dashboard>('/progress/dashboard')
}

export function getMastery() {
  return http.get<Mastery[]>('/progress/mastery')
}

export function recordStudyTime(minutes: number, note = '') {
  return http.post<LearningEvent>('/progress/events', { minutes, note })
}

export function getAdaptivePlan() {
  return http.get<AdaptivePlan>('/progress/adaptive')
}

export function getTimerState() {
  return http.get<TimerState>('/progress/timer')
}

export function startTimer(unitId?: number | null) {
  const payload: { unit_id?: number } = {}
  if (unitId) payload.unit_id = unitId
  return http.post<TimerState>('/progress/timer/start', payload)
}

export function pauseTimer() {
  return http.post<TimerState>('/progress/timer/pause', {})
}

export function resumeTimer() {
  return http.post<TimerState>('/progress/timer/resume', {})
}

export function finishTimer(note = '') {
  return http.post<TimerFinishResult>('/progress/timer/finish', { note })
}

export function manualStudyTime(minutes: number, unitId?: number | null, note = '') {
  const payload: { minutes: number; note: string; unit_id?: number } = { minutes, note }
  if (unitId) payload.unit_id = unitId
  return http.post<TimerFinishResult>('/progress/timer/manual', payload)
}
