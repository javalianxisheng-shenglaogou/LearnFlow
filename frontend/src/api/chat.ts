import http, { TOKEN_KEY } from './http'
import type {
  AnswerMode,
  ChatStreamEvent,
  Conversation,
  ConversationDetail,
  SearchResponse,
} from '../types'

export function listConversations(q?: string) {
  const params: Record<string, string> = {}
  if (q && q.trim()) params.q = q.trim()
  return http.get<Conversation[]>('/conversations', { params })
}

export function createConversation(payload?: { title?: string; context_unit_id?: number }) {
  return http.post<Conversation>('/conversations', payload ?? {})
}

export function getConversation(conversationId: number) {
  return http.get<ConversationDetail>(`/conversations/${conversationId}`)
}

export function renameConversation(conversationId: number, title: string) {
  return http.patch<Conversation>(`/conversations/${conversationId}`, { title })
}

export function deleteConversation(conversationId: number) {
  return http.delete<{ detail: string }>(`/conversations/${conversationId}`)
}

export function searchWeb(query: string, topK = 5) {
  return http.post<SearchResponse>('/search', { query, top_k: topK })
}

export interface SendMessagePayload {
  content: string
  use_search?: boolean
  answer_mode?: AnswerMode | null
}

export interface RegeneratePayload {
  use_search?: boolean
  answer_mode?: AnswerMode | null
}

interface StreamHandlers {
  onMeta?: (data: Extract<ChatStreamEvent, { event: 'meta' }>['data']) => void
  onDelta?: (content: string) => void
  onDone?: (data: Extract<ChatStreamEvent, { event: 'done' }>['data']) => void
  onError?: (detail: string) => void
}

function extractDetail(raw: string, fallback: string): string {
  try {
    const data = JSON.parse(raw) as { detail?: unknown }
    if (typeof data.detail === 'string' && data.detail) {
      return data.detail
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string }
      if (first?.msg) return first.msg
    }
  } catch {
    // 非 JSON 响应，使用兜底文案
  }
  return fallback
}

/**
 * 以 SSE 流式接收回答（发送消息 / 重新生成共用）。
 * 使用 fetch + ReadableStream，因为 axios 浏览器端不支持读取流。
 */
async function streamSse(
  url: string,
  payload: unknown,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY)
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
    signal,
  })

  if (!response.ok) {
    const raw = await response.text().catch(() => '')
    if (response.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      window.location.href = '/login'
    }
    throw new Error(extractDetail(raw, `请求失败（${response.status}）`))
  }
  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (block: string) => {
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart())
      }
    }
    if (dataLines.length === 0) return
    let data: unknown
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      return
    }
    if (eventName === 'meta') {
      handlers.onMeta?.(data as Parameters<NonNullable<StreamHandlers['onMeta']>>[0])
    } else if (eventName === 'delta') {
      handlers.onDelta?.((data as { content?: string }).content ?? '')
    } else if (eventName === 'done') {
      handlers.onDone?.(data as Parameters<NonNullable<StreamHandlers['onDone']>>[0])
    } else if (eventName === 'error') {
      handlers.onError?.((data as { detail?: string }).detail ?? '生成回答失败')
    }
  }

  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let separator = buffer.indexOf('\n\n')
      while (separator !== -1) {
        const block = buffer.slice(0, separator)
        buffer = buffer.slice(separator + 2)
        if (block.trim()) dispatch(block)
        separator = buffer.indexOf('\n\n')
      }
    }
    buffer += decoder.decode()
    if (buffer.trim()) dispatch(buffer.replace(/\r\n/g, '\n'))
  } finally {
    reader.releaseLock()
  }
}

export function streamMessage(
  conversationId: number,
  payload: SendMessagePayload,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  return streamSse(`/api/v1/conversations/${conversationId}/messages`, payload, handlers, signal)
}

export function regenerateMessage(
  conversationId: number,
  messageId: number,
  payload: RegeneratePayload,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  return streamSse(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/regenerate`,
    payload,
    handlers,
    signal,
  )
}
