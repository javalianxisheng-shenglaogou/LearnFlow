import http from './http'
import type {
  Report,
  ReportGeneratePayload,
  ReportListItem,
  ReportPeriodType,
} from '../types'

export function generateReport(payload: ReportGeneratePayload) {
  return http.post<Report>('/reports/generate', payload)
}

export function listReports(periodType?: ReportPeriodType) {
  const params: { period_type?: ReportPeriodType } = {}
  if (periodType) params.period_type = periodType
  return http.get<ReportListItem[]>('/reports', { params })
}

export function getReport(reportId: number) {
  return http.get<Report>(`/reports/${reportId}`)
}

export function deleteReport(reportId: number) {
  return http.delete(`/reports/${reportId}`)
}
