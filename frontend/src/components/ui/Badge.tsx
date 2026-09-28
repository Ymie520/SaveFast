/**
 * 状态徽章组件。
 *
 * 深色主题下用低饱和底色 + 高亮文字的组合，
 * 避免大面积纯色块破坏层次感。
 */

import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

type Tone = 'brand' | 'accent' | 'danger' | 'warning' | 'neutral'

const TONE_STYLES: Record<Tone, string> = {
  brand: 'bg-brand/15 text-brand-light border-brand/25',
  accent: 'bg-accent/15 text-accent border-accent/25',
  danger: 'bg-danger/15 text-danger border-danger/25',
  warning: 'bg-warning/15 text-warning border-warning/25',
  neutral: 'bg-elevated text-secondary border-border',
}

interface BadgeProps {
  children: ReactNode
  tone?: Tone
  className?: string
  /** 左侧小圆点，用于状态指示 */
  dot?: boolean
  /** 圆点是否脉动，用于「进行中」的状态 */
  pulse?: boolean
}

export function Badge({ children, tone = 'neutral', className, dot = false, pulse = false }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium',
        TONE_STYLES[tone],
        className,
      )}
    >
      {dot && (
        <span className="relative flex size-1.5">
          {pulse && (
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />
          )}
          <span className="relative inline-flex size-1.5 rounded-full bg-current" />
        </span>
      )}
      {children}
    </span>
  )
}
