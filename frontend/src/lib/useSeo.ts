/**
 * 客户端 SEO 同步 hook。
 *
 * 预渲染已经把每个静态页的 title、description、canonical 写进 HTML，
 * 但用户在站内点击导航切换路由时，浏览器不会重新加载文档，这些标签会停留在
 * 上一个页面的值。这个 hook 负责在路由变化后把它们改回当前页面的值。
 *
 * 只做增量同步：不接管渲染流程，不引入额外依赖，也不影响任何现有交互逻辑。
 */

import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

import { buildJsonLd, findRoute, absoluteUrl, OG_IMAGE, SITE_NAME } from './seo'

/** 写入或更新一个 meta 标签。已存在则改内容，不存在则创建。 */
function setMeta(selector: string, attribute: 'name' | 'property', key: string, content: string): void {
  let element = document.head.querySelector<HTMLMetaElement>(selector)
  if (!element) {
    element = document.createElement('meta')
    element.setAttribute(attribute, key)
    document.head.appendChild(element)
  }
  element.setAttribute('content', content)
}

/** 写入或更新 canonical 链接。 */
function setCanonical(href: string): void {
  let link = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')
  if (!link) {
    link = document.createElement('link')
    link.setAttribute('rel', 'canonical')
    document.head.appendChild(link)
  }
  link.setAttribute('href', href)
}

/**
 * 替换页面上的 JSON-LD。
 *
 * 预渲染与客户端共用 data-seo-jsonld 标记，切换路由时先移除上一页的标记。
 * 其它来源的结构化数据不会被删除。
 */
function setJsonLd(blocks: Record<string, unknown>[]): void {
  document.head.querySelectorAll('script[data-seo-jsonld="true"]').forEach((node) => node.remove())
  blocks.forEach((block) => {
    const script = document.createElement('script')
    script.type = 'application/ld+json'
    script.dataset.seoJsonld = 'true'
    script.textContent = JSON.stringify(block)
    document.head.appendChild(script)
  })
}

/**
 * 按当前路由同步页面级 SEO 标签。
 *
 * 未在路由表中登记的地址（例如带任务 ID 的结果页）会走 `findRoute` 的兜底逻辑：
 * 结果页会被识别为不索引页面，标题保持通用值，不会污染成首页的 TDK。
 */
export function useSeo(): void {
  const { pathname } = useLocation()

  useEffect(() => {
    const route = findRoute(pathname)

    if (!route) {
      // 完全未知的地址：明确标记为不索引，避免被当成重复内容收录
      document.title = `${SITE_NAME} - 视频下载与 AI 解读工具`
      setMeta('meta[name="robots"]', 'name', 'robots', 'noindex, follow')
      return
    }

    document.title = route.title
    setMeta('meta[name="description"]', 'name', 'description', route.description)
    setMeta('meta[name="keywords"]', 'name', 'keywords', route.keywords.join(','))
    setMeta('meta[name="robots"]', 'name', 'robots', route.indexable ? 'index, follow' : 'noindex, nofollow')

    const canonical = absoluteUrl(route.canonicalPath)
    setCanonical(canonical)

    setMeta('meta[property="og:title"]', 'property', 'og:title', route.title)
    setMeta('meta[property="og:description"]', 'property', 'og:description', route.description)
    setMeta('meta[property="og:url"]', 'property', 'og:url', canonical)
    setMeta('meta[property="og:type"]', 'property', 'og:type', route.ogType)
    setMeta('meta[property="og:image"]', 'property', 'og:image', OG_IMAGE)
    setMeta('meta[property="og:site_name"]', 'property', 'og:site_name', SITE_NAME)

    setMeta('meta[name="twitter:title"]', 'name', 'twitter:title', route.title)
    setMeta('meta[name="twitter:description"]', 'name', 'twitter:description', route.description)

    setJsonLd(buildJsonLd(route))
  }, [pathname])
}
