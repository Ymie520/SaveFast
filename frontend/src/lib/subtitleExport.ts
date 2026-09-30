import type { JobSubtitle } from './types'
import { safeFileName } from './saveFile'

export type SubtitleExportFormat = 'srt' | 'vtt' | 'txt'

/** 毫秒精度格式化，避免小时以上视频的时间码溢出。 */
function timeCode(seconds: number, separator: string): string {
  const ms = Math.max(0, Math.round(seconds * 1000))
  const hours = Math.floor(ms / 3600000)
  const minutes = Math.floor(ms / 60000) % 60
  const secs = Math.floor(ms / 1000) % 60
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}${separator}${String(ms % 1000).padStart(3, '0')}`
}

export function serializeSubtitle(subtitle: JobSubtitle, format: SubtitleExportFormat): string {
  if (format === 'txt') {
    return subtitle.segments.map((segment) => segment.text).join('\n\n') + '\n'
  }
  const cues = subtitle.segments.map((segment, index) => {
    const range = `${timeCode(segment.start, format === 'srt' ? ',' : '.')} --> ${timeCode(segment.end, format === 'srt' ? ',' : '.')}`
    return [format === 'srt' ? String(index + 1) : null, range, segment.text].filter(Boolean).join('\n')
  })
  return `${format === 'vtt' ? 'WEBVTT\n\n' : ''}${cues.join('\n\n')}\n`
}

/** 所有格式均在浏览器里由完整字幕转换，不再请求一次平台字幕。 */
export function downloadSubtitle(subtitle: JobSubtitle, format: SubtitleExportFormat, title: string): void {
  const blob = new Blob(['\uFEFF', serializeSubtitle(subtitle, format)], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${safeFileName(title)}.${safeFileName(subtitle.language)}.${format}`
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
