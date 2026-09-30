import { useRef, useState } from 'react'
import { Link2, Search } from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { ApiError, parseUrl } from '@/lib/api'
import type { ParseResponse } from '@/lib/types'

const EXAMPLES = [
  { label: 'YouTube', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
  { label: 'Bilibili', url: 'https://www.bilibili.com/video/BV1GJ411x7h7' },
]

export function Hero({ onParsed, onParsingChange }: { onParsed: (result: ParseResponse | null) => void; onParsingChange: (loading: boolean) => void }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const handleSubmit = async () => {
    const trimmed = url.trim()
    if (!trimmed || !/^https?:\/\//i.test(trimmed)) {
      setError(trimmed ? '链接需要以 http:// 或 https:// 开头' : '请先粘贴一个视频链接')
      inputRef.current?.focus()
      return
    }
    setLoading(true)
    onParsingChange(true)
    setError(null)
    onParsed(null)
    try {
      onParsed(await parseUrl(trimmed))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '解析失败，请稍后重试')
    } finally {
      setLoading(false)
      onParsingChange(false)
    }
  }

  return (
    <section className="bg-gradient-to-b from-elevated via-canvas to-surface px-4 pt-14 pb-16 text-center sm:px-6 sm:pt-20 sm:pb-20 lg:pt-24">
      <div className="mx-auto max-w-4xl">
        <div className="inline-flex items-center gap-2 rounded-full border border-border bg-white px-4 py-1.5 text-sm text-secondary shadow-sm">
          <span className="size-2 rounded-full bg-success" />
          支持 1000+ 平台，永久免费使用
        </div>
        <h1 className="mt-6 text-4xl font-bold leading-tight tracking-tight text-primary sm:text-5xl lg:text-6xl">
          免费视频下载，<span className="text-brand">一键保存</span>
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-secondary sm:text-lg">
          粘贴视频链接，智能解析下载。支持 YouTube、Bilibili、抖音、TikTok 等平台，多种清晰度可选，还能把字幕一起存进视频、生成 AI 总结。
        </p>

        <div id="hero-input" className="mx-auto mt-9 max-w-2xl scroll-mt-24">
          <div className="flex flex-col gap-2 sm:h-14 sm:flex-row sm:gap-0 sm:overflow-hidden sm:rounded-full sm:border sm:border-border sm:bg-white sm:shadow-sm">
            <div className="flex h-14 min-w-0 flex-1 items-center gap-2.5 rounded-full border border-border bg-white px-5 sm:h-full sm:rounded-none sm:border-0">
              <Link2 className="size-5 shrink-0 text-muted" />
              <input
                ref={inputRef}
                type="url"
                value={url}
                onChange={(event) => { setUrl(event.target.value); if (error) setError(null) }}
                onKeyDown={(event) => { if (event.key === 'Enter' && !loading) void handleSubmit() }}
                disabled={loading}
                aria-label="视频链接"
                placeholder="粘贴视频链接，例如 https://www.bilibili.com/video/BV..."
                className="h-full min-w-0 flex-1 bg-transparent text-base text-primary outline-none placeholder:text-muted"
              />
            </div>
            <Button
              size="lg"
              className="h-14 rounded-full px-7 shadow-none sm:rounded-none sm:px-9"
              icon={<Search className="size-5" />}
              loading={loading}
              onClick={() => void handleSubmit()}
            >
              {loading ? '解析中' : '解析视频'}
            </Button>
          </div>
          {error && <p role="alert" className="mt-3 text-left text-sm text-danger">{error}</p>}
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-center gap-2 text-sm text-muted">
          <span>试试：</span>
          {EXAMPLES.map((example) => (
            <button
              key={example.label}
              type="button"
              className="rounded-full border border-border bg-white px-4 py-1.5 transition-colors hover:border-border-strong hover:text-brand"
              onClick={() => { setUrl(example.url); setError(null); inputRef.current?.focus() }}
            >
              {example.label}
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
