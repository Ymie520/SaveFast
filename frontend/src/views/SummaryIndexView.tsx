/**
 * AI 解读结果页的入口占位。
 *
 * 路由：/summary（不带任务 ID）
 *
 * 结果页本身需要一个任务 ID 才能展示内容，直接访问 /summary 时给出指引，
 * 避免落到通配路由重定向到首页。这一页同时用于生成一份 noindex 的静态占位
 * HTML，让搜索引擎明确知道该路径下没有可索引内容。
 */

import { ArrowRight, Compass } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

export function SummaryIndexView() {
  const navigate = useNavigate()

  return (
    <PageShell withFooter={false}>
      <div className="mx-auto flex min-h-[calc(100vh-3.5rem)] max-w-page items-center justify-center px-4 py-10 sm:px-6 lg:px-8">
        <Card className="w-full max-w-xl" innerClassName="p-6 text-center sm:p-8">
          <Compass className="mx-auto size-6 text-brand" />
          <h1 className="mt-4 text-xl font-semibold text-primary sm:text-2xl">需要一个任务才能查看解读结果</h1>
          <p className="mt-3 text-sm leading-relaxed text-secondary">
            AI 解读结果页对应某一次具体的总结任务，地址里带有任务 ID。你可以从任务中心打开已完成的任务，
            或在解析结果页直接生成新的解读。
          </p>
          <div className="mt-6 flex flex-col justify-center gap-2 sm:flex-row">
            <Button
              variant="secondary"
              onClick={() => navigate('/download?tab=jobs')}
            >
              去任务中心
            </Button>
            <Button onClick={() => navigate('/download')} trailingIcon={<ArrowRight className="size-4" />}>
              解析新视频
            </Button>
          </div>
        </Card>
      </div>
    </PageShell>
  )
}

export default SummaryIndexView
