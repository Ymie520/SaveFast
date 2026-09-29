/**
 * API 客户端。
 *
 * 统一处理三件事：
 *   1. JSON 序列化与反序列化
 *   2. 把后端的 {"detail": "中文提示"} 归一成 ApiError，前端只需展示 message
 *   3. 网络异常转成可读文案，避免暴露 "Failed to fetch" 这类英文报错
 */

import type {
  ActionResponse,
  HealthResponse,
  JobCreateRequest,
  JobCreateResponse,
  JobDetail,
  ParseResponse,
  SubtitleResponse,
} from './types'

/** 与后端约定的 API 前缀。开发期由 Vite 代理转发，生产期由 FastAPI 同源托管。 */
const API_BASE = '/api'

/** 带可读信息的 API 错误。message 可直接展示给用户。 */
export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** 解析响应体中的错误信息。FastAPI 的校验错误是数组，需要单独处理。 */
function extractErrorMessage(payload: unknown, status: number): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail

    if (typeof detail === 'string') {
      return detail
    }

    // FastAPI 的 422 校验错误：detail 是 [{loc, msg, type}, ...]
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown }
      if (typeof first?.msg === 'string') {
        return first.msg
      }
    }
  }

  const fallback: Record<number, string> = {
    400: '请求参数有误，请检查后重试',
    404: '请求的资源不存在',
    409: '当前状态不允许该操作',
    410: '文件已被清理，请重新下载',
    422: '该视频暂不支持下载',
    500: '服务端出错了，请稍后重试',
    502: '网络连接失败，请检查网络或代理设置',
    504: '请求超时，请稍后重试',
  }
  return fallback[status] ?? `请求失败（HTTP ${status}）`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...init?.headers,
      },
    })
  } catch {
    // fetch 本身失败：后端没起来、端口不通、被浏览器拦截
    throw new ApiError('无法连接到服务，请确认后端已启动（scripts/dev.ps1）', 0)
  }

  if (!response.ok) {
    let payload: unknown = null
    try {
      payload = await response.json()
    } catch {
      // 响应体不是 JSON（如代理返回的 HTML 错误页），忽略
    }
    throw new ApiError(extractErrorMessage(payload, response.status), response.status)
  }

  // 204 或空响应体
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

/** 解析视频链接，返回元数据与清晰度档位。 */
export function parseUrl(url: string, signal?: AbortSignal): Promise<ParseResponse> {
  return request<ParseResponse>('/parse', {
    method: 'POST',
    body: JSON.stringify({ url }),
    signal,
  }).then((result) => ({
    ...result,
    // 兼容后端热更新前已经启动的旧进程：旧响应没有 subtitles 字段。
    // 统一归一化后，下载器页面不会因字段缺失而整页崩溃。
    formats: Array.isArray(result.formats) ? result.formats : [],
    subtitles: Array.isArray(result.subtitles) ? result.subtitles : [],
  }))
}

export function extractSubtitle(payload: {
  url: string
  language: string
  is_auto: boolean
  format: 'vtt' | 'srt'
}): Promise<SubtitleResponse> {
  return request<SubtitleResponse>('/subtitles', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

/** 创建下载任务，立即返回 job_id。 */
export function createJob(payload: JobCreateRequest): Promise<JobCreateResponse> {
  return request<JobCreateResponse>('/jobs', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

/** 任务列表，按创建时间倒序。 */
export function listJobs(signal?: AbortSignal): Promise<JobDetail[]> {
  return request<JobDetail[]>('/jobs', { signal })
}

/** 单个任务详情。 */
export function getJob(jobId: string, signal?: AbortSignal): Promise<JobDetail> {
  return request<JobDetail>(`/jobs/${jobId}`, { signal })
}

/** 取消进行中的任务。 */
export function cancelJob(jobId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/jobs/${jobId}/cancel`, { method: 'POST' })
}

/** 删除任务记录与磁盘产物。 */
export function deleteJob(jobId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/jobs/${jobId}`, { method: 'DELETE' })
}

/** 健康检查，用于页面顶部的环境警告条。 */
export function health(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>('/health', { signal })
}

/**
 * 构造文件直链。
 *
 * disposition 传 attachment 会触发浏览器另存；传 inline 则在页面内播放。
 * 生产期由 FastAPI 同源提供，所以直接用相对路径即可。
 */
export function fileUrl(jobId: string, disposition: 'attachment' | 'inline' = 'attachment'): string {
  return `${API_BASE}/jobs/${jobId}/file?disposition=${disposition}`
}

/** 构造 SSE 事件流地址。 */
export function eventsUrl(jobId: string): string {
  return `${API_BASE}/jobs/${jobId}/events`
}
