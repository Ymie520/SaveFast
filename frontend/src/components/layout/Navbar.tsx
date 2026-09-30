import { useEffect, useState } from 'react'
import { Menu, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'

import { Logo } from './Logo'
import { Button } from '@/components/ui/Button'
import { useToast } from '@/components/ui/Toast'
import { cn } from '@/lib/cn'

const NAV_ITEMS = [
  { to: '/', label: '视频解析', end: true },
  { to: '/features', label: '功能特性', end: false },
  { to: '/plans', label: '套餐价格', end: false },
  { to: '/tasks', label: '任务中心', end: false },
]

export function Navbar() {
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const toast = useToast()

  /**
   * 账号体系尚未开发。
   *
   * 登录与注册先只做占位提示，不渲染假表单、不伪造支付流程（见 `docs/开发文档.md` 第一部分）。
   * 后续接入真实用户体系时，把这里替换成跳转 /login 与 /register 即可。
   */
  const showAccountPlaceholder = (action: '登录' | '注册') => {
    toast.show(`${action}功能暂未开放，当前版本无需账号即可解析和下载`, 'info')
  }

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    if (!open) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = previous }
  }, [open])

  return <header className={cn('sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur transition-shadow duration-200', scrolled ? 'shadow-sm' : 'border-b-border/60')}>
    <nav className="mx-auto flex h-16 max-w-page items-center justify-between px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-2 sm:gap-3"><Logo /><span className="hidden rounded-full bg-elevated px-2.5 py-1 text-xs text-muted sm:inline">本地视频下载工具</span></div>
      <div className="hidden items-center gap-1 md:flex">{NAV_ITEMS.map((item) => <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => cn('rounded-full px-4 py-2 text-sm font-medium transition-colors', isActive ? 'bg-brand/10 text-brand' : 'text-secondary hover:bg-elevated hover:text-primary')}>{item.label}</NavLink>)}</div>
      <div className="hidden items-center gap-3 md:flex"><button type="button" className="rounded-full px-3 py-2 text-sm text-secondary transition-colors hover:text-primary" onClick={() => showAccountPlaceholder('登录')}>登录</button><Button size="sm" onClick={() => showAccountPlaceholder('注册')}>注册</Button></div>
      <button type="button" className="flex size-10 items-center justify-center rounded-full text-secondary hover:bg-elevated hover:text-primary md:hidden" onClick={() => setOpen((value) => !value)} aria-label={open ? '关闭菜单' : '打开菜单'} aria-expanded={open}>{open ? <X className="size-5" /> : <Menu className="size-5" />}</button>
    </nav>
    <div className={cn('overflow-hidden border-t border-border bg-surface transition-[max-height] duration-200 md:hidden', open ? 'max-h-96' : 'max-h-0 border-t-0')}>
      <div className="flex flex-col gap-1 px-4 py-3">{NAV_ITEMS.map((item) => <NavLink key={item.to} to={item.to} end={item.end} onClick={() => setOpen(false)} className={({ isActive }) => cn('rounded-xl px-3 py-3 text-base', isActive ? 'bg-brand/10 text-brand' : 'text-secondary hover:bg-elevated')}>{item.label}</NavLink>)}<button type="button" className="mt-1 rounded-xl px-3 py-3 text-left text-base text-secondary hover:bg-elevated" onClick={() => { setOpen(false); showAccountPlaceholder('登录') }}>登录</button><Button fullWidth className="mt-1" onClick={() => { setOpen(false); showAccountPlaceholder('注册') }}>注册</Button></div>
    </div>
  </header>
}
