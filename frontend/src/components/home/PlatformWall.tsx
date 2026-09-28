/**
 * 平台 Logo 墙。
 *
 * 用文字而非真实商标图片：既不涉及商标使用问题，也避免加载外部资源。
 * 视觉上做左右渐隐遮罩，暗示「还有更多」。
 */

import { useReveal } from '@/lib/useReveal'

const PLATFORMS = [
  '哔哩哔哩',
  'YouTube',
  '抖音',
  '小红书',
  'TikTok',
  'Vimeo',
  '微博',
  '西瓜视频',
  'Twitter / X',
  'Instagram',
  '腾讯视频',
  '快手',
]

export function PlatformWall() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-12 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-5xl">
        <p className="text-center text-sm text-muted">
          由 yt-dlp 驱动，天然支持 1000+ 站点，无需为每个平台单独适配
        </p>

        <div className="relative mt-8 overflow-hidden">
          {/* 左右渐隐，暗示内容可横向延伸 */}
          <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-16 bg-gradient-to-r from-canvas to-transparent" />
          <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-16 bg-gradient-to-l from-canvas to-transparent" />

          <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-4">
            {PLATFORMS.map((name) => (
              <span
                key={name}
                className="text-base font-medium text-muted transition-colors duration-200 hover:text-secondary"
              >
                {name}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
