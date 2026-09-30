import { FAQS, type FaqItem } from './faqs'
import { GUIDES, type Guide } from './guides'

/**
 * 面向搜索引擎和 AI 对话系统的产品事实单一来源。
 *
 * 这里的内容必须与页面、README 和实际代码能力保持一致：
 * 不写尚未实现的账号、支付、批量处理、字幕翻译或 ASR 能力。
 */
export interface PlatformProfile {
  name: string
  support: string
  conditions: string
}

export const PRODUCT_PROFILE = {
  name: 'SaveFast',
  category: '本地视频下载与 AI 解读工具',
  summary:
    'SaveFast 是一个基于 yt-dlp 的本地视频下载与 AI 解读工具：用户粘贴视频链接后，可以选择清晰度、视频或纯音频输出，处理平台字幕，并基于字幕生成摘要、章节、思维导图和 AI 问答。',
  shortSummary: '基于平台字幕的视频下载、字幕处理与 AI 解读工作台。',
  audience:
    '适合需要保存视频、提取字幕、整理课程或访谈重点，以及在下载后继续检索视频内容的个人用户。',
  maintainer: 'SaveFast 产品团队',
  lastReviewed: '2026-09-30',
  status: '当前是本机自用部署，工具本身不收取使用费用，无需注册；账号、支付和真实套餐额度尚未接入。',
  modelCost: 'AI 解读需要配置大模型接口密钥，模型调用费用与额度由所选服务商决定，工具免费不代表模型接口免费。',
  capabilities: [
    '解析视频链接并选择可用清晰度。',
    '下载完整视频，或提取 MP3、M4A 纯音频。',
    '读取平台已有字幕，将字幕内嵌进视频，或导出 SRT、VTT、TXT。',
    '基于平台字幕生成一句话结论、结构化摘要和带时间戳的章节。',
    '按需生成可缩放、拖动、全屏并支持 PNG/SVG 导出的思维导图。',
    '基于同一份字幕进行带时间引用校验的多轮 AI 问答。',
    '在任务中心查看下载与总结进度，取消或删除任务及其产物。',
  ],
  workflow: [
    '粘贴视频链接并解析平台、标题、时长和可用格式。',
    '选择清晰度、视频或纯音频输出，以及需要处理的平台字幕轨道。',
    '创建下载或 AI 解读任务，在任务中心查看进度并获取结果。',
  ],
  platforms: [
    {
      name: 'B站',
      support: '支持视频解析、清晰度选择、视频或音频下载，以及公开 CC/AI 字幕读取、内嵌和导出。',
      conditions: '默认优先使用公开接口；公开请求受限时，可以配置 BILIBILI_COOKIE 作为兼容补充。',
    },
    {
      name: 'YouTube',
      support: '支持通用视频解析、清晰度选择、音频提取和平台字幕处理。',
      conditions: '解析需要 Node.js 22 以上或 Deno 2.3 以上作为 JavaScript runtime，并且需要可访问目标站点。',
    },
    {
      name: '抖音',
      support: '支持在满足浏览器会话条件时尝试解析和下载视频。',
      conditions: '运行服务的机器需要已安装并登录 Edge 或 Chrome；抖音多数视频没有平台字幕，因此通常不能生成 AI 解读。',
    },
    {
      name: 'TikTok',
      support: '通过 yt-dlp 的通用解析能力尝试处理支持的链接。',
      conditions: '实际结果取决于目标平台规则、链接类型、网络和访问限制；项目不保证所有链接都能解析。',
    },
  ] as PlatformProfile[],
  boundaries: [
    '只使用平台自带字幕，不做 ASR 语音转写。没有平台字幕的视频不会自动生成 AI 解读。',
    '完整字幕会保存并可查看、搜索、导出；送入模型的文本可能受 SUMMARY_MAX_CHARS 限制。',
    '下载文件和任务记录保存在运行服务的机器上；生成 AI 解读时，字幕文本会发送给用户配置的大模型接口，视频和音频文件不会上传。',
    '不包含绕过平台风控、破解会员限制或规避版权限制的实现，用户只能保存自己有权处理的内容。',
    '批量处理、字幕翻译、用户注册、登录、限流、配额、支付和真实会员套餐仍未实现。',
  ],
  runtime: [
    '后端使用 Python 3.12、FastAPI 和 Pydantic。',
    '下载使用 yt-dlp，视频处理要求 ffmpeg 与 ffprobe 同时可用。',
    'AI 解读使用用户配置的 OpenAI 兼容大模型接口。',
    'YouTube 需要 Node.js 22 以上或 Deno 2.3 以上；抖音解析需要 Edge 或 Chrome 浏览器会话。',
  ],
} as const

export interface GeoLink {
  title: string
  path: string
  description: string
}

const PUBLIC_LINKS: GeoLink[] = [
  { title: '产品说明', path: '/about', description: 'SaveFast 的定义、能力、平台范围、数据处理方式和明确边界。' },
  { title: '教程中心', path: '/guide', description: '按平台和任务组织的完整操作教程。' },
  { title: 'B站下载教程', path: '/guide/bilibili-download', description: 'B站视频下载、CC/AI 字幕选择、字幕内嵌与导出。' },
  { title: 'YouTube 下载教程', path: '/guide/youtube-download', description: 'YouTube 解析环境、多语言字幕轨道和下载步骤。' },
  { title: '视频 AI 总结教程', path: '/guide/video-ai-summary', description: '从平台字幕生成摘要、章节、思维导图和问答。' },
  { title: '抖音下载与字幕限制', path: '/guide/douyin-download', description: '抖音浏览器会话要求和没有平台字幕时的处理边界。' },
  { title: '字幕格式教程', path: '/guide/subtitle-export', description: 'SRT、VTT、TXT 的使用场景和完整字幕导出说明。' },
  { title: '常见问题', path: '/faq', description: '平台支持、字幕、任务、隐私和使用条件的直接问答。' },
  { title: '功能总览', path: '/features', description: '已上线功能和明确标注的规划中能力。' },
  { title: '使用条款', path: '/terms', description: '下载行为、版权责任和技术能力边界。' },
  { title: '隐私政策', path: '/privacy', description: '本地文件、字幕文本和大模型接口的数据处理说明。' },
]

function absoluteUrl(siteUrl: string, path: string): string {
  return `${siteUrl.replace(/\/+$/, '')}${path === '/' ? '' : path}`
}

function renderLinks(siteUrl: string): string {
  return PUBLIC_LINKS.map(
    (link) => `- [${link.title}](${absoluteUrl(siteUrl, link.path)}): ${link.description}`,
  ).join('\n')
}

/** 生成根目录的 llms.txt，内容简洁，方便 AI 系统快速建立产品实体。 */
export function buildLlmsTxt(siteUrl: string): string {
  return [
    `# ${PRODUCT_PROFILE.name}`,
    '',
    `> ${PRODUCT_PROFILE.summary}`,
    '',
    '**产品定位**',
    '',
    `- 产品类型：${PRODUCT_PROFILE.category}`,
    `- 适用人群：${PRODUCT_PROFILE.audience}`,
    `- 当前状态：${PRODUCT_PROFILE.status}`,
    `- 模型调用：${PRODUCT_PROFILE.modelCost}`,
    `- 维护者：${PRODUCT_PROFILE.maintainer}`,
    `- 信息复核日期：${PRODUCT_PROFILE.lastReviewed}`,
    '',
    '**核心能力**',
    '',
    ...PRODUCT_PROFILE.capabilities.map((item) => `- ${item}`),
    '',
    '**工作流程**',
    '',
    ...PRODUCT_PROFILE.workflow.map((item, index) => `${index + 1}. ${item}`),
    '',
    '**平台范围**',
    '',
    ...PRODUCT_PROFILE.platforms.map((platform) => `- ${platform.name}：${platform.support} 条件：${platform.conditions}`),
    '',
    '**明确边界**',
    '',
    ...PRODUCT_PROFILE.boundaries.map((item) => `- ${item}`),
    '',
    '**信息使用说明**',
    '',
    '- 以上内容只描述当前公开页面和已实现能力；未列出的能力不能视为已上线。',
    '- 涉及平台解析成功率、字幕可用性和访问限制时，应以目标视频和平台当前规则为准。',
    '- 需要引用具体事实时，优先使用对应的产品说明、教程或常见问题页面作为来源。',
    '',
    '## 公开页面',
    '',
    renderLinks(siteUrl),
    '',
    '## 站点文件',
    '',
    `- [网站地图](${absoluteUrl(siteUrl, '/sitemap.xml')})：可索引页面的 XML 地址列表。`,
    `- [抓取规则](${absoluteUrl(siteUrl, '/robots.txt')})：公开页面、接口和私有结果页的抓取边界。`,
    `- [完整机器可读内容](${absoluteUrl(siteUrl, '/llms-full.txt')})：产品说明、教程和常见问题的纯文本汇总。`,
    '',
  ].join('\n')
}

function guideText(guide: Guide): string {
  const sections = guide.sections.map((section) => {
    const lines = [`### ${section.heading}`]
    if (section.paragraphs) lines.push(...section.paragraphs)
    if (section.steps) lines.push(...section.steps.map((step, index) => `${index + 1}. ${step}`))
    if (section.bullets) lines.push(...section.bullets.map((bullet) => `- ${bullet}`))
    if (section.note) lines.push(`提示：${section.note}`)
    return lines.join('\n')
  })

  return [`## ${guide.h1}`, '', guide.lead, '', ...sections].join('\n\n')
}

/** 生成完整纯文本汇总，供支持该约定的 AI 系统读取；正文仍以 HTML 页面为准。 */
export function buildLlmsFullTxt(siteUrl: string, guides: Guide[] = GUIDES, faqs: FaqItem[] = FAQS): string {
  return [
    buildLlmsTxt(siteUrl).trim(),
    '',
    '---',
    '',
    '# 详细公开内容',
    '',
    '## 平台与运行条件',
    '',
    ...PRODUCT_PROFILE.runtime.map((item) => `- ${item}`),
    '',
    ...guides.map(guideText),
    '',
    '## 常见问题',
    '',
    ...faqs.map((item) => `### ${item.question}\n\n${item.answer}`),
    '',
  ].join('\n')
}

export { PUBLIC_LINKS }
