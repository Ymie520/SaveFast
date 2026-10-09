/**
 * 时间戳的展示、跳转与引用解析。
 *
 * 总结章节、字幕文本、问答引用三处都要「显示 mm:ss 并点回原视频」，
 * 因此口径必须唯一，集中在这里，避免三处各写一份后格式逐渐走样。
 *
 * 引用规整的规则与后端 `backend/qa.py` 的 `normalize_citations` 保持一致，
 * 链接规则与后端 `backend/timestamp_links.py` 保持一致。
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

/** 支持 URL 参数定位的平台域名：主域名本身或其子域名，避免 fakeyoutube.com 这类域名被误判 */
const YOUTUBE_ROOTS = ['youtube.com', 'youtu.be']
const BILIBILI_ROOTS = ['bilibili.com', 'b23.tv']

function hostMatches(host: string, roots: string[]): boolean {
  return roots.some((root) => host === root || host.endsWith(`.${root}`))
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
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null

  const host = parsed.hostname.toLowerCase()

  if (hostMatches(host, YOUTUBE_ROOTS)) {
    parsed.searchParams.set('t', `${target}s`)
    return parsed.toString()
  }
  if (hostMatches(host, BILIBILI_ROOTS)) {
    parsed.searchParams.set('t', `${target}`)
    return parsed.toString()
  }
  return null
}

/** 该地址所在平台是否支持按时间点跳转。界面据此决定显示链接还是带说明的纯文本 */
export function supportsTimestampJump(rawUrl: string): boolean {
  return buildTimestampUrl(rawUrl, 0) !== null
}

/** 不支持跳转的平台上，时间标签的悬浮说明 */
export const NO_JUMP_HINT = '该平台不支持按时间点跳转，请在播放器中手动定位'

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
 * 只有已经闭合的 `[mm:ss]` 才会被识别，流式输出到一半的 `[03:1` 保持为普通文字，
 * 等后续增量补全后才变成链接，不会出现「先是文字、再闪成链接」的半截引用。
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

// --------------------------------------------------------------------------
// 前端版引用规整
// --------------------------------------------------------------------------

/** 引用落在字幕之外时允许的最大偏差（秒），与后端 `CITATION_TOLERANCE_SECONDS` 一致 */
export const CITATION_TOLERANCE_SECONDS = 15

/** 字幕里的一段，只需要起止时间 */
export interface TimedSegment {
  start: number
  end: number
}

const TIME = String.raw`(\d{1,3}):(\d{2})(?::(\d{2}))?`
const SEPARATOR = String.raw`\s*(?:-|–|—|~|～|至|到|,|，|、|;|；)\s*`
const BRACKET_GROUP = String.raw`[\[【]\s*${TIME}(?:${SEPARATOR}${TIME})*\s*[\]】]`
const BARE_TIME = String.raw`(?<![\d:：\[【])(?<b1>\d{1,3}):(?<b2>\d{2})(?::(?<b3>\d{2}))?(?![\d:：\]】])`
const RANGE_SEPARATOR_RE = /-|–|—|~|～|至|到/
const REMOVED = '\u0000'

function toSeconds(first: string, second: string, third?: string): number | null {
  const a = Number(first)
  const b = Number(second)
  if (third === undefined) {
    return b >= 60 ? null : a * 60 + b
  }
  const c = Number(third)
  return b >= 60 || c >= 60 ? null : a * 3600 + b * 60 + c
}

/** 吸附到字幕段起点；偏差超过容差返回 null */
function resolveCitation(seconds: number, segments: TimedSegment[], tolerance: number): number | null {
  for (const segment of segments) {
    if (segment.start <= seconds && seconds <= segment.end) return segment.start
  }
  let nearest = segments[0]
  let best = Number.POSITIVE_INFINITY
  for (const segment of segments) {
    const distance = seconds < segment.start ? segment.start - seconds : seconds - segment.end
    if (distance < best) {
      best = distance
      nearest = segment
    }
  }
  return best > tolerance ? null : nearest.start
}

/**
 * 在前端对回答里的时间引用做一次与后端一致的规整。
 *
 * 用在「用户点停止 / 连接中断」时：此时没有后端返回的规整结果，
 * 半截回答里的引用必须先校验再存进对话历史，否则未校验的时间点会被渲染成可点击链接，
 * 还会作为历史回传给下一轮提问。
 */
export function normalizeCitations(text: string, segments: TimedSegment[]): string {
  if (!text || segments.length === 0) return text

  const pattern = new RegExp(`(?<group>${BRACKET_GROUP})|(?:${BARE_TIME})`, 'g')
  const timePattern = new RegExp(TIME, 'g')

  const replaced = text.replace(pattern, (...args) => {
    const groups = args[args.length - 1] as Record<string, string | undefined>
    const whole = args[0] as string

    if (groups.group === undefined) {
      const seconds = toSeconds(groups.b1 ?? '', groups.b2 ?? '', groups.b3)
      if (seconds === null) return whole
      const snapped = resolveCitation(seconds, segments, 0)
      return snapped === null ? whole : `[${formatStamp(snapped)}]`
    }

    const body = whole.slice(1, -1)
    const times = [...body.matchAll(timePattern)]
    const stamps: string[] = []
    let valid = 0
    for (const item of times) {
      const seconds = toSeconds(item[1], item[2], item[3])
      if (seconds === null) continue
      valid += 1
      const snapped = resolveCitation(seconds, segments, CITATION_TOLERANCE_SECONDS)
      if (snapped === null) continue
      const stamp = formatStamp(snapped)
      if (!stamps.includes(stamp)) stamps.push(stamp)
    }
    if (valid === 0) return whole
    if (stamps.length === 0) return REMOVED

    const gap = times.length === 2 ? body.slice((times[0].index ?? 0) + times[0][0].length, times[1].index ?? 0) : ''
    const joiner = times.length === 2 && RANGE_SEPARATOR_RE.test(gap) ? '-' : '、'
    return stamps.map((stamp) => `[${stamp}]`).join(joiner)
  })

  if (!replaced.includes(REMOVED)) return replaced

  return replaced
    .replace(/\*{2}[ \t]*\u0000[ \t]*\*{2}/g, REMOVED)
    .replace(/^[ \t]*\u0000(?:[ \t]*\u0000)*[ \t]*/gm, '')
    .replace(/[ \t]*\u0000(?:[ \t]*\u0000)*[ \t]*(?=$|[\n，。！？；：、,.!?;:）)】」』])/gm, '')
    .replace(/[ \t]*\u0000(?:[ \t]*\u0000)*[ \t]*/g, (m) => (/[ \t]/.test(m) ? ' ' : ''))
    .replace(/\u0000/g, '')
}
