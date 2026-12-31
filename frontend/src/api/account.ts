import http from './http'

export function changePassword(oldPassword: string, newPassword: string) {
  return http.post<{ detail: string }>('/auth/change-password', {
    old_password: oldPassword,
    new_password: newPassword,
  })
}

export function exportAccountData() {
  return http.get<Record<string, unknown>>('/account/export')
}

export function deleteAccount(password: string) {
  return http.delete<{ detail: string }>('/account', { data: { password } })
}
