import http from './http'

export interface HealthResponse {
  status: string
  app: string
  version: string
  database: string
}

export function getHealth() {
  return http.get<HealthResponse>('/health')
}
