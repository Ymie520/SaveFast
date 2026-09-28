/**
 * 应用根组件与路由表。
 *
 * 三个视图对应 docs/02-方案设计.md 第一节的架构图：
 *   /          首页营销页
 *   /download  下载器
 *   /tasks     任务中心
 */

import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { ToastProvider } from '@/components/ui/Toast'
import { DownloadView } from '@/views/DownloadView'
import { HomeView } from '@/views/HomeView'
import { TasksView } from '@/views/TasksView'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomeView />} />
          <Route path="/download" element={<DownloadView />} />
          <Route path="/tasks" element={<TasksView />} />
          {/* 未知路径统一回到首页，避免出现空白页 */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  )
}
