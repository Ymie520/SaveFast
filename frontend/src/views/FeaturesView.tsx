import { AudioLines, Captions, Gauge, HardDriveDownload, Layers, ListChecks, MonitorSmartphone, ShieldCheck, Sparkles, Timer, type LucideIcon } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, SectionHeading } from '@/components/ui/Card'

interface FeatureItem { icon: LucideIcon; title: string; description: string }
const AVAILABLE: FeatureItem[] = [
  { icon: Layers, title: '解析与清晰度选择', description: '把复杂格式归并成清晰度档位，支持视频、MP3 和 M4A。' },
  { icon: AudioLines, title: '音频提取', description: '自动处理音视频合并，也可以只保存音轨。' },
  { icon: Captions, title: '字幕内嵌', description: 'B站 与 YouTube 的自带字幕可直接写进下载的视频，播放时可切换字幕轨；也可以单独导出 VTT 或 SRT。' },
  { icon: Sparkles, title: 'AI 视频总结', description: '用视频自带字幕生成一句话结论、结构化摘要和带时间戳的章节，可导出 Markdown。' },
  { icon: ListChecks, title: '任务进度', description: '查看速度、剩余时间和处理阶段，并支持取消任务。' },
  { icon: ShieldCheck, title: '本地隐私', description: '服务运行在自己的电脑上，文件直接写入本地磁盘。' },
  { icon: MonitorSmartphone, title: '手机也能用', description: '响应式页面适配手机和桌面端，入口保持清晰。' },
]
const COMING_SOON: FeatureItem[] = [
  { icon: Captions, title: '字幕翻译', description: '将平台字幕或转写内容转换为双语字幕文件。' },
  { icon: Gauge, title: '批量处理', description: '为创作者提供队列、并发和命名规则能力。' },
]

export function FeaturesView() {
  const navigate = useNavigate()
  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-14 sm:px-6 lg:px-8">
      <SectionHeading eyebrow="功能特性" title="清晰、快速、可控的视频下载" subtitle="所有页面共享同一套轻量蓝白界面，当前可用能力和后续规划一目了然。" />
      <section className="mt-12 rounded-3xl bg-inset px-5 py-8 sm:px-8"><div className="flex flex-wrap items-end justify-between gap-3"><div><Badge tone="accent">当前可用</Badge><h2 className="mt-3 text-2xl font-bold text-primary">下载链路已经准备好</h2></div><Button onClick={() => navigate('/')}>开始解析</Button></div><div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{AVAILABLE.map((item) => <FeatureCard key={item.title} item={item} />)}</div></section>
      <section className="mt-8 rounded-3xl bg-inset px-5 py-8 sm:px-8"><div><Badge tone="brand">即将上线</Badge><h2 className="mt-3 text-2xl font-bold text-primary">下一阶段的能力方向</h2><p className="mt-3 text-base text-secondary">当前页面只做产品说明，不代表这些功能已经提供服务。</p></div><div className="mt-7 grid gap-4 md:grid-cols-2">{COMING_SOON.map((item) => <FeatureCard key={item.title} item={item} comingSoon />)}</div></section>
      <Card className="mt-8" innerClassName="flex flex-col items-start justify-between gap-4 p-6 sm:flex-row sm:items-center"><div><h2 className="text-lg font-semibold text-primary">现在就保存一个视频</h2><p className="mt-1.5 text-sm leading-relaxed text-secondary">无需注册，解析和下载产物都在本机完成。</p></div><Button trailingIcon={<HardDriveDownload className="size-4" />} onClick={() => navigate('/')}>打开视频解析</Button></Card>
    </div>
  </PageShell>

  function FeatureCard({ item, comingSoon = false }: { item: FeatureItem; comingSoon?: boolean }) {
    return <Card plain className="h-full" innerClassName="h-full p-5"><div className="flex size-11 items-center justify-center rounded-xl bg-brand/10 text-brand"><item.icon className="size-5" /></div><div className="mt-4 flex items-center gap-2"><h3 className="text-base font-semibold text-primary">{item.title}</h3>{comingSoon && <Timer className="size-4 text-muted" aria-label="即将上线" />}</div><p className="mt-2 text-sm leading-relaxed text-secondary">{item.description}</p></Card>
  }
}

export default FeaturesView
