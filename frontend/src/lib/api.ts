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
  AdminOverview,
  HealthResponse,
  JobCreateRequest,
  JobCreateResponse,
  JobDetail,
  JobSubtitle,
  MindmapResult,
  ParseResponse,
  QAMessage,
  QAStreamFrame,
  SubtitleResponse,
  SummaryCreateRequest,
  SummaryResult,
  AuthMessageResponse,
  BillingMeResponse,
  BillingStatusResponse,
  CheckoutResponse,
  CurrentUserResponse,
  LoginRequest,
  PlanInfo,
  RegisterRequest,
} from './types'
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
      credentials: 'include',
      headers: {
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...init?.headers,
      },
    })
  } catch {
    // fetch 本身失败：后端没起来、端口不通、被浏览器拦截
    throw new ApiError('无法连接到服务，请确认后端已启动（.venv\\Scripts\\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000）', 0)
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
    body: JSON.stringify({ url, request_key: `parse-${crypto.randomUUID()}` }),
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
    body: JSON.stringify({ ...payload, request_key: payload.request_key ?? `download-${crypto.randomUUID()}` }),
  })
}

/**
 * 创建 AI 总结任务。
 *
 * 返回体与下载任务一致，落到同一个任务中心里，用 kind 区分。
 */
export function createSummary(payload: SummaryCreateRequest): Promise<JobCreateResponse> {
  return request<JobCreateResponse>('/summaries', {
    method: 'POST',
    body: JSON.stringify({ ...payload, request_key: payload.request_key ?? `summary-${crypto.randomUUID()}` }),
  })
}

/** 读取总结结果。任务未完成或失败时后端返回 409，错误信息可直接展示。 */
export function getSummary(jobId: string, signal?: AbortSignal): Promise<SummaryResult> {
  return request<SummaryResult>(`/jobs/${jobId}/summary`, { signal })
}

/** 读取总结任务的完整字幕；字幕尚未落盘时由调用方结合任务状态重试。 */
export function getJobSubtitle(jobId: string, signal?: AbortSignal): Promise<JobSubtitle> {
  return request<JobSubtitle>(`/jobs/${jobId}/subtitle`, { signal })
}

/** 总结结果的 Markdown 导出地址。 */
export function summaryMarkdownUrl(jobId: string): string {
  return `${API_BASE}/jobs/${jobId}/summary/markdown`
}

/** 用一个新任务重跑失败的总结，返回新任务 ID。 */
export function retrySummary(jobId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/jobs/${jobId}/summary/retry`, { method: 'POST' })
}

// --------------------------------------------------------------------------
// AI 问答
// --------------------------------------------------------------------------

/** 提问时的流式回调。四个回调互斥，`onDone` 与 `onStopped` 只会有一个被调用。 */
export interface AskHandlers {
  onDelta?: (text: string) => void
  onDone?: (answer: string) => void
  onStopped?: () => void
  signal?: AbortSignal
}

/**
 * 围绕视频字幕提问，逐字返回回答。
 *
 * 为什么不用 `EventSource`：需要把多轮历史作为请求体 POST 过去，
 * 而 `EventSource` 只支持 GET。因此这里用 `fetch` 读 `ReadableStream`，
 * 手动按空行分帧解析 SSE——格式与后端 `_sse()` 输出的完全一致。
 *
 * 主动中止（用户点「停止」）会抛 `AbortError`，调用方需要区分它与真正的失败：
 * 中止不是错误，不该弹报错提示。
 */
export async function askQuestion(
  jobId: string,
  payload: { question: string; history: QAMessage[]; request_key?: string },
  handlers: AskHandlers = {},
): Promise<void> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}/jobs/${jobId}/qa`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...payload, request_key: payload.request_key ?? `qa-${crypto.randomUUID()}` }),
      signal: handlers.signal,
    })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new ApiError('无法连接到服务，请确认后端已启动（.venv\\Scripts\\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000）', 0)
  }

  if (!response.ok) {
    let detail: unknown = null
    try {
      detail = await response.json()
    } catch {
      // 响应体不是 JSON，走状态码兜底文案
    }
    throw new ApiError(extractErrorMessage(detail, response.status), response.status)
  }

  if (!response.body) {
    throw new ApiError('当前浏览器不支持流式读取回答，请更换浏览器后重试', 0)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const handleFrame = (frame: string) => {
    for (const line of frame.split('\n')) {
      if (!line.startsWith('data:')) continue
      let parsed: QAStreamFrame
      try {
        parsed = JSON.parse(line.slice(5).trim()) as QAStreamFrame
      } catch {
        continue
      }
      // 心跳或空帧，忽略
      if (parsed.error) {
        throw new ApiError(parsed.error, 0)
      }
      if (typeof parsed.delta === 'string' && parsed.delta) {
        handlers.onDelta?.(parsed.delta)
      }
      if (parsed.done) {
        handlers.onDone?.(parsed.answer ?? '')
      }
      if (parsed.stopped) {
        handlers.onStopped?.()
      }
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })

      // SSE 以空行分帧；跨 chunk 的半帧留在 buffer 里等下一次拼接
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const frame = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        handleFrame(frame)
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (buffer.trim()) {
      handleFrame(buffer)
    }
  } finally {
    // 提前退出（出错或中止）时主动释放连接，避免后端线程继续写没人读的流
    reader.cancel().catch(() => undefined)
  }
}

/** 读取已保存的问答记录，按时间正序。 */
export function getConversation(jobId: string, signal?: AbortSignal): Promise<QAMessage[]> {
  return request<QAMessage[]>(`/jobs/${jobId}/qa`, { signal })
}

/** 清空该任务的问答记录。 */
export function clearConversation(jobId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/jobs/${jobId}/qa`, { method: 'DELETE' })
}

// --------------------------------------------------------------------------
// 思维导图
// --------------------------------------------------------------------------

/** 读取已生成的导图；尚未生成时后端返回 404，这里归一成 null。 */
export async function getMindmap(jobId: string, signal?: AbortSignal): Promise<MindmapResult | null> {
  try {
    return await request<MindmapResult>(`/jobs/${jobId}/mindmap`, { signal })
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null
    }
    throw error
  }
}

/** 触发生成导图。幂等：已生成过时后端直接返回缓存。 */
export function createMindmap(jobId: string): Promise<MindmapResult> {
  return request<MindmapResult>(`/jobs/${jobId}/mindmap`, { method: 'POST' })
}


/** 注册账号并发送邮箱验证邮件。 */
export function register(payload: RegisterRequest): Promise<AuthMessageResponse> {
  return request<AuthMessageResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) })
}

/** 登录并接收 HttpOnly 会话 Cookie。 */
export function login(payload: LoginRequest): Promise<CurrentUserResponse> {
  return request<CurrentUserResponse>('/auth/login', { method: 'POST', body: JSON.stringify(payload) })
}

export function logout(): Promise<ActionResponse> {
  return request<ActionResponse>('/auth/logout', { method: 'POST' })
}

export function getCurrentUser(signal?: AbortSignal): Promise<CurrentUserResponse> {
  return request<CurrentUserResponse>('/auth/me', { signal })
}

export function verifyEmail(token: string): Promise<AuthMessageResponse> {
  return request<AuthMessageResponse>('/auth/verify-email', { method: 'POST', body: JSON.stringify({ token }) })
}

export function forgotPassword(email: string): Promise<AuthMessageResponse> {
  return request<AuthMessageResponse>('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) })
}

export function resetPassword(token: string, password: string, passwordConfirm: string): Promise<AuthMessageResponse> {
  return request<AuthMessageResponse>('/auth/reset-password', {
    method: 'POST',
    body: JSON.stringify({ token, password, password_confirm: passwordConfirm }),
  })
}

export function getPlans(signal?: AbortSignal): Promise<PlanInfo[]> {
  return request<PlanInfo[]>('/billing/plans', { signal })
}

export function getBillingMe(signal?: AbortSignal): Promise<BillingMeResponse> {
  return request<BillingMeResponse>('/billing/me', { signal })
}

export function createCheckout(plan: 'plus' | 'pro', checkoutAttemptId: string): Promise<CheckoutResponse> {
  return request<CheckoutResponse>('/billing/checkout', {
    method: 'POST',
    body: JSON.stringify({ plan, checkout_attempt_id: checkoutAttemptId }),
  })
}

export function getBillingStatus(purchaseId: string, signal?: AbortSignal): Promise<BillingStatusResponse> {
  return request<BillingStatusResponse>(`/billing/status/${encodeURIComponent(purchaseId)}`, { signal })
}

export function getBillingStatusBySession(sessionId: string, signal?: AbortSignal): Promise<BillingStatusResponse> {
  return request<BillingStatusResponse>(`/billing/status?session_id=${encodeURIComponent(sessionId)}`, { signal })
}

export function getAdminOverview(signal?: AbortSignal): Promise<AdminOverview> {
  return request<AdminOverview>('/admin/overview', { signal })
}

export function disableAdminUser(userId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/admin/users/${encodeURIComponent(userId)}/disable`, { method: 'POST' })
}

export function enableAdminUser(userId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/admin/users/${encodeURIComponent(userId)}/enable`, { method: 'POST' })
}

export function resetAdminUserPassword(userId: string): Promise<AuthMessageResponse> {
  return request<AuthMessageResponse>(`/admin/users/${encodeURIComponent(userId)}/reset-password`, { method: 'POST' })
}

export function deleteAdminUser(userId: string): Promise<ActionResponse> {
  return request<ActionResponse>(`/admin/users/${encodeURIComponent(userId)}`, { method: 'DELETE' })
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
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
