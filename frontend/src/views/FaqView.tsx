/**
 * 常见问题页。
 *
 * 文案口径只描述项目当前已经具备的能力（对照 `README.md` 与 `TODO.md`）：
 * 不写语音转写、批量处理、字幕翻译这类尚未实现的能力，
 * 也不把站点描述成只能单机运行的工具，便于后续部署到服务器后继续复用。
 */

import { ArrowRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

interface FaqItem {
  question: string
  answer: string
}

const FAQS: FaqItem[] = [
  {
    question: 'VidGrab 是什么，能做什么？',
    answer:
      'VidGrab 是基于 yt-dlp 的视频下载与 AI 解读工具。粘贴链接即可解析并选择清晰度下载视频或纯音频，可以把平台字幕内嵌进下载的视频，也可以单独导出 VTT 或 SRT。对有平台字幕的视频，还能在此基础上生成一句话结论、结构化摘要、带时间戳的章节、思维导图和 AI 问答。',
  },
  {
    question: '支持哪些视频平台？',
    answer:
      '走 yt-dlp 的通用解析能力，YouTube、B站、抖音、TikTok 等主流站点都可以尝试。能否成功解析取决于目标平台的规则和链接类型。其中抖音解析需要运行服务的机器上已安装并登录 Edge 或 Chrome，YouTube 解析还需要 Node.js 22 或 Deno 2.3 以上作为 JavaScript runtime。',
  },
  {
    question: '怎么下载一个视频？',
    answer:
      '打开「使用」页，粘贴视频链接后点击解析。解析成功后选择清晰度档位、要内嵌的字幕，然后决定是直接保存到本地，还是先创建任务再到任务中心下载。',
  },
  {
    question: '为什么有的视频生成不了 AI 解读？',
    answer:
      'AI 解读只使用平台自带的字幕，项目不做语音转写。没有可用字幕轨道的视频不会生成总结或问答，页面会给出对应提示。抖音等平台多数视频没有字幕，这类情况需要等待平台提供字幕，或改用其他有字幕的视频。',
  },
  {
    question: 'AI 解读包含哪些内容？',
    answer:
      '包含四个部分：总结摘要（一句话结论、结构化摘要、标签，以及按字幕时间映射出的章节）、字幕文本（可搜索、按时间跳转、导出 SRT/VTT/TXT）、思维导图，以及基于同一份字幕的多轮 AI 问答。思维导图目前支持缩放、拖动、复位、全屏和 PNG/SVG 导出，暂无节点展开与折叠。',
  },
  {
    question: '为什么总结和问答没有覆盖全部字幕？',
    answer:
      '完整字幕会先原样保存，可以照常查看、搜索和导出。送入模型的内容受 SUMMARY_MAX_CHARS 限制（默认 60000 字符），超出时结果里会标记为已截断，总结、问答和思维导图只覆盖这部分内容。',
  },
  {
    question: '需要自己安装 ffmpeg 吗？',
    answer:
      '需要 ffmpeg 和 ffprobe 同时可用，缺少任何一个都会影响视频合并、音频提取和字幕内嵌。运行 scripts/setup.ps1 会自动准备这两个工具，页面顶部也会显示当前工具链的检查结果。',
  },
  {
    question: '任务和文件会保留多久？',
    answer:
      '已完成、失败或取消的任务默认保留 24 小时，由 JOB_TTL_HOURS 控制，后台每小时清理一次过期任务。任务中心也支持手动删除任务及其产物；正在进行的任务在服务重启后会被标记为中断，不会自动续跑。',
  },
  {
    question: 'B站字幕需要登录吗？',
    answer:
      '默认走公开接口，不需要登录。公开接口取不到字幕时，可以配置 BILIBILI_COOKIE 作为兼容方案。Cookie 只发送给 B站 API，不会发送到字幕 CDN；字幕地址带短期签名，仅用于当前任务即时读取，不会长期保存。',
  },
  {
    question: '需要注册或付费吗？',
    answer:
      '当前无需注册即可使用全部已上线功能。套餐页里的 Plus 和 Pro 代表后续规划，尚未接入账号、支付或真实额度，页面上也不会提供假的支付流程。',
  },
  {
    question: '解析或总结失败了怎么办？',
    answer:
      '解析失败常见于平台限流或链接类型不受支持，稍后重试通常可以恢复。总结失败时已经取回的字幕会保留，可以回到解析结果页重新选择字幕轨道后再次生成；总结任务本身也提供单独的重试入口。',
  },
  {
    question: '视频文件会上传到服务器吗？',
    answer:
      '下载产物和任务记录都保存在运行服务的机器上，也就是 downloads 和 summaries 目录中。只有在生成 AI 解读时，字幕文本会发送给配置的大模型接口，视频和音频文件不会被上传。',
  },
]

export function FaqView() {
  const navigate = useNavigate()

  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-14 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl text-center">
        <h1 className="text-3xl font-bold tracking-tight text-primary sm:text-4xl">常见问题</h1>
        <p className="mt-4 text-base leading-relaxed text-secondary">关于 VidGrab 视频下载与 AI 解读的快速解答</p>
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
            <p className="mt-1.5 text-sm leading-relaxed text-secondary">先到「使用」页粘贴一个链接试一次，多数流程问题页面上会直接给出提示。</p>
          </div>
          <Button onClick={() => navigate('/download')} trailingIcon={<ArrowRight className="size-4" />}>去解析下载</Button>
        </Card>
      </div>
    </div>
  </PageShell>
}

export default FaqView
