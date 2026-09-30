/**
 * 应用根组件与路由表。
 *
 * 营销内容拆分为首页、功能中心和会员方案；下载器与任务中心保持独立工具页。
 */

import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { ToastProvider } from '@/components/ui/Toast'
import { DownloadView } from '@/views/DownloadView'
import { FeaturesView } from '@/views/FeaturesView'
import { HomeView } from '@/views/HomeView'
import { PlansView } from '@/views/PlansView'
import { SummaryView } from '@/views/SummaryView'
import { TasksView } from '@/views/TasksView'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomeView />} />
          <Route path="/features" element={<FeaturesView />} />
          <Route path="/plans" element={<PlansView />} />
          <Route path="/download" element={<DownloadView />} />
          <Route path="/tasks" element={<TasksView />} />
          <Route path="/summary/:jobId" element={<SummaryView />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  )
}
