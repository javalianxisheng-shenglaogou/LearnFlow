<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ChatDotRound,
  CircleClose,
  CopyDocument,
  Delete,
  EditPen,
  Plus,
  Promotion,
  RefreshRight,
  Search,
} from '@element-plus/icons-vue'
import MarkdownView from '../components/MarkdownView.vue'
import {
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  regenerateMessage,
  renameConversation,
  streamMessage,
} from '../api/chat'
import { useAuthStore } from '../stores/auth'
import { getErrorMessage } from '../utils/error'
import {
  CHAT_ANSWER_MODE_LABELS,
  type AnswerMode,
  type ChatMessage,
  type Conversation,
  type SearchInfo,
} from '../types'

interface UiMessage extends ChatMessage {
  streaming?: boolean
  stopped?: boolean
  error?: string
  mode?: AnswerMode
  search?: SearchInfo
}

interface MessageBackup {
  content: string
  citations: ChatMessage['citations']
  model?: string | null
  mode?: AnswerMode
  search?: SearchInfo
  suggestions: string[]
  token_usage: Record<string, number>
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const conversations = ref<Conversation[]>([])
const listLoading = ref(true)
const showConversations = ref(false)
const searchKeyword = ref('')
const searching = ref(false)
const activeId = ref<number | null>(null)
const messages = ref<UiMessage[]>([])
const messagesLoading = ref(false)
const messagesError = ref('')

const draft = ref('')
const answerMode = ref<AnswerMode>(auth.profile?.answer_mode === 'direct' ? 'direct' : 'guided')
const useSearch = ref(false)
const isStreaming = ref(false)

const inputRef = ref<{ focus: () => void } | null>(null)
const messagesBox = ref<HTMLElement | null>(null)

let abortController: AbortController | null = null
let searchTimer: number | null = null
let tempSeq = 0

const examples = [
  '什么是 Python 列表推导式？',
  '解释一下 Python 装饰器的作用',
  '如何用 pandas 读取并筛选 CSV 数据？',
  'FastAPI 中如何定义带路径参数的接口？',
]

const activeConversation = computed(
  () => conversations.value.find((item) => item.id === activeId.value) ?? null,
)
const activeTitle = computed(() => activeConversation.value?.title ?? '新对话')

function formatTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value.slice(0, 16).replace('T', ' ')
  }
  const pad = (num: number) => String(num).padStart(2, '0')
  const now = new Date()
  const sameDay =
    parsed.getFullYear() === now.getFullYear() &&
    parsed.getMonth() === now.getMonth() &&
    parsed.getDate() === now.getDate()
  if (sameDay) {
    return `${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
  }
  return `${parsed.getMonth() + 1}-${pad(parsed.getDate())}`
}

function modeText(msg: UiMessage): string {
  return msg.mode ? CHAT_ANSWER_MODE_LABELS[msg.mode] : ''
}

function modelText(msg: UiMessage): string {
  if (!msg.model) return ''
  return msg.model === 'mock-tutor' ? 'Mock 导师（演示）' : msg.model
}

function searchStatusText(msg: UiMessage): string {
  const info = msg.search
  if (!info || !info.enabled) return ''
  const prefix = info.auto ? '检测到时效性问题，已自动联网搜索' : ''
  if (info.error) {
    return `${prefix ? `${prefix}，但` : ''}联网搜索失败：${info.error}，已降级为模型回答`
  }
  if (!info.used) {
    return `${prefix ? `${prefix}，但` : ''}未找到相关资料，已直接作答`
  }
  const count = msg.citations.length
  return `${prefix || '已联网搜索'}并参考 ${count} 条资料${info.cached ? '（命中缓存）' : ''}`
}

function isLastAssistant(msg: UiMessage): boolean {
  const last = messages.value[messages.value.length - 1]
  return Boolean(last && last.id === msg.id && last.role === 'assistant')
}

function restoreBackup(msg: UiMessage, backup: MessageBackup) {
  msg.content = backup.content
  msg.citations = backup.citations
  msg.model = backup.model
  msg.mode = backup.mode
  msg.search = backup.search
  msg.suggestions = backup.suggestions
  msg.token_usage = backup.token_usage
}

async function scrollToBottom() {
  await nextTick()
  const box = messagesBox.value
  if (box) {
    box.scrollTop = box.scrollHeight
  }
}

function focusComposer() {
  nextTick(() => inputRef.value?.focus())
}

function syncQuery(id: number | null) {
  const query = { ...route.query }
  if (id === null) {
    delete query.id
  } else {
    query.id = String(id)
  }
  router.replace({ query }).catch(() => {})
}

async function loadConversations(keyword?: string) {
  try {
    const { data } = await listConversations(keyword)
    conversations.value = data
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载会话列表失败'))
  } finally {
    listLoading.value = false
  }
}

async function refreshConversationsSilently() {
  try {
    const { data } = await listConversations(searchKeyword.value)
    conversations.value = data
  } catch {
    // 后台刷新失败不影响当前对话
  }
}

function runConversationSearch() {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }
  searching.value = true
  void loadConversations(searchKeyword.value).finally(() => {
    searching.value = false
  })
}

function handleSearchInput() {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
  }
  searchTimer = window.setTimeout(() => {
    searchTimer = null
    runConversationSearch()
  }, 320)
}

function clearSearch() {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }
  searchKeyword.value = ''
  runConversationSearch()
}

async function selectConversation(id: number) {
  if (isStreaming.value) {
    ElMessage.warning('当前回答生成中，请先停止后再切换会话')
    return
  }
  showConversations.value = false
  if (activeId.value === id && messages.value.length > 0) {
    return
  }
  activeId.value = id
  syncQuery(id)
  messagesLoading.value = true
  messagesError.value = ''
  messages.value = []
  try {
    const { data } = await getConversation(id)
    if (activeId.value !== id) return
    messages.value = data.messages.map((message) => ({
      ...message,
      citations: message.citations ?? [],
    }))
    await scrollToBottom()
  } catch (error) {
    if (activeId.value === id) {
      messagesError.value = getErrorMessage(error, '加载会话失败')
    }
  } finally {
    if (activeId.value === id) {
      messagesLoading.value = false
    }
  }
}

function startNewChat() {
  if (isStreaming.value) {
    ElMessage.warning('当前回答生成中，请先停止后再新建对话')
    return
  }
  showConversations.value = false
  activeId.value = null
  messages.value = []
  messagesError.value = ''
  messagesLoading.value = false
  draft.value = ''
  syncQuery(null)
  focusComposer()
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 降级处理
  }
  try {
    const textarea = document.createElement('textarea')
    textarea.value = text
    textarea.style.position = 'fixed'
    textarea.style.opacity = '0'
    document.body.appendChild(textarea)
    textarea.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(textarea)
    return ok
  } catch {
    return false
  }
}

async function copyAnswer(msg: UiMessage) {
  const ok = await copyText(msg.content)
  if (ok) {
    ElMessage.success('回答已复制')
  } else {
    ElMessage.warning('复制失败，请手动选择内容复制')
  }
}

function handleKeydown(event: Event | KeyboardEvent) {
  const keyboardEvent = event as KeyboardEvent
  if (keyboardEvent.key === 'Enter' && !keyboardEvent.shiftKey && !keyboardEvent.isComposing) {
    keyboardEvent.preventDefault()
    void send()
  }
}

function stopGeneration() {
  abortController?.abort()
}

async function send(override?: string) {
  if (isStreaming.value) return
  const content = (override ?? draft.value).trim()
  if (!content) {
    ElMessage.warning('请输入问题内容')
    return
  }
  if (content.length > 4000) {
    ElMessage.warning('问题内容不能超过 4000 字')
    return
  }
  if (override === undefined) {
    draft.value = ''
  }

  let conversationId = activeId.value
  if (conversationId === null) {
    try {
      const { data } = await createConversation()
      conversations.value.unshift(data)
      conversationId = data.id
      activeId.value = data.id
      syncQuery(data.id)
    } catch (error) {
      ElMessage.error(getErrorMessage(error, '新建会话失败'))
      if (override === undefined) {
        draft.value = content
      }
      return
    }
  }

  const now = new Date().toISOString()
  tempSeq -= 1
  messages.value.push({
    id: tempSeq,
    role: 'user',
    content,
    citations: [],
    token_usage: {},
    suggestions: [],
    created_at: now,
  })
  tempSeq -= 1
  const assistantTempId = tempSeq
  messages.value.push({
    id: assistantTempId,
    role: 'assistant',
    content: '',
    citations: [],
    token_usage: {},
    suggestions: [],
    created_at: now,
    streaming: true,
    mode: answerMode.value,
  })
  // 从响应式数组读取代理对象，确保后续增量更新能触发视图刷新
  const assistant = messages.value[messages.value.length - 1] as UiMessage

  isStreaming.value = true
  abortController = new AbortController()
  await scrollToBottom()

  try {
    await streamMessage(
      conversationId,
      { content, use_search: useSearch.value, answer_mode: answerMode.value },
      {
        onMeta: (meta) => {
          assistant.citations = meta.citations ?? []
          assistant.model = meta.model
          assistant.mode = meta.answer_mode
          assistant.search = meta.search
          void scrollToBottom()
        },
        onDelta: (chunk) => {
          assistant.content += chunk
          void scrollToBottom()
        },
        onDone: (data) => {
          assistant.id = data.message.id
          if (data.message.content) {
            assistant.content = data.message.content
          }
          assistant.citations = data.message.citations ?? assistant.citations
          assistant.model = data.message.model ?? assistant.model
          assistant.token_usage = data.message.token_usage ?? {}
          assistant.suggestions = data.message.suggestions ?? []
          assistant.created_at = data.message.created_at ?? assistant.created_at
          assistant.search = data.search ?? assistant.search
          assistant.streaming = false
          void refreshConversationsSilently()
          void scrollToBottom()
        },
        onError: (detail) => {
          assistant.error = detail
          assistant.streaming = false
          ElMessage.error(detail)
        },
      },
      abortController.signal,
    )
    if (assistant.streaming && !assistant.error && !assistant.stopped) {
      assistant.streaming = false
      if (!assistant.content) {
        assistant.error = '回答未完成，请重试'
      }
    }
  } catch (error) {
    if ((error as Error)?.name === 'AbortError') {
      assistant.stopped = true
      assistant.streaming = false
      window.setTimeout(() => {
        void refreshConversationsSilently()
      }, 600)
    } else {
      const detail = getErrorMessage(error, '发送消息失败')
      assistant.error = detail
      assistant.streaming = false
      ElMessage.error(detail)
    }
  } finally {
    assistant.streaming = false
    isStreaming.value = false
    abortController = null
    void scrollToBottom()
    focusComposer()
  }
}

async function regenerate(msg: UiMessage) {
  if (isStreaming.value) return
  const conversationId = activeId.value
  if (conversationId === null || msg.role !== 'assistant' || msg.id <= 0) return
  const backup: MessageBackup = {
    content: msg.content,
    citations: [...msg.citations],
    model: msg.model,
    mode: msg.mode,
    search: msg.search ? { ...msg.search } : undefined,
    suggestions: msg.suggestions ? [...msg.suggestions] : [],
    token_usage: msg.token_usage,
  }

  msg.streaming = true
  msg.stopped = false
  msg.error = ''
  msg.content = ''
  msg.citations = []
  msg.suggestions = []
  msg.search = undefined
  msg.mode = answerMode.value
  isStreaming.value = true
  abortController = new AbortController()
  await scrollToBottom()

  try {
    await regenerateMessage(
      conversationId,
      msg.id,
      { use_search: useSearch.value, answer_mode: answerMode.value },
      {
        onMeta: (meta) => {
          msg.citations = meta.citations ?? []
          msg.model = meta.model
          msg.mode = meta.answer_mode
          msg.search = meta.search
          void scrollToBottom()
        },
        onDelta: (chunk) => {
          msg.content += chunk
          void scrollToBottom()
        },
        onDone: (data) => {
          msg.id = data.message.id
          if (data.message.content) {
            msg.content = data.message.content
          }
          msg.citations = data.message.citations ?? msg.citations
          msg.model = data.message.model ?? msg.model
          msg.token_usage = data.message.token_usage ?? {}
          msg.suggestions = data.message.suggestions ?? []
          msg.created_at = data.message.created_at ?? msg.created_at
          msg.search = data.search ?? msg.search
          msg.streaming = false
          void refreshConversationsSilently()
          void scrollToBottom()
        },
        onError: (detail) => {
          restoreBackup(msg, backup)
          msg.error = detail
          msg.streaming = false
          ElMessage.error(detail)
        },
      },
      abortController.signal,
    )
    if (msg.streaming && !msg.error && !msg.stopped) {
      msg.streaming = false
      if (!msg.content) {
        restoreBackup(msg, backup)
        msg.error = '回答未完成，请重试'
      }
    }
  } catch (error) {
    if ((error as Error)?.name === 'AbortError') {
      msg.stopped = true
      msg.streaming = false
      if (!msg.content) {
        restoreBackup(msg, backup)
      }
      window.setTimeout(() => {
        void refreshConversationsSilently()
      }, 600)
    } else {
      const detail = getErrorMessage(error, '重新生成失败')
      restoreBackup(msg, backup)
      msg.error = detail
      msg.streaming = false
      ElMessage.error(detail)
    }
  } finally {
    msg.streaming = false
    isStreaming.value = false
    abortController = null
    void scrollToBottom()
    focusComposer()
  }
}

async function handleRename(conv: Conversation) {
  let value: string | null = null
  try {
    const result = await ElMessageBox.prompt('请输入新的会话标题', '重命名会话', {
      inputValue: conv.title,
      inputValidator: (input: string) => {
        const text = (input ?? '').trim()
        if (!text) return '标题不能为空'
        if (text.length > 120) return '标题不能超过 120 个字符'
        return true
      },
      confirmButtonText: '保存',
      cancelButtonText: '取消',
    })
    value = result.value
  } catch {
    return
  }
  try {
    const { data } = await renameConversation(conv.id, (value ?? '').trim())
    const target = conversations.value.find((item) => item.id === conv.id)
    if (target) target.title = data.title
    ElMessage.success('会话已重命名')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重命名失败'))
  }
}

async function handleDelete(conv: Conversation) {
  try {
    await ElMessageBox.confirm(
      `确定删除会话“${conv.title}”吗？删除后消息记录无法恢复。`,
      '删除会话',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  if (isStreaming.value && activeId.value === conv.id) {
    ElMessage.warning('当前回答生成中，请先停止后再删除')
    return
  }
  try {
    await deleteConversation(conv.id)
    conversations.value = conversations.value.filter((item) => item.id !== conv.id)
    if (activeId.value === conv.id) {
      const next = conversations.value[0]
      if (next) {
        await selectConversation(next.id)
      } else {
        activeId.value = null
        messages.value = []
        syncQuery(null)
      }
    }
    ElMessage.success('会话已删除')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除失败'))
  }
}

onMounted(async () => {
  await loadConversations()
  const queryId = Number(route.query.id)
  const fromQuery =
    Number.isInteger(queryId) && queryId > 0
      ? conversations.value.find((item) => item.id === queryId)
      : undefined
  const target = fromQuery ?? conversations.value[0]
  if (target) {
    await selectConversation(target.id)
  } else {
    syncQuery(null)
  }
})

onBeforeUnmount(() => {
  abortController?.abort()
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }
})
</script>

<template>
  <div class="chat-page">
    <button
      type="button"
      class="chat-history-toggle"
      aria-controls="chat-conversations"
      :aria-expanded="showConversations"
      @click="showConversations = !showConversations"
    >{{ showConversations ? '收起会话列表' : '打开会话列表' }}</button>
    <aside id="chat-conversations" class="chat-side" :class="{ 'is-open': showConversations }">
      <div class="chat-side-head">
        <div>
          <div class="chat-side-title">对话记录</div>
          <div class="chat-side-sub">{{ conversations.length }} 个会话</div>
        </div>
        <el-button type="primary" :icon="Plus" circle size="small" title="新建对话" @click="startNewChat" />
      </div>

      <div class="chat-search">
        <el-input
          v-model="searchKeyword"
          size="small"
          clearable
          placeholder="搜索会话标题或消息内容"
          :prefix-icon="Search"
          @input="handleSearchInput"
          @keyup.enter="runConversationSearch"
          @clear="clearSearch"
        />
        <div v-if="searchKeyword.trim()" class="chat-search-meta">
          <span>搜索「{{ searchKeyword.trim() }}」：{{ conversations.length }} 个结果</span>
          <el-button link size="small" @click="clearSearch">清除</el-button>
        </div>
      </div>

      <div v-loading="listLoading || searching" class="chat-conv-list">
        <div v-if="!listLoading && !searching && conversations.length === 0" class="chat-conv-empty">
          {{
            searchKeyword.trim()
              ? '没有找到匹配的会话，试试其他关键词'
              : '还没有对话，点击右上角 + 开始提问'
          }}
        </div>
        <div
          v-for="conv in conversations"
          :key="conv.id"
          class="chat-conv-item"
          :class="{ 'is-active': conv.id === activeId }"
        >
          <button type="button" class="chat-conv-main" :aria-current="conv.id === activeId ? 'true' : undefined" @click="selectConversation(conv.id)">
            <span class="chat-conv-title">{{ conv.title }}</span>
            <span class="chat-conv-meta">{{ conv.message_count }} 条消息 · {{ formatTime(conv.updated_at) }}</span>
          </button>
          <div class="chat-conv-actions">
            <el-button link size="small" :icon="EditPen" title="重命名" @click.stop="handleRename(conv)" />
            <el-button link size="small" :icon="Delete" title="删除" @click.stop="handleDelete(conv)" />
          </div>
        </div>
      </div>
    </aside>

    <section class="chat-main">
      <header class="chat-head">
        <div class="chat-head-title">
          <el-icon><ChatDotRound /></el-icon>
          <span class="chat-head-name">{{ activeTitle }}</span>
          <el-tag v-if="useSearch" size="small" type="success" effect="plain">联网搜索开启</el-tag>
        </div>
        <div class="chat-head-controls">
          <el-radio-group v-model="answerMode" size="small">
            <el-radio-button value="guided">引导式</el-radio-button>
            <el-radio-button value="direct">直接解答</el-radio-button>
          </el-radio-group>
          <el-switch v-model="useSearch" active-text="联网搜索" size="small" />
        </div>
      </header>

      <div ref="messagesBox" class="chat-messages">
        <div v-if="messagesLoading" class="chat-loading">正在加载对话…</div>
        <el-alert
          v-else-if="messagesError"
          :title="messagesError"
          type="error"
          show-icon
          :closable="false"
          class="chat-alert"
        />
        <div v-else-if="messages.length === 0" class="chat-welcome">
          <h2>今天想学点什么？</h2>
          <p>
            我会结合你的学习档案、当前目标和正在学习的单元来回答。开启「联网搜索」还能引用网络资料并标注来源。
          </p>
          <div class="chat-examples">
            <button
              v-for="item in examples"
              :key="item"
              type="button"
              class="chat-example"
              @click="send(item)"
            >
              {{ item }}
            </button>
          </div>
        </div>

        <template v-else>
          <div
            v-for="msg in messages"
            :key="msg.id"
            class="chat-msg"
            :class="msg.role === 'user' ? 'is-user' : 'is-assistant'"
          >
            <div class="chat-avatar">{{ msg.role === 'user' ? '我' : 'AI' }}</div>
            <div class="chat-msg-body">
              <div class="chat-bubble">
                <template v-if="msg.role === 'user'">
                  <div class="chat-user-text">{{ msg.content }}</div>
                </template>
                <template v-else>
                  <MarkdownView v-if="msg.content" :content="msg.content" />
                  <div v-if="msg.streaming && !msg.content" class="chat-typing">
                    <span></span><span></span><span></span>
                  </div>
                  <div v-if="msg.stopped" class="chat-msg-note">已停止生成</div>
                  <div v-if="msg.error" class="chat-msg-error">{{ msg.error }}</div>
                </template>
              </div>

              <template v-if="msg.role === 'assistant'">
                <div v-if="msg.citations.length" class="chat-citations">
                  <div class="chat-citations-title">
                    <el-icon><Search /></el-icon>
                    <span>参考来源</span>
                    <span v-if="msg.search?.cached" class="chat-cache-tag">缓存命中</span>
                  </div>
                  <a
                    v-for="cite in msg.citations"
                    :key="cite.index"
                    :href="cite.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="chat-citation"
                  >
                    <span class="chat-citation-index">[{{ cite.index }}]</span>
                    <span class="chat-citation-main">
                      <span class="chat-citation-title">{{ cite.title }}</span>
                      <span class="chat-citation-snippet">{{ cite.snippet }}</span>
                      <span class="chat-citation-source">{{ cite.source || cite.url }}</span>
                    </span>
                  </a>
                </div>

                <div
                  v-if="msg.search"
                  class="chat-search-status"
                  :class="{ 'is-error': msg.search.error }"
                >
                  {{ searchStatusText(msg) }}
                </div>

                <div v-if="msg.content && !msg.streaming" class="chat-msg-actions">
                  <el-button link size="small" :icon="CopyDocument" @click="copyAnswer(msg)">
                    复制回答
                  </el-button>
                  <el-button
                    v-if="isLastAssistant(msg) && !isStreaming"
                    link
                    size="small"
                    :icon="RefreshRight"
                    @click="regenerate(msg)"
                  >
                    重新生成
                  </el-button>
                  <span v-if="modeText(msg)" class="chat-msg-meta">{{ modeText(msg) }}</span>
                  <span v-if="modelText(msg)" class="chat-msg-meta">{{ modelText(msg) }}</span>
                </div>

                <div
                  v-if="!msg.streaming && msg.content && msg.suggestions && msg.suggestions.length"
                  class="chat-followups"
                >
                  <span class="chat-followups-label">你可能还想问</span>
                  <button
                    v-for="(item, index) in msg.suggestions"
                    :key="index"
                    type="button"
                    class="chat-followup"
                    :disabled="isStreaming"
                    @click="send(item)"
                  >
                    {{ item }}
                  </button>
                </div>
              </template>
            </div>
          </div>
        </template>
      </div>

      <footer class="chat-composer">
        <el-input
          ref="inputRef"
          v-model="draft"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 5 }"
          resize="none"
          maxlength="4000"
          placeholder="输入你的问题，Enter 发送，Shift + Enter 换行"
          :disabled="isStreaming"
          @keydown="handleKeydown"
        />
        <div class="chat-composer-bar">
          <span class="chat-composer-hint">
            AI 回答可能有误，请核对关键信息。
          </span>
          <div class="chat-composer-btns">
            <el-button v-if="isStreaming" type="danger" plain :icon="CircleClose" @click="stopGeneration">
              停止生成
            </el-button>
            <el-button v-else type="primary" :icon="Promotion" :disabled="!draft.trim()" @click="send()">
              发送
            </el-button>
          </div>
        </div>
      </footer>
    </section>
  </div>
</template>
