/**
 * 任务进度订阅 hook。
 *
 * 为什么不用单纯的 EventSource：见 `docs/开发文档.md` 第四部分第 10 条。
 * 经过 Vite dev server 的 http-proxy 时，SSE 事件流可能被缓冲，导致进度长时间不动。
 * 更麻烦的是 EventSource 在部分失败场景下 readyState 不会触发 onerror，
 * 前端会静默卡死，用户只看到进度条停住却没有任何提示。
 *
 * 因此实现三级兜底：
 *   1. 后端已设置 Cache-Control / X-Accel-Buffering 头，Vite 代理侧也移除缓冲头
 *   2. 连接后若在超时窗口内没收到任何事件，判定 SSE 不可用
 *   3. 降级为 1 秒间隔的轮询，并在 UI 上标注当前处于轮询模式
 */

import { useEffect, useRef, useState } from 'react'

import { eventsUrl, getJob } from './api'
import type { JobDetail, JobStatus } from './types'

/** 终态：不再变化，无需继续订阅 */
const TERMINAL_STATUSES: JobStatus[] = ['finished', 'error', 'cancelled']

function isTerminal(status: JobStatus): boolean {
  return TERMINAL_STATUSES.includes(status)
}

/** 传输方式，用于在 UI 上如实告知用户当前的数据来源 */
export type StreamMode = 'connecting' | 'sse' | 'polling'

interface UseJobStreamOptions {
  /** 首次推送时的初始状态，避免首帧空白 */
  initialJob?: JobDetail | null
  /** SSE 连接多久没收到任何事件就降级为轮询（毫秒） */
  sseTimeoutMs?: number
  /** 轮询间隔（毫秒） */
  pollIntervalMs?: number
  /** 是否启用订阅，false 时不建立连接 */
  enabled?: boolean
}

interface UseJobStreamResult {
  job: JobDetail | null
  mode: StreamMode
  /** 订阅过程中发生的非致命错误，如轮询失败 */
  error: string | null
}

/**
 * 订阅单个任务的状态变化。
 *
 * 任务进入终态后自动断开连接，不会持续占用资源。
 */
export function useJobStream(
  jobId: string | null,
  options: UseJobStreamOptions = {},
): UseJobStreamResult {
  const { initialJob = null, sseTimeoutMs = 6000, pollIntervalMs = 1000, enabled = true } = options

  const [job, setJob] = useState<JobDetail | null>(initialJob)
  const [mode, setMode] = useState<StreamMode>('connecting')
  const [error, setError] = useState<string | null>(null)

  // 用 ref 保存最新任务状态，供轮询回调判断是否需要停止
  const jobRef = useRef<JobDetail | null>(initialJob)

  useEffect(() => {
    jobRef.current = initialJob?.id === jobId ? initialJob : null
    setJob(jobRef.current)
    setError(null)
  }, [initialJob, jobId])

  useEffect(() => {
    if (!jobId || !enabled) {
      return
    }

    // 已经处于终态的任务没有订阅的意义
    if (jobRef.current && isTerminal(jobRef.current.status) && jobRef.current.id === jobId) {
      setMode('sse')
      return
    }

    let disposed = false
    let source: EventSource | null = null
    let pollTimer: ReturnType<typeof setInterval> | null = null
    let timeoutTimer: ReturnType<typeof setTimeout> | null = null

    const cleanup = () => {
      if (source) {
        source.close()
        source = null
      }
      if (pollTimer !== null) {
        clearInterval(pollTimer)
        pollTimer = null
      }
      if (timeoutTimer !== null) {
        clearTimeout(timeoutTimer)
        timeoutTimer = null
      }
    }

    /** 应用一次新状态；返回 true 表示已进入终态 */
    const apply = (next: JobDetail): boolean => {
      jobRef.current = next
      setJob(next)
      setError(null)
      return isTerminal(next.status)
    }

    /** 降级为轮询 */
    const startPolling = () => {
      if (disposed || pollTimer !== null) {
        return
      }
      setMode('polling')

      const tick = async () => {
        if (disposed) {
          return
        }
        try {
          const latest = await getJob(jobId)
          if (disposed) return
          const done = apply(latest)
          if (done) {
            cleanup()
          }
        } catch (err) {
          if (!disposed) {
            setError(err instanceof Error ? err.message : '获取任务进度失败')
          }
        }
      }

      // 立即拉一次，补齐降级前的空窗
      void tick()
      pollTimer = setInterval(() => void tick(), pollIntervalMs)
    }

    try {
      source = new EventSource(eventsUrl(jobId))
    } catch {
      startPolling()
      return cleanup
    }

    // 连接超时检测：EventSource 失败时 readyState 可能不触发 onerror，
    // 必须靠超时兜底，否则进度条会静默停住。
    timeoutTimer = setTimeout(() => {
      if (disposed) {
        return
      }
      if (jobRef.current && isTerminal(jobRef.current.status)) {
        return
      }
      // 连接建立了但一直没消息，或压根没连上，都降级
      source?.close()
      source = null
      startPolling()
    }, sseTimeoutMs)

    source.onopen = () => {
      if (disposed) {
        return
      }
      setMode('sse')
      if (timeoutTimer !== null) {
        clearTimeout(timeoutTimer)
        timeoutTimer = null
      }
    }

    source.onmessage = (event: MessageEvent<string>) => {
      if (disposed) {
        return
      }

      // 收到任何数据说明 SSE 通畅，撤销超时兜底
      if (timeoutTimer !== null) {
        clearTimeout(timeoutTimer)
        timeoutTimer = null
      }
      if (mode !== 'sse') {
        setMode('sse')
      }

      try {
        const next = JSON.parse(event.data) as JobDetail
        if (apply(next)) {
          cleanup()
        }
      } catch {
        // 心跳注释行或格式异常，忽略即可
      }
    }

    source.onerror = () => {
      if (disposed) {
        return
      }
      // EventSource 会自动重连，但服务端已关闭（任务终态）时不会恢复。
      // 先探测一次真实状态，再决定是降级轮询还是直接结束。
      void (async () => {
        try {
          const latest = await getJob(jobId)
          if (disposed) {
            return
          }
          if (apply(latest)) {
            cleanup()
            return
          }
        } catch {
          // 探测失败，走轮询兜底
        }
        if (!disposed && jobRef.current && isTerminal(jobRef.current.status)) {
          cleanup()
          return
        }
        source?.close()
        source = null
        startPolling()
      })()
    }

    return () => {
      disposed = true
      cleanup()
    }
    // mode 不放进依赖，否则 setMode 会触发重连
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, enabled, sseTimeoutMs, pollIntervalMs])

  return { job, mode, error }
}

/** 状态对应的中文文案与徽章配色 */
export const STATUS_LABELS: Record<JobStatus, string> = {
  queued: '排队中',
  downloading: '下载中',
  postprocessing: '处理中',
  finished: '已完成',
  error: '失败',
  cancelled: '已取消',
  fetching_subtitle: '获取字幕中',
  summarizing: 'AI 总结中',
}

/** 状态徽章的 Tailwind 类。低饱和底色 + 高亮文字。 */
export const STATUS_STYLES: Record<JobStatus, string> = {
  queued: 'bg-elevated text-secondary',
  downloading: 'bg-brand/15 text-brand-light',
  postprocessing: 'bg-accent/15 text-accent',
  finished: 'bg-accent/15 text-accent',
  error: 'bg-danger/15 text-danger',
  cancelled: 'bg-elevated text-muted',
  fetching_subtitle: 'bg-brand/15 text-brand-light',
  summarizing: 'bg-brand/15 text-brand-light',
}

/** 判断任务是否可取消 */
export function isCancellable(status: JobStatus): boolean {
  return (
    status === 'queued' ||
    status === 'downloading' ||
    status === 'postprocessing' ||
    status === 'fetching_subtitle' ||
    status === 'summarizing'
  )
}
