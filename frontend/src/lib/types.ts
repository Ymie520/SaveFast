/**
 * SaveFast 类型定义。
 *
 * 与 backend/models.py 的 Pydantic 模型一一对应，
 * 改动 API 契约时两边要同步。
 */

export interface RegisterRequest {
  username: string
  email: string
  password: string
  password_confirm: string
}

export interface LoginRequest {
  identifier: string
  password: string
}
export interface PublicUser {
  id: string
  username: string
  email: string
  role: 'user' | 'admin'
  email_verified: boolean
  created_at: string
}


export interface CurrentUserResponse {
  user: PublicUser
}

export interface AuthMessageResponse {
  message: string
}

export interface PlanInfo {
  id: 'plus' | 'pro'
  name: string
  amount: number
  currency: string
  membership_days: number
  daily_limits: Record<'parse' | 'download' | 'summary' | 'mindmap' | 'qa', number>
  available: boolean
}

export interface UsageItem {
  used: number
  reserved: number
  limit: number
  remaining: number
}

export interface EntitlementResponse {
  plan: 'free' | 'plus' | 'pro'
  starts_at: string
  expires_at: string | null
  usage_date: string
  usage: Record<'parse' | 'download' | 'summary' | 'mindmap' | 'qa', UsageItem>
}

export interface PublicPurchase {
  plan: 'plus' | 'pro'
  status: 'success' | 'failed' | 'refunded'
  created_at: string
  paid_at: string | null
  refund_status: 'none' | 'partial' | 'full'
}

export interface BillingMeResponse {
  entitlement: EntitlementResponse
  purchases: PublicPurchase[]
}

export interface AdminSession {
  id: string
  username: string
  email: string
  role: 'user' | 'admin'
  email_verified: boolean
  last_login_at: string | null
  active_session_count: number
  latest_session_at: string | null
}

export interface AdminUser {
  id: string
  username: string
  email: string
  role: 'user' | 'admin'
  email_verified: boolean
  disabled_at: string | null
  password_reset_required: boolean
  created_at: string
  last_login_at: string | null
  entitlement: EntitlementResponse
  purchases: Array<Record<string, unknown>>
}

export interface AdminOverview {
  users: AdminUser[]
  active_sessions: AdminSession[]
}

export interface CheckoutResponse {
  checkout_url: string
  purchase_id: string
}

export interface BillingStatusResponse {
  purchase_id: string | null
  status: string
  entitlement: EntitlementResponse | null
}


export type JobStatus =
  | 'queued'
  | 'downloading'
  | 'postprocessing'
  | 'finished'
  | 'error'
  | 'cancelled'
  /** 总结任务专用：正在取字幕 */
  | 'fetching_subtitle'
  /** 总结任务专用：正在调用模型 */
  | 'summarizing'

/** 任务类型：下载与总结共用同一套任务引擎 */
export type JobKind = 'download' | 'summary'

/** 下载交付模式：direct 立即引导浏览器拉取，center 留在任务中心 */
export type JobMode = 'direct' | 'center'

/** 格式类别：video 为音视频（含需合并），audio 为纯音频 */
export type FormatKind = 'video' | 'audio'

/** 归并后的一个清晰度档位（不是 yt-dlp 的原始 format） */
export interface FormatOption {
  id: string
  label: string
  ext: string
  resolution: string | null
  height: number | null
  filesize: number | null
  has_video: boolean
  has_audio: boolean
  kind: FormatKind
  note: string
}

export interface SubtitleOption {
  language: string
  name: string | null
  is_auto: boolean
  formats: string[]
}

/** POST /api/parse 的响应 */
export interface ParseResponse {
  url: string
  title: string
  thumbnail: string | null
  duration: number | null
  uploader: string | null
  platform: string
  webpage_url: string | null
  formats: FormatOption[]
  subtitles: SubtitleOption[]
}

export interface SubtitleResponse {
  url: string
  title: string
  language: string
  is_auto: boolean
  format: string
  content: string
}

// --------------------------------------------------------------------------
// AI 视频总结
// --------------------------------------------------------------------------

/** 创建总结任务的请求。解析阶段已知的元数据一并带上，避免后台重复解析平台。 */
export interface SummaryCreateRequest {
  url: string
  /** 字幕语言，为空时后端按「人工优先、自动兜底」自动选择 */
  language?: string | null
  is_auto?: boolean
  title?: string | null
  thumbnail?: string | null
  platform?: string | null
  duration?: number | null
  uploader?: string | null
  request_key?: string | null
  webpage_url?: string | null
}

/** 总结里的一章。时间是后端依据字幕时间表算出来的，不是模型编的。 */
export interface SummaryChapter {
  title: string
  /** 起始秒数 */
  start: number
  /** 结束秒数 */
  end: number
  points: string[]
}

/** 字幕对照用的语义段 */
export interface SummarySegment {
  start: number
  end: number
  text: string
}

/** 总结任务的完整字幕，与模型截断或压缩后的摘要片段独立。 */
export interface JobSubtitle {
  segments: SummarySegment[]
  language: string
  is_auto: boolean
}

/** GET /api/jobs/{id}/summary 的响应 */
export interface SummaryResult {
  /** 一句话结论 */
  tldr: string
  /** 结构化摘要正文（Markdown） */
  overview: string
  tags: string[]
  chapters: SummaryChapter[]
  segments: SummarySegment[]
  subtitle_language: string
  subtitle_is_auto: boolean
  model: string
  /** 字幕超出预算被截断时为真，界面必须如实提示 */
  truncated: boolean
  /** 结构化解析失败时的原始模型输出，用于兜底展示 */
  raw_output: string | null
}

// --------------------------------------------------------------------------
// AI 问答
// --------------------------------------------------------------------------

/** 一轮问答消息。role 只可能是 user / assistant，system 提示由服务端拼装 */
export interface QAMessage {
  role: 'user' | 'assistant'
  content: string
}

/** 问答流式响应的一帧。四种形态互斥，前端按收到的键分支处理 */
export interface QAStreamFrame {
  /** 增量文本，边生成边追加到屏幕上 */
  delta?: string
  /** 生成结束，answer 是已规整过时间引用的最终全文 */
  done?: boolean
  answer?: string
  /** 用户主动中止 */
  stopped?: boolean
  /** 失败原因，可直接展示 */
  error?: string
}

// --------------------------------------------------------------------------
// 思维导图
// --------------------------------------------------------------------------

/** 导图节点。层级由模型给出，深度与宽度由服务端裁剪 */
export interface MindmapNode {
  title: string
  detail: string
  children: MindmapNode[]
}

/** GET / POST /api/jobs/{id}/mindmap 的响应 */
export interface MindmapResult {
  root: MindmapNode
  model: string
  generated_at: string | null
  subtitle_language: string
}

/** 任务的完整状态，用于列表与详情 */
export interface JobDetail {
  id: string
  url: string
  /** 任务类型，前端据此区分展示与跳转 */
  kind: JobKind
  title: string
  thumbnail: string | null
  platform: string | null
  format_id: string | null
  format_label: string | null
  mode: JobMode

  status: JobStatus
  /** 百分比 0-100；total_bytes 未知时为 null，前端应显示不确定进度条 */
  progress: number | null
  downloaded_bytes: number
  total_bytes: number | null
  /** 字节/秒 */
  speed: number | null
  /** 预计剩余秒数 */
  eta: number | null
  elapsed: number | null

  filename: string | null
  filesize: number | null
  error: string | null

  /** 合并下载时为第几路流（1=视频流，2=音频流），避免进度条「重置」引起误解 */
  stream_index: number
  phase: string | null

  /** 总结任务的细阶段文案（如「正在获取字幕」）。下载任务为 null。 */
  stage: string | null

  /** 总结流式生成中的模型原文预览，任务完成后置空 */
  summary_preview: string | null

  /** 要内嵌进视频的字幕语言码；为空表示这个任务不内嵌字幕 */
  subtitle_language: string | null
  /** 该字幕轨道是否为平台自动生成 */
  subtitle_is_auto: boolean
  /** 产物里是否真的带上了字幕轨（后端用 ffprobe 探测得出，失败时任务依旧成功） */
  subtitle_embedded: boolean

  created_at: string
  updated_at: string
}

/** POST /api/jobs 的响应 */
export interface JobCreateResponse {
  job_id: string
}

/** GET /api/health 的响应 */
export interface HealthResponse {
  status: string
  version: string
  ffmpeg: {
    ffmpeg: string | null
    ffprobe: string | null
    source: string
    available: boolean
    error: string | null
  }
  available: boolean
}

export interface ActionResponse {
  ok: boolean
  message?: string | null
}

/**
 * 创建任务的请求体。
 * title/thumbnail/platform/format_label 是解析阶段已知的元数据，
 * 带上可让任务中心立刻显示标题，不必等下载完成后回填。
 */
export interface JobCreateRequest {
  url: string
  format_id: string | null
  mode: JobMode
  title?: string | null
  thumbnail?: string | null
  platform?: string | null
  format_label?: string | null
  /** 要把哪一条字幕轨内嵌进视频；为空表示不内嵌 */
  subtitle_language?: string | null
  subtitle_is_auto?: boolean
  request_key?: string | null
}
