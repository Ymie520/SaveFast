/**
 * 卡片组件。
 *
 * 用「渐变发光边框」手法：外层容器做渐变底，内层做卡片底，
 * 形成一圈从亮到透明的描边。内层圆角比外层少 1px，
 * 否则边缘会露出缝隙（见 docs/03-设计规范.md 第三节）。
 */

import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

interface CardProps {
  children: ReactNode
  className?: string
  /** 内层容器的额外类名，用于控制内边距等 */
  innerClassName?: string
  /** 是否可点击：悬停时描边变亮并轻微上移 */
  interactive?: boolean
  /** 关闭渐变发光边框，改用普通描边。用于大面积面板避免视觉噪音 */
  plain?: boolean
}

export function Card({
  children,
  className,
  innerClassName,
  interactive = false,
  plain = false,
}: CardProps) {
  if (plain) {
    return (
      <div
        className={cn(
          'rounded-2xl border border-border bg-surface transition duration-200',
          interactive && 'hover:border-border-strong hover:-translate-y-0.5 cursor-pointer',
          className,
        )}
      >
        {children}
      </div>
    )
  }

  return (
    <div
      className={cn(
        'glow-ring rounded-2xl p-px transition duration-200',
        interactive && 'hover:-translate-y-0.5 cursor-pointer',
        className,
      )}
    >
      <div
        className={cn(
          // 内层圆角比外层少 1px：rounded-2xl 是 16px，这里用 15px
          'h-full rounded-[15px] bg-surface p-6 transition duration-200',
          interactive && 'group-hover:bg-elevated',
          innerClassName,
        )}
      >
        {children}
      </div>
    </div>
  )
}

/** 区块标题 + 副标题的统一排版 */
export function SectionHeading({
  eyebrow,
  title,
  subtitle,
  className,
  align = 'center',
}: {
  eyebrow?: string
  title: ReactNode
  subtitle?: ReactNode
  className?: string
  align?: 'center' | 'left'
}) {
  return (
    <div
      className={cn(
        'max-w-2xl',
        align === 'center' ? 'mx-auto text-center' : 'text-left',
        className,
      )}
    >
      {eyebrow && (
        <p className="mb-3 text-sm font-medium tracking-wide text-brand-light uppercase">
          {eyebrow}
        </p>
      )}
      <h2 className="text-3xl font-bold text-primary md:text-4xl">{title}</h2>
      {subtitle && <p className="mt-4 text-lg text-secondary md:text-xl">{subtitle}</p>}
    </div>
  )
}
