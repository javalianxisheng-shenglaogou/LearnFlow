import http from './http'
import type { TokenResponse, User } from '../types'

export interface RegisterPayload {
  username: string
  email: string
  password: string
}

export interface LoginPayload {
  account: string
  password: string
}

export function register(payload: RegisterPayload) {
  return http.post<TokenResponse>('/auth/register', payload)
}

export function login(payload: LoginPayload) {
  return http.post<TokenResponse>('/auth/login', payload)
}

export function getMe() {
  return http.get<User>('/auth/me')
}
