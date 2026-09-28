/**
 * 任务中心视图。
 *
 * 列表来自 GET /api/jobs（含重启后从 job.json 恢复的历史记录，
 * 服务重启导致的断点任务会显示为「失败：服务重启导致任务中断」），
 * 进行中的任务各自订阅 SSE 获取实时进度。
 */

import { useMemo, useState } from 'react'
import { ArrowLeft, Inbox, Link2, RefreshCw } from 'lucide-react'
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

const ACTIVE_STATUSES: JobStatus[] = ['queued', 'downloading', 'postprocessing']

const FILTERS: TabItem<FilterId>[] = [
  { id: 'all', label: '全部' },
  { id: 'active', label: '进行中' },
  { id: 'finished', label: '已完成' },
  { id: 'failed', label: '失败与取消' },
]

function matchesFilter(job: JobDetail, filter: FilterId): boolean {
  switch (filter) {
    case 'active':
      return ACTIVE_STATUSES.includes(job.status)
    case 'finished':
      return job.status === 'finished'
    case 'failed':
      return job.status === 'error' || job.status === 'cancelled'
    default:
      return true
  }
}

export function TasksView() {
  const navigate = useNavigate()
  const { jobs, loading, error, refresh } = useJobList()
  const [filter, setFilter] = useState<FilterId>('all')
  const [refreshing, setRefreshing] = useState(false)

  const counts = useMemo(() => {
    return {
      all: jobs.length,
      active: jobs.filter((j) => matchesFilter(j, 'active')).length,
      finished: jobs.filter((j) => matchesFilter(j, 'finished')).length,
      failed: jobs.filter((j) => matchesFilter(j, 'failed')).length,
    }
  }, [jobs])

  const visible = useMemo(() => jobs.filter((job) => matchesFilter(job, filter)), [jobs, filter])

  const handleRefresh = async () => {
    setRefreshing(true)
    try {
      await refresh()
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <PageShell>
      <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 sm:py-16">
        <div className="mb-8">
          <Button
            variant="ghost"
            size="sm"
            icon={<ArrowLeft className="size-4" />}
            onClick={() => navigate('/')}
          >
            返回首页
          </Button>

          <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold text-primary md:text-4xl">任务中心</h1>
              <p className="mt-2 text-secondary">
                全部下载记录，进行中的任务实时更新进度
              </p>
            </div>

            <Button
              variant="secondary"
              size="sm"
              icon={<RefreshCw className={cn('size-4', refreshing && 'animate-spin')} />}
              disabled={refreshing}
              onClick={() => void handleRefresh()}
            >
              刷新
            </Button>
          </div>
        </div>

        <Tabs
          items={FILTERS.map((item) => ({
            ...item,
            label: `${item.label} ${counts[item.id]}`,
          }))}
          active={filter}
          onChange={setFilter}
          className="border-b border-border"
        />

        {error && (
          <div className="mt-6 rounded-xl border border-danger/25 bg-danger/10 px-4 py-3">
            <p className="text-sm text-danger">{error}</p>
            <p className="mt-1 text-xs text-muted">
              请确认后端已启动。开发模式运行 scripts/dev.ps1，生产模式确认 8000 端口在监听。
            </p>
          </div>
        )}

        <div className="mt-6 space-y-4">
          {loading && (
            <>
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-28 w-full rounded-2xl" />
              ))}
            </>
          )}

          {!loading &&
            visible.map((job) => (
              <JobCard key={job.id} job={job} compact onChanged={() => void refresh()} />
            ))}

          {!loading && visible.length === 0 && (
            <EmptyState
              icon={<Inbox className="size-6" />}
              title={filter === 'all' ? '还没有任何下载任务' : '这个分类下没有任务'}
              description={
                filter === 'all'
                  ? '去首页粘贴一个视频链接开始下载。任务会保留 24 小时，过期自动清理。'
                  : '切换到其他分类看看。'
              }
              action={
                filter === 'all' ? (
                  <Button
                    icon={<Link2 className="size-4" />}
                    onClick={() => navigate('/download')}
                  >
                    去下载器
                  </Button>
                ) : (
                  <Button variant="secondary" onClick={() => setFilter('all')}>
                    查看全部
                  </Button>
                )
              }
            />
          )}
        </div>

        {!loading && jobs.length > 0 && (
          <p className="mt-8 text-center text-xs text-muted">
            任务与文件默认保留 24 小时，超时由后台定时清理。下载产物位于项目的 downloads 目录。
          </p>
        )}
      </div>
    </PageShell>
  )
}
