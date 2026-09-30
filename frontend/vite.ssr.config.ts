/**
 * SSR 构建配置，只用于生成预渲染所需的 Node 端 bundle。
 *
 * 为什么单独一个文件而不是合并进 `vite.config.ts`：
 * 主配置同时服务开发服务器和生产构建，写条件分支风险更高，
 * 而 SSR 构建的输入输出与它们完全不同（Node 产物、不进 dist）。
 * 拆开之后主配置保持原样，预渲染失败也不会影响正常的 `npm run build`。
 *
 * 产物：`dist-ssr/entry-server.js`（ESM，被 prerender.mjs 动态 import）。
 * 该目录不提交版本库，也不参与后端静态托管。
 */

import { fileURLToPath } from 'node:url'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

/** 项目根目录，用于读取统一的 .env，与 vite.config.ts 保持一致 */
const projectRoot = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig({
  plugins: [react()],

  // 预渲染也要能读到 VITE_SITE_URL，否则 canonical 会退回占位域名
  envDir: projectRoot,

  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },

  build: {
    outDir: 'dist-ssr',
    emptyOutDir: true,
    // Node 端产物用 ESM，与 package.json 的 type: module 一致
    ssr: 'src/entry-server.tsx',
    target: 'node20',
    minify: false,
    // 保留可读的堆栈，预渲染出错时便于定位
    sourcemap: false,
    rollupOptions: {
      output: {
        entryFileNames: 'entry-server.js',
      },
    },
  },

  // 预渲染只需要 React 与路由逻辑，CSS 交给客户端构建处理
  css: {
    postcss: {},
  },

  // 图标与分享图由客户端构建负责拷贝到 dist，SSR 产物不需要重复一份
  publicDir: false,
})
