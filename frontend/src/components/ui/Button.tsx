/**
 * 按钮组件。
 *
 * 三个变体见 docs/03-设计规范.md 第四节：
 *   - primary：页面主行动（解析、下载），渐变紫底 + 悬停辉光
 *   - secondary：次要操作（取消、复制），抬升底色 + 描边
 *   - ghost：导航与图标按钮，透明底
 *
 * 交互统一为 hover:scale-[1.02] / active:scale-[0.97] / duration-200。
 * 禁用态移除所有悬停变换，避免「看起来可点」的误导。
 */

import type { ButtonHTMLAttributes, ReactNode } from 'react'

import { cn } from '@/lib/cn'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md' | 'lg'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  /** 左侧图标 */
  icon?: ReactNode
  /** 右侧图标 */
  trailingIcon?: ReactNode
  /** 加载态：显示旋转指示器并禁止点击 */
  loading?: boolean
  fullWidth?: boolean
}

const VARIANT_STYLES: Record<Variant, string> = {
  primary:
    'bg-gradient-to-r from-brand to-brand-light text-canvas font-semibold shadow-md hover:shadow-glow',
  secondary: 'bg-elevated border border-border text-primary hover:border-border-strong',
  ghost: 'bg-transparent text-secondary hover:text-primary hover:bg-elevated/60',
  danger: 'bg-danger/15 text-danger border border-danger/30 hover:bg-danger/25',
}

const SIZE_STYLES: Record<Size, string> = {
  sm: 'h-9 px-4 text-sm rounded-lg gap-1.5',
  md: 'h-11 px-6 text-sm rounded-xl gap-2',
  lg: 'h-14 px-8 text-base rounded-xl gap-2.5',
}

export function Button({
  variant = 'primary',
  size = 'md',
  icon,
  trailingIcon,
  loading = false,
  fullWidth = false,
  className,
  children,
  disabled,
  type = 'button',
  ...rest
}: ButtonProps) {
  const isDisabled = disabled || loading

  return (
    <button
      type={type}
      disabled={isDisabled}
      className={cn(
        'inline-flex items-center justify-center whitespace-nowrap',
        'transition-all duration-200 select-none',
        !isDisabled && 'hover:scale-[1.02] active:scale-[0.97]',
        isDisabled && 'opacity-50 cursor-not-allowed',
        VARIANT_STYLES[variant],
        SIZE_STYLES[size],
        fullWidth && 'w-full',
        className,
      )}
      {...rest}
    >
      {loading ? <Spinner /> : icon}
      {children}
      {!loading && trailingIcon}
    </button>
  )
}

/** 按钮内联的旋转指示器 */
function Spinner() {
  return (
    <svg
      className="size-4 animate-spin"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
      <path
        className="opacity-90"
        fill="currentColor"
        d="M12 2a10 10 0 0 1 10 10h-3a7 7 0 0 0-7-7V2z"
      />
    </svg>
  )
}
