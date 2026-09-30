/**
 * 教程中心与教程详情页。
 *
 * 路由：
 *   /guide            教程列表，按使用场景分组
 *   /guide/<slug>     单篇教程正文
 *
 * 正文数据全部来自 `lib/guides.ts`，SEO 元数据由 `lib/seo.ts` 从同一份数据派生，
 * 因此新增教程只需要往 `GUIDES` 里加一项，不需要改这个文件。
 *
 * 文案口径只描述项目当前已实现的能力，不写批量处理、字幕翻译、账号和支付。
 */

import { ArrowLeft, ArrowRight, BookOpen, Clock, ListTree } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { GUIDES, GUIDE_GROUPS, GUIDE_INDEX_LEAD, findGuide, type Guide } from '@/lib/guides'

/** 教程正文中的一个小组件：带左侧色条的提示块 */
function Note({ children }: { children: string }) {
  return (
    <p className="mt-4 border-l-2 border-brand/40 bg-inset py-2.5 pl-4 text-sm leading-relaxed text-secondary">
      {children}
    </p>
  )
}

/** 列表页：每篇教程一张卡片，显示主题、导语和阅读时长 */
function GuideCard({ guide }: { guide: Guide }) {
  return (
    <Card className="h-full" innerClassName="flex h-full flex-col p-5">
      <div className="flex items-center gap-2 text-xs text-muted">
        <BookOpen className="size-3.5" />
        <span>{guide.readingMinutes} 分钟阅读</span>
      </div>
      {/* 卡片标题用 h3，与列表页的 h1、分组 h2 保持层级不跳级 */}
      <h3 className="mt-3 text-base font-semibold leading-snug text-primary">
        <Link to={`/guide/${guide.slug}`} className="transition-colors hover:text-brand">
          {guide.h1}
        </Link>
      </h3>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-secondary">{guide.lead}</p>
      <Link
        to={`/guide/${guide.slug}`}
        className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-brand transition-colors hover:text-brand-hover"
      >
        阅读完整教程
        <ArrowRight className="size-3.5" />
      </Link>
    </Card>
  )
}

/** 教程列表页 */
export function GuideIndexView() {
  return (
    <PageShell>
      <div className="mx-auto max-w-page px-4 py-12 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="text-sm font-semibold text-brand">教程</p>
          <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight text-primary sm:text-4xl">
            视频下载与 AI 解读实操教程
          </h1>
          <p className="mt-4 text-base leading-relaxed text-secondary">{GUIDE_INDEX_LEAD}</p>
        </div>

        <div className="mt-10 space-y-10">
          {GUIDE_GROUPS.map((group) => {
            const items = group.slugs
              .map((slug) => findGuide(slug))
              .filter((guide): guide is Guide => guide !== null)
            if (items.length === 0) return null

            return (
              <section key={group.title} className="border-t border-border pt-6">
                <div className="flex flex-col gap-1 sm:max-w-2xl">
                  <h2 className="text-xl font-semibold text-primary">{group.title}</h2>
                  <p className="text-sm leading-relaxed text-secondary">{group.description}</p>
                </div>
                <div className="mt-5 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                  {items.map((guide) => (
                    <GuideCard key={guide.slug} guide={guide} />
                  ))}
                </div>
              </section>
            )
          })}
        </div>

        <section className="mt-12 flex flex-col gap-5 rounded-2xl bg-primary px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-7">
          <div>
            <p className="text-sm font-semibold text-accent">边看边试</p>
            <h2 className="mt-1.5 text-xl font-semibold text-surface">拿一个真实链接走一遍流程</h2>
            <p className="mt-1 text-sm leading-relaxed text-surface/70">
              教程里的每一步都对应使用页上真实存在的入口。
            </p>
          </div>
          <GuideCta />
        </section>
      </div>
    </PageShell>
  )
}

/** 列表页底部与详情页底部共用的行动入口 */
function GuideCta() {
  const navigate = useNavigate()
  return (
    <Button variant="secondary" onClick={() => navigate('/download')} trailingIcon={<ArrowRight className="size-4" />}>
      去使用页解析
    </Button>
  )
}

/** 教程详情页 */
export function GuideDetailView() {
  const { slug = '' } = useParams<{ slug: string }>()
  const navigate = useNavigate()
  const guide = findGuide(slug)

  // 未匹配到教程时给出可操作的提示，而不是落到首页
  if (!guide) {
    return (
      <PageShell>
        <div className="mx-auto max-w-page px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-xl text-center">
            <h1 className="text-2xl font-bold text-primary">没有找到这篇教程</h1>
            <p className="mt-3 text-sm leading-relaxed text-secondary">
              教程地址可能已经调整。可以回到教程中心查看当前全部教程列表。
            </p>
            <div className="mt-5 flex justify-center gap-2">
              <Button variant="secondary" icon={<ArrowLeft className="size-4" />} onClick={() => navigate('/guide')}>
                返回教程列表
              </Button>
              <Button onClick={() => navigate('/download')}>去使用页解析</Button>
            </div>
          </div>
        </div>
      </PageShell>
    )
  }

  const related = guide.related.map((item) => findGuide(item)).filter((item): item is Guide => item !== null)

  return (
    <PageShell>
      <div className="mx-auto max-w-page px-4 py-10 sm:px-6 lg:px-8">
        {/* 面包屑：与结构化数据中的 BreadcrumbList 保持一致 */}
        <nav aria-label="面包屑" className="flex items-center gap-1.5 text-sm text-muted">
          <Link to="/" className="transition-colors hover:text-brand">
            SaveFast
          </Link>
          <span aria-hidden="true">/</span>
          <Link to="/guide" className="transition-colors hover:text-brand">
            教程
          </Link>
        </nav>

        <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,1fr)_16rem] lg:items-start">
          <article className="min-w-0">
            <header className="border-b border-border pb-6">
              <h1 className="text-3xl font-bold leading-tight tracking-tight text-primary sm:text-4xl">{guide.h1}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="size-4" />
                  {guide.readingMinutes} 分钟阅读
                </span>
                <span>最后更新：{guide.updatedAt}</span>
              </div>
              <p className="mt-5 text-base leading-relaxed text-secondary">{guide.lead}</p>
            </header>

            <div className="mt-8 space-y-9">
              {guide.sections.map((section) => (
                <section key={section.heading}>
                  <h2 className="text-xl font-semibold text-primary sm:text-2xl">{section.heading}</h2>

                  {section.paragraphs?.map((paragraph) => (
                    <p key={paragraph} className="mt-3 text-base leading-relaxed text-secondary">
                      {paragraph}
                    </p>
                  ))}

                  {section.steps && (
                    <ol className="mt-4 space-y-2.5">
                      {section.steps.map((step, index) => (
                        <li key={step} className="flex gap-3 text-base leading-relaxed text-secondary">
                          <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-elevated font-mono text-xs text-brand">
                            {index + 1}
                          </span>
                          <span className="min-w-0">{step}</span>
                        </li>
                      ))}
                    </ol>
                  )}

                  {section.bullets && (
                    <ul className="mt-4 space-y-2.5">
                      {section.bullets.map((bullet) => (
                        <li key={bullet} className="flex gap-3 text-base leading-relaxed text-secondary">
                          <span aria-hidden="true" className="mt-2.5 size-1.5 shrink-0 rounded-full bg-brand" />
                          <span className="min-w-0">{bullet}</span>
                        </li>
                      ))}
                    </ul>
                  )}

                  {section.note && <Note>{section.note}</Note>}
                </section>
              ))}
            </div>

            {related.length > 0 && (
              <section className="mt-12 border-t border-border pt-6">
                <h2 className="text-lg font-semibold text-primary">相关教程</h2>
                <ul className="mt-4 grid gap-2 sm:grid-cols-2">
                  {related.map((item) => (
                    <li key={item.slug}>
                      <Link
                        to={`/guide/${item.slug}`}
                        className="flex items-start gap-2 rounded-xl border border-border bg-surface p-4 text-sm text-secondary transition-colors hover:border-border-strong hover:text-brand"
                      >
                        <ArrowRight className="mt-0.5 size-3.5 shrink-0 text-brand" />
                        <span className="min-w-0">{item.h1}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </article>

          {/* 侧栏：站内导航与去使用页的入口，兼作内链枢纽 */}
          <aside className="lg:sticky lg:top-20">
            <Card innerClassName="p-5">
              <div className="flex items-center gap-2">
                <ListTree className="size-4 text-brand" />
                <h2 className="text-sm font-semibold text-primary">全部教程</h2>
              </div>
              <ul className="mt-3 space-y-2">
                {GUIDES.map((item) => (
                  <li key={item.slug}>
                    <Link
                      to={`/guide/${item.slug}`}
                      className={
                        item.slug === guide.slug
                          ? 'text-sm font-medium text-brand'
                          : 'text-sm text-secondary transition-colors hover:text-brand'
                      }
                    >
                      {item.h1}
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>

            <Card className="mt-4" innerClassName="p-5">
              <h2 className="text-sm font-semibold text-primary">现在试一次</h2>
              <p className="mt-2 text-sm leading-relaxed text-secondary">
                粘贴一个视频链接，按教程里的步骤走完整流程。
              </p>
              <Button
                className="mt-4"
                size="sm"
                fullWidth
                onClick={() => navigate('/download')}
              >
                去使用页解析
              </Button>
            </Card>
          </aside>
        </div>

        <section className="mt-14 flex flex-col gap-5 rounded-2xl bg-primary px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-7">
          <div>
            <p className="text-sm font-semibold text-accent">下一步</p>
            <h2 className="mt-1.5 text-xl font-semibold text-surface">把一个链接真正处理一遍</h2>
            <p className="mt-1 text-sm leading-relaxed text-surface/70">
              解析、下载、字幕和 AI 解读共用同一套任务记录。
            </p>
          </div>
          <GuideCta />
        </section>
      </div>
    </PageShell>
  )
}

export default GuideIndexView
