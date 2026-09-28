/**
 * 下载器视图：解析结果 → 选清晰度 → 开始下载。
 *
 * 两种交付模式（这是产品上刻意的区分，见 docs/01-需求分析.md）：
 *   - 立即下载（direct）：任务完成后引导浏览器拉取文件
 *   - 加入任务中心（center）：留在服务端后台下载，去任务中心看进度
 *
 * 进度语义不同，UI 上必须说清楚：
 * direct 模式下浏览器接管传输后，服务端进度只到「文件已就绪」为止。
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  Download,
  Film,
  Link2,
  ListPlus,
  Music,
  RotateCcw,
  User,
} from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'

import { JobCard } from '@/components/JobCard'
import { PageShell } from '@/components/layout/PageShell'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { EmptyState, ParseSkeleton } from '@/components/ui/Skeleton'
import { useToast } from '@/components/ui/Toast'
import { ApiError, createJob, fileUrl, getJob, parseUrl } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatDuration } from '@/lib/format'
import type { FormatOption, JobDetail, ParseResponse } from '@/lib/types'
import { useJobStream } from '@/lib/useJobStream'

/** 通过路由 state 传入的解析结果 */
interface DownloadLocationState {
  parsed?: ParseResponse
}

export function DownloadView() {
  const location = useLocation()
  const navigate = useNavigate()
  const toast = useToast()

  const initial = (location.state as DownloadLocationState | null)?.parsed ?? null

  const [parsed, setParsed] = useState<ParseResponse | null>(initial)
  const [url, setUrl] = useState(initial?.url ?? '')
  const [parsing, setParsing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedFormat, setSelectedFormat] = useState<string | null>(null)

  // 当前正在跟踪的任务
  const [jobId, setJobId] = useState<string | null>(null)
  const [creating, setCreating] = useState<'direct' | 'center' | null>(null)
  const [initialJob, setInitialJob] = useState<JobDetail | null>(null)

  const { job: liveJob, mode: streamMode } = useJobStream(jobId, { initialJob })
  const job = liveJob ?? initialJob
  const autoDownloaded = useRef<string | null>(null)

  // 解析成功后默认选「最佳画质」
  useEffect(() => {
    if (parsed && parsed.formats.length > 0 && selectedFormat === null) {
      const best = parsed.formats.find((f) => f.id === '__best__') ?? parsed.formats[0]
      setSelectedFormat(best.id)
    }
  }, [parsed, selectedFormat])

  // direct 模式：任务完成后自动引导浏览器拉取文件。
  // 只在每个任务上触发一次，避免状态更新导致重复下载。
  useEffect(() => {
    if (!job || job.mode !== 'direct' || job.status !== 'finished') {
      return
    }
    if (autoDownloaded.current === job.id) {
      return
    }
    autoDownloaded.current = job.id

    // 用隐藏 iframe 触发下载，避免新标签页被浏览器拦截
    const iframe = document.createElement('iframe')
    iframe.style.display = 'none'
    iframe.src = fileUrl(job.id, 'attachment')
    document.body.appendChild(iframe)

    const timer = setTimeout(() => iframe.remove(), 60_000)
    toast.show('文件已就绪，浏览器正在开始下载', 'success')
    return () => clearTimeout(timer)
    // toast 与 fileUrl 是稳定引用，不放进依赖
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job])

  const handleParse = async () => {
    const trimmed = url.trim()
    if (!trimmed) {
      setError('请先粘贴一个视频链接')
      return
    }
    if (!/^https?:\/\//i.test(trimmed)) {
      setError('链接需要以 http:// 或 https:// 开头')
      return
    }

    setParsing(true)
    setError(null)
    // 重置上一个任务
    setJobId(null)
    setInitialJob(null)
    setSelectedFormat(null)

    try {
      const result = await parseUrl(trimmed)
      setParsed(result)
    } catch (err) {
      setParsed(null)
      setError(err instanceof ApiError ? err.message : '解析失败，请稍后重试')
    } finally {
      setParsing(false)
    }
  }

  const handleStart = async (mode: 'direct' | 'center') => {
    if (!parsed || !selectedFormat) {
      return
    }
    const format = parsed.formats.find((f) => f.id === selectedFormat)

    setCreating(mode)
    try {
      const { job_id } = await createJob({
        url: parsed.url,
        format_id: selectedFormat,
        mode,
        title: parsed.title,
        thumbnail: parsed.thumbnail,
        platform: parsed.platform,
        format_label: format?.label ?? null,
      })

      // 先拉一次详情作为首帧，避免订阅建立前界面空白
      const detail = await getJob(job_id)
      setInitialJob(detail)
      setJobId(job_id)

      toast.show(
        mode === 'center' ? '已加入任务中心，可以去做别的事了' : '任务已创建，正在下载',
        'success',
      )
    } catch (err) {
      toast.show(err instanceof Error ? err.message : '创建任务失败', 'error')
    } finally {
      setCreating(null)
    }
  }

  /** 把档位按 video / audio 分组，音频组置底 */
  const { videoFormats, audioFormats } = useMemo(() => {
    if (!parsed) {
      return { videoFormats: [] as FormatOption[], audioFormats: [] as FormatOption[] }
    }
    return {
      videoFormats: parsed.formats.filter((f) => f.kind === 'video'),
      audioFormats: parsed.formats.filter((f) => f.kind === 'audio'),
    }
  }, [parsed])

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
          <h1 className="mt-4 text-3xl font-bold text-primary md:text-4xl">下载器</h1>
          <p className="mt-2 text-secondary">粘贴链接，选好清晰度，剩下的交给服务端</p>
        </div>

        {/* 链接输入 */}
        <div className="flex flex-col gap-3 sm:flex-row">
          <Input
            icon={<Link2 className="size-5" />}
            placeholder="粘贴视频链接"
            value={url}
            invalid={error !== null}
            onChange={(e) => {
              setUrl(e.target.value)
              if (error) {
                setError(null)
              }
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !parsing) {
                void handleParse()
              }
            }}
            disabled={parsing}
            aria-label="视频链接"
          />
          <Button
            size="lg"
            className="shrink-0"
            loading={parsing}
            onClick={() => void handleParse()}
          >
            {parsing ? '解析中' : '解析链接'}
          </Button>
        </div>

        {error && (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-danger/25 bg-danger/10 px-3 py-2">
            <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" />
            <p className="text-sm text-danger">{error}</p>
          </div>
        )}

        {/* 解析中 */}
        {parsing && (
          <div className="mt-8">
            <ParseSkeleton />
          </div>
        )}

        {/* 解析结果 */}
        {!parsing && parsed && (
          <div className="mt-8 space-y-6">
            <Card innerClassName="p-5 sm:p-6">
              <div className="flex flex-col gap-5 sm:flex-row">
                {parsed.thumbnail ? (
                  <img
                    src={parsed.thumbnail}
                    alt=""
                    referrerPolicy="no-referrer"
                    className="aspect-video w-full shrink-0 rounded-xl border border-border bg-inset object-cover sm:w-44"
                  />
                ) : (
                  <div className="flex aspect-video w-full shrink-0 items-center justify-center rounded-xl border border-border bg-inset text-muted sm:w-44">
                    <Film className="size-6" />
                  </div>
                )}

                <div className="min-w-0 flex-1">
                  <h2 className="text-lg leading-snug font-semibold text-primary">
                    {parsed.title}
                  </h2>

                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-secondary">
                    <Badge tone="brand">{parsed.platform}</Badge>
                    {parsed.duration !== null && (
                      <span className="flex items-center gap-1.5">
                        <Calendar className="size-3.5" />
                        {formatDuration(parsed.duration)}
                      </span>
                    )}
                    {parsed.uploader && (
                      <span className="flex items-center gap-1.5">
                        <User className="size-3.5" />
                        {parsed.uploader}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </Card>

            {/* 清晰度选择 */}
            <div>
              <h3 className="mb-3 text-sm font-medium text-secondary">选择清晰度</h3>

              <div className="space-y-2">
                {videoFormats.map((format) => (
                  <FormatRow
                    key={format.id}
                    format={format}
                    selected={selectedFormat === format.id}
                    onSelect={() => setSelectedFormat(format.id)}
                  />
                ))}
              </div>

              {audioFormats.length > 0 && (
                <>
                  <h3 className="mt-6 mb-3 flex items-center gap-2 text-sm font-medium text-secondary">
                    <Music className="size-4" />
                    仅音频
                  </h3>
                  <div className="space-y-2">
                    {audioFormats.map((format) => (
                      <FormatRow
                        key={format.id}
                        format={format}
                        selected={selectedFormat === format.id}
                        onSelect={() => setSelectedFormat(format.id)}
                      />
                    ))}
                  </div>
                </>
              )}
            </div>

            {/* 双 CTA */}
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button
                size="lg"
                className="flex-1"
                icon={<Download className="size-5" />}
                loading={creating === 'direct'}
                disabled={creating !== null || !selectedFormat || jobId !== null}
                onClick={() => void handleStart('direct')}
              >
                立即下载
              </Button>
              <Button
                size="lg"
                variant="secondary"
                className="flex-1"
                icon={<ListPlus className="size-5" />}
                loading={creating === 'center'}
                disabled={creating !== null || !selectedFormat || jobId !== null}
                onClick={() => void handleStart('center')}
              >
                加入任务中心
              </Button>
            </div>

            <p className="text-xs leading-relaxed text-muted">
              「立即下载」会在文件就绪后自动触发浏览器保存；服务端进度只到「文件已就绪」为止，
              之后的传输速度由浏览器决定。「加入任务中心」则完整显示服务端侧的下载进度。
            </p>
          </div>
        )}

        {/* 当前任务 */}
        {job && (
          <div className="mt-8">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-secondary">当前任务</h3>
              {job.status === 'downloading' || job.status === 'postprocessing' ? (
                <span className="text-xs text-muted">
                  {streamMode === 'polling' ? '轮询模式（SSE 不可用）' : '实时推送中'}
                </span>
              ) : null}
            </div>

            <JobCard job={job} onChanged={() => setInitialJob(null)} />

            {job.mode === 'center' && (
              <Button
                variant="ghost"
                size="sm"
                className="mt-3"
                icon={<ListPlus className="size-4" />}
                onClick={() => navigate('/tasks')}
              >
                去任务中心查看全部任务
              </Button>
            )}
          </div>
        )}

        {/* 空状态 */}
        {!parsing && !parsed && !error && (
          <div className="mt-10">
            <EmptyState
              icon={<Link2 className="size-6" />}
              title="还没有解析任何链接"
              description="把视频页地址复制过来粘进上面的输入框，或者回首页点「试试示例链接」。"
              action={
                <Button
                  variant="secondary"
                  icon={<RotateCcw className="size-4" />}
                  onClick={() => navigate('/')}
                >
                  回首页
                </Button>
              }
            />
          </div>
        )}
      </div>
    </PageShell>
  )
}

/** 单个清晰度档位的可选行 */
function FormatRow({
  format,
  selected,
  onSelect,
}: {
  format: FormatOption
  selected: boolean
  onSelect: () => void
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={cn(
        'flex w-full items-center gap-4 rounded-xl border-2 px-4 py-3 text-left',
        'transition-all duration-200',
        selected
          ? 'border-brand bg-brand/10'
          : 'border-border bg-surface/60 hover:border-border-strong hover:bg-surface',
      )}
    >
      {/* 单选指示器 */}
      <span
        className={cn(
          'flex size-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors duration-200',
          selected ? 'border-brand' : 'border-muted',
        )}
      >
        {selected && <span className="size-2.5 rounded-full bg-brand" />}
      </span>

      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-primary">{format.label}</span>
          <span className="rounded-md bg-elevated px-1.5 py-0.5 text-[11px] font-medium text-muted uppercase">
            {format.ext}
          </span>
        </span>
        <span className="mt-0.5 block text-xs text-secondary">
          {format.resolution ?? format.note ?? '—'}
          {format.note && format.resolution ? ` · ${format.note}` : ''}
        </span>
      </span>

      <span className="shrink-0 text-xs text-muted">
        {format.filesize ? formatBytes(format.filesize) : '体积未知'}
      </span>
    </button>
  )
}
