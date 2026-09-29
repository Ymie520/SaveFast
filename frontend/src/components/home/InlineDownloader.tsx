import { useEffect, useMemo, useRef, useState } from 'react'
import { Calendar, Captions, CheckCircle2, Download, Film, ListPlus, Loader2, Music, User } from 'lucide-react'

import { JobCard } from '@/components/JobCard'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import { createJob, extractSubtitle, fileUrl, getJob } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatDuration } from '@/lib/format'
import {
  canPickSaveLocation,
  downloadViaAnchor,
  pickSaveLocation,
  safeFileName,
  saveUrlToHandle,
} from '@/lib/saveFile'
import type { FormatOption, JobDetail, ParseResponse, SubtitleOption } from '@/lib/types'
import { useJobStream } from '@/lib/useJobStream'

/** 「立即下载」的落盘状态，用于给用户明确反馈 */
type SaveState =
  | { phase: 'idle' }
  | { phase: 'waiting'; handle: FileSystemFileHandle | null; filename: string }
  | { phase: 'saving'; written: number; total: number | null }
  | { phase: 'done'; written: number }
  | { phase: 'error'; message: string }

export function InlineDownloader({ parsed }: { parsed: ParseResponse }) {
  const toast = useToast()
  const [selectedFormat, setSelectedFormat] = useState<string | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [creating, setCreating] = useState<'direct' | 'center' | null>(null)
  const [subtitleBusy, setSubtitleBusy] = useState<string | null>(null)
  const [initialJob, setInitialJob] = useState<JobDetail | null>(null)
  const [saveState, setSaveState] = useState<SaveState>({ phase: 'idle' })
  // 记录已经落盘过的任务，避免重复写入；同时防止 SSE 重放触发二次保存
  const savedJobs = useRef<Set<string>>(new Set())
  const { job: liveJob, mode: streamMode } = useJobStream(jobId, { initialJob })
  const job = liveJob ?? initialJob

  useEffect(() => {
    const best = parsed.formats.find((format) => format.id === '__best__') ?? parsed.formats[0]
    setSelectedFormat(best?.id ?? null)
    setJobId(null)
    setInitialJob(null)
    setCreating(null)
    setSaveState({ phase: 'idle' })
    savedJobs.current = new Set()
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

  const handleSubtitleDownload = async (subtitle: SubtitleOption) => {
    const key = `${subtitle.language}-${subtitle.is_auto}`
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
      toast.show(`字幕已提取（${result.language}）`, 'success')
    } catch (error) {
      toast.show(error instanceof Error ? error.message : '字幕提取失败', 'error')
    } finally {
      setSubtitleBusy(null)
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
    setCreating(mode)
    if (mode === 'center') {
      setSaveState({ phase: 'idle' })
    }
    try {
      const { job_id } = await createJob({ url: parsed.url, format_id: selectedFormat, mode, title: parsed.title, thumbnail: parsed.thumbnail, platform: parsed.platform, format_label: format?.label ?? null })
      const detail = await getJob(job_id)
      setInitialJob(detail)
      setJobId(job_id)

      if (mode === 'center') {
        toast.show('已加入任务中心，可随时把文件保存到本地', 'success')
      } else if (handle === null || handle === undefined) {
        // 不支持文件选择：任务完成后由浏览器保存到默认下载目录
        toast.show('任务已创建；完成后浏览器会保存到默认下载目录', 'info')
      } else {
        toast.show('已选定保存位置，下载完成后会自动写入', 'success')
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

  return (
    <section className="border-y border-border bg-white px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-4xl">
        <div className="grid gap-5 rounded-xl border border-border bg-surface p-4 shadow-sm sm:grid-cols-[180px_1fr] sm:p-5">
          {parsed.thumbnail ? <img src={parsed.thumbnail} alt="" referrerPolicy="no-referrer" className="aspect-video w-full rounded-lg object-cover sm:h-28" /> : <div className="flex aspect-video items-center justify-center rounded-lg bg-elevated text-muted sm:h-28"><Film className="size-6" /></div>}
          <div className="min-w-0">
            <h2 className="text-lg font-semibold leading-snug text-primary">{parsed.title}</h2>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-secondary">
              <Badge tone="brand">{parsed.platform}</Badge>
              {parsed.duration !== null && <span className="flex items-center gap-1"><Calendar className="size-3.5" />{formatDuration(parsed.duration)}</span>}
              {parsed.uploader && <span className="flex items-center gap-1"><User className="size-3.5" />{parsed.uploader}</span>}
            </div>
          </div>
        </div>

        {parsed.subtitles.length > 0 && <Card plain className="mt-4" innerClassName="p-4">
          <div className="flex items-center gap-2"><Captions className="size-4 text-brand" /><h3 className="text-sm font-medium text-primary">可用字幕</h3><Badge tone="accent">VTT / SRT</Badge></div>
          <div className="mt-3 space-y-2">{parsed.subtitles.map((subtitle) => { const key = `${subtitle.language}-${subtitle.is_auto}`; return <div key={key} className="flex flex-wrap items-center gap-3 rounded-lg bg-inset px-3 py-2"><span className="min-w-0 flex-1 text-xs text-secondary">{subtitle.name || subtitle.language}{subtitle.is_auto ? ' · 自动' : ' · 人工'}<span className="ml-1 text-muted">{subtitle.formats.join(' / ')}</span></span><Button size="sm" variant="ghost" loading={subtitleBusy === key} disabled={subtitleBusy !== null} onClick={() => void handleSubtitleDownload(subtitle)}>提取字幕</Button></div> })}</div>
        </Card>}

        <div className="mt-5"><div className="mb-3 flex items-center justify-between"><h3 className="text-sm font-semibold text-primary">选择下载格式</h3><span className="text-xs text-muted">共 {parsed.formats.length} 个档位</span></div><div className="grid gap-2 sm:grid-cols-2">{videoFormats.map((format) => <FormatRow key={format.id} format={format} selected={selectedFormat === format.id} onSelect={() => setSelectedFormat(format.id)} />)}</div>{audioFormats.length > 0 && <><h3 className="mt-5 mb-3 flex items-center gap-2 text-sm font-semibold text-primary"><Music className="size-4 text-brand" />仅音频</h3><div className="grid gap-2 sm:grid-cols-2">{audioFormats.map((format) => <FormatRow key={format.id} format={format} selected={selectedFormat === format.id} onSelect={() => setSelectedFormat(format.id)} />)}</div></>}</div>

        <div className="mt-5">
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button size="lg" className="flex-1" icon={<Download className="size-5" />} loading={creating === 'direct'} disabled={creating !== null || !selectedFormat || jobId !== null} onClick={() => void handleDirectDownload()}>
              {canPickSaveLocation() ? '下载并选择保存位置' : '立即下载'}
            </Button>
            <Button size="lg" variant="secondary" className="flex-1" icon={<ListPlus className="size-5" />} loading={creating === 'center'} disabled={creating !== null || !selectedFormat || jobId !== null} onClick={() => void handleStart('center')}>
              加入任务中心
            </Button>
          </div>
          <p className="mt-2 text-xs text-muted">
            {canPickSaveLocation()
              ? '点击后会先弹出系统对话框，由你决定保存在哪个文件夹；服务端下载完成后会自动写入该位置，不会再触发浏览器二次下载。'
              : '当前访问方式不支持选择保存位置，将保存到浏览器默认下载目录。用 127.0.0.1 或 localhost 访问即可启用。'}
          </p>
          <SaveStatus state={saveState} />
        </div>

        {job && <div className="mt-5"><div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold text-primary">当前任务</h3><span className="text-xs text-muted">{streamMode === 'polling' ? '轮询模式' : '实时更新'}</span></div><JobCard job={job} onChanged={() => setInitialJob(null)} /></div>}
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
      <div className="mt-3 flex items-center gap-2 rounded-lg border border-border bg-inset px-3 py-2 text-xs text-secondary">
        <Loader2 className="size-3.5 shrink-0 animate-spin text-brand" />
        已选定保存位置，正在服务端下载；完成后会自动写入所选文件夹。
      </div>
    )
  }

  if (state.phase === 'saving') {
    const percent = state.total && state.total > 0 ? Math.min(100, (state.written / state.total) * 100) : null
    return (
      <div className="mt-3 rounded-lg border border-border bg-inset px-3 py-2">
        <div className="flex items-center gap-2 text-xs text-secondary">
          <Loader2 className="size-3.5 shrink-0 animate-spin text-brand" />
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
      <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-accent/25 bg-accent/10 px-3 py-2 text-xs text-accent">
        <CheckCircle2 className="size-3.5 shrink-0" />
        {state.written > 0 ? `已保存到所选位置（${formatBytes(state.written)}）` : '已交给浏览器保存，请查看下载目录'}
      </div>
    )
  }

  return (
    <div className="mt-3 rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger">
      写入本地文件失败：{state.message}。可改用「加入任务中心」，在任务中心重新下载。
    </div>
  )
}

/** 按标题与扩展名拼一个建议文件名，用户可在对话框中修改。 */
function buildFileName(title: string, ext: string): string {
  return `${safeFileName(title)}.${ext.replace(/^\./, '')}`
}

function FormatRow({ format, selected, onSelect }: { format: FormatOption; selected: boolean; onSelect: () => void }) {
  return <button type="button" onClick={onSelect} aria-pressed={selected} className={cn('flex w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors', selected ? 'border-brand bg-brand/5' : 'border-border bg-surface hover:border-border-strong hover:bg-elevated')}><span className={cn('flex size-4 shrink-0 items-center justify-center rounded-full border-2', selected ? 'border-brand' : 'border-muted')}>{selected && <span className="size-2 rounded-full bg-brand" />}</span><span className="min-w-0 flex-1"><span className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium text-primary">{format.label}</span><span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] text-muted uppercase">{format.ext}</span></span><span className="mt-0.5 block text-xs text-secondary">{format.resolution ?? format.note ?? '—'}{format.note && format.resolution ? ` · ${format.note}` : ''}</span></span><span className="shrink-0 text-xs text-muted">{format.filesize ? formatBytes(format.filesize) : '未知'}</span></button>
}
