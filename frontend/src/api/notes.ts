import http from './http'
import type { NoteGeneratePayload, StudyNote } from '../types'

export function generateStudyNote(payload: NoteGeneratePayload) {
  return http.post<StudyNote>('/notes/generate', payload)
}

async function downloadNote(url: string, fallbackName: string): Promise<string> {
  const response = await http.get<Blob>(url, { responseType: 'blob' })
  const disposition = String(response.headers['content-disposition'] ?? '')
  const match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  const filename = match ? decodeURIComponent(match[1]) : fallbackName
  const objectUrl = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(objectUrl)
  return filename
}

export function downloadStudyNote(noteId: number, format: 'md' | 'json' = 'md') {
  return downloadNote(
    `/notes/${noteId}/export?format=${format}`,
    `学习笔记-${noteId}.${format}`,
  )
}
