/**
 * 顶部导航栏。
 *
 * 移动端折叠为抽屉：< md 断点显示汉堡按钮，点击展开纵向菜单。
 * 滚过一定距离后加毛玻璃背景，避免导航与内容文字糊在一起。
 */

import { useEffect, useState } from 'react'
import { Menu, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'

import { Logo } from './Logo'
import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/cn'

const NAV_ITEMS = [
  { to: '/', label: '首页', end: true },
  { to: '/download', label: '下载器', end: false },
  { to: '/tasks', label: '任务中心', end: false },
]

export function Navbar() {
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  // 锁定抽屉打开时的页面滚动
  useEffect(() => {
    if (!open) {
      return
    }
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previous
    }
  }, [open])

  return (
    <header
      className={cn(
        'sticky top-0 z-40 transition-all duration-300',
        scrolled ? 'border-b border-border bg-canvas/80 backdrop-blur-xl' : 'bg-transparent',
      )}
    >
      <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Logo />

        {/* 桌面端导航 */}
        <div className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  'rounded-lg px-4 py-2 text-sm font-medium transition-colors duration-200',
                  isActive ? 'text-primary' : 'text-secondary hover:text-primary',
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
        </div>

        <div className="hidden md:block">
          <Button size="sm" variant="primary" onClick={() => scrollToId('hero-input')}>
            立即下载
          </Button>
        </div>

        {/* 移动端汉堡按钮 */}
        <button
          type="button"
          className="flex size-10 items-center justify-center rounded-lg text-secondary transition-colors duration-200 hover:text-primary md:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label={open ? '关闭菜单' : '打开菜单'}
          aria-expanded={open}
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </nav>

      {/* 移动端抽屉 */}
      <div
        className={cn(
          'overflow-hidden border-t border-border bg-canvas/95 backdrop-blur-xl transition-[max-height] duration-300 md:hidden',
          open ? 'max-h-80' : 'max-h-0 border-t-0',
        )}
      >
        <div className="flex flex-col gap-1 px-4 py-4">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                cn(
                  'rounded-lg px-4 py-3 text-base font-medium transition-colors duration-200',
                  isActive
                    ? 'bg-elevated text-primary'
                    : 'text-secondary hover:bg-elevated/60 hover:text-primary',
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
          <Button
            fullWidth
            className="mt-2"
            onClick={() => {
              setOpen(false)
              scrollToId('hero-input')
            }}
          >
            立即下载
          </Button>
        </div>
      </div>
    </header>
  )
}

/** 平滑滚动到指定 id 的元素 */
function scrollToId(id: string) {
  const element = document.getElementById(id)
  if (element) {
    element.scrollIntoView({ behavior: 'smooth', block: 'center' })
    // 滚动后把焦点交给输入框，用户可直接粘贴
    const input = element.querySelector('input')
    input?.focus()
  }
}
