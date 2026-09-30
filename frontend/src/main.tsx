import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import './styles/theme.css'

const container = document.getElementById('root')
if (!container) {
  throw new Error('未找到 #root 挂载点，请检查 index.html')
}

/**
 * 构建期预渲染会把静态 HTML 写进 #root，让不支持 JavaScript 的爬虫也能读到正文。
 *
 * 这里刻意清空后再用 createRoot 挂载，而不是 hydrateRoot：
 * 预渲染产物面向搜索引擎，客户端渲染才是用户看到的结果，
 * 两者一旦出现细微差异，hydrate 会报错甚至导致交互失效。
 * 清空重建虽然丢弃了预渲染的 DOM，但行为可预期，也不会影响任何功能。
 *
 * 清空后可能出现一次极短的空屏，实际感知不到：
 * 首屏 Hero 与 Navbar 本身没有入场动画，且浏览器会在同一帧内完成挂载。
 */
container.replaceChildren()

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
