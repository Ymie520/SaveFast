/** 从平台分享文案中提取单个视频链接，保留查询参数和原始编码。 */
export function extractVideoUrl(input: string): string {
  const text = input.trim()
  if (!text) {
    throw new Error('请先粘贴一个视频链接')
  }

  const candidates = (text.match(/https?:\/\/[^\s<>"'`，。！？；、（）【】「」『』《》“”‘’]+/gi) ?? [])
    .flatMap((candidate) => candidate.split(/(?<=[,;])(?=https?:\/\/)/i))
  if (candidates.length === 0) {
    throw new Error('未识别到视频链接，请粘贴以 http:// 或 https:// 开头的链接')
  }
  if (candidates.length > 1) {
    throw new Error('检测到多个链接，请只保留一个视频链接后再解析')
  }

  let url = candidates[0].replace(/[.,!?;:]+$/g, '')
  // 去掉包裹链接的右括号，但保留链接路径中成对出现的括号。
  for (const [open, close] of [['(', ')'], ['[', ']'], ['{', '}']]) {
    while (url.endsWith(close) && url.split(close).length > url.split(open).length) {
      url = url.slice(0, -1)
    }
  }

  try {
    const parsed = new URL(url)
    if (!parsed.hostname) throw new Error()
  } catch {
    throw new Error('视频链接格式不正确，请检查后重试')
  }
  if (url.length > 2048) {
    throw new Error('链接过长，请确认粘贴的内容是否正确')
  }
  return url
}
