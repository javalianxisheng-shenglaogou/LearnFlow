<script setup lang="ts">
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{ content: string }>()

const html = computed(() => renderMarkdown(props.content))

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 降级到 execCommand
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

async function handleClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null
  const button = target?.closest<HTMLButtonElement>('[data-copy-code]')
  if (!button) return
  const pre = button.closest('pre')
  const code = pre?.querySelector('code')
  if (!code) return
  const ok = await copyText(code.innerText)
  if (ok) {
    const original = button.textContent
    button.textContent = '已复制'
    window.setTimeout(() => {
      if (button.isConnected) button.textContent = original || '复制'
    }, 1500)
  } else {
    ElMessage.warning('复制失败，请手动选择代码复制')
  }
}
</script>

<template>
  <div class="markdown-body" @click="handleClick" v-html="html"></div>
</template>
