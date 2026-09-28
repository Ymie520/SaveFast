/**
 * 数字行：三个统计数字建立信任。
 *
 * 数字进入视口时用 requestAnimationFrame 递增（easeOutExpo，1.2 秒），
 * 只在首次可见时播放一次（见 docs/03-设计规范.md 第五节）。
 *
 * 注意：这里的数字是产品能力上限，不是真实使用量。
 * 不用「10 万+ 用户」这类无法核实的宣称，避免误导。
 */

import { useCountUp, useReveal } from '@/lib/useReveal'

interface StatItem {
  /** 目标数值 */
  value: number
  /** 后缀，如 "万+"、"+" */
  suffix: string
  /** 数值超过这个量级时按「万」显示 */
  label: string
  description: string
}

const STATS: StatItem[] = [
  { value: 1000, suffix: '+', label: '支持平台', description: 'yt-dlp 内置的站点提取器数量' },
  { value: 4, suffix: 'K', label: '最高画质', description: '平台提供多高就存多高，不做阉割' },
  { value: 24, suffix: ' 小时', label: '文件保留', description: '过期自动清理，可随时手动删除' },
]

function Stat({ item, delayMs }: { item: StatItem; delayMs: number }) {
  const [ref, value] = useCountUp(item.value)

  return (
    <div
      className="text-center"
      style={{ transitionDelay: `${delayMs}ms` }}
    >
      <p className="text-4xl font-bold tracking-tight text-primary md:text-5xl">
        <span ref={ref}>{value}</span>
        <span className="bg-gradient-to-r from-brand-light to-accent bg-clip-text text-transparent">
          {item.suffix}
        </span>
      </p>
      <p className="mt-2 text-sm font-medium text-primary">{item.label}</p>
      <p className="mt-1 text-xs text-muted">{item.description}</p>
    </div>
  )
}

export function StatsRow() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-16 sm:px-6">
      <div
        ref={ref}
        data-reveal={state}
        className="mx-auto grid max-w-4xl grid-cols-1 gap-10 sm:grid-cols-3"
      >
        {STATS.map((item, index) => (
          <Stat key={item.label} item={item} delayMs={index * 80} />
        ))}
      </div>
    </section>
  )
}
