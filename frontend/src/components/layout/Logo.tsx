import { cn } from '@/lib/cn'

/**
 * 静态品牌标识。
 *
 * 进入网站后的主入口由「使用」导航和根路径负责，Logo 只承担品牌识别，
 * 不再绑定页面跳转，避免用户误以为它会打开另一套首页。
 */
export function Logo({ className }: { className?: string }) {
  return (
    <div className={cn('inline-flex items-center gap-2', className)} aria-label="VidGrab">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand text-surface" aria-hidden="true">
        <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="8" />
          <path d="M12 8v4l2.5 2" />
        </svg>
      </span>
      <span className="text-lg font-bold tracking-tight text-primary">VidGrab</span>
    </div>
  )
}
