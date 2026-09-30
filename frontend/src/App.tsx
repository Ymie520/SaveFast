/**
 * 应用根组件与路由表。
 *
 * 根路径 `/`、`/download` 和 `/home` 共用带宣传语的使用主界面，
 * 解析下载与任务中心通过页内 Tab 合并；旧的 `/tasks` 保留为重定向。
 */

import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { ToastProvider } from '@/components/ui/Toast'
import { FaqView } from '@/views/FaqView'
import { FeaturesView } from '@/views/FeaturesView'
import { HomeView } from '@/views/HomeView'
import { PlansView } from '@/views/PlansView'
import { SummaryView } from '@/views/SummaryView'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomeView />} />
          <Route path="/home" element={<HomeView />} />
          <Route path="/features" element={<FeaturesView />} />
          <Route path="/plans" element={<PlansView />} />
          <Route path="/download" element={<HomeView />} />
          <Route path="/faq" element={<FaqView />} />
          {/* 解析下载与任务中心已合并到 /download，旧地址保留重定向 */}
          <Route path="/tasks" element={<Navigate to="/download" replace />} />
          <Route path="/summary/:jobId" element={<SummaryView />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  )
}
