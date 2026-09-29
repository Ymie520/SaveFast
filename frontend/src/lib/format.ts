/**
 * 展示用格式化工具。
 *
 * 所有函数都对 null/undefined/NaN 做兜底，返回 "—" 而不是 "NaN" 或 "undefined"。
 * 后端在 total_bytes 未知时会传 null（见 `docs/开发文档.md` 第四部分第 9 条），这里必须处理。
 */

const DASH = '—'

/** 字节数转人类可读体积，如 125829120 → "120.0 MB" */
export function formatBytes(bytes: number | null | undefined, fractionDigits = 1): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) {
    return DASH
  }
  if (bytes === 0) {
    return '0 B'
  }

  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  const value = bytes / 1024 ** exponent

  // 字节级别不显示小数
  return `${value.toFixed(exponent === 0 ? 0 : fractionDigits)} ${units[exponent]}`
}

/** 下载速度，如 3145728 → "3.0 MB/s" */
export function formatSpeed(bytesPerSecond: number | null | undefined): string {
  if (bytesPerSecond === null || bytesPerSecond === undefined || !Number.isFinite(bytesPerSecond) || bytesPerSecond <= 0) {
    return DASH
  }
  return `${formatBytes(bytesPerSecond)}/s`
}

/** 时长，秒 → "12:34" 或 "1:02:03" */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return DASH
  }

  const total = Math.floor(seconds)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = total % 60

  const pad = (n: number) => n.toString().padStart(2, '0')

  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(secs)}` : `${minutes}:${pad(secs)}`
}

/** 剩余时间，如 23 → "约 23 秒"，3670 → "约 1 小时 1 分钟" */
export function formatEta(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return DASH
  }

  const total = Math.floor(seconds)
  if (total < 60) {
    return `约 ${total} 秒`
  }

  const minutes = Math.floor(total / 60)
  if (minutes < 60) {
    return `约 ${minutes} 分钟`
  }

  const hours = Math.floor(minutes / 60)
  const remainMinutes = minutes % 60
  return remainMinutes > 0 ? `约 ${hours} 小时 ${remainMinutes} 分钟` : `约 ${hours} 小时`
}

/** 相对时间，如 "刚刚"、"5 分钟前"、"昨天 14:30"、"09-27 14:30" */
export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) {
    return DASH
  }

  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return DASH
  }

  const diffMs = Date.now() - date.getTime()
  const diffSeconds = Math.floor(diffMs / 1000)

  if (diffSeconds < 0) {
    // 服务端与客户端时钟有偏差时可能出现，直接显示时间
    return formatClock(date)
  }
  if (diffSeconds < 60) {
    return '刚刚'
  }
  if (diffSeconds < 3600) {
    return `${Math.floor(diffSeconds / 60)} 分钟前`
  }
  if (diffSeconds < 86400) {
    return `${Math.floor(diffSeconds / 3600)} 小时前`
  }
  if (diffSeconds < 172800) {
    return `昨天 ${formatClock(date)}`
  }
  if (diffSeconds < 604800) {
    return `${Math.floor(diffSeconds / 86400)} 天前`
  }

  return `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${formatClock(date)}`
}

function pad2(value: number): string {
  return value.toString().padStart(2, '0')
}

function formatClock(date: Date): string {
  return `${pad2(date.getHours())}:${pad2(date.getMinutes())}`
}

/** 数字加千分位，如 100000 → "100,000" */
export function formatNumber(value: number): string {
  return value.toLocaleString('zh-CN')
}

/** 从链接中提取站点名，用于解析失败时给用户更明确的提示 */
export function extractHostname(url: string): string | null {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}
