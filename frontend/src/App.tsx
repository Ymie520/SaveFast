/**
 * 应用根组件与路由表。
 *
 * 根路径 `/`、`/download` 和 `/home` 共用带宣传语的使用主界面，
 * 解析下载与任务中心通过页内 Tab 合并；旧的 `/tasks` 保留为重定向。
 *
 * 这里刻意把「路由内容」和「路由器」拆开：
 *   - `AppRoutes` 只描述路由，可以被 BrowserRouter 或 StaticRouter 包裹
 *   - `App` 是浏览器端默认导出，内部用 BrowserRouter
 * 预渲染入口 `entry-server.tsx` 复用 `AppRoutes` + `StaticRouter`，
 * 这样构建期渲染才能在没有 window 和 history 的 Node 环境里跑通。
 *
 * 静态页面（首页、功能、教程、常见问题、定价、隐私、条款）都会被
 * `frontend/scripts/prerender.mjs` 预渲染成独立 HTML，各自带专属 TDK。
 */

import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { SeoManager } from '@/components/layout/SeoManager'
import { AboutView } from '@/views/AboutView'
import { AuthView } from '@/views/AuthView'
import { AccountView } from '@/views/AccountView'
import { AdminView } from '@/views/AdminView'
import { ToastProvider } from '@/components/ui/Toast'
import { FaqView } from '@/views/FaqView'
import { FeaturesView } from '@/views/FeaturesView'
import { GuideDetailView, GuideIndexView } from '@/views/GuideView'
import { BillingResultView } from '@/views/BillingResultView'
import { HomeView } from '@/views/HomeView'
import { PlansView } from '@/views/PlansView'
import { PrivacyView } from '@/views/PrivacyView'
import { SummaryView } from '@/views/SummaryView'
import { SummaryIndexView } from '@/views/SummaryIndexView'
import { TermsView } from '@/views/TermsView'

/**
 * 路由内容。不包含任何路由器，因此可以被两种 Router 复用。
 *
 * `SeoManager` 放在 `Routes` 之外，才能在路由变化时同步 title 与 meta；
 * 它只返回 null，不产生任何 DOM。
 */
export function AppRoutes() {
  return (
    <>
      <SeoManager />
      <Routes>
        <Route path="/" element={<HomeView />} />
        <Route path="/home" element={<HomeView />} />
        <Route path="/features" element={<FeaturesView />} />
        <Route path="/about" element={<AboutView />} />
        <Route path="/guide" element={<GuideIndexView />} />
        <Route path="/guide/:slug" element={<GuideDetailView />} />
        <Route path="/plans" element={<PlansView />} />
        <Route path="/login" element={<AuthView />} />
        <Route path="/register" element={<AuthView />} />
        <Route path="/forgot-password" element={<AuthView />} />
        <Route path="/reset-password" element={<AuthView />} />
        <Route path="/verify-email" element={<AuthView />} />
        <Route path="/account" element={<AccountView />} />
        <Route path="/admin" element={<AdminView />} />
        <Route path="/billing/success" element={<BillingResultView />} />
        <Route path="/billing/cancel" element={<BillingResultView cancelled />} />
        <Route path="/download" element={<HomeView />} />
        <Route path="/faq" element={<FaqView />} />
        <Route path="/privacy" element={<PrivacyView />} />
        <Route path="/terms" element={<TermsView />} />
        {/* 解析下载与任务中心已合并到 /download，旧地址保留重定向 */}
        <Route path="/tasks" element={<Navigate to="/download" replace />} />
        {/* 不带任务 ID 时给出指引，避免落到通配重定向（也用于生成 noindex 占位页） */}
        <Route path="/summary" element={<SummaryIndexView />} />
        <Route path="/summary/:jobId" element={<SummaryView />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </ToastProvider>
  )
}
