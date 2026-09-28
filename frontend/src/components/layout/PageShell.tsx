/**
 * 页面外壳：点阵背景 + 导航 + 内容 + 页脚。
 *
 * 所有视图共用，保证导航与页脚只写一次。
 * 同时负责检测后端可用性，工具链异常时在顶部给出警告条。
 */

import { useEffect, useState, type ReactNode } from 'react'
import { AlertTriangle, X } from 'lucide-react'

import { BackgroundDots } from './BackgroundDots'
import { Footer } from './Footer'
import { Navbar } from './Navbar'
import { health } from '@/lib/api'
import { cn } from '@/lib/cn'

interface PageShellProps {
  children: ReactNode
  /** 是否显示页脚。任务中心这类工具页可以关掉 */
  withFooter?: boolean
  className?: string
}

export function PageShell({ children, withFooter = true, className }: PageShellProps) {
  const [ffmpegWarning, setFfmpegWarning] = useState<string | null>(null)
  const [dismissed, setDismissed] = useState(false)

  // 启动时探一次后端健康状态。失败不阻塞页面，只是不显示警告。
  useEffect(() => {
    const controller = new AbortController()

    health(controller.signal)
      .then((data) => {
        if (!data.available) {
          setFfmpegWarning(
            data.ffmpeg.error ??
              '未检测到 ffmpeg/ffprobe，视频合并与音频提取会失败。请运行 scripts/setup.ps1 预下载。',
          )
        }
      })
      .catch(() => {
        // 后端起不来时页面本身也打不开，无需重复提示
      })

    return () => controller.abort()
  }, [])

  const showWarning = ffmpegWarning !== null && !dismissed

  return (
    <div className={cn('relative flex min-h-screen flex-col', className)}>
      <BackgroundDots />
      <Navbar />

      {showWarning && (
        <div className="border-b border-warning/30 bg-warning/10">
          <div className="mx-auto flex max-w-6xl items-start gap-3 px-4 py-3 sm:px-6">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
            <p className="flex-1 text-sm text-warning">{ffmpegWarning}</p>
            <button
              type="button"
              onClick={() => setDismissed(true)}
              className="shrink-0 text-warning/70 transition-colors duration-200 hover:text-warning"
              aria-label="关闭警告"
            >
              <X className="size-4" />
            </button>
          </div>
        </div>
      )}

      <main className="flex-1">{children}</main>
      {withFooter && <Footer />}
    </div>
  )
}
