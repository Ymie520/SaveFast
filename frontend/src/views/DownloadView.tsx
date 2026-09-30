import { useState } from 'react'
import { Link2, Search } from 'lucide-react'
import { useLocation } from 'react-router-dom'

import { InlineDownloader } from '@/components/home/InlineDownloader'
import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { ParseSkeleton } from '@/components/ui/Skeleton'
import { ApiError, parseUrl } from '@/lib/api'
import type { ParseResponse } from '@/lib/types'

export function DownloadView() {
  const location = useLocation()
  const initial = (location.state as { parsed?: ParseResponse } | null)?.parsed ?? null
  const [parsed, setParsed] = useState<ParseResponse | null>(initial)
  const [url, setUrl] = useState(initial?.url ?? '')
  const [parsing, setParsing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [generation, setGeneration] = useState(0)

  const handleParse = async () => {
    const trimmed = url.trim()
    if (!trimmed || !/^https?:\/\//i.test(trimmed)) {
      setError(trimmed ? '链接需要以 http:// 或 https:// 开头' : '请先粘贴一个视频链接')
      return
    }
    setParsing(true)
    setParsed(null)
    setError(null)
    try {
      setParsed(await parseUrl(trimmed))
      setGeneration((value) => value + 1)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '解析失败，请稍后重试')
    } finally {
      setParsing(false)
    }
  }

  return <PageShell>
    <div className="mx-auto max-w-page px-4 pt-14 pb-10 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold text-primary sm:text-4xl">下载器</h1>
      <p className="mt-3 text-base leading-relaxed text-secondary">粘贴链接后选择画质、要内嵌的字幕与下载方式。</p>
      <div className="mt-8 flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="flex h-14 min-w-0 flex-1 items-center gap-2.5 rounded-full border border-border bg-white px-5">
          <Link2 className="size-5 shrink-0 text-muted" />
          <input type="url" aria-label="视频链接" placeholder="粘贴视频链接" value={url} disabled={parsing} onChange={(event) => { setUrl(event.target.value); setError(null) }} onKeyDown={(event) => { if (event.key === 'Enter' && !parsing) void handleParse() }} className="min-w-0 flex-1 bg-transparent text-base text-primary outline-none placeholder:text-muted" />
        </div>
        <Button size="lg" icon={<Search className="size-5" />} loading={parsing} onClick={() => void handleParse()}>{parsing ? '解析中' : '解析视频'}</Button>
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
    </div>
    {parsing && <div className="mx-auto max-w-page px-4 pb-10 sm:px-6 lg:px-8"><ParseSkeleton /></div>}
    {!parsing && parsed && <InlineDownloader key={`${generation}-${parsed.url}`} parsed={parsed} />}
  </PageShell>
}
