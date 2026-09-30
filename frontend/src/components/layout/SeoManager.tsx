/**
 * SEO 标签同步组件。
 *
 * 只做一件事：调用 `useSeo` 在路由变化时更新 title 与 meta，不渲染任何 DOM。
 *
 * 单独抽成组件的原因是这个 hook 必须位于 `BrowserRouter` 内部才能读到路由，
 * 而 `App` 的路由树需要在 `Routes` 之外放一个稳定的挂载点。
 */

import { useSeo } from '@/lib/useSeo'

export function SeoManager() {
  useSeo()
  return null
}
