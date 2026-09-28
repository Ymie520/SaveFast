/**
 * 核心功能网格。
 *
 * 六个短卡片，与上方的功能 Tab 形成「详略互补」：
 * Tab 讲深，网格讲广。
 */

import {
  Cookie,
  Film,
  HardDriveDownload,
  MonitorSmartphone,
  ShieldCheck,
  Timer,
  type LucideIcon,
} from 'lucide-react'

import { useReveal } from '@/lib/useReveal'

interface GridItem {
  icon: LucideIcon
  title: string
  description: string
}

const ITEMS: GridItem[] = [
  {
    icon: Film,
    title: '音视频自动合并',
    description:
      '高清视频通常音视频分离，服务端用 ffmpeg 自动合并成一个能直接播放的 MP4，不需要你做任何处理。',
  },
  {
    icon: HardDriveDownload,
    title: '断点续传',
    description: '文件下发支持 Range 请求，浏览器可以分段拉取，播放器也能拖动进度条边下边看。',
  },
  {
    icon: Timer,
    title: '过期自动清理',
    description: '下载产物按任务分目录存放，默认保留 24 小时。过期自动删除，也可以随时手动清掉。',
  },
  {
    icon: MonitorSmartphone,
    title: '手机电脑都能用',
    description: '响应式布局，同一套代码适配手机与桌面。手机访问时输入框与按钮自动堆叠。',
  },
  {
    icon: ShieldCheck,
    title: '本机运行',
    description: '服务跑在你自己电脑上，下载产物直接落本机磁盘，不经过任何第三方服务器。',
  },
  {
    icon: Cookie,
    title: '诚实说明限制',
    description:
      'B站 1080P 以上需要登录 Cookie，本期不做自动登录，会回退到免登录档位并明确告知原因，而不是静默失败。',
  },
]

export function FeatureGrid() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-5xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">还有这些细节</h2>
          <p className="mt-4 text-lg text-secondary">工具类产品的好坏，藏在不起眼的地方</p>
        </div>

        <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {ITEMS.map((item) => (
            <div
              key={item.title}
              className="group rounded-2xl border border-border bg-surface/60 p-5 transition duration-200 hover:-translate-y-0.5 hover:border-border-strong hover:bg-surface"
            >
              <span className="flex size-10 items-center justify-center rounded-xl bg-elevated text-brand-light transition-colors duration-200 group-hover:text-accent">
                <item.icon className="size-[18px]" />
              </span>
              <h3 className="mt-4 text-base font-semibold text-primary">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-secondary">{item.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
