import { cn } from '@/lib/cn'

/**
 * 静态品牌标识。
 *
 * 图形由视频播放窗口、播放符号和下载箭头组成，表达 SaveFast 的核心用途。
 * 进入网站后的主入口由「使用」导航和根路径负责，Logo 只承担品牌识别。
 */
export function Logo({ className }: { className?: string }) {
  return (
    <div className={cn('savefast-logo inline-flex items-center gap-2', className)} aria-label="SaveFast">
      <span className="savefast-logo-mark flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand text-surface" aria-hidden="true">
        <svg viewBox="0 0 200 200" className="size-7" fill="currentColor" aria-hidden="true">
          <path d="M28 29h125c6 0 11 5 11 11v50h-18V47H34v105h76v18H28c-7 0-12-5-12-12V41c0-7 5-12 12-12Z" />
          <path fillRule="evenodd" d="M75 67c-3-2-6 0-6 4v54c0 5 5 7 9 4l37-27c4-3 4-9 0-12L78 68c-1-1-2-1-3-1Zm7 21 15 11-15 11V88Z" />
          <path d="M150 102c-5 0-9 4-9 9v31l-10-10-13 13 25 25c4 4 10 4 14 0l25-25-13-13-10 10v-31c0-5-4-9-9-9Z" />
        </svg>
      </span>
      <span className="text-lg font-bold tracking-tight text-primary">SaveFast</span>
    </div>
  )
}
