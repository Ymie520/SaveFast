/**
 * 隐私政策页。
 *
 * 只陈述项目当前真实的数据处理方式，不写通用的合规模板话术，
 * 也不声明尚未实现的账号、统计、广告或数据导出能力。
 *
 * 这一页同时用于修复页脚此前指向首页的失效链接，为站点补齐信任信号。
 */

import { Link } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Card } from '@/components/ui/Card'

/** 一个政策小节。标题渲染为 H2，与页面唯一的 H1 保持层级不跳级。 */
interface PolicySection {
  heading: string
  paragraphs: string[]
  bullets?: string[]
}

const SECTIONS: PolicySection[] = [
  {
    heading: '数据保存在哪里',
    paragraphs: [
      'SaveFast 当前定位是本机自用工具，服务运行在你自己的机器上。下载产物写入 downloads 目录，任务记录与 AI 解读结果写入 summaries 目录，两者都按任务 ID 分开存放。',
      '账号、会话和购买记录保存在本机 SQLite 数据库中。登录使用 HttpOnly 会话 Cookie；支付页面由 Stripe 托管，本站不接触完整银行卡信息。Stripe 只会收到创建支付所需的订单与邮箱信息，支付结果通过签名 Webhook 返回本机服务。',
    ],
  },
  {
    heading: '什么内容会被发送出去',
    paragraphs: [
      '只有生成 AI 解读时，字幕文本会发送给你所配置的大模型接口。这是摘要、章节、思维导图和问答能够工作的前提。',
      '视频文件和音频文件不会被上传。项目也不会为了生成解读而下调原始音视频做额外处理。',
    ],
    bullets: [
      '发送内容：平台字幕的文本与时间信息。',
      '不会发送：视频文件、音频文件、浏览器 Cookie、本地文件路径。',
      '模型接口地址与密钥由你在配置文件中提供，项目不自带任何第三方分析服务。',
    ],
  },
  {
    heading: '平台凭据怎么处理',
    paragraphs: [
      '部分平台的解析需要读取本机浏览器会话。这类凭据只在请求对应平台接口时使用，不会发送到字幕 CDN 或其他域名。',
      'B站字幕地址带短期签名，仅在当前任务中即时读取，不会写入磁盘。相关校验会限制请求只能发往可信的 HTTPS 域名。',
    ],
  },
  {
    heading: '本站不使用统计与追踪',
    paragraphs: [
      '前端页面没有接入访问统计、广告或第三方追踪脚本，也不会写入用于跨站点识别的标识。所有界面状态都保存在浏览器当前会话内。',
      '如果你在浏览器的网络面板里检查请求，看到的只会是本站静态资源和后端接口调用。',
    ],
  },
  {
    heading: '你的选择',
    paragraphs: [
      '你可以随时在任务中心删除任务及其产物，文件会从磁盘移除。不配置模型接口时，下载与字幕功能仍然可用，只是不会生成 AI 解读。',
      '如果你想进一步了解功能边界与使用限制，可以查看使用条款和常见问题。',
    ],
  },
]

export function PrivacyView() {
  return (
    <PageShell>
      <div className="mx-auto max-w-page px-4 py-12 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="text-sm font-semibold text-brand">隐私政策</p>
          <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight text-primary sm:text-4xl">
            隐私政策与数据处理说明
          </h1>
          <p className="mt-4 text-base leading-relaxed text-secondary">
            这一页说明 SaveFast 会保存什么、发送什么，以及哪些内容始终留在本地。
          </p>
        </div>

        <div className="mt-10 grid gap-3 lg:grid-cols-2">
          {SECTIONS.map((section) => (
            <Card key={section.heading} className="h-full" innerClassName="h-full p-5 sm:p-6">
              <h2 className="text-lg font-semibold text-primary">{section.heading}</h2>
              {section.paragraphs.map((paragraph) => (
                <p key={paragraph} className="mt-3 text-sm leading-relaxed text-secondary">
                  {paragraph}
                </p>
              ))}
              {section.bullets && (
                <ul className="mt-3 space-y-2">
                  {section.bullets.map((bullet) => (
                    <li key={bullet} className="flex gap-2.5 text-sm leading-relaxed text-secondary">
                      <span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-brand" />
                      <span className="min-w-0">{bullet}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ))}
        </div>

        <p className="mt-8 text-sm leading-relaxed text-muted">
          相关说明参见
          <Link to="/terms" className="mx-1 text-brand transition-colors hover:text-brand-hover">
            使用条款
          </Link>
          与
          <Link to="/faq" className="mx-1 text-brand transition-colors hover:text-brand-hover">
            常见问题
          </Link>
          ，也可以回到
          <Link to="/guide" className="mx-1 text-brand transition-colors hover:text-brand-hover">
            教程中心
          </Link>
          查看具体操作方式。
        </p>
      </div>
    </PageShell>
  )
}

export default PrivacyView
