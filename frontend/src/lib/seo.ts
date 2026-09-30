/**
 * SEO 元数据单一真源。
 *
 * 这个模块是全站 SEO 文案的唯一来源，被三处消费：
 *   1. `frontend/scripts/prerender.mjs`：构建期生成每个路由的静态 HTML
 *   2. `lib/useSeo.ts`：客户端路由切换时同步 title 与 meta
 *   3. `docs/SEO-TDK.md`：TDK 规范表格由这里的定义导出，避免文档与代码脱节
 *
 * 修改任何页面的标题、描述或关键词，只改这里。
 *
 * 域名配置：`SITE_URL` 是 canonical、og:url 和 sitemap 的前缀。
 * 换域名时优先设置环境变量 `VITE_SITE_URL`，其次改下面的兜底占位值。
 */

import { GUIDES, GUIDE_INDEX_LEAD } from './guides'
import { FAQS } from './faqs'
import { PRODUCT_PROFILE } from './geo'

/**
 * 站点绝对地址，不含结尾斜杠。
 *
 * 项目当前定位是本机自用，尚未绑定正式域名，因此默认值是占位地址。
 * 上线时设置 `VITE_SITE_URL=https://你的域名` 后重新构建即可全站生效，
 * 不要在组件里各自硬编码域名。
 */
export const SITE_URL: string = (
  (import.meta.env?.VITE_SITE_URL as string | undefined) ?? 'https://vidgrab.example.com'
).replace(/\/+$/, '')

/** 品牌名，用于标题后缀与结构化数据。 */
export const SITE_NAME = PRODUCT_PROFILE.name

/** 社交分享图的绝对地址，尺寸 1200x630。 */
export const OG_IMAGE = `${SITE_URL}/og-cover.png`

/** 默认语言地区，写入 og:locale。 */
export const OG_LOCALE = 'zh_CN'

/** 页面使用的默认分享图描述。 */
export const OG_IMAGE_ALT = `${SITE_NAME} ${PRODUCT_PROFILE.category}`

/**
 * 一个路由的完整元数据定义。
 *
 * `canonicalPath` 与 `path` 分开的原因：`/home` 和 `/download` 渲染的内容
 * 与首页完全相同，它们需要把 canonical 指向 `/`，避免自我竞争。
 */
export interface SeoRoute {
  /** 实际访问路径 */
  path: string
  /** SEO 标题，遵循「页面名称 - 品牌名 | 核心介绍」结构，控制在 30 个汉字内 */
  title: string
  /** 描述，前 150 字符承载最核心信息，适配 Google 与百度 */
  description: string
  /** 关键词，不超过 10 个，按重要性排序 */
  keywords: string[]
  /** canonical 路径。默认等于 path，共享内容的页面显式指向规范页 */
  canonicalPath: string
  /** 是否允许搜索引擎索引 */
  indexable: boolean
  /** og:type */
  ogType: 'website' | 'article'
  /** sitemap 中的优先级 */
  priority: number
  /** sitemap 中的更新频率 */
  changefreq: 'daily' | 'weekly' | 'monthly' | 'yearly'
  /** 最后更新日期，写入 sitemap 的 lastmod */
  lastmod: string
  /** 面包屑，用于 BreadcrumbList 结构化数据。首页不写 */
  breadcrumb?: { name: string; path: string }[]
}

/** 站点上线或内容更新时统一调整这里。 */
const SITE_LASTMOD = '2026-09-30'

/**
 * 首页 TDK。
 *
 * 标题刻意把「视频下载」和「AI 总结」两个核心词前置，并用竖线分隔品牌与核心介绍，
 * 符合「页面名称 - 产品名称 | 产品核心介绍」的三段式结构。
 */
const HOME_ROUTE: SeoRoute = {
  path: '/',
  title: '视频下载与AI总结工具 - SaveFast | B站 YouTube 抖音一键解析',
  description:
    'SaveFast 是基于 yt-dlp 的视频下载与 AI 解读工具：粘贴链接即可解析 B站、YouTube、抖音、TikTok 视频，选择清晰度下载视频或纯音频，导出或内嵌平台字幕，并基于字幕生成摘要、章节、思维导图和 AI 问答。当前无需注册，生成 AI 解读时仅发送字幕文本。',
  keywords: [
    '视频下载工具',
    '视频下载总结器',
    'B站视频下载',
    'YouTube视频下载',
    '抖音视频下载',
    '视频AI总结',
    '字幕提取导出',
    'yt-dlp下载器',
    'SaveFast',
  ],
  canonicalPath: '/',
  indexable: true,
  ogType: 'website',
  priority: 1,
  changefreq: 'weekly',
  lastmod: SITE_LASTMOD,
}

/** 静态页面路由表。顺序即 sitemap 的顺序。 */
const STATIC_ROUTES: SeoRoute[] = [
  HOME_ROUTE,
  {
    path: '/features',
    title: '功能 - 视频下载、字幕提取与AI解读 | SaveFast',
    description:
      '查看 SaveFast 已上线功能：多平台解析、清晰度档位选择、MP3 与 M4A 音频提取、任务实时进度、平台字幕内嵌与 SRT/VTT/TXT 导出，以及基于字幕的 AI 摘要、章节、思维导图和问答。正在规划的能力也单独标注。',
    keywords: ['视频下载功能', '字幕提取', '字幕内嵌', '音频提取MP3', '视频AI解读', 'SaveFast功能'],
    canonicalPath: '/features',
    indexable: true,
    ogType: 'website',
    priority: 0.8,
    changefreq: 'monthly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '功能', path: '/features' }],
  },
  {
    path: '/about',
    title: 'SaveFast 是什么 - 视频下载与 AI 解读工具 | SaveFast',
    description:
      '了解 SaveFast：一个基于 yt-dlp 的本地视频下载与 AI 解读工具。查看已上线能力、B站与 YouTube 等平台的处理条件、字幕来源、数据处理方式和明确的功能边界。',
    keywords: ['SaveFast是什么', '视频下载总结器', '视频AI解读工具', '平台字幕下载', '视频摘要工具', '本地视频下载'],
    canonicalPath: '/about',
    indexable: true,
    ogType: 'website',
    priority: 0.7,
    changefreq: 'monthly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '产品说明', path: '/about' }],
  },
  {
    path: '/guide',
    title: '视频下载与AI解读教程 - 实操指南 | SaveFast',
    description:
      '按平台和任务整理的视频处理教程：B站、YouTube、抖音的解析下载条件，字幕轨道选择，SRT/VTT/TXT 导出格式对比，以及从字幕生成摘要、思维导图和问答的完整流程。',
    keywords: ['视频下载教程', '字幕提取教程', '视频AI总结教程', 'B站下载教程', 'YouTube下载教程', 'SaveFast教程'],
    canonicalPath: '/guide',
    indexable: true,
    ogType: 'website',
    priority: 0.8,
    changefreq: 'weekly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '教程', path: '/guide' }],
  },
  {
    path: '/faq',
    title: '常见问题 - 视频下载与字幕使用答疑 | SaveFast',
    description:
      '整理视频下载、字幕提取、AI 解读和任务管理的常见问题：支持哪些平台、需要哪些运行环境、为什么有些视频没有 AI 解读、字幕是否会被截断、任务和文件保留多久，以及 B站字幕是否需要登录。',
    keywords: ['视频下载常见问题', '字幕导出FAQ', '视频AI总结问题', 'B站字幕登录', 'yt-dlp常见问题', 'SaveFast答疑'],
    canonicalPath: '/faq',
    indexable: true,
    ogType: 'website',
    priority: 0.7,
    changefreq: 'monthly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '常见问题', path: '/faq' }],
  },
  {
    path: '/plans',
    title: '定价 - 免费使用全部已上线功能 | SaveFast',
    description:
      'SaveFast 工具当前无需注册且不收取使用费用即可使用全部已上线功能。AI 解读需要用户配置大模型接口，模型调用费用与额度由所选服务商决定；Plus 与 Pro 是后续规划，尚未接入账号、支付或真实额度。',
    keywords: ['视频下载工具价格', '免费视频下载', '视频总结工具费用', 'SaveFast定价', '视频处理套餐'],
    canonicalPath: '/plans',
    indexable: true,
    ogType: 'website',
    priority: 0.6,
    changefreq: 'monthly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '定价', path: '/plans' }],
  },
  {
    path: '/privacy',
    title: '隐私政策 - 本地存储与数据使用说明 | SaveFast',
    description:
      '说明 SaveFast 如何处理你的数据：下载产物与任务记录只保存在运行服务的机器上，只有在生成 AI 解读时字幕文本会发送给所配置的大模型接口，视频与音频文件不会上传，项目不使用统计脚本或广告追踪。',
    keywords: ['视频下载隐私政策', '数据本地存储', '字幕数据处理', 'AI解读隐私', 'SaveFast隐私'],
    canonicalPath: '/privacy',
    indexable: true,
    ogType: 'website',
    priority: 0.3,
    changefreq: 'yearly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '隐私政策', path: '/privacy' }],
  },
  {
    path: '/terms',
    title: '使用条款 - 下载行为与版权说明 | SaveFast',
    description:
      'SaveFast 的使用条款与版权说明：工具基于开源项目 yt-dlp 构建，只提供下载技术能力，不包含绕过平台风控或破解会员限制的实现，请仅下载你有权保存的内容，下载内容的版权责任由使用者承担。',
    keywords: ['视频下载使用条款', '下载版权说明', 'yt-dlp合规使用', '视频保存法律风险', 'SaveFast条款'],
    canonicalPath: '/terms',
    indexable: true,
    ogType: 'website',
    priority: 0.3,
    changefreq: 'yearly',
    lastmod: SITE_LASTMOD,
    breadcrumb: [{ name: '使用条款', path: '/terms' }],
  },
]

/**
 * 重复内容页：`/home` 与 `/download` 渲染的组件与首页完全相同。
 *
 * canonical 全部指向 `/`，并且不写入 sitemap。
 * 这样浏览器书签和外部旧链接仍能正常打开，但搜索引擎只认一个首页。
 */
const ALIAS_ROUTES: SeoRoute[] = [
  {
    ...HOME_ROUTE,
    path: '/home',
    canonicalPath: '/',
    indexable: true,
    priority: 0,
  },
  {
    ...HOME_ROUTE,
    path: '/download',
    canonicalPath: '/',
    indexable: true,
    priority: 0,
  },
]

/** 教程详情页路由，由 `lib/guides.ts` 派生，新增教程不需要改这里。 */
const GUIDE_ROUTES: SeoRoute[] = GUIDES.map((guide) => ({
  path: `/guide/${guide.slug}`,
  title: guide.seoTitle,
  description: guide.description,
  keywords: guide.keywords,
  canonicalPath: `/guide/${guide.slug}`,
  indexable: true,
  ogType: 'article' as const,
  priority: 0.7,
  changefreq: 'monthly' as const,
  lastmod: guide.updatedAt,
  breadcrumb: [
    { name: '教程', path: '/guide' },
    { name: guide.h1, path: `/guide/${guide.slug}` },
  ],
}))

/**
 * 用户私有结果页。内容取决于某个具体任务，不应被搜索引擎收录。
 * 这里只用于生成 `dist/summary/index.html` 与客户端兜底。
 */
const SUMMARY_ROUTE: SeoRoute = {
  path: '/summary',
  title: 'AI 解读结果 | SaveFast',
  description: 'SaveFast 的单次视频 AI 解读结果页，内容取决于你创建的任务，不对外索引。',
  keywords: ['SaveFast解读结果'],
  canonicalPath: '/summary',
  indexable: false,
  ogType: 'website',
  priority: 0,
  changefreq: 'yearly',
  lastmod: SITE_LASTMOD,
}

/** 全部静态路由，含重复内容页。预渲染脚本按这个列表逐个生成 HTML。 */
export const ALL_ROUTES: SeoRoute[] = [...STATIC_ROUTES, ...ALIAS_ROUTES, ...GUIDE_ROUTES]

/** 只包含需要进 sitemap 的规范页。排除重复内容页和 noindex 页。 */
export const SITEMAP_ROUTES: SeoRoute[] = ALL_ROUTES.filter(
  (route) => route.indexable && route.priority > 0 && route.canonicalPath === route.path,
)

/** 私有页面，不索引但需要预渲染一份 HTML。 */
export const PRIVATE_ROUTES: SeoRoute[] = [SUMMARY_ROUTE]

export { SUMMARY_ROUTE }

/** 把路径归一成「无结尾斜杠」的形式，`/` 保持原样。 */
export function normalizePath(path: string): string {
  if (path === '/') return '/'
  return path.replace(/\/+$/, '')
}

/** 拼接绝对地址。 */
export function absoluteUrl(path: string): string {
  return `${SITE_URL}${normalizePath(path)}`
}

/**
 * 按路径查找路由定义。
 *
 * 带参数的路径（如 `/summary/<任务ID>`）先用完整路径匹配，
 * 匹配不到再把最后一段替换为父级路径重试，这样 `/summary/abc` 会命中 `/summary`。
 */
export function findRoute(pathname: string): SeoRoute | null {
  const normalized = normalizePath(pathname)
  const exact = ALL_ROUTES.find((route) => normalizePath(route.path) === normalized)
  if (exact) return exact

  // 结果页带任务 ID，统一落到私有页定义上，保证 noindex 不会漏
  if (normalized === SUMMARY_ROUTE.path || normalized.startsWith('/summary/')) {
    return SUMMARY_ROUTE
  }
  return null
}

/** HTML 转义，避免文案里的特殊字符破坏标记。 */
export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

/**
 * 单个页面的 JSON-LD 结构化数据。
 *
 * 只声明页面上真实存在的内容：
 *   - 全站级 Organization、WebSite 与 WebPage/AboutPage 实体关联
 *   - 首页 SoftwareApplication（含真实 featureList，不含评分等虚构字段）
 *   - 常见问题页 FAQPage，问题与答案直接取自 `lib/faqs.ts`
 *   - 教程页 Article，日期取自教程数据
 *   - 有 breadcrumb 的页面生成 BreadcrumbList
 */
export function buildJsonLd(route: SeoRoute): Record<string, unknown>[] {
  const url = absoluteUrl(route.canonicalPath)
  const blocks: Record<string, unknown>[] = []

  // 每个页面都带上组织与站点信息，便于搜索引擎建立实体关联
  blocks.push({
    '@context': 'https://schema.org',
    '@type': 'Organization',
    '@id': `${SITE_URL}#organization`,
    name: SITE_NAME,
    url: SITE_URL,
    logo: `${SITE_URL}/apple-touch-icon.png`,
    description: PRODUCT_PROFILE.summary,
    contactPoint: {
      '@type': 'ContactPoint',
      contactType: 'customer support',
      email: '2278042430@qq.com',
      availableLanguage: 'zh-CN',
    },
  })

  blocks.push({
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    '@id': `${SITE_URL}#website`,
    name: SITE_NAME,
    url: SITE_URL,
    inLanguage: 'zh-CN',
    publisher: { '@id': `${SITE_URL}#organization` },
  })

  const pageType = route.canonicalPath === '/about' ? 'AboutPage' : 'WebPage'
  blocks.push({
    '@context': 'https://schema.org',
    '@type': pageType,
    '@id': `${url}#webpage`,
    name: route.title,
    url,
    description: route.description,
    inLanguage: 'zh-CN',
    dateModified: route.lastmod,
    isPartOf: { '@id': `${SITE_URL}#website` },
    about: { '@id': `${SITE_URL}#organization` },
  })

  if (route.breadcrumb && route.breadcrumb.length > 0) {
    blocks.push({
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      itemListElement: route.breadcrumb.map((item, index) => ({
        '@type': 'ListItem',
        position: index + 1,
        name: item.name,
        item: absoluteUrl(item.path),
      })),
    })
  }

  if (route.canonicalPath === '/') {
    blocks.push({
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: SITE_NAME,
      url: SITE_URL,
      applicationCategory: 'MultimediaApplication',
      operatingSystem: 'Windows, macOS, Linux',
      description: route.description,
      inLanguage: 'zh-CN',
      // 只列已实现能力，与产品说明页和功能页保持一致
      featureList: [...PRODUCT_PROFILE.capabilities],
      offers: {
        '@type': 'Offer',
        price: '0',
        priceCurrency: 'CNY',
        description: PRODUCT_PROFILE.status,
      },
    })
  }

  if (route.canonicalPath === '/faq') {
    blocks.push({
      '@context': 'https://schema.org',
      '@type': 'FAQPage',
      mainEntity: FAQS.map((item) => ({
        '@type': 'Question',
        name: item.question,
        acceptedAnswer: { '@type': 'Answer', text: item.answer },
      })),
    })
  }

  if (route.ogType === 'article' && route.path.startsWith('/guide/')) {
    const guide = GUIDES.find((item) => `/guide/${item.slug}` === route.path)
    if (guide) {
      blocks.push({
        '@context': 'https://schema.org',
        '@type': 'Article',
        headline: guide.h1,
        description: guide.description,
        articleSection: '教程',
        inLanguage: 'zh-CN',
        datePublished: guide.updatedAt,
        dateModified: guide.updatedAt,
        mainEntityOfPage: { '@type': 'WebPage', '@id': url },
        author: { '@type': 'Organization', name: SITE_NAME },
        publisher: {
          '@type': 'Organization',
          name: SITE_NAME,
          logo: { '@type': 'ImageObject', url: `${SITE_URL}/apple-touch-icon.png` },
        },
      })
    }
  }

  return blocks
}

/** 生成 `\n` 分隔的 JSON-LD script 标签，供预渲染脚本直接插入 head。 */
export function renderJsonLdScripts(route: SeoRoute): string {
  return buildJsonLd(route)
    .map((block) => `<script type="application/ld+json" data-seo-jsonld="true">${JSON.stringify(block)}</script>`)
    .join('\n    ')
}

/** 页面级 og:title，和 Title 一致即可，保持分享场景的可读性。 */
export function ogTitle(route: SeoRoute): string {
  return route.title
}

/**
 * 生成注入到 `<head>` 的完整标签片段。
 *
 * 返回内容会替换掉模板 index.html 里原有的 title 与 description，
 * 并被 `frontend/scripts/prerender.mjs` 直接插入。客户端侧的 `useSeo.ts`
 * 使用同一组字段，保证预渲染结果与运行时一致。
 *
 * 这里刻意返回字符串而不是 React 元素：预渲染脚本运行在 Node 环境，
 * 用纯字符串替换不需要引入额外的 HTML 解析依赖。
 */
export function buildHeadTags(route: SeoRoute): string {
  const url = absoluteUrl(route.canonicalPath)
  const robots = route.indexable ? 'index, follow' : 'noindex, nofollow'

  const lines: string[] = [
    `<title>${escapeHtml(route.title)}</title>`,
    `<meta name="description" content="${escapeHtml(route.description)}" />`,
    `<meta name="keywords" content="${escapeHtml(route.keywords.join(','))}" />`,
    `<meta name="robots" content="${robots}" />`,
    `<link rel="canonical" href="${url}" />`,
    `<link rel="describedby" href="${absoluteUrl('/llms.txt')}" />`,
    `<meta property="og:title" content="${escapeHtml(ogTitle(route))}" />`,
    `<meta property="og:description" content="${escapeHtml(route.description)}" />`,
    `<meta property="og:image" content="${OG_IMAGE}" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta property="og:image:alt" content="${escapeHtml(OG_IMAGE_ALT)}" />`,
    `<meta property="og:type" content="${route.ogType}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:locale" content="${OG_LOCALE}" />`,
    `<meta property="og:site_name" content="${SITE_NAME}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${escapeHtml(ogTitle(route))}" />`,
    `<meta name="twitter:description" content="${escapeHtml(route.description)}" />`,
    `<meta name="twitter:image" content="${OG_IMAGE}" />`,
    renderJsonLdScripts(route),
  ]

  return lines.join('\n    ')
}

/** sitemap 条目所需的精简信息。 */
export interface SitemapEntry {
  path: string
  priority: number
  changefreq: string
  lastmod: string
}

/** 导出 sitemap 需要的路由信息，只在规范页里挑选。 */
export function sitemapEntries(): SitemapEntry[] {
  return SITEMAP_ROUTES.map((route) => ({
    path: route.canonicalPath,
    priority: route.priority,
    changefreq: route.changefreq,
    lastmod: route.lastmod,
  }))
}

/** 导出预渲染脚本需要的全部路径与索引状态。 */
export function prerenderTargets(): { path: string; indexable: boolean }[] {
  return [...ALL_ROUTES, ...PRIVATE_ROUTES].map((route) => ({
    path: route.path,
    indexable: route.indexable,
  }))
}

export { GUIDE_INDEX_LEAD }
