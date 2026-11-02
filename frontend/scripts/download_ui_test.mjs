/**
 * 分享输入与合并任务卡片的离线回归，不调用真实平台或后端接口。
 * 运行：node frontend/scripts/download_ui_test.mjs
 */
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { createServer } from 'vite'

import { extractVideoUrl } from '../src/lib/videoUrl.ts'

let checks = 0
function check(condition, message) {
  assert.ok(condition, message)
  checks += 1
}

const validInputs = [
  ['https://www.bilibili.com/video/BV1GJ411x7h7', 'https://www.bilibili.com/video/BV1GJ411x7h7'],
  ['  https://youtu.be/test?t=75  ', 'https://youtu.be/test?t=75'],
  ['推荐你看这个视频 https://v.douyin.com/abc123/ 复制后打开抖音', 'https://v.douyin.com/abc123/'],
  ['分享视频：https://www.bilibili.com/video/BV1GJ411x7h7?p=2。', 'https://www.bilibili.com/video/BV1GJ411x7h7?p=2'],
  ['“https://youtu.be/test”', 'https://youtu.be/test'],
  ['链接（https://youtu.be/test）', 'https://youtu.be/test'],
  ['Watch (https://youtu.be/test).', 'https://youtu.be/test'],
  ['链接：https://example.com/video_(test)', 'https://example.com/video_(test)'],
  ['https://www.youtube.com/watch?v=abc&list=PL123&t=10s', 'https://www.youtube.com/watch?v=abc&list=PL123&t=10s'],
  ['https://example.com/video?q=%E4%B8%AD%E6%96%87&next=https://example.com/next', 'https://example.com/video?q=%E4%B8%AD%E6%96%87&next=https://example.com/next'],
  ['HTTPS://WWW.BILIBILI.COM/video/BV1GJ411x7h7', 'HTTPS://WWW.BILIBILI.COM/video/BV1GJ411x7h7'],
]
for (const [input, expected] of validInputs) {
  check(extractVideoUrl(input) === expected, `应准确提取并保留链接：${input}`)
}

const invalidInputs = [
  ['', /请先粘贴/],
  ['   \n ', /请先粘贴/],
  ['推荐一个好视频', /未识别到视频链接/],
  ['ftp://example.com/video', /http:\/\/ 或 https:\/\//],
  ['https://[invalid', /格式不正确/],
  ['https://youtu.be/one https://youtu.be/two', /多个链接/],
  ['https://youtu.be/one\nhttps://youtu.be/two', /多个链接/],
  ['https://youtu.be/one，https://youtu.be/two', /多个链接/],
  ['https://youtu.be/one,https://youtu.be/two', /多个链接/],
  [`https://example.com/${'a'.repeat(2048)}`, /链接过长/],
]
for (const [input, error] of invalidInputs) {
  assert.throws(() => extractVideoUrl(input), error)
  checks += 1
}
console.log(`分享输入：${checks} 项通过`)

const root = fileURLToPath(new URL('..', import.meta.url))
const server = await createServer({
  root,
  configFile: fileURLToPath(new URL('../vite.config.ts', import.meta.url)),
  server: { middlewareMode: true, hmr: false },
  appType: 'custom',
  logLevel: 'error',
})

try {
  const { JobCard } = await server.ssrLoadModule('/src/components/JobCard.tsx')
  const { ToastProvider } = await server.ssrLoadModule('/src/components/ui/Toast.tsx')
  const baseJob = {
    id: 'download-test', url: 'https://example.com/video', kind: 'download',
    title: '离线验收视频', thumbnail: null, platform: 'test', format_id: '__best__',
    format_label: '1080p', mode: 'center', status: 'downloading', progress: 50,
    downloaded_bytes: 1024, total_bytes: 2048, speed: 512, eta: 2, elapsed: 2,
    filename: 'test.mp4', filesize: 2048, error: null, stream_index: 1,
    phase: null, stage: null, summary_preview: null, subtitle_language: null,
    subtitle_is_auto: false, subtitle_embedded: false,
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
  }
  function renderCard(job, linkedJob) {
    const html = renderToStaticMarkup(createElement(ToastProvider, null,
      createElement(MemoryRouter, null, createElement(JobCard, { job, linkedJob, compact: true }))))
    const buttons = Array.from(html.matchAll(/<button\b[^>]*>([\s\S]*?)<\/button>/g),
      (match) => match[1].replace(/<[^>]*>/g, ''))
    return { text: html.replace(/<[^>]*>/g, ''), buttons, html }
  }
  const downloadStatuses = ['queued', 'downloading', 'postprocessing', 'finished', 'error', 'cancelled']
  const summaryStatuses = ['queued', 'fetching_subtitle', 'summarizing', 'finished', 'error', 'cancelled']
  for (const downloadStatus of downloadStatuses) {
    for (const summaryStatus of summaryStatuses) {
      const job = { ...baseJob, status: downloadStatus, error: downloadStatus === 'error' ? '下载失败详情' : null }
      const summary = { ...baseJob, id: 'summary-test', kind: 'summary', status: summaryStatus,
        error: summaryStatus === 'error' ? '总结失败详情' : null }
      const { text, buttons } = renderCard(job, summary)
      const label = `${downloadStatus} 下载 + ${summaryStatus} 总结`
      for (const action of ['下载并选择保存位置', '在线预览', '复制直链']) {
        check(buttons.includes(action) === (downloadStatus === 'finished'), `${label}：${action}只在文件完成后出现`)
      }
      check(buttons.some((button) => button.includes('总结')), `${label}：可以打开已有总结任务`)
      if (summaryStatus === 'error' || summaryStatus === 'cancelled') {
        check(!text.includes('AI 总结进行中'), `${label}：终态总结不能显示进行中`)
      }
      if (downloadStatus === 'error') check(text.includes('下载失败详情'), `${label}：下载错误仍可见`)
      if (summaryStatus === 'error') check(text.includes('总结失败详情'), `${label}：关联总结错误可见`)
    }
  }
  for (const status of downloadStatuses) {
    const { buttons } = renderCard({ ...baseJob, status })
    check(buttons.includes('在线预览') === (status === 'finished'), `独立下载 ${status}：文件操作状态正确`)
  }
  for (const status of summaryStatuses) {
    const { buttons } = renderCard({ ...baseJob, id: 'summary-test', kind: 'summary', status })
    check(!buttons.includes('在线预览') && !buttons.includes('复制直链'), `独立总结 ${status}：不展示视频文件操作`)
  }
  console.log('合并任务卡片：36 组状态及独立任务检查通过')
} finally {
  await server.close()
}
console.log(`全部通过，共 ${checks} 项检查`)
