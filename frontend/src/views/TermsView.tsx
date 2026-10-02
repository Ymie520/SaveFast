/**
 * 使用条款页。
 *
  * 内容与页脚原有的免责声明保持一致口径，说明工具能力边界、账号、支付和版权责任。
 *
 * 这一页同时用于修复页脚此前指向首页的失效链接。
 */

import { Link } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Card } from '@/components/ui/Card'

interface TermSection {
  heading: string
  paragraphs: string[]
  bullets?: string[]
}

const SECTIONS: TermSection[] = [
  {
    heading: '工具提供的能力',
    paragraphs: [
      'SaveFast 基于开源项目 yt-dlp 构建，提供视频解析、清晰度选择、视频与音频下载、平台字幕内嵌与导出，以及基于字幕的 AI 摘要、思维导图和问答能力。',
      '项目只提供下载与处理的技术能力，不包含任何绕过平台风控、破解会员限制或规避付费墙的实现。能否成功解析某个链接，取决于目标平台自身的规则。',
    ],
  },
  {
    heading: '你需要遵守的约定',
    paragraphs: [
      '请仅下载你有权保存的内容。下载内容的版权责任由使用者承担，本项目不对你使用下载产物产生的后果负责。',
      '公网部署时，你需要自行评估服务所在地的法律法规和目标平台的服务条款，并自行承担由此产生的责任。',
    ],
    bullets: [
      '不要使用本工具批量抓取受版权保护的内容并对外传播。',
      '不要将本工具用于绕过平台的访问控制或商业限制。',
      '发布或分享下载产物前，确认你已获得相应授权。',
    ],
  },
  {
    heading: 'AI 解读的边界',
    paragraphs: [
      'AI 解读只使用平台自带字幕，不进行语音转写。没有字幕的视频不会生成摘要或问答，这是产品设计边界，不是服务故障。',
      '摘要、章节、思维导图和问答的结果由你所配置的第三方大模型生成，可能存在事实偏差或遗漏。涉及重要决策时请以原始视频内容为准。',
    ],
  },
  {
    heading: '可用性与数据保留',
    paragraphs: [
      'Plus 与 Pro 通过 Stripe 一次性支付获得 30 天会员权益，不自动续费。功能次数按北京时间每日刷新，会员有效期间不能重复购买；全额退款会撤销对应权益，部分退款保留权益并记录退款金额。',
      '账号、支付、每日次数和任务归属由本地服务维护。平台接口变化、限流或本机环境缺少依赖时，部分功能可能暂时不可用。',
    ],
  },
  {
    heading: '条款变更',
    paragraphs: [
      '功能范围和条款口径会随版本更新。变更会直接反映在本页面，不单独提供邮件或站内通知。继续使用即表示你接受当前页面的说明。',
    ],
  },
]

export function TermsView() {
  return (
    <PageShell>
      <div className="mx-auto max-w-page px-4 py-12 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="text-sm font-semibold text-brand">使用条款</p>
          <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight text-primary sm:text-4xl">
            使用条款与版权说明
          </h1>
          <p className="mt-4 text-base leading-relaxed text-secondary">
            这一页说明工具的定位、你能用它做什么，以及需要自行承担的责任。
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
          数据处理方式见
          <Link to="/privacy" className="mx-1 text-brand transition-colors hover:text-brand-hover">
            隐私政策
          </Link>
          ，运行环境与操作步骤见
          <Link to="/guide" className="mx-1 text-brand transition-colors hover:text-brand-hover">
            教程中心
          </Link>
          。
        </p>
      </div>
    </PageShell>
  )
}

export default TermsView
