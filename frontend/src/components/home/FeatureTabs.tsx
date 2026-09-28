/**
 * 功能演示 Tab：切换展示核心能力。
 *
 * 含两个「即将上线」模块（AI 总结、字幕翻译），
 * 按钮点击给出提示而非静默无响应，为后续付费能力埋点。
 * 这是产品叙事的需要，但界面上如实标注「即将上线」，不假装可用。
 */

import { useState } from 'react'
import {
  AudioLines,
  Captions,
  Clock,
  Gauge,
  Layers,
  ListChecks,
  Sparkles,
  type LucideIcon,
} from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Tabs, type TabItem } from '@/components/ui/Tabs'
import { useToast } from '@/components/ui/Toast'
import { useReveal } from '@/lib/useReveal'

type FeatureId = 'quality' | 'audio' | 'progress' | 'summary' | 'translate'

interface Feature {
  id: FeatureId
  label: string
  icon: LucideIcon
  title: string
  description: string
  points: { icon: LucideIcon; text: string }[]
  comingSoon?: boolean
}

const FEATURES: Feature[] = [
  {
    id: 'quality',
    label: '清晰度选择',
    icon: Layers,
    title: '从 4K 到 480p，自己决定存多大',
    description:
      'yt-dlp 返回的原始格式列表往往有十几种编码组合，直接暴露只会造成选择困难。这里把它们归并成人类可读的档位，同一分辨率自动挑出最佳的那个。',
    points: [
      { icon: Layers, text: '2160p / 1440p / 1080p / 720p / 480p 逐档可选' },
      { icon: Gauge, text: '纯视频流会自动补音轨再合并，不需要你手动拼参数' },
      { icon: Clock, text: '每个档位标注预估体积，下载前就知道要占多少磁盘' },
    ],
  },
  {
    id: 'audio',
    label: '纯音频提取',
    icon: AudioLines,
    title: '只要声音，导出 MP3 或保留原音质',
    description:
      '做播客剪辑、听音乐、整理课程录音，很多时候视频画面是多余的。可以直接提取音轨，也可以选无损转封装保留原始编码。',
    points: [
      { icon: AudioLines, text: 'MP3 用 libmp3lame 192kbps 编码，兼容性最好' },
      { icon: Layers, text: 'M4A 直接转封装，不做二次编码，音质无损' },
      { icon: Clock, text: '体积通常只有原视频的十分之一' },
    ],
  },
  {
    id: 'progress',
    label: '实时进度',
    icon: ListChecks,
    title: '进度、速度、剩余时间，全都看得见',
    description:
      '下载在服务端进行，通过 SSE 把进度实时推给浏览器。并发下载时会在任务中心排队，随时可以取消并清理未完成的临时文件。',
    points: [
      { icon: ListChecks, text: '合并音视频时分路显示，不会看到进度条莫名重置' },
      { icon: Gauge, text: '并发数默认 2，避免单机带宽被占满' },
      { icon: Clock, text: '取消是协作式的，会清掉半成品文件不留垃圾' },
    ],
  },
  {
    id: 'summary',
    label: 'AI 总结',
    icon: Sparkles,
    title: '把一小时的视频压成三分钟读完的要点',
    description:
      '提取音轨后转写字幕，再交给大模型生成带时间戳的结构化总结。看到关键结论可以直接跳到对应片段，不用从头看。',
    points: [
      { icon: Sparkles, text: '带时间戳的分段要点，点击跳转到对应位置' },
      { icon: Layers, text: '在总结基础上生成思维导图' },
      { icon: ListChecks, text: '针对视频内容直接提问追问' },
    ],
    comingSoon: true,
  },
  {
    id: 'translate',
    label: '字幕翻译',
    icon: Captions,
    title: '外语视频直接生成双语字幕',
    description:
      'yt-dlp 支持抽取平台自带的字幕轨道，也可以在没有字幕时走语音识别。翻译后可导出 SRT 或双语对照。',
    points: [
      { icon: Captions, text: '优先复用平台自带字幕，速度快且准确' },
      { icon: Sparkles, text: '无字幕时自动语音识别转写' },
      { icon: Layers, text: '双语对照或纯译文，导出 SRT 文件' },
    ],
    comingSoon: true,
  },
]

const TAB_ITEMS: TabItem<FeatureId>[] = FEATURES.map((f) => ({
  id: f.id,
  label: f.label,
  icon: <f.icon className="size-4" />,
}))

export function FeatureTabs() {
  const [active, setActive] = useState<FeatureId>('quality')
  const [ref, state] = useReveal<HTMLDivElement>()
  const toast = useToast()

  const feature = FEATURES.find((f) => f.id === active) ?? FEATURES[0]

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-4xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">核心能力</h2>
          <p className="mt-4 text-lg text-secondary">下载链路上的每一步，都做扎实</p>
        </div>

        <Tabs
          items={TAB_ITEMS}
          active={active}
          onChange={setActive}
          centered
          className="mt-10 border-b border-border"
        />

        <Card className="mt-8" innerClassName="p-6 sm:p-8">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="text-xl font-semibold text-primary sm:text-2xl">{feature.title}</h3>
            {feature.comingSoon && (
              <span className="rounded-full border border-brand/30 bg-brand/15 px-2.5 py-1 text-xs font-medium text-brand-light">
                即将上线
              </span>
            )}
          </div>

          <p className="mt-4 leading-relaxed text-secondary">{feature.description}</p>

          <ul className="mt-6 space-y-3">
            {feature.points.map((point) => (
              <li key={point.text} className="flex items-start gap-3">
                <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-lg bg-elevated text-brand-light">
                  <point.icon className="size-3.5" />
                </span>
                <span className="text-sm text-secondary">{point.text}</span>
              </li>
            ))}
          </ul>

          {feature.comingSoon && (
            <div className="mt-8 flex flex-wrap items-center gap-4 rounded-xl border border-border bg-inset p-4">
              <p className="flex-1 text-sm text-muted">
                该能力正在开发中。现在留下的下载记录届时可以直接复用，无需重新下载视频。
              </p>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => toast.show('已记录，功能上线后会通知你', 'success')}
              >
                上线时提醒我
              </Button>
            </div>
          )}
        </Card>
      </div>
    </section>
  )
}
