/**
 * VidGrab 类型定义。
 *
 * 与 backend/models.py 的 Pydantic 模型一一对应，
 * 改动 API 契约时两边要同步。
 */

/** 任务状态机：queued → downloading → postprocessing → finished，任意进行中状态都可能转 error/cancelled */
export type JobStatus = 'queued' | 'downloading' | 'postprocessing' | 'finished' | 'error' | 'cancelled'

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

/** 任务的完整状态，用于列表与详情 */
export interface JobDetail {
  id: string
  url: string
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
}
