/**
 * 解析结果页：左侧操作区（视频信息 / 字幕内嵌 / 清晰度 / 下载）+ 右侧 AI 解读面板。
 *
 * 布局参考 SaveAny 的两栏结构：下载是「左栏一件事」，四个解读 Tab 常驻右栏，
 * 两者互不阻塞——用户可以只看总结不下载，也可以只下载不看总结。
 *
 * 字幕策略（本产品的明确取舍）：
 *   平台自带字幕（B站 的 CC/AI 字幕、YouTube 的人工/自动字幕）会被**内嵌进视频**，
 *   不额外产生外挂字幕文件。为此下载时必须把选中的语言与 is_auto 一起提交给后端，
 *   由后端的 FFmpegEmbedSubtitle 写进 MP4 的 mov_text 轨。
 *   本功能不做语音转写：没有字幕轨的视频只给用户明确提示。
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import { Calendar, Captions, Check, CheckCircle2, Clapperboard, Download, ExternalLink, Film, Info, ListPlus, Loader2, Music, Sparkles, User } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { JobCard } from '@/components/JobCard'
import { AiInsightPanel } from '@/components/summary/AiInsightPanel'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import { ApiError, createJob, createSummary, extractSubtitle, fileUrl, getJob, getSummary } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatDuration } from '@/lib/format'
import {
  canPickSaveLocation,
  downloadViaAnchor,
  pickSaveLocation,
  safeFileName,
  saveUrlToHandle,
} from '@/lib/saveFile'
import { pickBestSubtitle, rankSubtitles, subtitleKey, subtitleLabel, supportedFormats } from '@/lib/subtitle'
import type { FormatOption, JobDetail, ParseResponse, SubtitleOption, SummaryResult } from '@/lib/types'
import { useJobStream } from '@/lib/useJobStream'

/** 「立即下载」的落盘状态，用于给用户明确反馈 */
type SaveState =
  | { phase: 'idle' }
  | { phase: 'waiting'; handle: FileSystemFileHandle | null; filename: string }
  | { phase: 'saving'; written: number; total: number | null }
  | { phase: 'done'; written: number }
  | { phase: 'error'; message: string }

/** 不内嵌字幕时选择器的取值。用空串而不是 null，方便直接绑到 <select> */
const NO_SUBTITLE = ''

/** 字幕轨道折叠时默认展示的条数。YouTube 自动字幕动辄上百条，全列出来太长 */
const TRACK_PREVIEW_COUNT = 3

export function InlineDownloader({ parsed }: { parsed: ParseResponse }) {
  const toast = useToast()
  const navigate = useNavigate()
  const [selectedFormat, setSelectedFormat] = useState<string | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [creating, setCreating] = useState<'direct' | 'center' | null>(null)
  const [subtitleBusy, setSubtitleBusy] = useState<string | null>(null)
  const [initialJob, setInitialJob] = useState<JobDetail | null>(null)
  const [saveState, setSaveState] = useState<SaveState>({ phase: 'idle' })
  // 要内嵌进视频的字幕轨道，值为 `语言|是否自动`；空串表示不内嵌。
  const [embedKey, setEmbedKey] = useState<string>(NO_SUBTITLE)
  // 字幕轨道可能有上百条（YouTube 的自动字幕尤其多），默认只展示排在前面的几条，
  // 否则左栏会被列表拉到无限长。
  const [showAllTracks, setShowAllTracks] = useState(false)
  // AI 总结：用同一个键作为选项值，因为同一语言可能同时有人工与自动两条轨道
  const [summaryKey, setSummaryKey] = useState<string>('')
  const [summarizing, setSummarizing] = useState(false)
  // 总结任务在本页内就地生成，不再跳转：面板自己订阅进度并读取结果。
  // 用独立的 jobId 与下载任务分开，两者互不影响。
  const [summaryJobId, setSummaryJobId] = useState<string | null>(null)
  const [summaryInitialJob, setSummaryInitialJob] = useState<JobDetail | null>(null)
  const [summaryResult, setSummaryResult] = useState<SummaryResult | null>(null)
  const [summaryResultError, setSummaryResultError] = useState<string | null>(null)
  const summaryRequestRef = useRef<Promise<string> | null>(null)
  const autoStartedFor = useRef<ParseResponse | null>(null)
  const activeParsedRef = useRef<ParseResponse | null>(parsed)
  const lastParsedRef = useRef(parsed)
  // 记录已经落盘过的任务，避免重复写入；同时防止 SSE 重放触发二次保存
  const savedJobs = useRef<Set<string>>(new Set())
  const { job: liveJob, mode: streamMode } = useJobStream(jobId, { initialJob })
  const { job: liveSummaryJob } = useJobStream(summaryJobId, { initialJob: summaryInitialJob })
  const job = liveJob?.id === jobId ? liveJob : initialJob?.id === jobId ? initialJob : null
  const summaryJob = liveSummaryJob?.id === summaryJobId ? liveSummaryJob : summaryInitialJob?.id === summaryJobId ? summaryInitialJob : null

  useEffect(() => {
    const best = parsed.formats.find((format) => format.id === '__best__') ?? parsed.formats[0]
    setSelectedFormat(best?.id ?? null)
    setJobId(null)
    setInitialJob(null)
    setCreating(null)
    setSaveState({ phase: 'idle' })
    savedJobs.current = new Set()
    const bestSubtitle = pickBestSubtitle(parsed.subtitles)
    setSummaryKey(bestSubtitle ? subtitleKey(bestSubtitle) : '')
    // 默认就内嵌：用户要的是「下载的视频带字幕」，多数情况下不需要手动选一次
    setEmbedKey(bestSubtitle ? subtitleKey(bestSubtitle) : NO_SUBTITLE)
    // 换了一个视频就必须丢掉上一个的解读结果，否则面板会显示张冠李戴的内容
    setSummaryJobId(null)
    setSummaryInitialJob(null)
    setSummaryResult(null)
    setSummaryResultError(null)
    if (lastParsedRef.current !== parsed) summaryRequestRef.current = null
    lastParsedRef.current = parsed
    activeParsedRef.current = parsed
    return () => { if (activeParsedRef.current === parsed) activeParsedRef.current = null }
  }, [parsed])

  /**
   * 服务端下载完成后把文件写入用户在点击时选定的位置。
   *
   * 这里不再向页面注入隐藏 iframe：那样会让浏览器把服务端已经下好的文件
   * 完整再拉一遍，用户看到「下载了两次」，且落点无法选择。
   */
  useEffect(() => {
    if (!job || job.status !== 'finished') return
    if (saveState.phase !== 'waiting') return
    if (savedJobs.current.has(job.id)) return

    const target = saveState
    savedJobs.current.add(job.id)
    setSaveState({ phase: 'saving', written: 0, total: job.filesize ?? null })

    if (!target.handle) {
      // 环境不支持文件选择：退回浏览器下载，走用户点击「立即下载」后的这次手势
      downloadViaAnchor(fileUrl(job.id, 'attachment'), target.filename)
      setSaveState({ phase: 'done', written: 0 })
      toast.show('服务端已下载完成，浏览器正在保存文件', 'success')
      return
    }

    let cancelled = false
    void saveUrlToHandle(fileUrl(job.id), target.handle, (written, total) => {
      if (!cancelled) {
        setSaveState({ phase: 'saving', written, total })
      }
    })
      .then((written) => {
        if (cancelled) return
        setSaveState({ phase: 'done', written })
        toast.show(`已保存到所选位置（${formatBytes(written)}）`, 'success')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const message = error instanceof Error ? error.message : '写入文件失败'
        setSaveState({ phase: 'error', message })
        toast.show(message, 'error')
      })

    return () => {
      cancelled = true
    }
    // saveState 只在等待落盘时参与，额外依赖会重复触发写入
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job])

  /**
   * 总结任务跑完后把结果取回来交给面板。
   *
   * 面板的四个 Tab 全部建立在这份结果之上（字幕文本取其中的语义段，问答与导图的
   * 提示词也由它组装），所以失败时必须给出明确提示，不能让面板停在「还没生成」
   * 的形态里，否则用户会反复点按钮、反复建任务。
   */
  useEffect(() => {
    if (!summaryJobId || summaryJob?.status !== 'finished') return
    if (summaryResult || summaryResultError) return

    let cancelled = false
    getSummary(summaryJobId)
      .then((data) => {
        if (!cancelled) setSummaryResult(data)
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setSummaryResultError(error instanceof ApiError ? error.message : '读取总结结果失败')
        }
      })
    return () => {
      cancelled = true
    }
  }, [summaryJobId, summaryJob?.status, summaryResult, summaryResultError])

  /** 把当前选中轨道单独导出成 VTT/SRT 文件（不下载视频时的补充用法） */
  const handleSubtitleDownload = async (subtitle: SubtitleOption) => {
    const key = subtitleKey(subtitle)
    setSubtitleBusy(key)
    try {
      const format = subtitle.formats.includes('srt') ? 'srt' : 'vtt'
      const result = await extractSubtitle({ url: parsed.url, language: subtitle.language, is_auto: subtitle.is_auto, format })
      const blob = new Blob([result.content], { type: 'text/plain;charset=utf-8' })
      const objectUrl = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = objectUrl
      anchor.download = `${safeFileName(result.title)}.${result.language}.${result.format}`
      anchor.click()
      URL.revokeObjectURL(objectUrl)
      toast.show(`字幕已导出（${result.language}）`, 'success')
    } catch (error) {
      toast.show(error instanceof Error ? error.message : '字幕提取失败', 'error')
    } finally {
      setSubtitleBusy(null)
    }
  }

  /** 解析后立即创建总结；同一解析结果复用进行中的创建请求。 */
  const handleSummarize = async (key = summaryKey) => {
    if (summaryRequestRef.current) return summaryRequestRef.current
    const target = rankSubtitles(parsed.subtitles).find((item) => subtitleKey(item) === key)
    if (!target) return

    setSummarizing(true)
    setSummaryJobId(null)
    setSummaryInitialJob(null)
    setSummaryResult(null)
    setSummaryResultError(null)
    const request = createSummary({
      url: parsed.url,
      language: target.language,
      is_auto: target.is_auto,
      title: parsed.title,
      thumbnail: parsed.thumbnail,
      platform: parsed.platform,
      duration: parsed.duration,
      uploader: parsed.uploader,
      webpage_url: parsed.webpage_url,
    }).then(({ job_id }) => job_id)
    summaryRequestRef.current = request
    try {
      const jobId = await request
      if (activeParsedRef.current !== parsed) return
      // 先接入事件流，再补任务详情；详情失败也不阻断实时状态。
      setSummaryJobId(jobId)
      setSummaryInitialJob(null)
      void getJob(jobId).then((detail) => {
        if (activeParsedRef.current === parsed) setSummaryInitialJob(detail)
      }).catch(() => undefined)
    } catch (error) {
      if (activeParsedRef.current === parsed) {
        setSummaryResultError(error instanceof ApiError ? error.message : '创建总结任务失败')
        toast.show(error instanceof ApiError ? error.message : '创建总结任务失败', 'error')
      }
    } finally {
      if (activeParsedRef.current === parsed) setSummarizing(false)
      if (summaryRequestRef.current === request) summaryRequestRef.current = null
    }
  }

  /**
   * 立即下载：先让用户选保存位置，再开始服务端下载。
   *
   * 必须先弹对话框：`showSaveFilePicker()` 要求瞬时用户激活，
   * 这里正处于点击事件处理器内，是唯一能弹的时机。
   */
  const handleDirectDownload = async () => {
    if (!selectedFormat) return

    const filename = buildFileName(parsed.title, parsed.formats.find((item) => item.id === selectedFormat)?.ext ?? 'mp4')
    let handle: FileSystemFileHandle | null = null

    // 关键：这一句必须在任何 await 之前，否则用户手势会失效
    if (canPickSaveLocation()) {
      try {
        handle = await pickSaveLocation(filename, { 'video/mp4': ['.mp4'], 'audio/mp4': ['.m4a'], 'audio/mpeg': ['.mp3'] })
      } catch (error) {
        toast.show(error instanceof Error ? error.message : '无法打开保存对话框', 'error')
        return
      }
      // 用户取消选择：不创建任务，保持现状
      if (!handle) {
        return
      }
    }

    setSaveState({ phase: 'waiting', handle, filename })
    await handleStart('direct', handle)
  }

  const handleStart = async (
    mode: 'direct' | 'center',
    handle?: FileSystemFileHandle | null,
  ) => {
    if (!selectedFormat) return
    const format = parsed.formats.find((item) => item.id === selectedFormat)
    // 字幕只对视频档位有意义：纯音频装不下字幕轨，后端也会拒绝，这里直接不提交，
    // 免得用户以为「选了字幕却没生效」。
    const embedTarget =
      format?.kind === 'video'
        ? subtitleOptions.find((item) => subtitleKey(item) === embedKey) ?? null
        : null

    setCreating(mode)
    if (mode === 'center') {
      setSaveState({ phase: 'idle' })
    }
    try {
      const { job_id } = await createJob({
        url: parsed.url,
        format_id: selectedFormat,
        mode,
        title: parsed.title,
        thumbnail: parsed.thumbnail,
        platform: parsed.platform,
        format_label: format?.label ?? null,
        subtitle_language: embedTarget?.language ?? null,
        subtitle_is_auto: embedTarget?.is_auto ?? false,
      })
      const detail = await getJob(job_id)
      setInitialJob(detail)
      setJobId(job_id)

      if (mode === 'center') {
        toast.show(
          embedTarget ? '已加入任务中心，完成后视频里会带字幕' : '已加入任务中心，可随时把文件保存到本地',
          'success',
        )
      } else if (handle === null || handle === undefined) {
        // 不支持文件选择：任务完成后由浏览器保存到默认下载目录
        toast.show('任务已创建；完成后浏览器会保存到默认下载目录', 'info')
      } else {
        toast.show(
          embedTarget ? '已选定保存位置，字幕会一起写进视频' : '已选定保存位置，下载完成后会自动写入',
          'success',
        )
      }
    } catch (error) {
      if (mode === 'direct') {
        setSaveState({ phase: 'idle' })
      }
      toast.show(error instanceof Error ? error.message : '创建任务失败', 'error')
    } finally {
      setCreating(null)
    }
  }

  const { videoFormats, audioFormats } = useMemo(() => ({
    videoFormats: parsed.formats.filter((format) => format.kind === 'video'),
    audioFormats: parsed.formats.filter((format) => format.kind === 'audio'),
  }), [parsed])

  // 中文优先，其次人工优先：这一顺序既决定下拉框里的先后，也决定默认选中的轨道，
  // 详见 lib/subtitle.ts 的 rankSubtitles 注释。
  const subtitleOptions = useMemo(() => rankSubtitles(parsed.subtitles), [parsed.subtitles])
  useEffect(() => {
    const best = pickBestSubtitle(parsed.subtitles)
    if (!best || autoStartedFor.current === parsed) return
    autoStartedFor.current = parsed
    void handleSummarize(subtitleKey(best))
    // 同一解析对象只自动启动一次；手动重试仍可换轨道。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parsed])
  const selectedFormatOption = parsed.formats.find((item) => item.id === selectedFormat) ?? null
  const audioOnly = selectedFormatOption?.kind === 'audio'
  const embedTarget = subtitleOptions.find((item) => subtitleKey(item) === embedKey) ?? null
  // 折叠时只展示排在最前面的几条。当前选中的轨道必须可见，
  // 否则用户看不到自己选了什么（排序靠后的语言会被折叠隐藏）。
  const visibleTracks = useMemo(() => {
    if (showAllTracks) return subtitleOptions
    const head = subtitleOptions.slice(0, TRACK_PREVIEW_COUNT)
    if (embedTarget && !head.some((item) => subtitleKey(item) === embedKey)) {
      head.push(embedTarget)
    }
    return head
  }, [subtitleOptions, showAllTracks, embedTarget, embedKey])

  return (
    <section className="border-y border-border bg-canvas px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-page">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-start">
          {/* ---------------- 左栏：下载操作 ---------------- */}
          <div className="space-y-5">
            <Card innerClassName="p-5">
              <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
                {parsed.thumbnail ? (
                  <img src={parsed.thumbnail} alt="" referrerPolicy="no-referrer" className="aspect-video w-full rounded-xl object-cover" />
                ) : (
                  <div className="flex aspect-video items-center justify-center rounded-xl bg-elevated text-muted"><Film className="size-7" /></div>
                )}
                <div className="min-w-0">
                  <h2 className="text-lg font-semibold leading-snug text-primary sm:text-xl">{parsed.title}</h2>
                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-secondary">
                    <Badge tone="brand">{parsed.platform}</Badge>
                    {parsed.duration !== null && <span className="flex items-center gap-1.5"><Calendar className="size-4" />{formatDuration(parsed.duration)}</span>}
                    {parsed.uploader && <span className="flex min-w-0 items-center gap-1.5"><User className="size-4 shrink-0" /><span className="truncate">{parsed.uploader}</span></span>}
                  </div>
                </div>
              </div>
            </Card>

            <Card innerClassName="p-5">
              <div className="flex flex-wrap items-center gap-2">
                <Captions className="size-5 text-brand" />
                <h3 className="text-base font-semibold text-primary">字幕</h3>
                {subtitleOptions.length > 0
                  ? <Badge tone="accent">将内嵌进视频</Badge>
                  : <Badge tone="neutral">无可用字幕</Badge>}
              </div>

              {subtitleOptions.length === 0 ? (
                <p className="mt-3 text-sm leading-relaxed text-muted">{noSubtitleHint(parsed.platform)}</p>
              ) : (
                <>
                  <div className="mt-4 space-y-2">
                    {visibleTracks.map((subtitle) => {
                      const key = subtitleKey(subtitle)
                      const active = key === embedKey
                      return (
                        <button
                          key={key}
                          type="button"
                          disabled={audioOnly}
                          aria-pressed={active}
                          onClick={() => setEmbedKey(active ? NO_SUBTITLE : key)}
                          className={cn(
                            'flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left transition-colors',
                            active ? 'border-brand bg-brand/5' : 'border-border bg-surface hover:border-border-strong hover:bg-elevated',
                            audioOnly && 'cursor-not-allowed opacity-60',
                          )}
                        >
                          <span className={cn('flex size-5 shrink-0 items-center justify-center rounded-md border-2', active ? 'border-brand bg-brand text-white' : 'border-muted')}>
                            {active && <Check className="size-3.5" />}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block text-sm font-medium text-primary">{subtitleLabel(subtitle)}</span>
                            <span className="mt-0.5 block text-xs text-muted">{supportedFormats(subtitle).join(' / ')}</span>
                          </span>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="shrink-0"
                            loading={subtitleBusy === key}
                            disabled={subtitleBusy !== null}
                            onClick={(event) => {
                              event.stopPropagation()
                              void handleSubtitleDownload(subtitle)
                            }}
                          >
                            单独导出
                          </Button>
                        </button>
                      )
                    })}
                    {subtitleOptions.length > TRACK_PREVIEW_COUNT && (
                      <button
                        type="button"
                        onClick={() => setShowAllTracks((value) => !value)}
                        className="w-full rounded-xl px-4 py-2 text-sm text-brand transition-colors hover:bg-elevated"
                      >
                        {showAllTracks ? '收起字幕轨道' : `展开全部 ${subtitleOptions.length} 条字幕轨道`}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={audioOnly}
                      aria-pressed={embedKey === NO_SUBTITLE}
                      onClick={() => setEmbedKey(NO_SUBTITLE)}
                      className={cn(
                        'flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left transition-colors',
                        embedKey === NO_SUBTITLE ? 'border-brand bg-brand/5' : 'border-border bg-surface hover:border-border-strong hover:bg-elevated',
                        audioOnly && 'cursor-not-allowed opacity-60',
                      )}
                    >
                      <span className={cn('flex size-5 shrink-0 items-center justify-center rounded-md border-2', embedKey === NO_SUBTITLE ? 'border-brand bg-brand text-white' : 'border-muted')}>
                        {embedKey === NO_SUBTITLE && <Check className="size-3.5" />}
                      </span>
                      <span className="text-sm font-medium text-primary">不内嵌字幕</span>
                    </button>
                  </div>

                  <p className="mt-3 flex items-start gap-1.5 text-xs leading-relaxed text-muted">
                    <Info className="mt-0.5 size-3.5 shrink-0" />
                    {audioOnly
                      ? '当前选的是「仅音频」档位，纯音频文件装不下字幕轨；换成任意视频档位即可内嵌。'
                      : embedTarget
                        ? '下载完成后字幕会写进视频文件，用播放器打开即可切换字幕，不会额外产生字幕文件。'
                        : '已选择不内嵌，下载得到的视频不带字幕轨。'}
                  </p>
                </>
              )}
            </Card>

            <Card innerClassName="p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-base font-semibold text-primary">选择清晰度</h3>
                <span className="text-xs text-muted">共 {parsed.formats.length} 个档位</span>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {videoFormats.map((format) => (
                  <FormatCard key={format.id} format={format} selected={selectedFormat === format.id} onSelect={() => setSelectedFormat(format.id)} />
                ))}
              </div>
              {audioFormats.length > 0 && (
                <>
                  <h3 className="mt-6 mb-3 flex items-center gap-2 text-base font-semibold text-primary"><Music className="size-4 text-brand" />仅音频</h3>
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    {audioFormats.map((format) => (
                      <FormatCard key={format.id} format={format} selected={selectedFormat === format.id} onSelect={() => setSelectedFormat(format.id)} />
                    ))}
                  </div>
                </>
              )}
            </Card>

            <div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button size="lg" className="flex-1" icon={<Download className="size-5" />} loading={creating === 'direct'} disabled={creating !== null || !selectedFormat || jobId !== null} onClick={() => void handleDirectDownload()}>
                  {canPickSaveLocation() ? '下载并选择保存位置' : '立即下载'}
                </Button>
                <Button size="lg" variant="secondary" className="flex-1" icon={<ListPlus className="size-5" />} loading={creating === 'center'} disabled={creating !== null || !selectedFormat || jobId !== null} onClick={() => void handleStart('center')}>
                  加入任务中心
                </Button>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-muted">
                {canPickSaveLocation()
                  ? '点击后会先弹出系统对话框，由你决定保存在哪个文件夹；服务端下载完成后会自动写入该位置，不会再触发浏览器二次下载。'
                  : '当前访问方式不支持选择保存位置，将保存到浏览器默认下载目录。用 127.0.0.1 或 localhost 访问即可启用。'}
              </p>
              <SaveStatus state={saveState} />
            </div>

            {job && (
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-base font-semibold text-primary">当前任务</h3>
                  <span className="text-xs text-muted">{streamMode === 'polling' ? '轮询模式' : '实时更新'}</span>
                </div>
                <JobCard job={job} onChanged={() => setInitialJob(null)} />
              </div>
            )}
          </div>

          {/* ---------------- 右栏：AI 解读 ---------------- */}
          <div className="lg:sticky lg:top-24">
            {subtitleOptions.length > 0 ? (
              <AiInsightPanel
                key={summaryJobId ?? 'pending'}
                jobId={summaryJobId ?? ''}
                job={summaryJob}
                result={summaryResult}
                resultError={summaryResultError}
                resultPending={summaryJob?.status === 'finished' && !summaryResult && !summaryResultError}
                videoUrl={parsed.webpage_url ?? parsed.url}
                retrying={summarizing}
                onRetry={() => void handleSummarize()}
                extraActions={
                  summaryJobId ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={<ExternalLink className="size-3.5" />}
                      onClick={() => navigate(`/summary/${summaryJobId}`)}
                    >
                      独立页面
                    </Button>
                  ) : null
                }
                trackSelector={
                  <select
                    aria-label="选择用于解读的字幕"
                    value={summaryKey}
                    disabled={summarizing}
                    onChange={(event) => setSummaryKey(event.target.value)}
                    className="h-10 w-full rounded-lg border border-border bg-white px-3 text-sm text-primary outline-none focus:border-brand disabled:bg-elevated"
                  >
                    {subtitleOptions.map((item) => (
                      <option key={subtitleKey(item)} value={subtitleKey(item)}>
                        {subtitleLabel(item)}
                      </option>
                    ))}
                  </select>
                }
                startAction={
                  <Button
                    icon={<Sparkles className="size-4" />}
                    loading={summarizing}
                    onClick={() => void handleSummarize()}
                  >
                    生成 AI 解读
                  </Button>
                }
              />
            ) : (
              <Card innerClassName="p-5">
                <div className="flex items-center gap-2">
                  <Sparkles className="size-5 text-brand" />
                  <h3 className="text-base font-semibold text-primary">AI 解读</h3>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-muted">{noSubtitleHint(parsed.platform)}</p>
              </Card>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}

/** 落盘进度提示：明确区分「服务端下载中」与「正在写入本地文件」 */
function SaveStatus({ state }: { state: SaveState }) {
  if (state.phase === 'idle') {
    return null
  }

  if (state.phase === 'waiting') {
    return (
      <div className="mt-3 flex items-center gap-2 rounded-xl border border-border bg-inset px-4 py-3 text-sm text-secondary">
        <Loader2 className="size-4 shrink-0 animate-spin text-brand" />
        已选定保存位置，正在服务端下载；完成后会自动写入所选文件夹。
      </div>
    )
  }

  if (state.phase === 'saving') {
    const percent = state.total && state.total > 0 ? Math.min(100, (state.written / state.total) * 100) : null
    return (
      <div className="mt-3 rounded-xl border border-border bg-inset px-4 py-3">
        <div className="flex items-center gap-2 text-sm text-secondary">
          <Loader2 className="size-4 shrink-0 animate-spin text-brand" />
          正在写入本地文件
          {percent !== null ? ` ${percent.toFixed(1)}%` : ''}
          <span className="text-muted">
            {formatBytes(state.written)}
            {state.total ? ` / ${formatBytes(state.total)}` : ''}
          </span>
        </div>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-elevated">
          <div
            className={cn('h-full rounded-full bg-brand transition-[width] duration-200', percent === null && 'animate-pulse')}
            style={{ width: percent === null ? '100%' : `${percent}%` }}
          />
        </div>
      </div>
    )
  }

  if (state.phase === 'done') {
    return (
      <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-accent/25 bg-accent/10 px-4 py-3 text-sm text-accent">
        <CheckCircle2 className="size-4 shrink-0" />
        {state.written > 0 ? `已保存到所选位置（${formatBytes(state.written)}）` : '已交给浏览器保存，请查看下载目录'}
      </div>
    )
  }

  return (
    <div className="mt-3 rounded-xl border border-danger/25 bg-danger/10 px-4 py-3 text-sm text-danger">
      写入本地文件失败：{state.message}。可改用「加入任务中心」，在任务中心重新下载。
    </div>
  )
}

/** 按标题与扩展名拼一个建议文件名，用户可在对话框中修改。 */
function buildFileName(title: string, ext: string): string {
  return `${safeFileName(title)}.${ext.replace(/^\./, '')}`
}

/**
 * 清晰度档位卡片。参考图的做法是「图标块 + 档位名 + 一行说明」的卡片，
 * 选中时整卡变蓝，比单选圆点更容易一眼扫到。
 */
function FormatCard({ format, selected, onSelect }: { format: FormatOption; selected: boolean; onSelect: () => void }) {
  const detail = [format.ext.toUpperCase(), format.resolution ?? format.note, format.has_video && !format.has_audio ? '无音频' : '含音频']
    .filter(Boolean)
    .join(' · ')
  const Icon = format.kind === 'audio' ? Music : Clapperboard

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={cn(
        'flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors',
        selected ? 'border-brand bg-brand/5 ring-1 ring-brand' : 'border-border bg-surface hover:border-border-strong hover:bg-elevated',
      )}
    >
      <span className={cn('flex size-10 shrink-0 items-center justify-center rounded-xl', selected ? 'bg-brand text-white' : 'bg-elevated text-brand')}>
        <Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold text-primary">{format.label}</span>
        <span className="mt-0.5 block text-xs text-secondary">{detail}</span>
        <span className="mt-1 block text-xs text-muted">{format.filesize ? formatBytes(format.filesize) : '体积未知'}</span>
      </span>
      {selected && <Check className="mt-0.5 size-4 shrink-0 text-brand" />}
    </button>
  )
}

/**
 * 视频没有可用字幕时的提示。
 *
 * 文案与后端 `jobs.py` 的 `_subtitle_error_message()` 对齐：B站 的字幕接口需要登录态，
 * 抖音基本不提供字幕轨道。用户需要知道「该做什么」，而不是只看到一句「没有字幕」。
 */
function noSubtitleHint(platform: string): string {
  const base = '字幕与 AI 解读都基于视频自带的字幕，不做语音转写，因此需要至少一条人工或自动字幕轨道。'
  const name = (platform ?? '').toLowerCase()
  if (name.includes('bilibili')) {
    return `${base}B站 的字幕接口需要登录态，请在后端 .env 中配置 BILIBILI_COOKIE（浏览器里的 SESSDATA）后重启后端。`
  }
  if (name.includes('douyin') || platform.includes('抖音')) {
    return `${base}抖音视频通常没有字幕轨道，因此无法内嵌字幕或生成解读。`
  }
  return `${base}这个视频没有可用的字幕轨道。`
}
