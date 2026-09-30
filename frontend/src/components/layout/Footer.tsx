/**
 * 页脚：保留产品入口和合规声明，并把最后一个行动入口收紧到同一条工作流。
 */

import { Code2, Mail } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Logo } from './Logo'

const LINK_GROUPS: { title: string; links: { label: string; to: string }[] }[] = [
  {
    title: '产品',
    links: [
      { label: '首页', to: '/' },
      { label: '产品介绍', to: '/home' },
      { label: '功能', to: '/features' },
      { label: '使用', to: '/download' },
      { label: '定价', to: '/plans' },
    ],
  },
  {
    title: '功能与规划',
    links: [
      { label: '字幕提取与内嵌', to: '/features' },
      { label: 'AI 视频总结', to: '/features' },
      { label: '任务与进度', to: '/download?tab=jobs' },
    ],
  },
  {
    title: '关于',
    links: [
      { label: '常见问题', to: '/faq' },
      { label: '使用条款', to: '/' },
      { label: '隐私政策', to: '/' },
    ],
  },
]

export function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto max-w-page px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
        <div className="flex flex-col gap-4 border-b border-border pb-7 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-semibold text-brand">准备好开始了吗？</p>
            <h2 className="mt-1 text-xl font-semibold text-primary">从一个视频链接开始。</h2>
          </div>
          <Link to="/download" className="inline-flex h-10 items-center justify-center rounded-full bg-primary px-5 text-sm font-semibold text-surface transition-colors hover:bg-brand">打开使用页</Link>
        </div>

        <div className="grid gap-8 pt-8 md:grid-cols-[1.5fr_repeat(3,1fr)] md:gap-10">
          <div>
            <Logo />
            <p className="mt-3 max-w-xs text-sm leading-relaxed text-secondary">粘贴一个链接，把视频保存下来，也把字幕和重点留下来。</p>
            <div className="mt-4 flex items-center gap-2.5">
              <a href="https://github.com/yt-dlp/yt-dlp" target="_blank" rel="noreferrer noopener" className="flex size-9 items-center justify-center rounded-full border border-border text-muted transition-colors duration-200 hover:border-border-strong hover:text-primary" aria-label="yt-dlp 项目主页"><Code2 className="size-4" /></a>
              <a href="mailto:contact@example.com" className="flex size-9 items-center justify-center rounded-full border border-border text-muted transition-colors duration-200 hover:border-border-strong hover:text-primary" aria-label="联系邮箱"><Mail className="size-4" /></a>
            </div>
          </div>

          {LINK_GROUPS.map((group) => (
            <div key={group.title}>
              <h3 className="text-sm font-semibold text-primary">{group.title}</h3>
              <ul className="mt-3 space-y-2">
                {group.links.map((link) => <li key={link.label}><Link to={link.to} className="text-sm text-secondary transition-colors duration-200 hover:text-brand">{link.label}</Link></li>)}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-8 border-t border-border pt-6">
          <p className="text-xs leading-relaxed text-muted">本工具基于开源项目 yt-dlp 构建，仅提供下载技术能力，不包含任何绕过平台风控或破解会员限制的实现。请仅下载你有权保存的内容，下载内容的版权责任由使用者承担。公网运营需自行评估所在地区的法律法规与平台服务条款。</p>
          <p className="mt-3 text-xs text-muted">© {new Date().getFullYear()} VidGrab · 本机自用部署 · 非商业用途</p>
        </div>
      </div>
    </footer>
  )
}
