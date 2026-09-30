/**
 * 常见问题页。
 *
 * 问答数据来自 `lib/faqs.ts`，与页面里的 FAQPage 结构化数据共用同一份来源，
 * 保证标记内容与页面展示一致。
 *
 * 文案口径只描述项目当前已经具备的能力（对照 `README.md` 与 `TODO.md`）：
 * 不写语音转写、批量处理、字幕翻译这类尚未实现的能力。
 */

import { ArrowRight } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { FAQS } from '@/lib/faqs'

export function FaqView() {
  const navigate = useNavigate()

  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-14 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl text-center">
        <h1 className="text-3xl font-bold tracking-tight text-primary sm:text-4xl">常见问题</h1>
        <p className="mt-4 text-base leading-relaxed text-secondary">
          关于 SaveFast 视频下载与 AI 解读的快速解答
        </p>
      </div>

      <div className="mx-auto mt-8 grid max-w-page gap-3 sm:grid-cols-2">
        {FAQS.map((item) => (
          <Card key={item.question} className="h-full" innerClassName="h-full p-5 sm:p-6">
            <h2 className="text-lg font-semibold text-primary">{item.question}</h2>
            <p className="mt-3 text-sm leading-relaxed text-secondary">{item.answer}</p>
          </Card>
        ))}

        <Card className="sm:col-span-2" innerClassName="flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center sm:p-6">
          <div>
            <h2 className="text-lg font-semibold text-primary">还有别的问题？</h2>
            <p className="mt-1.5 text-sm leading-relaxed text-secondary">
              教程中心按平台和任务整理了完整操作步骤，也可以直接粘贴一个链接试一次。
            </p>
            <p className="mt-2 text-sm leading-relaxed text-secondary">
              常用入口：
              <Link to="/guide" className="mx-1 text-brand transition-colors hover:text-brand-hover">
                视频下载教程
              </Link>
              、
              <Link to="/guide/subtitle-export" className="mx-1 text-brand transition-colors hover:text-brand-hover">
                字幕导出格式说明
              </Link>
              、
              <Link to="/guide/video-ai-summary" className="mx-1 text-brand transition-colors hover:text-brand-hover">
                视频 AI 总结流程
              </Link>
              。
            </p>
          </div>
          <Button onClick={() => navigate('/download')} trailingIcon={<ArrowRight className="size-4" />}>
            去解析下载
          </Button>
        </Card>
      </div>
    </div>
  </PageShell>
}

export default FaqView
