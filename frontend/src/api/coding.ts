import http from './http'
import type {
  CodeReview,
  CodeRunResult,
  CodeSubmission,
  CodeSubmissionDetail,
  CodeSubmitResult,
  CodingGeneratePayload,
  CodingMeta,
  CodingProblem,
  SubmissionCompare,
} from '../types'

const RUN_TIMEOUT = 30000
const SUBMIT_TIMEOUT = 90000
const REVIEW_TIMEOUT = 60000

export function getCodingMeta() {
  return http.get<CodingMeta>('/coding/meta')
}

export function generateCodingProblems(payload: CodingGeneratePayload) {
  return http.post<CodingProblem[]>('/coding/problems/generate', payload)
}

export function listCodingProblems(params?: {
  unit_id?: number
  knowledge_point?: string
  limit?: number
}) {
  return http.get<CodingProblem[]>('/coding/problems', { params })
}

export function getCodingProblem(problemId: number) {
  return http.get<CodingProblem>(`/coding/problems/${problemId}`)
}

export function runCodingProblem(problemId: number, code: string, stdin: string) {
  return http.post<CodeRunResult>(
    `/coding/problems/${problemId}/run`,
    { code, stdin },
    { timeout: RUN_TIMEOUT },
  )
}

export function submitCodingProblem(problemId: number, code: string) {
  return http.post<CodeSubmitResult>(
    `/coding/problems/${problemId}/submit`,
    { code },
    { timeout: SUBMIT_TIMEOUT },
  )
}

export function listCodeSubmissions(params?: { problem_id?: number; limit?: number }) {
  return http.get<CodeSubmission[]>('/coding/submissions', { params })
}

export function getCodeSubmission(submissionId: number) {
  return http.get<CodeSubmissionDetail>(`/coding/submissions/${submissionId}`)
}

export function reviewCodeSubmission(submissionId: number) {
  return http.post<CodeReview>(
    `/coding/submissions/${submissionId}/review`,
    {},
    { timeout: REVIEW_TIMEOUT },
  )
}

export function compareCodeSubmissions(baseId: number, targetId: number) {
  return http.post<SubmissionCompare>('/coding/submissions/compare', {
    base_id: baseId,
    target_id: targetId,
  })
}
