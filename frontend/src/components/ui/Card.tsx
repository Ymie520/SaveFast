import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

interface CardProps { children: ReactNode; className?: string; innerClassName?: string; interactive?: boolean; plain?: boolean }

/**
 * 通用卡片。
 *
 * plain 表示「无边框、无阴影」的平铺形态：用于页面里已经嵌在白色区块内的次级卡片，
 * 避免出现「卡片套卡片」的双层描边。
 */
export function Card({ children, className, innerClassName, interactive = false, plain = false }: CardProps) {
  return <div className={cn('rounded-2xl transition duration-200', !plain && 'border border-border bg-surface shadow-sm', interactive && 'hover:-translate-y-0.5 hover:border-border-strong', className)}>
    <div className={cn('bg-surface p-5', plain ? 'rounded-xl' : 'rounded-2xl', innerClassName)}>{children}</div>
  </div>
}

export function SectionHeading({ eyebrow, title, subtitle, className, align = 'center' }: { eyebrow?: string; title: ReactNode; subtitle?: ReactNode; className?: string; align?: 'center' | 'left' }) {
  return <div className={cn('max-w-3xl', align === 'center' ? 'mx-auto text-center' : 'text-left', className)}>
    {eyebrow && <p className="mb-3 text-sm font-medium tracking-wide text-brand uppercase">{eyebrow}</p>}
    <h2 className="text-3xl font-bold text-primary sm:text-4xl">{title}</h2>
    {subtitle && <p className="mt-4 text-base leading-relaxed text-secondary">{subtitle}</p>}
  </div>
}
