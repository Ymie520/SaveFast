/**
 * AI 解读面板：总结摘要 / 字幕文本 / 思维导图 / AI 问答。
 *
 * 解析结果页（`InlineDownloader`）与独立结果页（`SummaryView`）共用这一个组件，
 * 保证两处的 Tab 顺序、文案与交互不会随着改动逐渐走样。
 *
 * 职责划分：任务快照与总结结果由父组件持有；面板负责完整字幕轮询、
 * 导图自动准备以及原有的流式多轮问答。
 *
 * 面板在任务创建后立即显示四个 Tab：完整字幕由任务字幕接口提前提供，
 * 总结与问答待模型完成后就绪；导图在总结完成后自动生成并优先读取缓存。
 */

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  AlertTriangle,
  ArrowUpRight,
  Captions,
  Check,
  Clock,
  Copy,
  Download,
  Eraser,
  GitBranch,
  ListTree,
  Loader2,
  MessageCircleQuestion,
  RefreshCw,
  Send,
  Sparkles,
  Square,
} from 'lucide-react'

import { MindmapCanvas } from '@/components/summary/MindmapCanvas'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Tabs, type TabItem } from '@/components/ui/Tabs'
import { useToast } from '@/components/ui/Toast'
import {
  ApiError,
  askQuestion,
  clearConversation,
  createMindmap,
  getConversation,
  getJobSubtitle,
  getMindmap,
  isAbortError,
  summaryMarkdownUrl,
} from '@/lib/api'
import { cn } from '@/lib/cn'
import { downloadSubtitle, type SubtitleExportFormat } from '@/lib/subtitleExport'
import {
  NO_JUMP_HINT,
  buildTimestampUrl,
  formatStamp,
  normalizeCitations,
  splitCitations,
  type TimedSegment,
} from '@/lib/timestamp'
import type { JobDetail, JobSubtitle, MindmapResult, QAMessage, SummaryResult } from '@/lib/types'
import { STATUS_LABELS, isCancellable } from '@/lib/useJobStream'

const mindmapRequests = new Map<string, Promise<MindmapResult>>()

/** 四个 Tab 的标识。顺序即展示顺序。 */
type PanelTab = 'summary' | 'transcript' | 'mindmap' | 'qa'

const PANEL_TABS: TabItem<PanelTab>[] = [
  { id: 'summary', label: '总结摘要', icon: <Sparkles className="size-3.5" /> },
  { id: 'transcript', label: '字幕文本', icon: <Captions className="size-3.5" /> },
  { id: 'mindmap', label: '思维导图', icon: <GitBranch className="size-3.5" /> },
  { id: 'qa', label: 'AI 问答', icon: <MessageCircleQuestion className="size-3.5" /> },
]

/** 首次进入问答 Tab 时给用户的示例问题，覆盖最典型的三种问法 */
const SUGGESTED_QUESTIONS = [
  '这个视频的主要内容是什么？',
  '作者给出了哪些关键论据或例子？',
  '视频里有没有提到具体的操作步骤？',
]

interface AiInsightPanelProps {
  jobId: string
  /** 独立结果页的布局类名，例如全屏工作区中的填充样式 */
  className?: string
  /** 任务快照：用于展示进行中的阶段与失败原因 */
  job: JobDetail | null
  /** 已完成的总结结果；为 null 表示还没生成好 */
  result: SummaryResult | null
  /** 读取结果失败的原因（例如结果已被清理） */
  resultError?: string | null
  /**
   * 任务已结束但结果还没读回来时的过渡态。
   * 少了它，取结果的那几百毫秒里界面会闪一下「还没生成」并露出启动按钮，
   * 用户可能误点第二次，白白多建一个任务。
   */
  resultPending?: boolean
  /** 原视频地址，用于把时间戳渲染成可跳转链接 */
  videoUrl: string
  /**
   * 字幕轨道选择器。放在面板头部常驻，而不是只在「未开始」时出现：
   * 取字幕失败（常见于平台限流）时用户最需要的就是换一条轨道重试，
   * 如果这时把选择器藏起来，用户只能反复重试同一条失败轨道。
   */
  trackSelector?: ReactNode
  /** 尚无结果时的启动入口（解析结果页传入「生成总结」按钮） */
  startAction?: ReactNode
  /** 有结果时的补充操作（例如「在独立页面打开」） */
  extraActions?: ReactNode
  /** 是否显示复制与导出 Markdown */
  showExport?: boolean
  /** 失败后的重试入口 */
  onRetry?: () => void
  retrying?: boolean
}

export function AiInsightPanel({
  className,
  jobId,
  job,
  result,
  resultError = null,
  resultPending = false,
  videoUrl,
  trackSelector,
  startAction,
  extraActions,
  showExport = true,
  onRetry,
  retrying = false,
}: AiInsightPanelProps) {
  const [tab, setTab] = useState<PanelTab>('summary')
  const [subtitle, setSubtitle] = useState<JobSubtitle | null>(null)
  const [subtitleError, setSubtitleError] = useState<string | null>(null)
  const [mindmap, setMindmap] = useState<MindmapResult | null>(null)
  const [mindmapError, setMindmapError] = useState<string | null>(null)
  const [mapLoading, setMapLoading] = useState(false)
  const mapRequested = useRef(false)

  // 字幕由独立接口提供完整正文；总结结果中的片段可能被压缩、截断，不能用于导出。
  useEffect(() => {
    if (!jobId) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let terminalRetries = 0
    setSubtitle(null)
    setSubtitleError(null)
    const fetchSubtitle = async () => {
      try {
        const data = await getJobSubtitle(jobId, controller.signal)
        if (!controller.signal.aborted) setSubtitle(data)
      } catch (error) {
        if (controller.signal.aborted) return
        const terminal = job?.status === 'finished' || job?.status === 'error' || job?.status === 'cancelled'
        if (error instanceof ApiError && (error.status === 404 || error.status === 409) && (!terminal || terminalRetries++ < 3)) {
          timer = setTimeout(() => void fetchSubtitle(), 2000)
        } else {
          setSubtitleError(error instanceof ApiError && error.status === 404 ? '当前服务尚未提供完整字幕接口，暂时无法读取或导出完整字幕' : error instanceof Error ? error.message : '读取字幕失败')
        }
      }
    }
    void fetchSubtitle()
    return () => { controller.abort(); if (timer) clearTimeout(timer) }
  }, [jobId, job?.status === 'finished' || job?.status === 'error' || job?.status === 'cancelled'])

  // 总结完成后自动准备导图，先读取缓存；切换 Tab 不会重新触发调用。
  const loadMindmap = useCallback(async () => {
    if (!jobId || mapRequested.current) return
    mapRequested.current = true
    setMapLoading(true)
    setMindmapError(null)
    try {
      let request = mindmapRequests.get(jobId)
      if (!request) {
        request = getMindmap(jobId).then((cached) => cached ?? createMindmap(jobId))
        mindmapRequests.set(jobId, request)
        void request.finally(() => { if (mindmapRequests.get(jobId) === request) mindmapRequests.delete(jobId) }).catch(() => undefined)
      }
      setMindmap(await request)
    } catch (error) {
      setMindmapError(error instanceof Error ? error.message : '生成思维导图失败')
    } finally {
      setMapLoading(false)
    }
  }, [jobId])

  useEffect(() => {
    if (result && job?.status === 'finished') void loadMindmap()
  }, [result, job?.status, loadMindmap])

  // 切换任务时卸载旧面板，取消字幕轮询与旧状态。
  useEffect(() => {
    setTab('summary')
    setSubtitle(null)
    setSubtitleError(null)
    setMindmap(null)
    setMindmapError(null)
    mapRequested.current = false
  }, [jobId])

  return (
    <Card className={cn('mt-4', className)} innerClassName="p-0">
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
        <Sparkles className="size-4 text-brand" />
        <h3 className="text-sm font-medium text-primary">AI 解读</h3>
        {result?.subtitle_language && (
          <Badge tone="neutral">
            {result.subtitle_language}
            {result.subtitle_is_auto ? ' · 自动字幕' : ' · 人工字幕'}
          </Badge>
        )}
        {!result && trackSelector && <div className="min-w-0 flex-1 sm:max-w-xs">{trackSelector}</div>}
        <div className="ml-auto flex items-center gap-2">{extraActions}</div>
      </div>

      {jobId ? (
        <>
          <div className="px-2 pt-2 sm:px-3">
            <Tabs items={PANEL_TABS} active={tab} onChange={setTab} />
          </div>
          <div className="p-4">
            {tab === 'summary' && (result ? (
              <SummaryTab result={result} videoUrl={videoUrl} jobId={jobId} showExport={showExport} />
            ) : (
              <PendingState job={job} resultError={resultError} resultPending={resultPending} startAction={startAction} onRetry={onRetry} retrying={retrying} />
            ))}
            {tab === 'transcript' && <TranscriptTab subtitle={subtitle} error={subtitleError} pending={job?.status !== 'finished' && job?.status !== 'error' && job?.status !== 'cancelled'} videoUrl={videoUrl} title={job?.title ?? '视频字幕'} />}
            {tab === 'mindmap' && (result ? (
              <MindmapTab mindmap={mindmap} loading={mapLoading} error={mindmapError} subtitleLanguage={result.subtitle_language} title={job?.title ?? '视频'} onRetry={() => { mapRequested.current = false; void loadMindmap() }} />
            ) : <p className="text-sm text-secondary">总结完成后会自动生成思维导图，请稍候。</p>)}
            {tab === 'qa' && (result ? <QaTab jobId={jobId} videoUrl={videoUrl} title={job?.title ?? ''} segments={subtitle?.segments ?? result.segments} /> : <p className="text-sm text-secondary">总结完成后即可围绕视频字幕提问。</p>)}
          </div>
        </>
      ) : (
        <PendingState job={job} resultError={resultError} resultPending={resultPending} startAction={startAction} onRetry={onRetry} retrying={retrying} />
      )}
    </Card>
  )
}

/** 总结尚未生成时的状态区：进行中 / 失败 / 未开始三种形态 */
function PendingState({
  job,
  resultError,
  resultPending,
  startAction,
  onRetry,
  retrying,
}: {
  job: JobDetail | null
  resultError: string | null
  resultPending: boolean
  startAction?: ReactNode
  onRetry?: () => void
  retrying: boolean
}) {
  const status = job?.status
  const running = resultPending || (status !== undefined && isCancellable(status))

  if (running) {
    const stageText = resultPending
      ? '正在整理结果'
      : job?.stage ?? (status ? STATUS_LABELS[status] : '准备中')
    return (
      <div className="p-4">
        <div className="flex items-center gap-3">
          <Loader2 className="size-4 shrink-0 animate-spin text-brand" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-primary">{stageText}</p>
            <p className="mt-0.5 text-xs text-muted">
              {resultPending && '生成已经完成，正在把结果读进来'}
              {status === 'fetching_subtitle' && '正在从平台读取字幕轨道'}
              {status === 'summarizing' && '已把字幕交给模型，长视频可能需要一两分钟'}
              {status === 'queued' && '前面还有任务在排队'}
            </p>
          </div>
        </div>
        {job?.summary_preview && (
          <div className="mt-4 max-h-36 overflow-y-auto rounded-lg border border-border bg-inset px-3 py-2 text-xs leading-relaxed text-secondary">
            {job.summary_preview}
          </div>
        )}
        <div className="mt-3 h-1 overflow-hidden rounded-full bg-elevated">
          <div className="h-full w-1/3 animate-pulse rounded-full bg-brand" />
        </div>
      </div>
    )
  }

  const failure = resultError ?? (status === 'error' ? job?.error ?? '生成失败' : null)

  if (failure) {
    return (
      <div className="p-4">
        <div className="flex items-start gap-3 rounded-lg border border-danger/25 bg-danger/5 px-3 py-2.5">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-danger" />
          <p className="text-xs leading-relaxed text-danger">{failure}</p>
        </div>
        {onRetry && (
          <div className="mt-3 flex items-center gap-2">
            <Button size="sm" icon={<RefreshCw className="size-3.5" />} loading={retrying} onClick={onRetry}>
              重新生成
            </Button>
            <span className="text-xs text-muted">可以换一条字幕轨道再试，平台限流时稍等几分钟</span>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="p-4">
      <p className="text-xs leading-relaxed text-secondary">
        生成一次 AI 解读，会同时准备好四个 Tab：总结摘要、字幕文本、思维导图与 AI 问答。
        它们都基于视频自带的字幕，<span className="text-primary">不需要先下载视频</span>。
      </p>
      {startAction && <div className="mt-3">{startAction}</div>}
    </div>
  )
}

// --------------------------------------------------------------------------
// Tab 1：总结摘要
// --------------------------------------------------------------------------

function SummaryTab({
  result,
  videoUrl,
  jobId,
  showExport,
}: {
  result: SummaryResult
  videoUrl: string
  jobId: string
  showExport: boolean
}) {
  const toast = useToast()
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(buildCopyText(result, videoUrl))
      setCopied(true)
      toast.show('总结已复制到剪贴板', 'success')
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.show('复制失败，请手动选择文本', 'error')
    }
  }

  return (
    <div className="space-y-4">
      {result.truncated && (
        <div className="flex items-start gap-2 rounded-lg border border-warning/25 bg-warning/5 px-3 py-2 text-xs text-warning">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          字幕过长，本次只覆盖视频前段内容，导图与问答同样只基于这部分字幕。
        </div>
      )}

      {result.tldr && (
        <div className="rounded-xl border border-border bg-surface p-4">
          <div className="flex items-center gap-2">
            <Sparkles className="size-4 text-brand" />
            <h4 className="text-sm font-semibold text-primary">一句话结论</h4>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-primary">{result.tldr}</p>
          {result.tags.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {result.tags.map((tag) => (
                <Badge key={tag} tone="neutral">
                  {tag}
                </Badge>
              ))}
            </div>
          )}
        </div>
      )}

      {result.overview && (
        <div className="rounded-xl border border-border bg-surface p-4">
          <div className="mb-3 flex items-center gap-2">
            <ListTree className="size-4 text-brand" />
            <h4 className="text-sm font-semibold text-primary">结构化摘要</h4>
          </div>
          <MarkdownLite text={result.overview} />
        </div>
      )}

      {result.chapters.length > 0 && (
        <div className="rounded-xl border border-border bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock className="size-4 text-brand" />
              <h4 className="text-sm font-semibold text-primary">章节大纲</h4>
            </div>
            <span className="text-xs text-muted">共 {result.chapters.length} 章</span>
          </div>
          <ol className="space-y-3">
            {result.chapters.map((chapter, index) => (
              <ChapterRow
                key={`${chapter.start}-${index}`}
                chapter={chapter}
                jobUrl={videoUrl}
                index={index}
              />
            ))}
          </ol>
        </div>
      )}

      {showExport && (
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button
            className="flex-1"
            variant="secondary"
            icon={copied ? <Check className="size-4" /> : <Copy className="size-4" />}
            onClick={() => void handleCopy()}
          >
            {copied ? '已复制' : '复制总结'}
          </Button>
          <Button
            className="flex-1"
            variant="secondary"
            icon={<Download className="size-4" />}
            onClick={() => {
              window.location.href = summaryMarkdownUrl(jobId)
            }}
          >
            导出 Markdown
          </Button>
        </div>
      )}

      <p className="text-center text-[11px] text-muted">内容可能存在偏差，请结合原视频核对。</p>
    </div>
  )
}

/** 单章。时间戳在支持的平台上是可点击的跳转链接。 */
function ChapterRow({
  chapter,
  jobUrl,
  index,
}: {
  chapter: SummaryResult['chapters'][number]
  jobUrl: string
  index: number
}) {
  const link = buildTimestampUrl(jobUrl, chapter.start)
  const label = formatStamp(chapter.start)

  return (
    <li className="flex gap-3">
      <div className="w-16 shrink-0 pt-0.5">
        {link ? (
          <a
            href={link}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-block rounded bg-brand/10 px-1.5 py-0.5 font-mono text-xs text-brand transition-colors hover:bg-brand/20"
            title="在原平台打开并跳转到该时间点"
          >
            {label}
          </a>
        ) : (
          <span
            title={NO_JUMP_HINT}
            className="inline-block cursor-help px-1.5 py-0.5 font-mono text-xs text-muted"
          >
            {label}
          </span>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-primary">
          <span className="mr-1.5 text-xs text-muted">{index + 1}.</span>
          {chapter.title}
        </p>
        {chapter.points.length > 0 && (
          <ul className="mt-1.5 space-y-1">
            {chapter.points.map((point) => (
              <li key={point} className="flex gap-2 text-xs leading-relaxed text-secondary">
                <span className="mt-1.5 size-1 shrink-0 rounded-full bg-muted" />
                <span className="min-w-0 flex-1">{point}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  )
}

/** 把概览里的 Markdown 粗略渲染成 JSX。只支持模型实际会用到的语法。 */
function MarkdownLite({ text }: { text: string }) {
  const blocks = useMemo(() => text.split('\n'), [text])

  return (
    <div className="space-y-1.5">
      {blocks.map((line, index) => {
        const trimmed = line.trim()
        if (!trimmed) {
          return <div key={index} className="h-2" />
        }
        if (trimmed.startsWith('### ')) {
          return (
            <h5 key={index} className="pt-2 text-sm font-semibold text-primary">
              {renderInline(trimmed.slice(4))}
            </h5>
          )
        }
        if (trimmed.startsWith('## ') || trimmed.startsWith('# ')) {
          return (
            <h4 key={index} className="pt-3 text-base font-semibold text-primary">
              {renderInline(trimmed.replace(/^#+\s*/, ''))}
            </h4>
          )
        }
        if (/^[-*]\s+/.test(trimmed)) {
          return (
            <div key={index} className="flex gap-2 text-sm leading-relaxed text-secondary">
              <span className="mt-2 size-1.5 shrink-0 rounded-full bg-brand/60" />
              <span className="min-w-0 flex-1">{renderInline(trimmed.replace(/^[-*]\s+/, ''))}</span>
            </div>
          )
        }
        return (
          <p key={index} className="text-sm leading-relaxed text-secondary">
            {renderInline(trimmed)}
          </p>
        )
      })}
    </div>
  )
}

/** 处理行内的 **加粗** 与 `代码`，其余按纯文本输出 */
function renderInline(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={index} className="font-semibold text-primary">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={index} className="rounded bg-inset px-1 py-0.5 text-xs text-brand">
          {part.slice(1, -1)}
        </code>
      )
    }
    return <span key={index}>{part}</span>
  })
}

// --------------------------------------------------------------------------
// Tab 2：字幕文本
// --------------------------------------------------------------------------

function TranscriptTab({ subtitle, error, pending, videoUrl, title }: { subtitle: JobSubtitle | null; error: string | null; pending: boolean; videoUrl: string; title: string }) {
  const [keyword, setKeyword] = useState('')
  const segments = useMemo(() => subtitle?.segments.filter((segment) => segment.text.toLowerCase().includes(keyword.trim().toLowerCase())) ?? [], [subtitle, keyword])
  if (!subtitle) return <p className="py-6 text-sm text-secondary">{error ?? (pending ? '正在获取完整字幕，可先等待总结生成。' : '完整字幕尚未就绪。')}</p>
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-lg border border-border bg-white px-3">
          <Captions className="size-3.5 shrink-0 text-muted" />
          <input type="search" aria-label="搜索字幕" placeholder="在字幕里搜索关键词" value={keyword} onChange={(event) => setKeyword(event.target.value)} className="min-w-0 flex-1 bg-transparent text-xs text-primary outline-none placeholder:text-muted" />
        </div>
        <Badge tone="neutral">{subtitle.language} · {subtitle.is_auto ? '自动字幕' : '人工字幕'}</Badge>
        <span className="text-xs text-muted">{segments.length} / {subtitle.segments.length} 段</span>
      </div>
      <div className="mb-3 flex flex-wrap gap-2">
        {(['srt', 'vtt', 'txt'] as SubtitleExportFormat[]).map((format) => (
          <Button key={format} size="sm" variant="secondary" icon={<Download className="size-3.5" />} onClick={() => downloadSubtitle(subtitle, format, title)}>导出 {format.toUpperCase()}</Button>
        ))}
      </div>
      {segments.length === 0 ? <p className="py-8 text-center text-xs text-muted">字幕里没有包含「{keyword}」的内容</p> : (
        <div className="max-h-[28rem] space-y-2 overflow-y-auto pr-1">
          {segments.map((segment, index) => {
            const link = buildTimestampUrl(videoUrl, segment.start)
            const label = formatStamp(segment.start)
            return <div key={`${segment.start}-${index}`} className="flex gap-3 text-xs">
              {link ? <a href={link} target="_blank" rel="noreferrer noopener" className="w-14 shrink-0 pt-0.5 text-right font-mono text-brand hover:underline">{label}</a> : <span title={NO_JUMP_HINT} className="w-14 shrink-0 cursor-help pt-0.5 text-right font-mono text-muted">{label}</span>}
              <p className="min-w-0 flex-1 whitespace-pre-wrap leading-relaxed text-secondary">{segment.text}</p>
            </div>
          })}
        </div>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
// Tab 3：思维导图
// --------------------------------------------------------------------------

function MindmapTab({ mindmap, loading, error, subtitleLanguage, title, onRetry }: { mindmap: MindmapResult | null; loading: boolean; error: string | null; subtitleLanguage: string; title: string; onRetry: () => void }) {
  if (loading && !mindmap) return <div className="flex items-center gap-3 py-6 text-sm text-secondary"><Loader2 className="size-4 animate-spin text-brand" />正在生成思维导图，首次可能需要一些时间。</div>
  if (!mindmap) return <div className="space-y-3"><p className="text-sm text-danger">{error ?? '思维导图尚未就绪'}</p><Button size="sm" icon={<RefreshCw className="size-4" />} onClick={onRetry}>重新生成</Button></div>
  return <div className="space-y-3"><div className="flex items-center gap-2"><Badge tone="neutral">基于 {subtitleLanguage} 字幕</Badge></div><MindmapCanvas root={mindmap.root} filename={title} /></div>
}

// --------------------------------------------------------------------------
// Tab 4：AI 问答
// --------------------------------------------------------------------------

function QaTab({ jobId, videoUrl, title, segments }: { jobId: string; videoUrl: string; title: string; segments: TimedSegment[] }) {
  const toast = useToast()
  const [messages, setMessages] = useState<QAMessage[] | null>(null)
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [partial, setPartial] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)

  // 首次进入本 Tab 时恢复已保存的对话（页面刷新后仍能看到上次的追问）
  useEffect(() => {
    let cancelled = false
    setMessages(null)
    setLoadError(null)
    getConversation(jobId)
      .then((history) => {
        if (!cancelled) setMessages(history)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setLoadError(err instanceof ApiError ? err.message : '读取历史对话失败')
        setMessages([])
      })
    return () => {
      cancelled = true
    }
  }, [jobId])

  // 新消息或流式增量到达时滚到底部
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, partial])

  // 离开本 Tab 或切换任务时中止仍在进行的生成，避免后台继续烧额度
  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [jobId])

  const handleAsk = useCallback(
    async (question: string) => {
      const trimmed = question.trim()
      if (!trimmed || streaming) return

      const history = messages ?? []
      setMessages([...history, { role: 'user', content: trimmed }])
      setInput('')
      setPartial('')
      setError(null)
      setStreaming(true)

      const controller = new AbortController()
      abortRef.current = controller
      let received = false

      try {
        await askQuestion(
          jobId,
          { question: trimmed, history },
          {
            signal: controller.signal,
            onDelta: (text) => {
              received = true
              setPartial((prev) => prev + text)
            },
            onDone: (answer) => {
              setMessages((prev) => [...(prev ?? []), { role: 'assistant', content: answer }])
              setPartial('')
            },
          },
        )
      } catch (err) {
        if (isAbortError(err)) {
          // 用户主动停止：保留已经生成的部分，标明它不完整。
          // 没有后端规整结果可用，先在前端按同一规则校验引用再存入历史。
          setPartial((prev) => {
            if (prev.trim()) {
              const safe = normalizeCitations(prev, segments)
              setMessages((historyNow) => [
                ...(historyNow ?? []),
                { role: 'assistant', content: `${safe}\n\n（已停止生成）` },
              ])
            }
            return ''
          })
        } else if (err instanceof ApiError && err.status === 0 && received) {
          // 连接中断但已经收到内容：同样先规整再保留部分结果
          setPartial((prev) => {
            if (prev.trim()) {
              const safe = normalizeCitations(prev, segments)
              setMessages((historyNow) => [
                ...(historyNow ?? []),
                { role: 'assistant', content: `${safe}\n\n（连接中断，回答不完整）` },
              ])
            }
            return ''
          })
        } else {
          setError(err instanceof Error ? err.message : '提问失败，请重试')
          setPartial('')
        }
      } finally {
        setStreaming(false)
        abortRef.current = null
      }
    },
    [jobId, messages, streaming, segments],
  )

  const handleClear = async () => {
    setBusy(true)
    try {
      await clearConversation(jobId)
      setMessages([])
      setError(null)
      toast.show('对话已清空', 'success')
    } catch (err) {
      toast.show(err instanceof Error ? err.message : '清空失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  if (messages === null) {
    return (
      <div className="flex items-center gap-3 py-6">
        <Loader2 className="size-4 shrink-0 animate-spin text-brand" />
        <p className="text-sm text-secondary">正在载入历史对话…</p>
      </div>
    )
  }

  const empty = messages.length === 0 && !streaming && !partial

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="min-w-0 flex-1 text-xs leading-relaxed text-secondary">
          直接针对{title ? `《${title}》` : '这个视频'}的字幕提问，回答会标注可点击的时间点。
        </p>
        {messages.length > 0 && (
          <Button
            size="sm"
            variant="ghost"
            icon={<Eraser className="size-3.5" />}
            loading={busy}
            onClick={() => void handleClear()}
          >
            清空
          </Button>
        )}
      </div>

      {loadError && (
        <div className="rounded-lg border border-warning/25 bg-warning/5 px-3 py-2 text-xs text-warning">
          {loadError}，本次仍可继续提问
        </div>
      )}

      <div className="max-h-[26rem] space-y-3 overflow-y-auto pr-1">
        {empty && (
          <div className="rounded-xl border border-dashed border-border bg-inset px-3 py-4">
            <p className="text-xs text-secondary">试试这些问题：</p>
            <div className="mt-2 flex flex-col gap-2">
              {SUGGESTED_QUESTIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  onClick={() => void handleAsk(question)}
                  className="flex items-center justify-between gap-2 rounded-lg border border-border bg-white px-3 py-2 text-left text-xs text-primary transition-colors hover:border-border-strong hover:bg-elevated"
                >
                  {question}
                  <ArrowUpRight className="size-3.5 shrink-0 text-muted" />
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((message, index) => (
          <QaBubble key={index} message={message} videoUrl={videoUrl} />
        ))}

        {partial && <QaBubble message={{ role: 'assistant', content: partial }} videoUrl={videoUrl} streaming />}

        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-danger/25 bg-danger/5 px-3 py-2 text-xs text-danger">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          {error}
        </div>
      )}

      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          void handleAsk(input)
        }}
      >
        <textarea
          aria-label="提问"
          rows={2}
          value={input}
          disabled={streaming}
          placeholder="例如：作者为什么反对这个方案？"
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            // Enter 发送，Shift+Enter 换行——中文输入法组合期间不拦截
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              void handleAsk(input)
            }
          }}
          className="min-h-[3rem] min-w-0 flex-1 resize-none rounded-lg border border-border bg-white px-3 py-2 text-xs leading-relaxed text-primary outline-none placeholder:text-muted focus:border-brand disabled:bg-elevated"
        />
        {streaming ? (
          <Button
            variant="secondary"
            icon={<Square className="size-3.5" />}
            onClick={() => abortRef.current?.abort()}
          >
            停止
          </Button>
        ) : (
          <Button type="submit" icon={<Send className="size-3.5" />} disabled={!input.trim()}>
            提问
          </Button>
        )}
      </form>

      <p className="text-[11px] text-muted">
        回答只依据视频字幕，字幕里没提到的内容它会直接说明。
      </p>
    </div>
  )
}

/** 一条问答气泡。助手的回答会把时间引用渲染成可跳转链接。 */
function QaBubble({
  message,
  videoUrl,
  streaming = false,
}: {
  message: QAMessage
  videoUrl: string
  streaming?: boolean
}) {
  const isUser = message.role === 'user'

  return (
    <div className={cn('flex', isUser ? 'justify-end' : 'justify-start')}>
      <div
        className={cn(
          'max-w-[92%] rounded-xl px-3 py-2',
          isUser ? 'bg-brand text-white' : 'border border-border bg-surface',
        )}
      >
        {isUser ? (
          <p className="text-xs leading-relaxed whitespace-pre-wrap">{message.content}</p>
        ) : (
          <AnswerText text={message.content} videoUrl={videoUrl} />
        )}
        {streaming && (
          <span className="mt-1 flex items-center gap-1.5 text-[11px] text-muted">
            <Loader2 className="size-3 animate-spin" />
            正在生成
          </span>
        )}
      </div>
    </div>
  )
}

/** 回答正文：把 [mm:ss] 引用渲染成指向原视频的可点击链接 */
function AnswerText({ text, videoUrl }: { text: string; videoUrl: string }) {
  const pieces = useMemo(() => splitCitations(text), [text])

  return (
    <p className="text-xs leading-relaxed whitespace-pre-wrap text-primary">
      {pieces.map((piece, index) => {
        if (piece.seconds === null) {
          // 模型经常把时间点写成 **[00:01]**，粗体标记交给同一个行内渲染器处理，
          // 否则用户会看到裸露的星号
          return <span key={index}>{renderInline(piece.text)}</span>
        }
        const link = buildTimestampUrl(videoUrl, piece.seconds)
        if (!link) {
          return (
            <span
              key={index}
              title={NO_JUMP_HINT}
              className="mx-0.5 cursor-help rounded bg-brand/10 px-1 font-mono text-[11px] text-brand"
            >
              {piece.text}
            </span>
          )
        }
        return (
          <a
            key={index}
            href={link}
            target="_blank"
            rel="noreferrer noopener"
            title="在原平台打开并跳转到该时间点"
            className="mx-0.5 rounded bg-brand/10 px-1 font-mono text-[11px] text-brand transition-colors hover:bg-brand/20"
          >
            {piece.text}
          </a>
        )
      })}
    </p>
  )
}

/** 组装复制用的纯文本 */
function buildCopyText(result: SummaryResult, url: string): string {
  const lines: string[] = []

  if (result.tldr) {
    lines.push('## 一句话结论', '', result.tldr, '')
  }
  if (result.tags.length > 0) {
    lines.push('## 主题标签', '', result.tags.map((tag) => `\`${tag}\``).join(' '), '')
  }
  if (result.overview) {
    lines.push('## 结构化摘要', '', result.overview, '')
  }
  if (result.chapters.length > 0) {
    lines.push('## 章节大纲', '')
    for (const chapter of result.chapters) {
      const link = buildTimestampUrl(url, chapter.start)
      const stamp = formatStamp(chapter.start)
      lines.push(`### ${link ? `[${stamp}](${link})` : stamp} ${chapter.title}`, '')
      for (const point of chapter.points) {
        lines.push(`- ${point}`)
      }
      lines.push('')
    }
  }
  lines.push('---', '', `来源：${url}`)
  return lines.join('\n')
}
