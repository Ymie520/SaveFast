/**
 * 构建期预渲染脚本。
 *
 * 职责：
 *   1. 读取客户端构建产物 `dist/index.html` 作为模板
 *   2. 逐路由调用 SSR bundle 渲染正文，替换模板里的 #root 占位
 *   3. 用每个路由专属的 TDK、canonical、OG、Twitter 和 JSON-LD 替换 head 标记区
 *   4. 生成 robots.txt、sitemap.xml 和不可索引的结果页占位 HTML
 *
 * 前置条件：必须先执行客户端构建（生成 dist/index.html）和 SSR 构建
 * （生成 dist-ssr/entry-server.js）。顺序由 scripts/build.ps1 保证。
 *
 * 用法：node scripts/prerender.mjs
 */

import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const frontendDir = resolve(currentDir, '..')
const distDir = join(frontendDir, 'dist')
const ssrEntry = join(frontendDir, 'dist-ssr', 'entry-server.js')

/** head 标记区，与 frontend/index.html 中的注释标记一一对应 */
const HEAD_START = '<!--seo-head-start-->'
const HEAD_END = '<!--seo-head-end-->'

/** 控制台输出统一走这里，方便排查是哪个环节失败 */
function log(message) {
  process.stdout.write(`    ${message}\n`)
}

/** 把路径转成输出文件路径：`/a/b` -> `dist/a/b/index.html`，`/` -> `dist/index.html` */
function outputPathFor(routePath) {
  if (routePath === '/') return join(distDir, 'index.html')
  const segments = routePath.split('/').filter(Boolean)
  return join(distDir, ...segments, 'index.html')
}

/**
 * 用渲染结果替换模板中的 head 标记区与 #root 内容。
 *
 * 用字符串替换而不是引入 HTML 解析库：模板结构完全可控，
 * 多一个解析依赖只会增加构建体积和失败面。
 */
function composeHtml(template, headTags, bodyHtml) {
  let html = template

  const startIndex = html.indexOf(HEAD_START)
  const endIndex = html.indexOf(HEAD_END)
  if (startIndex === -1 || endIndex === -1 || endIndex < startIndex) {
    throw new Error(`模板中找不到 SEO 标记区（${HEAD_START} / ${HEAD_END}），请检查 frontend/index.html`)
  }

  html =
    html.slice(0, startIndex + HEAD_START.length) +
    '\n    ' +
    headTags +
    '\n    ' +
    html.slice(endIndex)

  // 替换空挂载点。预渲染后 #root 内已有完整正文，脚本运行时会被清空重建。
  const rootPattern = /<div id="root"><\/div>/
  if (!rootPattern.test(html)) {
    throw new Error('模板中找不到 <div id="root"></div>，请检查 frontend/index.html')
  }
  html = html.replace(rootPattern, `<div id="root">${bodyHtml}</div>`)

  return html
}

/** 生成 robots.txt。允许抓取样式与脚本，屏蔽接口与私有结果页。 */
function buildRobotsTxt(siteUrl) {
  return [
    '# SaveFast robots.txt',
    '# 公开页面允许搜索引擎与 AI 抓取器读取；接口路径与用户私有结果页不参与索引。',
    '# 主流 AI 抓取器是否访问仍由各平台自身规则决定，本文件不主动屏蔽公开内容。',
    `# AI 内容索引说明：${siteUrl}/llms.txt`,
    'User-agent: *',
    'Allow: /',
    'Disallow: /api/',
    'Disallow: /summary/',
    'Disallow: /tasks',
    '',
    `Sitemap: ${siteUrl}/sitemap.xml`,
    '',
  ].join('\n')
}

/** 生成 sitemap.xml。只收录规范页，重复内容页与私有页不写入。 */
function buildSitemapXml(siteUrl, entries) {
  const urls = entries
    .map((entry) => {
      const lines = [
        '  <url>',
        `    <loc>${siteUrl}${entry.path === '/' ? '' : entry.path}</loc>`,
        `    <lastmod>${entry.lastmod}</lastmod>`,
        `    <changefreq>${entry.changefreq}</changefreq>`,
        `    <priority>${entry.priority.toFixed(1)}</priority>`,
        '  </url>',
      ]
      return lines.join('\n')
    })
    .join('\n')

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    urls,
    '</urlset>',
    '',
  ].join('\n')
}

async function main() {
  log('读取客户端构建产物作为模板…')

  let template
  try {
    template = await readFile(join(distDir, 'index.html'), 'utf8')
  } catch {
    throw new Error('未找到 frontend/dist/index.html，请先执行 npm run build')
  }

  let ssr
  try {
    ssr = await import(pathToFileURL(ssrEntry).href)
  } catch (error) {
    throw new Error(`无法加载 SSR 产物 ${ssrEntry}，请先执行 SSR 构建。原始错误：${error.message}`)
  }

  const { render, findRoute, buildHeadTags, sitemapEntries, prerenderTargets, SITE_URL, buildLlmsTxt, buildLlmsFullTxt } = ssr

  const targets = prerenderTargets()
  log(`开始预渲染 ${targets.length} 个路由，站点地址 ${SITE_URL}`)

  for (const target of targets) {
    const route = findRoute(target.path)
    if (!route) {
      throw new Error(`路由 ${target.path} 在 seo.ts 中没有定义，无法生成 TDK`)
    }

    let bodyHtml
    try {
      bodyHtml = render(target.path)
    } catch (error) {
      throw new Error(`渲染 ${target.path} 失败：${error.message}`)
    }

    const html = composeHtml(template, buildHeadTags(route), bodyHtml)
    const outPath = outputPathFor(target.path)
    await mkdir(dirname(outPath), { recursive: true })
    await writeFile(outPath, html, 'utf8')
    log(`  ${target.path} -> ${outPath.replace(frontendDir, 'frontend')}`)
  }

  log('生成 robots.txt、sitemap.xml 和 AI 内容索引文件…')
  await writeFile(join(distDir, 'robots.txt'), buildRobotsTxt(SITE_URL), 'utf8')
  await writeFile(join(distDir, 'sitemap.xml'), buildSitemapXml(SITE_URL, sitemapEntries()), 'utf8')
  await writeFile(join(distDir, 'llms.txt'), buildLlmsTxt(SITE_URL), 'utf8')
  await writeFile(join(distDir, 'llms-full.txt'), buildLlmsFullTxt(SITE_URL), 'utf8')

  log('预渲染完成')
}

main().catch((error) => {
  process.stderr.write(`\n预渲染失败：${error.message}\n`)
  process.exit(1)
})
