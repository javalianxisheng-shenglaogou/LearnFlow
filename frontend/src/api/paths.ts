import http from './http'
import type { PathDetail, PathStatus, PathSummary, PathUnit, UnitStatus } from '../types'

export function generatePath(goalId?: number) {
  return http.post<PathDetail>('/paths/generate', goalId ? { goal_id: goalId } : {})
}

export function listPaths(params?: { goal_id?: number; status?: PathStatus }) {
  return http.get<PathSummary[]>('/paths', { params })
}

export function getPath(pathId: number) {
  return http.get<PathDetail>(`/paths/${pathId}`)
}

export function replanPath(pathId: number) {
  return http.post<PathDetail>(`/paths/${pathId}/replan`)
}

export function updateUnitStatus(unitId: number, status: UnitStatus) {
  return http.patch<PathUnit>(`/units/${unitId}`, { status })
}
