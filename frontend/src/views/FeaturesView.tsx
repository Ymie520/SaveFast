import { AudioLines, Captions, Gauge, HardDriveDownload, Layers, ListChecks, MonitorSmartphone, ShieldCheck, Sparkles, Timer, type LucideIcon } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

interface FeatureItem {
  icon: LucideIcon
  title: string
  description: string
}

const DOWNLOAD_FEATURES: FeatureItem[] = [
  { icon: Layers, title: '解析与清晰度选择', description: '把复杂格式归并成清晰度档位，支持视频、MP3 和 M4A。' },
  { icon: AudioLines, title: '音频提取', description: '自动处理音视频合并，也可以只保存音轨。' },
  { icon: ListChecks, title: '任务进度', description: '查看速度、剩余时间和处理阶段，并支持取消任务。' },
  { icon: ShieldCheck, title: '本地文件控制', description: '下载产物写入运行服务的机器，任务和文件可手动删除。' },
]

const INSIGHT_FEATURES: FeatureItem[] = [
  { icon: Captions, title: '字幕内嵌与导出', description: '使用 B站、YouTube 等平台自带字幕，可写进视频，也可导出 VTT、SRT 或 TXT。' },
  { icon: Sparkles, title: 'AI 视频总结', description: '基于平台字幕生成一句话结论、结构化摘要和带时间戳的章节，并可导出 Markdown。' },
  { icon: MonitorSmartphone, title: '响应式页面', description: '手机和桌面端都能完成解析、下载与查看结果，入口保持清晰。' },
]

const COMING_SOON: FeatureItem[] = [
  { icon: Captions, title: '字幕翻译', description: '未来基于平台提供的字幕生成双语字幕文件，不把语音转写作为来源。' },
  { icon: Gauge, title: '批量处理', description: '未来提供批量链接、队列、并发和命名规则能力。' },
]

function FeatureCard({ item, comingSoon = false }: { item: FeatureItem; comingSoon?: boolean }) {
  return (
    <Card className="h-full" innerClassName="h-full p-5">
      <div className="flex items-start gap-3.5">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-elevated text-brand"><item.icon className="size-5" /></div>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="text-base font-semibold text-primary">{item.title}</h3>
            {comingSoon && <Timer className="size-4 shrink-0 text-muted" aria-label="即将上线" />}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-secondary">{item.description}</p>
        </div>
      </div>
    </Card>
  )
}

function FeatureGroup({ label, title, items }: { label: string; title: string; items: FeatureItem[] }) {
  return (
    <section className="grid gap-5 border-t border-border pt-6 lg:grid-cols-[12rem_minmax(0,1fr)] lg:gap-10">
      <div>
        <p className="text-sm font-semibold text-brand">{label}</p>
        <h2 className="mt-1.5 text-xl font-semibold text-primary">{title}</h2>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {items.map((item) => <FeatureCard key={item.title} item={item} />)}
      </div>
    </section>
  )
}

export function FeaturesView() {
  const navigate = useNavigate()

  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
      <div className="grid gap-6 border-b border-border pb-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-end">
        <div>
          <p className="text-sm font-semibold text-brand">功能</p>
          <h1 className="mt-2 max-w-2xl text-3xl font-bold leading-tight text-primary sm:text-4xl">清晰、快速、可控的视频工作流</h1>
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-secondary">从下载到 AI 解读，当前可用能力和后续规划分开呈现，不用猜哪些功能已经可以使用。</p>
        </div>
        <div className="border-l-2 border-brand/30 pl-4 text-sm leading-relaxed text-secondary">
          <Badge tone="accent">当前版本</Badge>
        <p className="mt-2">登录后按北京时间使用每日功能次数，Plus 与 Pro 提供更高额度。</p>
        </div>
      </div>

      <div className="mt-8 space-y-8">
        <FeatureGroup label="01 · 下载" title="先把需要的文件保存好" items={DOWNLOAD_FEATURES} />
        <FeatureGroup label="02 · 解读" title="再从字幕里提取重点" items={INSIGHT_FEATURES} />

        <section className="grid gap-5 border-t border-border pt-6 lg:grid-cols-[12rem_minmax(0,1fr)] lg:gap-10">
          <div>
            <Badge tone="brand">规划中</Badge>
            <h2 className="mt-2 text-xl font-semibold text-primary">下一阶段</h2>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {COMING_SOON.map((item) => <FeatureCard key={item.title} item={item} comingSoon />)}
          </div>
        </section>
      </div>

      <section className="mt-10 flex flex-col gap-5 rounded-2xl bg-primary px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-7">
        <div>
          <p className="text-sm font-semibold text-accent">现在就试</p>
          <h2 className="mt-1.5 text-xl font-semibold text-surface">先保存一个视频，再决定要不要深入解读</h2>
          <p className="mt-1 text-sm leading-relaxed text-surface/70">下载、字幕和 AI 解读共用同一套任务记录。</p>
        </div>
        <Button variant="secondary" onClick={() => navigate('/download')} trailingIcon={<HardDriveDownload className="size-4" />}>开始使用</Button>
      </section>
    </div>
  </PageShell>
}

export default FeaturesView
