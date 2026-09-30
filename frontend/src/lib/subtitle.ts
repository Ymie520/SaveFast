/**
 * 字幕轨道的展示名与排序规则。
 *
 * 解析结果页（内嵌字幕选择、AI 解读的轨道选择）与任务卡（显示已内嵌哪条字幕）
 * 共用这一份规则，避免两处逐渐走样。
 */

/** 只要求调用方给出这三个字段，SubtitleOption 与 JobDetail 都能满足 */
export interface SubtitleLike {
  language: string
  name?: string | null
  is_auto: boolean
}

/**
 * 常见字幕语言的展示名，按主语言代码索引。
 *
 * 平台返回的是 `zh-Hans`、`de-DE`、`es-419` 这类代码：直接展示对用户不友好，
 * 而 yt-dlp 给的 name 常常是英文（German (Germany)）。因此查表时先精确匹配、
 * 再退回主语言代码（`de-DE` → `de`），最后才用 name 或原始代码兜底。
 *
 * 中文各变体必须逐个列全：它们的主语言是 `zh`，走主语言回退只会得到「中文」，
 * 会丢掉简体/繁体这一关键区别。
 */
const LANGUAGE_LABELS: Record<string, string> = {
  zh: '中文',
  'zh-CN': '中文（简体）',
  'zh-SG': '中文（简体）',
  'zh-Hans': '中文（简体）',
  'zh-TW': '中文（繁体）',
  'zh-HK': '中文（繁体）',
  'zh-Hant': '中文（繁体）',
  en: '英语',
  ja: '日语',
  ko: '韩语',
  fr: '法语',
  de: '德语',
  es: '西班牙语',
  ru: '俄语',
  pt: '葡萄牙语',
  it: '意大利语',
  ar: '阿拉伯语',
  hi: '印地语',
  th: '泰语',
  vi: '越南语',
  id: '印尼语',
  tr: '土耳其语',
  nl: '荷兰语',
  pl: '波兰语',
  uk: '乌克兰语',
}

/**
 * 取语言代码的主语言部分：`de-DE` → `de`，`es-419` → `es`，`zh_CN` → `zh`。
 *
 * B站 的 AI 字幕会把语言码写成 `ai-zh`（`ai-` 是「AI 生成」的标记，
 * 不是语言的一部分），先剥掉前缀再取主语言，否则会判成一种不存在的 `ai` 语言。
 */
export function primaryLanguage(language: string): string {
  return stripAiPrefix(language).split(/[-_]/)[0].toLowerCase()
}

/** 剥掉 B站 AI 字幕的语言码前缀：`ai-zh` → `zh`，其它语言码原样返回 */
export function stripAiPrefix(language: string): string {
  return language.replace(/^ai-/i, '')
}

/** 该轨道是否为平台 AI 生成的字幕（B站 用 `ai-<lang>` 标记） */
export function isAiSubtitle(language: string): boolean {
  return /^ai-/i.test(language)
}

/** `zh`、`zh-Hans`、`zh_CN`、`ai-zh` 都算中文 */
export function isChineseLanguage(language: string): boolean {
  return primaryLanguage(language) === 'zh'
}

/** 字幕轨道的唯一键。同一语言可能同时存在人工与自动两条轨道，必须用 is_auto 区分。 */
export function subtitleKey(subtitle: SubtitleLike): string {
  return `${subtitle.language}-${subtitle.is_auto}`
}

/** 语言展示名：精确代码 → 主语言代码 → yt-dlp 的 name → 原始代码 */
export function languageLabel(subtitle: { language: string; name?: string | null }): string {
  const normalized = stripAiPrefix(subtitle.language)
  const exact = LANGUAGE_LABELS[normalized]
  if (exact) {
    return exact
  }
  const base = LANGUAGE_LABELS[primaryLanguage(subtitle.language)]
  if (base) {
    return base
  }
  return subtitle.name ?? subtitle.language
}

/**
 * 字幕展示名，如「中文（简体） · 人工」。
 *
 * B站 的 AI 字幕被 yt-dlp 归在人工字幕表里（它的接口就是这么返回的），
 * 直接按 is_auto 展示会把它标成「人工」，与事实不符，因此单独识别 `ai-` 前缀。
 */
export function subtitleLabel(subtitle: SubtitleLike): string {
  const kind = isAiSubtitle(subtitle.language) ? 'AI' : subtitle.is_auto ? '自动' : '人工'
  return `${languageLabel(subtitle)} · ${kind}`
}

/**
 * 排序字幕轨道。这一份顺序同时决定下拉框的先后与默认选中的轨道。
 *
 * 中文优先是主规则，其次才看人工/自动。理由是本产品面向中文用户：
 * 一条德语视频即便带人工德语字幕，用户也读不了，自动生成的中文字幕反而更有用；
 * 而同一语言内，人工字幕一定比自动字幕准确。
 *
 * 所以顺序是：中文（人工 > 自动）→ 其它语言（人工 > 自动），同级按语言代码升序，
 * 顺带让简体（`zh-Hans`）排在繁体（`zh-Hant`）之前。
 */
export function rankSubtitles<T extends SubtitleLike>(subtitles: T[]): T[] {
  return [...subtitles].sort((left, right) => {
    const leftZh = isChineseLanguage(left.language)
    const rightZh = isChineseLanguage(right.language)
    if (leftZh !== rightZh) {
      return leftZh ? -1 : 1
    }
    if (left.is_auto !== right.is_auto) {
      return left.is_auto ? 1 : -1
    }
    return left.language.localeCompare(right.language)
  })
}

/** 默认选中的字幕轨道：排序后的第一条；没有任何字幕时为 null。 */
export function pickBestSubtitle<T extends SubtitleLike>(subtitles: T[]): T | null {
  return rankSubtitles(subtitles)[0] ?? null
}

/**
 * 只保留产品真正支持的格式标签。
 *
 * yt-dlp 会把平台侧所有可用形态都报出来（YouTube 自动字幕就有 json3、srv1、srv2、
 * srv3、ttml 等一堆），对用户没有意义——我们只会取 VTT 或 SRT，界面上也只该展示这两个。
 */
export function supportedFormats(subtitle: SubtitleLike & { formats?: string[] }): string[] {
  const formats = subtitle.formats ?? []
  const wanted = formats.filter((format) => format === 'vtt' || format === 'srt')
  return wanted.length > 0 ? wanted : formats
}
