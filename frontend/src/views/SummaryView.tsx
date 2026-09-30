/**
 * AI 解读结果页。
 *
 * 路由：/summary/:jobId
 *
 * 这一页是「解析结果页内嵌面板」的持久化入口：任务中心的「查看总结」会跳到这里，
 * 链接也可以直接分享。任务创建后显示四个 Tab，进度面板保留取消与重试操作。
 */

import { useEffect, useState } from 'react'
import { AlertTriangle, ArrowLeft, Clock, Film, Loader2, RefreshCw } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'

import { AiInsightPanel } from '@/components/summary/AiInsightPanel'
import { PageShell } from '@/components/layout/PageShell'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import { ApiError, cancelJob, getJob, getSummary, retrySummary } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatRelativeTime } from '@/lib/format'
import type { JobDetail, SummaryResult } from '@/lib/types'
import { isCancellable, STATUS_LABELS, useJobStream } from '@/lib/useJobStream'

export function SummaryView() {
  const { jobId = '' } = useParams<{ jobId: string }>()
  const toast = useToast()
  const navigate = useNavigate()

  const [job, setJob] = useState<JobDetail | null>(null)
  const [initialJob, setInitialJob] = useState<JobDetail | null>(null)
  const [result, setResult] = useState<SummaryResult | null>(null)
  const [resultFor, setResultFor] = useState<string | null>(null)
  const [resultError, setResultError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'cancel' | 'retry' | null>(null)

  const { job: liveJob, mode } = useJobStream(jobId, { initialJob, enabled: Boolean(jobId) })
  const current = (liveJob?.id === jobId ? liveJob : null) ?? (job?.id === jobId ? job : null)
  const visibleResult = resultFor === jobId ? result : null
  const status = current?.status
  const isDone = status === 'finished'

  // 首次进入：拉一次任务详情，拿到标题、封面与当前状态
  useEffect(() => {
    if (!jobId) return
    const controller = new AbortController()
    getJob(jobId, controller.signal)
      .then((detail) => {
        setJob(detail)
        setInitialJob(detail)
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setLoadError(error instanceof ApiError ? error.message : '读取任务失败')
      })
    return () => controller.abort()
  }, [jobId])

  // 换个任务就把上一个的结果清掉，避免闪出别的视频的内容
  useEffect(() => {
    setResult(null)
    setResultFor(null)
    setJob(null)
    setInitialJob(null)
    setResultError(null)
    setLoadError(null)
  }, [jobId])

  // 任务完成后取结果
  useEffect(() => {
    if (!jobId || !isDone || visibleResult || resultError) return
    let cancelled = false
    getSummary(jobId)
      .then((data) => {
        if (!cancelled) { setResult(data); setResultFor(jobId) }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setResultError(error instanceof ApiError ? error.message : '读取总结结果失败')
        }
      })
    return () => {
      cancelled = true
    }
  }, [jobId, isDone, visibleResult, resultError])

  const handleCancel = async () => {
    if (!jobId) return
    setBusy('cancel')
    try {
      await cancelJob(jobId)
      toast.show('已请求取消', 'info')
    } catch (error) {
      toast.show(error instanceof Error ? error.message : '取消失败', 'error')
    } finally {
      setBusy(null)
    }
  }

  const handleRetry = async () => {
    if (!jobId) return
    setBusy('retry')
    try {
      const response = await retrySummary(jobId)
      if (response.ok && response.message) {
        toast.show('已重新开始生成', 'success')
        navigate(`/summary/${response.message}`)
      } else {
        toast.show(response.message ?? '无法重试', 'error')
      }
    } catch (error) {
      toast.show(error instanceof Error ? error.message : '重试失败', 'error')
    } finally {
      setBusy(null)
    }
  }

  if (loadError && !current) {
    return (
      <PageShell withFooter={false}>
        <div className="mx-auto flex min-h-[calc(100vh-3.5rem)] w-full max-w-[100rem] items-center justify-center px-3 py-6 sm:px-5 lg:px-6">
          <Card className="w-full max-w-xl" innerClassName="p-6 text-center">
            <AlertTriangle className="mx-auto size-6 text-danger" />
            <p className="mt-3 text-sm text-danger">{loadError}</p>
            <div className="mt-4 flex justify-center gap-2">
              <Button variant="secondary" icon={<ArrowLeft className="size-4" />} onClick={() => navigate(-1)}>
                返回
              </Button>
              <Button onClick={() => window.location.reload()} icon={<RefreshCw className="size-4" />}>
                重新加载
              </Button>
            </div>
          </Card>
        </div>
      </PageShell>
    )
  }

  return (
    <PageShell withFooter={false}>
      <div className="mx-auto flex min-h-[calc(100vh-3.5rem)] w-full max-w-[100rem] flex-col overflow-hidden px-3 py-3 sm:px-5 lg:h-[calc(100vh-3.5rem)] lg:px-6">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="mb-3 inline-flex w-fit items-center gap-1.5 text-sm text-secondary transition-colors hover:text-brand"
        >
          <ArrowLeft className="size-4" />
          返回
        </button>

        <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <aside className="min-w-0 overflow-y-auto lg:pr-1">
            {current && <VideoHeader job={current} sidebar />}
            {current && !isDone && (
              <ProgressPanel job={current} mode={mode} busy={busy} onCancel={handleCancel} onRetry={handleRetry} />
            )}
          </aside>

          <section className="min-h-0 min-w-0 overflow-y-auto lg:pr-1">
            {current && (
              <AiInsightPanel
                key={jobId}
                className="mt-0"
                jobId={jobId}
                job={current}
                result={visibleResult}
                resultError={resultError}
                resultPending={isDone && !visibleResult && !resultError}
                videoUrl={current.url}
                retrying={busy === 'retry'}
                onRetry={() => void handleRetry()}
              />
            )}
          </section>
        </div>
      </div>
    </PageShell>
  )
}

/** 视频信息卡 */
function VideoHeader({ job, sidebar = false }: { job: JobDetail; sidebar?: boolean }) {
  return (
    <div className={cn(
      'rounded-2xl border border-border bg-surface shadow-sm',
      sidebar ? 'flex flex-col gap-3 p-4' : 'grid gap-5 p-5 sm:grid-cols-[180px_1fr]',
    )}>
      {job.thumbnail ? (
        <img
          src={job.thumbnail}
          alt=""
          referrerPolicy="no-referrer"
          className={cn(
            'w-full rounded-xl object-cover',
            sidebar ? 'aspect-video' : 'aspect-video sm:h-28',
          )}
        />
      ) : (
        <div className={cn(
          'flex items-center justify-center rounded-xl bg-elevated text-muted',
          sidebar ? 'aspect-video' : 'aspect-video sm:h-28',
        )}>
          <Film className="size-7" />
        </div>
      )}
      <div className="min-w-0">
        <h1 className={cn('font-semibold leading-snug text-primary', sidebar ? 'text-base' : 'text-xl')}>{job.title}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-secondary">
          {job.platform && <Badge tone="brand">{job.platform}</Badge>}
          <span className="flex items-center gap-1.5">
            <Clock className="size-4" />
            {formatRelativeTime(job.created_at)}
          </span>
        </div>
      </div>
    </div>
  )
}

/** 进行中 / 失败状态的提示面板。带取消与重新生成入口。 */
function ProgressPanel({
  job,
  mode,
  busy,
  onCancel,
  onRetry,
}: {
  job: JobDetail
  mode: string
  busy: 'cancel' | 'retry' | null
  onCancel: () => void
  onRetry: () => void
}) {
  const status = job.status

  if (status === 'error' || status === 'cancelled') {
    const failed = status === 'error'
    return (
      <Card className="mt-4" innerClassName="p-4">
        <div className="flex items-start gap-3">
          <AlertTriangle className={cn('mt-0.5 size-4 shrink-0', failed ? 'text-danger' : 'text-muted')} />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-primary">{failed ? '生成失败' : '已取消'}</p>
            <p className="mt-1 text-xs leading-relaxed text-secondary">
              {failed ? job.error ?? '未知原因' : '这个解读任务已被取消。'}
            </p>
          </div>
        </div>
        <div className="mt-3 flex gap-2">
          <Button size="sm" icon={<RefreshCw className="size-3.5" />} loading={busy === 'retry'} onClick={onRetry}>
            重新生成
          </Button>
          {failed && job.error?.includes('DASHSCOPE_API_KEY') && (
            <span className="self-center text-xs text-muted">配置后需重启后端生效</span>
          )}
        </div>
      </Card>
    )
  }

  const stageText = job.stage ?? STATUS_LABELS[status]
  return (
    <Card className="mt-5" innerClassName="p-5">
      <div className="flex items-center gap-3">
        <Loader2 className="size-5 shrink-0 animate-spin text-brand" />
        <div className="min-w-0 flex-1">
          <p className="text-base font-medium text-primary">{stageText}</p>
          <p className="mt-1 text-sm text-muted">
            {status === 'fetching_subtitle' && '正在从平台读取字幕轨道'}
            {status === 'summarizing' && '已把字幕交给模型，长视频可能需要一两分钟'}
            {status === 'queued' && '前面还有任务在排队'}
          </p>
        </div>
        {isCancellable(status) && (
          <Button size="sm" variant="danger" loading={busy === 'cancel'} onClick={onCancel}>
            取消
          </Button>
        )}
      </div>
      <p className="mt-2 text-[11px] text-muted">{mode === 'polling' ? '轮询模式' : '实时更新'}</p>
    </Card>
  )
}
