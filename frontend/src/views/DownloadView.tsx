/**
 * 「使用」页：把解析下载和任务中心合并成一个入口，页内用 Tab 切换。
 *
 * 拆分理由见 `AGENTS.md`：/tasks 会重定向到这里，避免两个入口分别维护。
 * Tab 状态同步到 `?tab=jobs`，方便从任务中心链接直接跳进来（刷新或分享都落在同一个 Tab）。
 *
 * 两个面板的挂载策略不同：
 *   - 解析面板始终挂载，切走时只是隐藏，避免丢失清晰度、字幕轨道和 AI 解读面板的选择；
 *   - 任务面板按需挂载，没进任务 Tab 时不会建立 SSE 订阅。
 */

import { useCallback, useState } from 'react'
import { Link2, Search } from 'lucide-react'
import { useLocation, useSearchParams } from 'react-router-dom'

import { InlineDownloader } from '@/components/home/InlineDownloader'
import { JobsPanel } from '@/components/jobs/JobsPanel'
import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { ParseSkeleton } from '@/components/ui/Skeleton'
import { ApiError, parseUrl } from '@/lib/api'
import { cn } from '@/lib/cn'
import type { ParseResponse } from '@/lib/types'

type UseTab = 'parse' | 'jobs'

const TABS: { id: UseTab; label: string }[] = [
  { id: 'parse', label: '解析下载' },
  { id: 'jobs', label: '任务中心' },
]

export function DownloadView() {
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const initial = (location.state as { parsed?: ParseResponse } | null)?.parsed ?? null
  const [parsed, setParsed] = useState<ParseResponse | null>(initial)
  const [url, setUrl] = useState(initial?.url ?? '')
  const [parsing, setParsing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [generation, setGeneration] = useState(0)

  const tab: UseTab = searchParams.get('tab') === 'jobs' ? 'jobs' : 'parse'

  // 用 replace 写入查询参数：Tab 切换不应该堆进浏览器历史，否则「后退」会被困在 Tab 之间。
  const switchTab = useCallback(
    (next: UseTab) => {
      setSearchParams(
        (prev) => {
          const params = new URLSearchParams(prev)
          if (next === 'jobs') {
            params.set('tab', 'jobs')
          } else {
            params.delete('tab')
          }
          return params
        },
        { replace: true },
      )
    },
    [setSearchParams],
  )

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
    <div className="mx-auto max-w-page px-4 pt-14 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold text-primary sm:text-4xl">视频解析与任务中心</h1>
      <p className="mt-3 text-base leading-relaxed text-secondary">粘贴链接开始解析，或切换到任务中心查看下载与 AI 解读的进度。</p>
      <div role="tablist" className="mt-8 flex items-center gap-6 border-b border-border">
        {TABS.map((item) => {
          const isActive = item.id === tab
          return (
            <button
              key={item.id}
              role="tab"
              type="button"
              aria-selected={isActive}
              onClick={() => switchTab(item.id)}
              className={cn(
                '-mb-px border-b-2 px-1 pb-3 text-sm font-medium transition-colors',
                isActive ? 'border-brand text-brand' : 'border-transparent text-secondary hover:text-primary',
              )}
            >
              {item.label}
            </button>
          )
        })}
      </div>
    </div>

    {/* 解析面板：始终挂载，切到任务 Tab 时仅隐藏 */}
    <div className={tab === 'parse' ? undefined : 'hidden'}>
      <div className="mx-auto max-w-page px-4 pt-8 pb-10 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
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
    </div>

    {/* 任务面板：按需挂载，避免没进任务 Tab 就建立 SSE 订阅 */}
    {tab === 'jobs' && (
      <div className="mx-auto max-w-page px-4 pt-8 pb-14 sm:px-6 lg:px-8">
        <JobsPanel onGoParse={() => switchTab('parse')} />
      </div>
    )}
  </PageShell>
}
