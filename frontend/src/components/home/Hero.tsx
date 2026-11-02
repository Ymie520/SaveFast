import { Captions, Check, Link2, ListVideo, Search, Sparkles } from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { ApiError, parseUrl } from '@/lib/api'
import type { ParseResponse } from '@/lib/types'
import { extractVideoUrl } from '@/lib/videoUrl'

const EXAMPLES = [
  { label: 'YouTube', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
  { label: 'Bilibili', url: 'https://www.bilibili.com/video/BV1GJ411x7h7' },
]

const WORKFLOW = [
  { icon: Link2, title: '解析链接', description: '识别平台、时长和可用格式' },
  { icon: ListVideo, title: '选择输出', description: '清晰度、纯音频和平台字幕' },
  { icon: Sparkles, title: '留下重点', description: '总结、思维导图和 AI 问答' },
]

export function Hero({ onParsed, onParsingChange }: { onParsed: (result: ParseResponse | null) => void; onParsingChange: (loading: boolean) => void }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const handleSubmit = async () => {
    let videoUrl: string
    try {
      videoUrl = extractVideoUrl(url)
    } catch (error) {
      setError(error instanceof Error ? error.message : '请检查粘贴的视频链接')
      inputRef.current?.focus()
      return
    }
    setUrl(videoUrl)
    setLoading(true)
    onParsingChange(true)
    setError(null)
    onParsed(null)
    try {
      onParsed(await parseUrl(videoUrl))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '解析失败，请稍后重试')
    } finally {
      setLoading(false)
      onParsingChange(false)
    }
  }

  return (
    <section className="border-b border-border bg-canvas px-4 pb-10 pt-8 sm:px-6 sm:pb-12 sm:pt-12 lg:px-8 lg:pt-14">
      <div className="mx-auto max-w-page">
        <div className="grid items-center gap-8 lg:grid-cols-[minmax(0,1.12fr)_minmax(20rem,0.88fr)] lg:gap-12">
          <div className="savefast-motion-rise">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-secondary">
              <span className="inline-flex items-center gap-2 font-medium text-brand"><span className="savefast-status-dot size-2 rounded-full bg-success" />视频工作台</span>
              <span className="hidden text-muted sm:inline">下载 · 字幕 · AI 解读</span>
            </div>
            <h1 className="mt-5 max-w-2xl text-4xl font-bold leading-[1.12] tracking-tight text-primary sm:text-5xl lg:text-[3.75rem]">
              把视频保存下来，<span className="block">也把重点留下来</span>
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-secondary sm:text-lg">
              SaveFast 是一个基于平台字幕的视频下载与 AI 解读工具。粘贴链接后，先选清晰度和字幕，再决定下载或生成解读；支持 YouTube、Bilibili、抖音、TikTok 等平台。
            </p>

            <div id="hero-input" className="mt-7 max-w-2xl scroll-mt-24">
              <div className="flex flex-col gap-2 sm:h-14 sm:flex-row sm:gap-0 sm:overflow-hidden sm:rounded-full sm:border sm:border-border sm:bg-surface sm:shadow-sm">
                <div className="flex h-14 min-w-0 flex-1 items-center gap-2.5 rounded-full border border-border bg-surface px-5 sm:h-full sm:rounded-none sm:border-0">
                  <Link2 className="size-5 shrink-0 text-muted" />
                  <input
                    ref={inputRef}
                    type="url"
                    value={url}
                    onChange={(event) => { setUrl(event.target.value); if (error) setError(null) }}
                    onKeyDown={(event) => { if (event.key === 'Enter' && !loading) void handleSubmit() }}
                    disabled={loading}
                    aria-label="视频链接"
                    placeholder="粘贴视频链接或分享文案，例如 https://www.bilibili.com/video/BV..."
                    className="h-full min-w-0 flex-1 bg-transparent text-base text-primary outline-none placeholder:text-muted"
                  />
                </div>
                <Button
                  size="lg"
                  className="h-14 rounded-full px-7 shadow-none sm:rounded-none sm:px-8"
                  icon={<Search className="size-5" />}
                  loading={loading}
                  onClick={() => void handleSubmit()}
                >
                  {loading ? '解析中' : '解析视频'}
                </Button>
              </div>
              {error && <p role="alert" className="mt-3 text-left text-sm text-danger">{error}</p>}
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-muted">
              <span>试试：</span>
              {EXAMPLES.map((example) => (
                <button
                  key={example.label}
                  type="button"
                  className="rounded-full border border-border bg-surface px-3.5 py-1.5 transition-colors hover:border-border-strong hover:text-brand"
                  onClick={() => { setUrl(example.url); setError(null); inputRef.current?.focus() }}
                >
                  {example.label}
                </button>
              ))}
              <span className="inline-flex items-center gap-1.5 sm:ml-2"><Captions className="size-4 text-brand" />只使用平台字幕，不做语音转写</span>
            </div>
          </div>

          <div className="savefast-motion-rise-delay rounded-2xl border border-border bg-surface p-5 shadow-sm lg:mt-5">
            <div className="flex items-center justify-between border-b border-border pb-4">
              <div>
                <p className="text-xs font-semibold tracking-[0.12em] text-brand">处理流程</p>
                <h2 className="mt-1 text-lg font-semibold text-primary">三步完成一次处理</h2>
              </div>
              <span className="rounded-full bg-elevated px-3 py-1 text-xs font-medium text-secondary">可控输出</span>
            </div>
            <div className="divide-y divide-border">
              {WORKFLOW.map((step, index) => (
                <div key={step.title} className="savefast-interactive-lift -mx-2 flex gap-3.5 rounded-xl px-2 py-4 first:pt-5 last:pb-2">
                  <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-elevated text-brand">
                    <step.icon className="size-4.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs text-muted">0{index + 1}</span>
                      <h3 className="text-sm font-semibold text-primary">{step.title}</h3>
                    </div>
                    <p className="mt-1 text-sm leading-relaxed text-secondary">{step.description}</p>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-3 flex items-center gap-2 border-t border-border pt-4 text-sm text-secondary">
              <Check className="size-4 text-success" />
              <span>完整字幕保留，模型输入单独控制长度</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
