/**
 * 时间戳的展示、跳转与引用解析。
 *
 * 总结章节、字幕文本、问答引用三处都要「显示 mm:ss 并点回原视频」，
 * 因此口径必须唯一，集中在这里，避免三处各写一份后格式逐渐走样。
 */

/** 秒数转 mm:ss / hh:mm:ss，与后端 `render_markdown` 的口径保持一致 */
export function formatStamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = total % 60
  const pad = (n: number) => n.toString().padStart(2, '0')
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(secs)}` : `${pad(minutes)}:${pad(secs)}`
}

/**
 * 构造可跳转到指定秒数的链接。
 *
 * YouTube 与 B站 都支持 URL 参数定位，但参数名与拼接方式不同：
 *   - YouTube 用 `t=<秒数>s`，且已有 query 时要用 & 连接
 *   - B站 用 `t=<秒数>`
 * 其它平台一律返回 null，界面上只展示时间文本，不显示可点击的样式。
 */
export function buildTimestampUrl(rawUrl: string, seconds: number): string | null {
  const target = Math.max(0, Math.floor(seconds))
  let parsed: URL
  try {
    parsed = new URL(rawUrl)
  } catch {
    return null
  }

  const host = parsed.hostname.replace(/^www\./, '').toLowerCase()

  if (host.endsWith('youtube.com') || host === 'youtu.be') {
    parsed.searchParams.set('t', `${target}s`)
    return parsed.toString()
  }
  if (host.endsWith('bilibili.com') || host === 'b23.tv') {
    parsed.searchParams.set('t', `${target}`)
    return parsed.toString()
  }
  return null
}

/** 一小段文本，要么是普通文字，要么是指向某个时间点的引用 */
export interface TextPiece {
  text: string
  /** 引用对应的秒数；普通文字为 null */
  seconds: number | null
}

/** 匹配回答里的时间引用，与后端 `qa.normalize_citations` 输出的格式一致 */
const CITATION_RE = /\[(\d{1,3}):(\d{2})(?::(\d{2}))?\]/g

/**
 * 把回答切分成「普通文字」与「时间引用」两类片段，供界面把引用渲染成可点击链接。
 *
 * 后端已经过滤掉越界引用并把区间内的引用吸附到真实段落起点，所以这里只需解析，
 * 不需要再判断合法性；万一格式异常，整段就退化成普通文字，不会丢内容。
 */
export function splitCitations(text: string): TextPiece[] {
  const pieces: TextPiece[] = []
  let cursor = 0

  for (const match of text.matchAll(CITATION_RE)) {
    const index = match.index ?? 0
    if (index > cursor) {
      pieces.push({ text: text.slice(cursor, index), seconds: null })
    }

    const [first, second, third] = [match[1], match[2], match[3]]
    const seconds = third
      ? Number(first) * 3600 + Number(second) * 60 + Number(third)
      : Number(first) * 60 + Number(second)
    pieces.push({ text: match[0], seconds })

    cursor = index + match[0].length
  }

  if (cursor < text.length) {
    pieces.push({ text: text.slice(cursor), seconds: null })
  }
  return pieces
}
