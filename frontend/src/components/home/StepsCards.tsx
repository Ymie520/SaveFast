/**
 * 三步流程卡：01 / 02 / 03 编号。
 *
 * 用大号渐隐数字做视觉锚点，卡片数量少但要撑住版面。
 */

import { Link, ListChecks, Play } from 'lucide-react'

import { useReveal } from '@/lib/useReveal'

const STEPS = [
  {
    index: '01',
    icon: Link,
    title: '粘贴链接',
    description: '从浏览器地址栏复制视频页链接，粘进输入框。支持 1000+ 平台，不用管是哪个站。',
  },
  {
    index: '02',
    icon: Play,
    title: '选清晰度',
    description: '解析出标题、封面、时长与可选档位。想要 4K 还是要纯音频，自己定。',
  },
  {
    index: '03',
    icon: ListChecks,
    title: '下载与追踪',
    description: '立即下载或丢进任务中心排队。进度、速度、剩余时间实时可见，随时可取消。',
  },
]

export function StepsCards() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-5xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">三步存好一个视频</h2>
          <p className="mt-4 text-lg text-secondary">不需要装软件，不需要学命令行参数</p>
        </div>

        <div className="mt-14 grid gap-6 md:grid-cols-3">
          {STEPS.map((step) => (
            <div
              key={step.index}
              className="group relative rounded-2xl border border-border bg-surface/60 p-6 transition duration-200 hover:-translate-y-0.5 hover:border-border-strong"
            >
              {/* 大号编号作为视觉锚点，低透明度避免喧宾夺主 */}
              <span
                className="pointer-events-none absolute top-4 right-5 text-5xl font-bold text-brand/12 select-none"
                aria-hidden="true"
              >
                {step.index}
              </span>

              <span className="flex size-11 items-center justify-center rounded-xl bg-gradient-to-br from-brand/25 to-accent/15 text-brand-light">
                <step.icon className="size-5" />
              </span>

              <h3 className="mt-5 text-lg font-semibold text-primary">{step.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-secondary">{step.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
