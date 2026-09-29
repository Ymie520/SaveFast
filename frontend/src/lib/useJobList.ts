/**
 * 任务列表 hook：拉取列表 + 为进行中的任务建立 SSE 订阅。
 *
 * 设计考虑：
 *   - 列表本身通过 GET /api/jobs 拉取，进行中的任务再各自订阅 SSE 获取实时进度。
 *     并发数默认是 2（见 backend/config.py），所以同时最多只有 2 个 EventSource，
 *     不会给浏览器和后端造成压力。
 *   - 任务进入终态后立即关闭对应连接，避免连接泄漏。
 *   - 另有一个低频轮询作为兜底：SSE 全挂掉时列表仍能刷新（见 `docs/开发文档.md` 第四部分第 10 条）。
 */

import { useCallback, useEffect, useRef, useState } from 'react'

import { eventsUrl, listJobs } from './api'
import type { JobDetail, JobStatus } from './types'

const TERMINAL: JobStatus[] = ['finished', 'error', 'cancelled']

function isActive(status: JobStatus): boolean {
  return !TERMINAL.includes(status)
}

/** 兜底轮询间隔。只在存在进行中任务时启用。 */
const FALLBACK_POLL_MS = 3000

interface UseJobListResult {
  jobs: JobDetail[]
  loading: boolean
  error: string | null
  /** 手动刷新 */
  refresh: () => Promise<void>
}

export function useJobList(): UseJobListResult {
  const [jobs, setJobs] = useState<JobDetail[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // 每个进行中任务对应一个 EventSource
  const sources = useRef(new Map<string, EventSource>())
  const mounted = useRef(true)

  const applyUpdate = useCallback((updated: JobDetail) => {
    setJobs((prev) => {
      const index = prev.findIndex((j) => j.id === updated.id)
      if (index === -1) {
        return [updated, ...prev]
      }
      const next = [...prev]
      next[index] = updated
      return next
    })
  }, [])

  const closeSource = useCallback((jobId: string) => {
    const source = sources.current.get(jobId)
    if (source) {
      source.close()
      sources.current.delete(jobId)
    }
  }, [])

  const openSource = useCallback(
    (jobId: string) => {
      if (sources.current.has(jobId)) {
        return
      }

      let source: EventSource
      try {
        source = new EventSource(eventsUrl(jobId))
      } catch {
        return
      }
      sources.current.set(jobId, source)

      source.onmessage = (event: MessageEvent<string>) => {
        if (!mounted.current) {
          return
        }
        try {
          const updated = JSON.parse(event.data) as JobDetail
          applyUpdate(updated)
          if (!isActive(updated.status)) {
            // 终态：服务端推完最后一帧就会关闭流，这里主动清理
            source.close()
            sources.current.delete(jobId)
          }
        } catch {
          // 心跳或异常帧，忽略
        }
      }

      source.onerror = () => {
        // EventSource 会自动重连。若任务已结束，服务端会返回 404，
        // 此时重连没有意义，直接关掉，由兜底轮询负责最终状态。
        if (source.readyState === EventSource.CLOSED) {
          sources.current.delete(jobId)
        }
      }
    },
    [applyUpdate],
  )

  const refresh = useCallback(async () => {
    try {
      const list = await listJobs()
      if (!mounted.current) {
        return
      }
      setJobs(list)
      setError(null)

      // 为进行中的任务建立订阅，为已结束的关闭订阅
      const activeIds = new Set<string>()
      for (const job of list) {
        if (isActive(job.status)) {
          activeIds.add(job.id)
          openSource(job.id)
        }
      }
      for (const jobId of Array.from(sources.current.keys())) {
        if (!activeIds.has(jobId)) {
          closeSource(jobId)
        }
      }
    } catch (err) {
      if (mounted.current) {
        setError(err instanceof Error ? err.message : '获取任务列表失败')
      }
    } finally {
      if (mounted.current) {
        setLoading(false)
      }
    }
  }, [closeSource, openSource])

  // 首次加载
  useEffect(() => {
    mounted.current = true
    void refresh()

    return () => {
      mounted.current = false
      sources.current.forEach((source) => source.close())
      sources.current.clear()
    }
  }, [refresh])

  // 兜底轮询：存在进行中任务时定时刷新列表，防止 SSE 静默失效
  useEffect(() => {
    const hasActive = jobs.some((job) => isActive(job.status))
    if (!hasActive) {
      return
    }

    const timer = setInterval(() => void refresh(), FALLBACK_POLL_MS)
    return () => clearInterval(timer)
  }, [jobs, refresh])

  return { jobs, loading, error, refresh }
}
