/**
 * 预渲染入口（服务端渲染）。
 *
 * 由 `frontend/scripts/prerender.mjs` 在构建期调用：给一个路径，返回
 * 该路径对应的 HTML 字符串。输出会写进 `dist/<path>/index.html`，
 * 让不支持 JavaScript 的搜索引擎也能读到完整正文与专属 TDK。
 *
 * 关键约束：
 *   1. 使用 `StaticRouter`，它在 Node 环境下不需要 `window` 和 `history`。
 *      因此这里渲染的是 `AppRoutes`，不能直接用 `App` —— 后者内部固定使用
 *      `BrowserRouter`，在服务端会因为访问 `document` 而直接报错。
 *   2. 不引入 `styles/theme.css`，样式由客户端构建负责，避免重复产出 CSS。
 *   3. `SeoManager` 在服务端会正常调用，但 `useSeo` 返回的副作用在
 *      `renderToString` 期间不会执行，因此不会破坏输出。
 *
 * `useEffect` 在服务端不会执行，所以 `PageShell` 里的健康检查请求、
 * `useJobStream` 的事件订阅和 `useReveal` 的入场动画都不会在构建期触发，
 * 输出的是「动画已完成」的最终状态，与用户实际看到的首屏一致。
 */

import { renderToString } from 'react-dom/server'
import { StaticRouter } from 'react-router-dom'

import { AppRoutes } from './App'
import { ToastProvider } from '@/components/ui/Toast'

/** 把指定路径渲染成 HTML 字符串。 */
export function render(path: string): string {
  return renderToString(
    <ToastProvider>
      <StaticRouter location={path}>
        <AppRoutes />
      </StaticRouter>
    </ToastProvider>,
  )
}

/**
 * 把 SEO 元数据一并从这里导出。
 *
 * 预渲染脚本只需要 import 一个 bundle 就能拿到「路由表 + 渲染函数 + head 标签」，
 * 不必再单独编译一份 SEO 模块，减少构建步骤与两处数据不同步的风险。
 */
export {
  ALL_ROUTES,
  PRIVATE_ROUTES,
  buildHeadTags,
  findRoute,
  prerenderTargets,
  sitemapEntries,
  SITE_URL,
  SITE_NAME,
} from './lib/seo'

export {
  buildLlmsFullTxt,
  buildLlmsTxt,
  PRODUCT_PROFILE,
} from './lib/geo'

export type { GeoLink, PlatformProfile } from './lib/geo'

export type { SeoRoute, SitemapEntry } from './lib/seo'
