/**
 * 任务中心面板。
 *
 * 由原「任务中心」页面抽出的内容区，不含 `PageShell` 和页面级标题，
 * 供「使用」页在页内 Tab 中复用（路由见 `frontend/src/views/DownloadView.tsx`）。
 * 列表、筛选和实时更新逻辑与独立页面时期保持一致：
 * 列表走 `GET /api/jobs`，进行中的任务各自订阅 SSE，另有低频轮询兜底。
 */

import { useMemo, useState } from 'react'
import { Inbox, Link2, RefreshCw } from 'lucide-react'

import { JobCard } from '@/components/JobCard'
import { Button } from '@/components/ui/Button'
import { EmptyState, Skeleton } from '@/components/ui/Skeleton'
import { Tabs, type TabItem } from '@/components/ui/Tabs'
import { cn } from '@/lib/cn'
import type { JobDetail, JobStatus } from '@/lib/types'
import { useJobList } from '@/lib/useJobList'

type FilterId = 'all' | 'active' | 'finished' | 'failed'

const ACTIVE_STATUSES: JobStatus[] = ['queued', 'downloading', 'postprocessing', 'fetching_subtitle', 'summarizing']

const FILTERS: TabItem<FilterId>[] = [
  { id: 'all', label: '全部' },
  { id: 'active', label: '进行中' },
  { id: 'finished', label: '已完成' },
  { id: 'failed', label: '失败与取消' },
]

function matchesFilter(job: JobDetail, filter: FilterId): boolean {
  if (filter === 'active') return ACTIVE_STATUSES.includes(job.status)
  if (filter === 'finished') return job.status === 'finished'
  if (filter === 'failed') return job.status === 'error' || job.status === 'cancelled'
  return true
}

interface JobsPanelProps {
  /** 空态里「去解析下载」的动作，由外层切回解析 Tab */
  onGoParse: () => void
}

export function JobsPanel({ onGoParse }: JobsPanelProps) {
  const { jobs, loading, error, refresh } = useJobList()
  const [filter, setFilter] = useState<FilterId>('all')
  const [refreshing, setRefreshing] = useState(false)

  const counts = useMemo(
    () => ({
      all: jobs.length,
      active: jobs.filter((job) => matchesFilter(job, 'active')).length,
      finished: jobs.filter((job) => matchesFilter(job, 'finished')).length,
      failed: jobs.filter((job) => matchesFilter(job, 'failed')).length,
    }),
    [jobs],
  )

  const visible = useMemo(() => jobs.filter((job) => matchesFilter(job, filter)), [jobs, filter])

  const handleRefresh = async () => {
    setRefreshing(true)
    try {
      await refresh()
    } finally {
      setRefreshing(false)
    }
  }

  return <>
    <div className="flex flex-wrap items-end justify-between gap-4">
      <p className="max-w-2xl text-base leading-relaxed text-secondary">
        进行中的任务会自动更新。下载任务完成后可以下载、预览或复制直链，总结任务可以直接打开结果页。
      </p>
      <Button
        variant="secondary"
        icon={<RefreshCw className={cn('size-4', refreshing && 'animate-spin')} />}
        disabled={refreshing}
        onClick={() => void handleRefresh()}
      >
        刷新
      </Button>
    </div>

    <div className="mt-6 rounded-2xl border border-border bg-surface p-2 shadow-sm">
      <Tabs
        items={FILTERS.map((item) => ({ ...item, label: `${item.label} ${counts[item.id]}` }))}
        active={filter}
        onChange={setFilter}
      />
    </div>

    {error && (
      <div className="mt-4 rounded-2xl border border-danger/20 bg-danger/5 px-4 py-3">
        <p className="text-sm text-danger">{error}</p>
        <p className="mt-1 text-xs text-muted">请确认后端已启动。</p>
      </div>
    )}

    <div className="mt-6 space-y-4">
      {loading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-32 w-full rounded-2xl" />)}
      {!loading && visible.filter((job) => job.kind !== 'summary' || !visible.some((candidate) => candidate.kind === 'download' && candidate.url === job.url)).map((job) => {
        const linkedSummary = job.kind === 'download' ? visible.find((candidate) => candidate.kind === 'summary' && candidate.url === job.url) : undefined
        return <JobCard key={job.id} job={job} linkedJob={linkedSummary} compact onChanged={() => void refresh()} />
      })}
      {!loading && visible.length === 0 && (
        <EmptyState
          icon={<Inbox className="size-6" />}
          title={filter === 'all' ? '还没有任何任务' : '这个分类下没有任务'}
          description={
            filter === 'all'
              ? '在「解析下载」里粘贴一个视频链接开始下载，或对有字幕的视频生成 AI 解读。任务会保留 24 小时。'
              : '切换到其他分类看看。'
          }
          action={
            filter === 'all'
              ? <Button icon={<Link2 className="size-4" />} onClick={onGoParse}>去解析下载</Button>
              : <Button variant="secondary" onClick={() => setFilter('all')}>查看全部</Button>
          }
        />
      )}
    </div>

    {!loading && jobs.length > 0 && (
      <p className="mt-8 text-center text-sm text-muted">任务与文件默认保留 24 小时，超时由后台定时清理。</p>
    )}
  </>
}
