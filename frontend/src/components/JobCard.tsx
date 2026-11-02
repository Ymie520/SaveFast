/**
 * 任务卡片：状态徽章 + 缩略图 + 进度 + 操作。
 *
 * 两个视图共用（下载器显示单个任务，任务中心显示列表）。
 *
 * 处理了两个容易让用户误判的细节（见 `README.md`中的相关约束 9、14 条）：
 *   1. progress 为 null 时渲染往复动画条，而不是假装是 0%
 *   2. 合并音视频时会分路下载，进度逐路从 0 到 100，
 *      因此必须显示「第几路 / 阶段」，否则用户会以为进度条出问题
 */

import { useState } from 'react'
import { Captions, CheckCircle2, Copy, Download, ExternalLink, Loader2, Sparkles, Trash2, X, XCircle } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { useToast } from '@/components/ui/Toast'
import { cancelJob, deleteJob, fileUrl } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatEta, formatRelativeTime, formatSpeed } from '@/lib/format'
import { canPickSaveLocation, downloadViaAnchor, pickSaveLocation, safeFileName, saveUrlToHandle } from '@/lib/saveFile'
import { isAiSubtitle, languageLabel } from '@/lib/subtitle'
import type { JobDetail } from '@/lib/types'
import { STATUS_LABELS, STATUS_STYLES, isCancellable } from '@/lib/useJobStream'

interface JobCardProps {
  job: JobDetail
  /** 同一视频的另一个任务：下载卡片与总结卡片在任务中心合并展示。 */
  linkedJob?: JobDetail
  /** 操作后通知父组件刷新列表 */
  onChanged?: () => void
  /** 紧凑模式，用于任务中心列表 */
  compact?: boolean
  className?: string
}

export function JobCard({ job, linkedJob, onChanged, compact = false, className }: JobCardProps) {
  const toast = useToast()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState(false)
  const [savedBytes, setSavedBytes] = useState<number | null>(null)

  const cancellable = isCancellable(job.status)
  const finished = job.status === 'finished'
  const isSummary = job.kind === 'summary'
  const linkedSummary = linkedJob?.kind === 'summary' ? linkedJob : isSummary ? job : null
  const summaryActive = Boolean(linkedSummary && isCancellable(linkedSummary.status))
  const downloadFinished = !isSummary && finished
  const cancellableJob = cancellable ? job : summaryActive ? linkedSummary : null
  const summaryStatusLabel = linkedSummary
    ? linkedSummary.status === 'summarizing' ? STATUS_LABELS.summarizing : `AI 总结${STATUS_LABELS[linkedSummary.status]}`
    : ''

  const handleCancel = async () => {
    if (!cancellableJob) return
    setBusy(true)
    try {
      await cancelJob(cancellableJob.id)
      toast.show('已请求取消，正在清理临时文件', 'info')
      onChanged?.()
    } catch (err) {
      toast.show(err instanceof Error ? err.message : '取消失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  /**
   * 保存文件到用户选定的位置。
   *
   * 先弹系统对话框再拉取文件：`showSaveFilePicker()` 要求瞬时用户激活，
   * 只能在点击处理器里直接调用。旧实现用 `window.location.href` 触发下载，
   * 落点固定在浏览器默认目录，用户无法选择。
   */
  const handleSave = async () => {
    const filename = job.filename ?? `${safeFileName(job.title)}.mp4`

    if (!canPickSaveLocation()) {
      // 不支持文件选择的环境：交给浏览器默认目录
      downloadViaAnchor(fileUrl(job.id, 'attachment'), filename)
      toast.show('已交给浏览器保存，请查看下载目录', 'success')
      return
    }

    let handle: FileSystemFileHandle | null = null
    try {
      handle = await pickSaveLocation(filename)
    } catch (err) {
      toast.show(err instanceof Error ? err.message : '无法打开保存对话框', 'error')
      return
    }
    if (!handle) {
      return
    }

    setSaving(true)
    setSavedBytes(0)
    try {
      const written = await saveUrlToHandle(fileUrl(job.id), handle, (value) => setSavedBytes(value))
      setSavedBytes(written)
      toast.show(`已保存到所选位置（${formatBytes(written)}）`, 'success')
    } catch (err) {
      setSavedBytes(null)
      toast.show(err instanceof Error ? err.message : '写入文件失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    setBusy(true)
    try {
      await deleteJob(job.id)
      toast.show('任务与文件已删除', 'success')
      onChanged?.()
    } catch (err) {
      toast.show(err instanceof Error ? err.message : '删除失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(new URL(fileUrl(job.id), window.location.origin).toString())
      toast.show('直链已复制', 'success')
    } catch {
      toast.show('复制失败，请手动从地址栏复制', 'error')
    }
  }

  return (
    <div
      className={cn(
        'rounded-2xl border border-border bg-surface shadow-sm transition duration-200',
        compact ? 'p-4' : 'p-5',
        className,
      )}
    >
      <div className={cn('flex gap-4', compact ? 'items-start' : 'flex-col sm:flex-row')}>
        {/* 缩略图 */}
        {job.thumbnail ? (
          <img
            src={job.thumbnail}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            className={cn(
              'shrink-0 rounded-xl border border-border bg-inset object-cover',
              compact ? 'h-14 w-24' : 'aspect-video w-full sm:w-40',
            )}
          />
        ) : (
          <div
            className={cn(
              'flex shrink-0 items-center justify-center rounded-xl border border-border bg-inset text-muted',
              compact ? 'h-14 w-24' : 'aspect-video w-full sm:w-40',
            )}
          >
            {isSummary ? <Sparkles className="size-5" /> : <Download className="size-5" />}
          </div>
        )}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              tone={statusTone(job.status)}
              dot
              pulse={job.status === 'downloading' || job.status === 'postprocessing'}
            >
              {STATUS_LABELS[job.status]}
            </Badge>

            {!isSummary && linkedSummary && <Badge tone={statusTone(linkedSummary.status)}>{summaryStatusLabel}</Badge>}
            {job.format_label && <Badge tone="neutral">{job.format_label}</Badge>}
            {job.platform && <Badge tone="neutral">{job.platform}</Badge>}
          </div>

          <h3
            className={cn(
              'mt-2 font-semibold text-primary',
              compact ? 'line-clamp-1 text-sm' : 'line-clamp-2 text-base',
            )}
            title={job.title}
          >
            {job.title}
          </h3>

          <p className="mt-1 text-xs text-muted">
            {formatRelativeTime(job.created_at)}
            {job.filename && !compact && (
              <>
                <span className="mx-1.5">·</span>
                <span className="break-all">{job.filename}</span>
              </>
            )}
          </p>

          {/* 进度区只展示主任务，关联总结的状态单独显示。 */}
          {cancellable && (
            <div className="mt-3">
              <ProgressBar value={job.progress} />

              {isSummary ? (
                <p className="mt-2 text-xs text-secondary">
                  {job.stage ?? STATUS_LABELS[job.status]}
                  <span className="ml-1.5 text-muted">生成耗时取决于字幕长度，长视频可能需要一两分钟</span>
                </p>
              ) : (
                <>
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-secondary">
                    <span className="font-medium text-primary">
                      {job.progress === null ? '进度未知' : `${job.progress.toFixed(1)}%`}
                    </span>

                    {job.total_bytes ? (
                      <span>
                        {formatBytes(job.downloaded_bytes)} / {formatBytes(job.total_bytes)}
                      </span>
                    ) : (
                      <span>已下载 {formatBytes(job.downloaded_bytes)}</span>
                    )}

                    {job.speed ? <span>{formatSpeed(job.speed)}</span> : null}
                    {job.eta !== null && job.eta !== undefined ? (
                      <span>剩余 {formatEta(job.eta)}</span>
                    ) : null}

                    {job.total_bytes === null && (
                      <span className="text-muted">总量未知，按已下载体积显示</span>
                    )}
                  </div>

                  {/* 阶段说明：合并音视频时分路下载，进度会从 0 重新开始 */}
                  {job.phase && (
                    <p className="mt-2 text-xs text-brand-light">
                      {job.phase}
                      {job.stream_index > 1 && ` · 第 ${job.stream_index} 路流`}
                    </p>
                  )}
                </>
              )}
            </div>
          )}

          {finished && (
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-secondary">
              <span className="flex items-center gap-1.5 text-accent"><CheckCircle2 className="size-3.5" />{isSummary ? '总结已生成' : '文件已就绪'}</span>
              {job.filesize ? <span>{formatBytes(job.filesize)}</span> : null}
              {!isSummary && job.subtitle_language && (job.subtitle_embedded ? <span className="flex items-center gap-1.5 text-brand"><Captions className="size-3.5" />已内嵌{languageLabel({ language: job.subtitle_language })}{isAiSubtitle(job.subtitle_language) ? '（AI）' : job.subtitle_is_auto ? '（自动）' : ''}字幕</span> : <span className="flex items-center gap-1.5 text-warning"><Captions className="size-3.5" />未取到字幕，视频不含字幕轨</span>)}
            </div>
          )}

          {!isSummary && linkedSummary && (
            <p className={cn(
              'mt-3 flex items-start gap-1.5 text-xs',
              linkedSummary.status === 'error' ? 'text-danger' : linkedSummary.status === 'cancelled' ? 'text-muted' : 'text-brand',
            )}>
              <Sparkles className="mt-0.5 size-3.5 shrink-0" />
              <span className="min-w-0 break-words">
                {summaryStatusLabel}
                {summaryActive && linkedSummary.stage && ` · ${linkedSummary.stage}`}
                {linkedSummary.status === 'error' && linkedSummary.error && `：${linkedSummary.error}`}
              </span>
            </p>
          )}

          {job.status === 'error' && job.error && (
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-danger/25 bg-danger/10 px-3 py-2">
              <XCircle className="mt-0.5 size-3.5 shrink-0 text-danger" />
              <p className="text-xs leading-relaxed text-danger">{job.error}</p>
            </div>
          )}

          {/* 操作区 */}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {linkedSummary && (
              <Button size="sm" icon={<Sparkles className="size-3.5" />} onClick={() => navigate(`/summary/${linkedSummary.id}`)}>查看总结</Button>
            )}

            {downloadFinished && (
              <>
                <Button
                  size="sm"
                  icon={saving ? <Loader2 className="size-3.5 animate-spin" /> : <Download className="size-3.5" />}
                  disabled={saving}
                  onClick={() => void handleSave()}
                >
                  {saving && savedBytes !== null ? `保存中 ${formatBytes(savedBytes)}` : '下载并选择保存位置'}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<ExternalLink className="size-3.5" />}
                  onClick={() => window.open(fileUrl(job.id, 'inline'), '_blank', 'noopener')}
                >
                  在线预览
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Copy className="size-3.5" />}
                  onClick={() => void handleCopyLink()}
                >
                  复制直链
                </Button>
              </>
            )}

            {cancellableJob && (
              <Button
                size="sm"
                variant="danger"
                icon={<X className="size-3.5" />}
                disabled={busy}
                onClick={() => void handleCancel()}
              >
                {linkedJob ? (cancellableJob.kind === 'summary' ? '取消总结' : '取消下载') : '取消'}
              </Button>
            )}

            {!cancellableJob && !linkedJob && (
              <Button
                size="sm"
                variant="ghost"
                icon={<Trash2 className="size-3.5" />}
                disabled={busy}
                onClick={() => void handleDelete()}
              >
                删除
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

/** 把任务状态映射到徽章色调 */
function statusTone(status: JobDetail['status']): 'brand' | 'accent' | 'danger' | 'neutral' {
  switch (status) {
    case 'downloading':
    case 'postprocessing':
    case 'fetching_subtitle':
    case 'summarizing':
      return 'brand'
    case 'finished':
      return 'accent'
    case 'error':
      return 'danger'
    default:
      return 'neutral'
  }
}

/** 供其他模块复用的状态样式导出，避免重复定义 */
export { STATUS_STYLES }
