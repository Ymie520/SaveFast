import { ArrowRight, Check, ExternalLink, ShieldCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PRODUCT_PROFILE } from '@/lib/geo'

/**
 * 产品说明页：用可直接引用的事实块说明产品是什么、能做什么以及不能做什么。
 * 这页不参与下载和总结流程，只增加公开内容与站内内链。
 */
export function AboutView() {
  const navigate = useNavigate()

  return (
    <PageShell>
      <div className="mx-auto max-w-page px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
        <header className="grid gap-6 border-b border-border pb-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-end">
          <div>
            <p className="text-sm font-semibold text-brand">产品说明</p>
            <h1 className="mt-2 max-w-3xl text-3xl font-bold leading-tight tracking-tight text-primary sm:text-4xl">
              SaveFast 是什么？
            </h1>
            <p className="mt-4 max-w-3xl text-base leading-relaxed text-secondary">
              {PRODUCT_PROFILE.summary}
            </p>
          </div>
          <div className="border-l-2 border-brand/30 pl-4 text-sm leading-relaxed text-secondary">
            <Badge tone="accent">当前状态</Badge>
            <p className="mt-2">{PRODUCT_PROFILE.status}</p>
            <p className="mt-2">{PRODUCT_PROFILE.modelCost}</p>
          </div>
        </header>

        <section className="mt-8 grid gap-3 sm:grid-cols-3" aria-label="产品核心事实">
          <FactCard label="产品类型" value={PRODUCT_PROFILE.category} />
          <FactCard label="适合人群" value={PRODUCT_PROFILE.audience} />
          <FactCard label="维护者" value={PRODUCT_PROFILE.maintainer} />
        </section>

        <section className="mt-12 grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
          <div>
            <SectionHeading eyebrow="核心能力" title="从链接到可用结果，流程保持在同一个工作台里" />
            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              {PRODUCT_PROFILE.capabilities.map((item) => (
                <Card key={item} innerClassName="flex gap-3 p-5">
                  <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-elevated text-brand">
                    <Check className="size-4" />
                  </span>
                  <p className="text-sm leading-relaxed text-secondary">{item}</p>
                </Card>
              ))}
            </div>
          </div>

          <Card innerClassName="p-5">
            <div className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-success" />
              <h2 className="text-sm font-semibold text-primary">三步工作流程</h2>
            </div>
            <ol className="mt-4 space-y-4">
              {PRODUCT_PROFILE.workflow.map((item, index) => (
                <li key={item} className="flex gap-3">
                  <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-elevated font-mono text-xs text-brand">
                    {index + 1}
                  </span>
                  <span className="text-sm leading-relaxed text-secondary">{item}</span>
                </li>
              ))}
            </ol>
          </Card>
        </section>

        <section className="mt-12 border-t border-border pt-8">
          <SectionHeading eyebrow="平台范围" title="不同平台的支持方式和前置条件不同" />
          <div className="mt-5 grid gap-3 md:grid-cols-2">
            {PRODUCT_PROFILE.platforms.map((platform) => (
              <Card key={platform.name} innerClassName="p-5">
                <h2 className="text-lg font-semibold text-primary">{platform.name}</h2>
                <p className="mt-2 text-sm leading-relaxed text-secondary">{platform.support}</p>
                <p className="mt-3 border-l-2 border-brand/30 pl-3 text-sm leading-relaxed text-muted">
                  条件：{platform.conditions}
                </p>
              </Card>
            ))}
          </div>
        </section>

        <section className="mt-12 grid gap-8 border-t border-border pt-8 lg:grid-cols-2">
          <div>
            <SectionHeading eyebrow="明确边界" title="哪些事情当前不会做" />
            <ul className="mt-5 space-y-3">
              {PRODUCT_PROFILE.boundaries.map((item) => (
                <li key={item} className="flex gap-3 text-sm leading-relaxed text-secondary">
                  <span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-brand" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <SectionHeading eyebrow="数据处理" title="视频文件留在运行服务的机器上" />
            <p className="mt-5 text-sm leading-relaxed text-secondary">
              下载文件和任务记录写入运行服务机器的本地目录。只有创建 AI 解读时，字幕文本会发送给用户配置的大模型接口；视频和音频文件不会上传。
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Link className="text-sm font-semibold text-brand hover:text-brand-hover" to="/privacy">
                阅读隐私政策
              </Link>
              <Link className="text-sm font-semibold text-brand hover:text-brand-hover" to="/terms">
                阅读使用条款
              </Link>
            </div>
          </div>
        </section>

        <section className="mt-12 border-t border-border pt-8">
          <SectionHeading eyebrow="技术与维护" title="公开、可核验的实现边界" />
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {PRODUCT_PROFILE.runtime.map((item) => (
              <p key={item} className="rounded-xl bg-inset p-4 text-sm leading-relaxed text-secondary">
                {item}
              </p>
            ))}
          </div>
          <p className="mt-4 text-sm leading-relaxed text-muted">
            本页最后复核：{PRODUCT_PROFILE.lastReviewed}。下载能力基于{' '}
            <a
              href="https://github.com/yt-dlp/yt-dlp"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-brand hover:text-brand-hover"
            >
              yt-dlp 开源项目
              <ExternalLink className="size-3.5" />
            </a>
            。
          </p>
        </section>

        <section className="mt-12 flex flex-col gap-5 rounded-2xl bg-primary px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-7">
          <div>
            <p className="text-sm font-semibold text-accent">继续了解</p>
            <h2 className="mt-1.5 text-xl font-semibold text-surface">按平台和任务查看实操说明</h2>
            <p className="mt-1 text-sm leading-relaxed text-surface/70">
              教程和常见问题只描述当前已经存在的入口与能力。
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => navigate('/guide')} trailingIcon={<ArrowRight className="size-4" />}>
              查看教程
            </Button>
            <Button variant="ghost" className="text-surface hover:bg-surface/10 hover:text-surface" onClick={() => navigate('/download')}>
              开始使用
            </Button>
          </div>
        </section>
      </div>
    </PageShell>
  )
}

function SectionHeading({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div>
      <p className="text-sm font-semibold text-brand">{eyebrow}</p>
      <h2 className="mt-1.5 text-xl font-semibold text-primary sm:text-2xl">{title}</h2>
    </div>
  )
}

function FactCard({ label, value }: { label: string; value: string }) {
  return (
    <Card innerClassName="h-full p-5">
      <p className="text-xs font-semibold text-muted">{label}</p>
      <p className="mt-2 text-sm leading-relaxed text-primary">{value}</p>
    </Card>
  )
}

export default AboutView
