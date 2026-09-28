# AGENTS.md — VidGrab 项目入口索引

> 这是给 AI 助手的入口文档。接手本项目前**先读完本文件**，再按需查阅 `docs/` 下的详细文档。

## 一句话定位

VidGrab 是一个基于 yt-dlp 的跨平台视频下载 Web 应用：粘贴链接 → 解析清晰度 → 下载到本地，附带任务中心与实时进度。视觉风格为**暗紫色深色主题**，设计语言参考 bibigpt.co。

## 快速上手

```powershell
# 1. 首次初始化（建 venv、装依赖、预下载 ffmpeg/ffprobe）
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# 2. 开发模式（同时启动后端 8000 与前端 5173）
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1

# 3. 生产构建（前端构建产物交由 FastAPI 单端口托管）
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

访问地址：开发模式前端 `http://127.0.0.1:5173`，后端 API 文档 `http://127.0.0.1:8000/docs`。

## 技术栈与锁定版本

版本号均为实际从 PyPI / npm 查询确认，非凭记忆书写。升级前请先验证。

| 层 | 技术 | 版本 |
|---|---|---|
| 运行时 | Python | **3.12.3** |
| 下载引擎 | yt-dlp | 2026.8.19 |
| Web 框架 | FastAPI | 0.141.1 |
| ASGI 服务器 | uvicorn[standard] | 0.54.0 |
| 数据校验 | pydantic / pydantic-settings | 2.13.5 / 2.15.0 |
| ffmpeg 引导 | static-ffmpeg | 3.0 |
| 前端构建 | Vite | 8.x |
| UI 框架 | React | 19.x |
| 样式 | Tailwind CSS | 4.x（CSS 优先配置） |
| 路由 | react-router-dom | 7.x |

## 目录地图

```
d:\xY-vid-summarizer\
├── AGENTS.md                 # 本文件，AI 入口索引
├── requirements.txt          # 后端依赖（版本已锁定）
├── docs/                     # 项目文档，扩展功能前必读
│   ├── 01-需求分析.md
│   ├── 02-方案设计.md
│   ├── 03-设计规范.md
│   └── 04-决策与踩坑记录.md   # 踩过的坑，改代码前先看这个
├── backend/                  # FastAPI 后端
│   ├── main.py               # 应用入口、路由挂载、静态托管
│   ├── config.py             # 配置项（含 PUBLIC_DEPLOY 开关）
│   ├── ffmpeg_env.py         # ffmpeg/ffprobe 引导与校验
│   ├── models.py             # Pydantic 数据模型
│   ├── ytdlp_service.py      # yt-dlp 薄封装：解析 + 下载
│   ├── jobs.py               # 任务注册表、线程池、进度、取消
│   └── routers/              # API 路由
├── frontend/                 # React 前端
│   └── src/
│       ├── styles/theme.css  # 暗紫主题设计令牌（改配色只改这里）
│       ├── components/       # layout / ui / home 三层组件
│       ├── views/            # 页面级视图
│       └── lib/              # api 客户端、SSE hook、格式化工具
├── scripts/                  # setup / dev / build 脚本
├── downloads/                # 下载产物（不入版本控制）
└── .venv/                    # Python 虚拟环境
```

## 必须遵守的约束

这几条是踩坑后总结出来的硬约束，违反会直接导致运行失败。

1. **必须使用 Python 3.12，不要用 Anaconda 的 3.14**。本机默认 `python` 指向 Anaconda 3.14，污染基础环境风险高。始终用 `.venv\Scripts\python.exe`。

2. **ffmpeg 与 ffprobe 必须同时存在**。yt-dlp 源码 `yt_dlp/postprocessor/ffmpeg.py` 中有硬性检查：
   ```python
   if not self.probe_available and not self.available:
       raise PostProcessingError('ffprobe and ffmpeg not found...')
   ```
   只有 `ffmpeg` 没有 `ffprobe` 会直接报错。**不要改用 `imageio-ffmpeg`**，它只打包了 `ffmpeg.exe`。用 `static-ffmpeg`，两个二进制都在 `site-packages/static_ffmpeg/bin/win32/`。

3. **yt-dlp 的 `YoutubeDL` 实例不是线程安全的**。每个下载任务必须在自己的线程里创建独立实例，不要共享单例。

4. **不要修改 yt-dlp 的源码**。它以库方式 `import` 使用，所有定制都通过 `ydl_opts` 参数完成。升级 yt-dlp 不应产生冲突。

5. **配色只改 `frontend/src/styles/theme.css`**。组件里不写死十六进制色值，一律用 Tailwind 主题类（如 `bg-surface`、`text-primary`）。

## 常见任务指引

| 我要做什么 | 去哪里改 |
|---|---|
| 改配色、圆角、动效参数 | `frontend/src/styles/theme.css` |
| 新增首页区块 | `frontend/src/components/home/`，然后在 `views/HomeView.tsx` 挂载 |
| 新增 API 接口 | `backend/routers/`，数据模型加在 `backend/models.py` |
| 调整下载参数（格式、并发、命名） | `backend/ytdlp_service.py` 的 `build_ydl_opts()` |
| 调整并发数、超时、目录 | `backend/config.py` |
| 新增平台支持 | 通常不需要改代码，yt-dlp 自带 1000+ 站点支持 |
| 排查下载失败 | 先看 `docs/04-决策与踩坑记录.md`，再看后端日志 |

## 后续扩展方向

已在 `docs/01-需求分析.md` 中详细规划，简述：

- **视频总结**：复用已有的下载链路拿音频 → 转字幕 → 接 LLM API 生成总结。前端已有「即将上线」占位模块，可直接替换。
- **字幕翻译**：yt-dlp 本身支持字幕提取（`writesubtitles` 参数），需要新增字幕处理链路。
- **付费能力**：目前仅 UI 展示层。接入真实支付需新增用户体系与订单表，届时需要引入数据库。
