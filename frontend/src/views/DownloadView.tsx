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
    <div className="mx-auto max-w-4xl px-4 pt-12 pb-8 sm:px-6">
      <h1 className="text-3xl font-bold text-primary">下载器</h1>
      <p className="mt-2 text-sm text-secondary">粘贴链接后选择画质、字幕与下载方式。</p>
      <div className="mt-6 flex flex-col gap-2 sm:flex-row"><div className="flex h-12 min-w-0 flex-1 items-center gap-2 rounded-full border border-border bg-white px-4"><Link2 className="size-4 shrink-0 text-muted" /><input type="url" aria-label="视频链接" placeholder="粘贴视频链接" value={url} disabled={parsing} onChange={(event) => { setUrl(event.target.value); setError(null) }} onKeyDown={(event) => { if (event.key === 'Enter' && !parsing) void handleParse() }} className="min-w-0 flex-1 bg-transparent text-sm text-primary outline-none placeholder:text-muted" /></div><Button icon={<Search className="size-4" />} className="h-12 rounded-full px-7" loading={parsing} onClick={() => void handleParse()}>{parsing ? '解析中' : '解析视频'}</Button></div>
      {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
    </div>
    {parsing && <div className="mx-auto max-w-4xl px-4 pb-8 sm:px-6"><ParseSkeleton /></div>}
    {!parsing && parsed && <InlineDownloader key={`${generation}-${parsed.url}`} parsed={parsed} />}
  </PageShell>
}
