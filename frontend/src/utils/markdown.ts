import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/common'
import katexPlugin from '@vscode/markdown-it-katex'
import 'highlight.js/styles/github.css'
import 'katex/dist/katex.css'

const markdownItKatex =
  (katexPlugin as unknown as { default?: typeof katexPlugin }).default ?? katexPlugin

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function safeHref(href: string): string {
  const trimmed = href.trim()
  if (/^(https?:|mailto:)/i.test(trimmed) || trimmed.startsWith('/') || trimmed.startsWith('#')) {
    return trimmed
  }
  return '#'
}

function renderCodeBlock(str: string, lang: string): string {
  const language = (lang || '').trim().split(/\s+/)[0]?.toLowerCase() ?? ''
  const known = Boolean(language && hljs.getLanguage(language))
  let body: string
  try {
    body = known
      ? hljs.highlight(str, { language, ignoreIllegals: true }).value
      : escapeHtml(str)
  } catch {
    body = escapeHtml(str)
  }
  const label = language || 'text'
  return (
    `<pre class="code-block"><div class="code-head">` +
    `<span class="code-lang">${escapeHtml(label)}</span>` +
    `<button class="code-copy" type="button" data-copy-code>复制</button>` +
    `</div><code class="hljs${known ? ` language-${escapeHtml(language)}` : ''}">${body}</code></pre>`
  )
}

const renderer = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
  highlight: renderCodeBlock,
})

renderer.use(markdownItKatex, { throwOnError: false })

const defaultLinkOpen = renderer.renderer.rules.link_open

renderer.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const token = tokens[idx]
  const hrefIndex = token.attrIndex('href')
  if (hrefIndex >= 0 && token.attrs) {
    const [name, value] = token.attrs[hrefIndex]
    token.attrs[hrefIndex] = [name, safeHref(String(value))]
  }
  token.attrSet('target', '_blank')
  token.attrSet('rel', 'noopener noreferrer')
  if (defaultLinkOpen) {
    return defaultLinkOpen(tokens, idx, options, env, self)
  }
  return self.renderToken(tokens, idx, options)
}

/** 将 Markdown 渲染为安全 HTML（禁用原始 HTML，链接强制新窗口打开）。 */
export function renderMarkdown(source: string): string {
  if (!source) return ''
  return renderer.render(source)
}
