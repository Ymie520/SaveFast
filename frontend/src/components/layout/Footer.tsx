/**
 * 页脚。
 *
 * 含品牌、三列链接与合规声明。
 * 合规声明是必需的：项目基于 yt-dlp，需明确版权责任由使用者承担
 * （见 docs/01-需求分析.md 第七节）。
 */

import { Code2, Mail } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Logo } from './Logo'

const LINK_GROUPS: { title: string; links: { label: string; to: string }[] }[] = [
  {
    title: '产品',
    links: [
      { label: '下载器', to: '/download' },
      { label: '任务中心', to: '/tasks' },
      { label: '支持平台', to: '/' },
    ],
  },
  {
    title: '即将上线',
    links: [
      { label: 'AI 视频总结', to: '/' },
      { label: '字幕翻译', to: '/' },
      { label: '思维导图', to: '/' },
    ],
  },
  {
    title: '关于',
    links: [
      { label: '使用条款', to: '/' },
      { label: '隐私政策', to: '/' },
      { label: '常见问题', to: '/' },
    ],
  },
]

export function Footer() {
  return (
    <footer className="mt-24 border-t border-border bg-surface/40">
      <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="grid gap-10 md:grid-cols-[1.5fr_repeat(3,1fr)]">
          <div>
            <Logo />
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-secondary">
              粘贴一个链接，把全网视频存到本地。支持 1000+ 平台，可选清晰度，实时查看进度。
            </p>
            <div className="mt-5 flex items-center gap-3">
              <a
                href="https://github.com/yt-dlp/yt-dlp"
                target="_blank"
                rel="noreferrer noopener"
                className="flex size-9 items-center justify-center rounded-lg border border-border text-muted transition-colors duration-200 hover:border-border-strong hover:text-primary"
                aria-label="yt-dlp 项目主页"
              >
                <Code2 className="size-4" />
              </a>
              <a
                href="mailto:contact@example.com"
                className="flex size-9 items-center justify-center rounded-lg border border-border text-muted transition-colors duration-200 hover:border-border-strong hover:text-primary"
                aria-label="联系邮箱"
              >
                <Mail className="size-4" />
              </a>
            </div>
          </div>

          {LINK_GROUPS.map((group) => (
            <div key={group.title}>
              <h3 className="text-sm font-semibold text-primary">{group.title}</h3>
              <ul className="mt-4 space-y-3">
                {group.links.map((link) => (
                  <li key={link.label}>
                    <Link
                      to={link.to}
                      className="text-sm text-secondary transition-colors duration-200 hover:text-primary"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-12 border-t border-border pt-8">
          <p className="text-xs leading-relaxed text-muted">
            本工具基于开源项目 yt-dlp 构建，仅提供下载技术能力，不包含任何绕过平台风控或破解会员限制的实现。
            请仅下载你有权保存的内容，下载内容的版权责任由使用者承担。公网运营需自行评估所在地区的法律法规与平台服务条款。
          </p>
          <p className="mt-4 text-xs text-muted">
            © {new Date().getFullYear()} VidGrab · 本机自用部署 · 非商业用途
          </p>
        </div>
      </div>
    </footer>
  )
}
