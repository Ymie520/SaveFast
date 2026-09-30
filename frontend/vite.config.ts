import { fileURLToPath } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

/** 项目根目录，用于读取统一的 .env（Vite 默认只读 frontend/.env） */
const projectRoot = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig({
  plugins: [react(), tailwindcss()],

  // 让 VITE_ 变量能从项目根目录的 .env 读取，与后端配置保持同一个文件。
  // Vite 只把 VITE_ 前缀的变量暴露给前端代码，.env 中的其它密钥不会被注入。
  envDir: projectRoot,

  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },

  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      // 开发期把 /api 转给后端，前端保持同源，无需处理 CORS。
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
        // SSE 事件流必须禁用缓冲，否则进度事件会被攒着一次性下发，
        // 表现为进度条长时间不动。详见 `README.md`中的相关约束 10 条。
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            const contentType = proxyRes.headers['content-type'] ?? ''
            if (contentType.includes('text/event-stream')) {
              // 去掉压缩与缓冲相关的响应头
              delete proxyRes.headers['content-encoding']
              proxyRes.headers['cache-control'] = 'no-cache, no-transform'
              proxyRes.headers['x-accel-buffering'] = 'no'
            }
          })
        },
      },
    },
  },

  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    // 单端口托管时由 FastAPI 提供静态文件，产物路径保持相对安全
    assetsDir: 'assets',
  },
})
