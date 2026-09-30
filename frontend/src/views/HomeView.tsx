import { useState } from 'react'
import { Bot, Clapperboard, Globe2, Smartphone, Zap } from 'lucide-react'

import { Hero } from '@/components/home/Hero'
import { InlineDownloader } from '@/components/home/InlineDownloader'
import { PageShell } from '@/components/layout/PageShell'
import { ParseSkeleton } from '@/components/ui/Skeleton'
import type { ParseResponse } from '@/lib/types'

const FEATURES = [
  { icon: Globe2, title: '支持多平台', description: 'YouTube、Bilibili、抖音、TikTok 等站点均可解析。', tone: 'bg-brand/10 text-brand' },
  { icon: Zap, title: '极速解析下载', description: '粘贴链接，自动匹配可用格式，快速进入下载。', tone: 'bg-warning/10 text-warning' },
  { icon: Smartphone, title: '手机也能用', description: '响应式页面适配手机浏览器，随时访问本机服务。', tone: 'bg-success/10 text-success' },
  { icon: Clapperboard, title: '多种清晰度', description: '支持不同画质与纯音频，满足不同保存需求。', tone: 'bg-brand/10 text-brand' },
  { icon: Bot, title: '字幕与 AI 总结', description: '提取 VTT/SRT 字幕，并用字幕生成带时间戳的章节总结。', tone: 'bg-brand/10 text-brand' },
]

export function HomeView() {
  const [parsed, setParsed] = useState<ParseResponse | null>(null)
  const [parsing, setParsing] = useState(false)
  return <PageShell>
    <Hero onParsed={setParsed} onParsingChange={setParsing} />
    {parsing && <div className="mx-auto max-w-page px-4 py-8 sm:px-6 lg:px-8"><ParseSkeleton /></div>}
    {!parsing && parsed && <InlineDownloader key={parsed.url + parsed.title} parsed={parsed} />}
    <section className="px-4 py-16 sm:px-6 sm:py-20 lg:px-8">
      <div className="mx-auto max-w-page">
        <div className="mx-auto max-w-3xl text-center">
          <h2 className="text-3xl font-bold text-primary sm:text-4xl">为什么选择 <span className="text-brand">VidGrab</span> 视频下载器</h2>
          <p className="mt-4 text-base leading-relaxed text-secondary">简单、快速、清晰的在线视频下载体验，字幕内嵌与 AI 总结也已可用</p>
        </div>
        <div className="mt-12 grid gap-4 text-left sm:grid-cols-2 lg:grid-cols-5">
          {FEATURES.map((item) => (
            <div key={item.title} className="rounded-2xl border border-border bg-white p-5 shadow-sm">
              <span className={`flex size-12 items-center justify-center rounded-xl ${item.tone}`}><item.icon className="size-6" /></span>
              <h3 className="mt-5 text-base font-semibold text-primary">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-secondary">{item.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  </PageShell>
}
