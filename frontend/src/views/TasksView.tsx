import { useMemo, useState } from 'react'
import { Inbox, Link2, RefreshCw } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { JobCard } from '@/components/JobCard'
import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { EmptyState, Skeleton } from '@/components/ui/Skeleton'
import { Tabs, type TabItem } from '@/components/ui/Tabs'
import { cn } from '@/lib/cn'
import type { JobDetail, JobStatus } from '@/lib/types'
import { useJobList } from '@/lib/useJobList'

type FilterId = 'all' | 'active' | 'finished' | 'failed'
const ACTIVE_STATUSES: JobStatus[] = ['queued', 'downloading', 'postprocessing', 'fetching_subtitle', 'summarizing']
const FILTERS: TabItem<FilterId>[] = [{ id: 'all', label: '全部' }, { id: 'active', label: '进行中' }, { id: 'finished', label: '已完成' }, { id: 'failed', label: '失败与取消' }]

function matchesFilter(job: JobDetail, filter: FilterId): boolean {
  if (filter === 'active') return ACTIVE_STATUSES.includes(job.status)
  if (filter === 'finished') return job.status === 'finished'
  if (filter === 'failed') return job.status === 'error' || job.status === 'cancelled'
  return true
}

export function TasksView() {
  const navigate = useNavigate()
  const { jobs, loading, error, refresh } = useJobList()
  const [filter, setFilter] = useState<FilterId>('all')
  const [refreshing, setRefreshing] = useState(false)
  const counts = useMemo(() => ({ all: jobs.length, active: jobs.filter((j) => matchesFilter(j, 'active')).length, finished: jobs.filter((j) => matchesFilter(j, 'finished')).length, failed: jobs.filter((j) => matchesFilter(j, 'failed')).length }), [jobs])
  const visible = useMemo(() => jobs.filter((job) => matchesFilter(job, filter)), [jobs, filter])

  const handleRefresh = async () => { setRefreshing(true); try { await refresh() } finally { setRefreshing(false) } }

  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-14 sm:px-6 lg:px-8">
      <div className="rounded-3xl bg-inset px-5 py-8 sm:px-8"><div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-sm font-medium tracking-wide text-brand uppercase">任务中心</p><h1 className="mt-3 text-3xl font-bold text-primary sm:text-4xl">下载与总结记录</h1><p className="mt-3 max-w-2xl text-base leading-relaxed text-secondary">进行中的任务会自动更新；下载任务完成后可下载、预览或复制直链，总结任务可直接打开结果页。</p></div><Button variant="secondary" icon={<RefreshCw className={cn('size-4', refreshing && 'animate-spin')} />} disabled={refreshing} onClick={() => void handleRefresh()}>刷新</Button></div></div>
      <div className="mt-6 rounded-2xl border border-border bg-surface p-2 shadow-sm"><Tabs items={FILTERS.map((item) => ({ ...item, label: `${item.label} ${counts[item.id]}` }))} active={filter} onChange={setFilter} /></div>
      {error && <div className="mt-4 rounded-2xl border border-danger/20 bg-danger/5 px-4 py-3"><p className="text-sm text-danger">{error}</p><p className="mt-1 text-xs text-muted">请确认后端已启动。</p></div>}
      <div className="mt-6 space-y-4">{loading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-32 w-full rounded-2xl" />)}{!loading && visible.map((job) => <JobCard key={job.id} job={job} compact onChanged={() => void refresh()} />)}{!loading && visible.length === 0 && <EmptyState icon={<Inbox className="size-6" />} title={filter === 'all' ? '还没有任何任务' : '这个分类下没有任务'} description={filter === 'all' ? '去首页粘贴一个视频链接开始下载，或对有字幕的视频生成 AI 解读。任务会保留 24 小时。' : '切换到其他分类看看。'} action={filter === 'all' ? <Button icon={<Link2 className="size-4" />} onClick={() => navigate('/')}>去视频解析</Button> : <Button variant="secondary" onClick={() => setFilter('all')}>查看全部</Button>} />}</div>
      {!loading && jobs.length > 0 && <p className="mt-8 text-center text-sm text-muted">任务与文件默认保留 24 小时，超时由后台定时清理。</p>}
    </div>
  </PageShell>
}
