/**
 * 进度条组件。
 *
 * 两种形态（见 `docs/开发文档.md` 第三部分与第四部分第 9 条）：
 *   - 确定进度：progress 为 0-100，品牌蓝到浅蓝的渐变填充 + 斜条纹流动光效
 *   - 不确定进度：progress 为 null（total_bytes 未知，如 HLS 直播流），
 *     改左右往复动画，避免显示误导性的百分比
 */

import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

interface ProgressBarProps {
  /** 百分比 0-100；传 null 表示总量未知，渲染不确定进度 */
  value: number | null
  className?: string
  /** 高度类，默认 h-2 */
  heightClass?: string
}

export function ProgressBar({ value, className, heightClass = 'h-2' }: ProgressBarProps) {
  const indeterminate = value === null
  // 夹紧到 0-100，防止后端传入异常值导致视觉溢出
  const clamped = indeterminate ? 0 : Math.min(Math.max(value, 0), 100)

  return (
    <div
      className={cn('relative w-full overflow-hidden rounded-full bg-inset', heightClass, className)}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={indeterminate ? undefined : Math.round(clamped)}
      aria-label={indeterminate ? '进度未知' : `已完成 ${Math.round(clamped)}%`}
    >
      {indeterminate ? (
        <div className="animate-indeterminate h-full w-full origin-left rounded-full bg-gradient-to-r from-brand to-accent" />
      ) : (
        <div
          className="relative h-full rounded-full bg-gradient-to-r from-brand to-accent transition-[width] duration-500 ease-out"
          style={{ width: `${clamped}%` }}
        >
          {/* 流动光效：半透明白色斜条纹水平循环移动 */}
          <div
            className="animate-shimmer absolute inset-0 rounded-full opacity-40"
            style={{
              backgroundImage:
                'linear-gradient(115deg, transparent 30%, rgba(255,255,255,0.75) 50%, transparent 70%)',
              backgroundSize: '2rem 100%',
            }}
          />
        </div>
      )}
    </div>
  )
}

/**
 * 环形进度，用于下载器视图的主进度显示。
 *
 * 不确定进度时渲染一段旋转的圆弧。
 */
export function ProgressRing({
  value,
  size = 128,
  strokeWidth = 8,
  className,
  children,
}: {
  value: number | null
  size?: number
  strokeWidth?: number
  className?: string
  children?: ReactNode
}) {
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const indeterminate = value === null
  const clamped = indeterminate ? 0 : Math.min(Math.max(value, 0), 100)

  // 让进度从 12 点方向开始顺时针增长
  const dashOffset = circumference * (1 - clamped / 100)

  return (
    <div className={cn('relative inline-flex items-center justify-center', className)}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <defs>
          <linearGradient id="ring-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="var(--color-brand)" />
            <stop offset="100%" stopColor="var(--color-accent)" />
          </linearGradient>
        </defs>

        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--color-border)"
          strokeWidth={strokeWidth}
        />

        {indeterminate ? (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="url(#ring-gradient)"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={`${circumference * 0.25} ${circumference * 0.75}`}
            className="origin-center animate-spin"
            style={{ animationDuration: '1.4s' }}
          />
        ) : (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="url(#ring-gradient)"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            className="transition-[stroke-dashoffset] duration-500 ease-out"
          />
        )}
      </svg>

      {children && (
        <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
      )}
    </div>
  )
}
