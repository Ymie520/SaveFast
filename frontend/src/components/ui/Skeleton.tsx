/**
 * 骨架屏与空状态组件。
 *
 * 解析链接时用骨架屏占位，比转圈更能表达「正在获取内容」。
 */

import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

/** 基础骨架块：微弱的紫色脉冲 */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-lg bg-elevated', className)} aria-hidden="true" />
}

/** 解析结果卡的骨架屏 */
export function ParseSkeleton() {
  return (
    <div className="glow-ring rounded-2xl p-px">
      <div className="rounded-[15px] bg-surface p-6">
        <div className="flex flex-col gap-5 sm:flex-row">
          <Skeleton className="aspect-video w-full shrink-0 sm:w-48" />
          <div className="flex-1 space-y-3">
            <Skeleton className="h-6 w-4/5" />
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="h-4 w-1/4" />
          </div>
        </div>
        <div className="mt-6 space-y-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      </div>
    </div>
  )
}

/** 通用空状态：图标 + 标题 + 说明 + 可选操作 */
export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-2xl border border-border bg-surface/50 px-6 py-16 text-center',
        className,
      )}
    >
      {icon && (
        <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-elevated text-muted">
          {icon}
        </div>
      )}
      <h3 className="text-lg font-semibold text-primary">{title}</h3>
      {description && <p className="mt-2 max-w-sm text-sm text-secondary">{description}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}
