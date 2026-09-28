/**
 * 使用场景区块。
 *
 * 原计划这里是「用户评价」，但本项目是本机自用工具，
 * 编造用户姓名与引语属于虚构内容，一旦将来公网部署会构成误导。
 * 因此改为呈现真实的使用场景，同样起到「让访客对号入座」的作用。
 * 若后续有了真实用户反馈，把 SCENARIOS 换成引语数组即可。
 */

import { GraduationCap, Music, Scissors, TrendingUp, type LucideIcon } from 'lucide-react'

import { useReveal } from '@/lib/useReveal'

interface Scenario {
  icon: LucideIcon
  /** 场景标题 */
  title: string
  /** 具体诉求 */
  need: string
  /** 用到的能力 */
  solution: string
}

const SCENARIOS: Scenario[] = [
  {
    icon: GraduationCap,
    title: '存课程与讲座',
    need: '平台的课程有有效期，过期就看不到了，想留一份本地备份慢慢看。',
    solution: '选 1080p 存成 MP4，任务中心排队下载，几十讲的合集也能一次挂上。',
  },
  {
    icon: Scissors,
    title: '剪视频找素材',
    need: '需要特定画质的片段做二次创作，或者只要背景音乐不要画面。',
    solution: '逐档清晰度可选，还能单独导出纯音频 MP3，体积只有原视频的十分之一。',
  },
  {
    icon: Music,
    title: '整理音频资料',
    need: '播客、访谈、有声书，通勤时想离线听，不想开着视频耗流量。',
    solution: '直接提取音轨，选 M4A 转封装可保留原始编码，不做二次压缩。',
  },
  {
    icon: TrendingUp,
    title: '做内容研究',
    need: '要拆解同行的爆款视频，需要反复拉片看节奏与文案结构。',
    solution: '本地文件可任意拖动进度、逐帧回看，不受平台播放器限制。',
  },
]

export function Testimonials() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-5xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">你会用它做什么</h2>
          <p className="mt-4 text-lg text-secondary">四种最常见的使用场景</p>
        </div>

        <div className="mt-14 grid gap-5 sm:grid-cols-2">
          {SCENARIOS.map((item) => (
            <div
              key={item.title}
              className="rounded-2xl border border-border bg-surface/60 p-6 transition duration-200 hover:border-border-strong"
            >
              <div className="flex items-center gap-3">
                <span className="flex size-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand/25 to-accent/15 text-brand-light">
                  <item.icon className="size-[18px]" />
                </span>
                <h3 className="text-base font-semibold text-primary">{item.title}</h3>
              </div>

              <p className="mt-4 text-sm leading-relaxed text-secondary">{item.need}</p>

              <div className="mt-4 border-t border-border pt-4">
                <p className="text-xs font-medium tracking-wide text-muted uppercase">怎么解决</p>
                <p className="mt-1.5 text-sm leading-relaxed text-brand-light">{item.solution}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
