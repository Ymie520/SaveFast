# AGENTS.md — VidGrab 项目入口索引

> 这是给 AI 助手的入口文档。接手本项目前**先读完本文件**，需要细节时再查阅 `docs/开发文档.md`。
>
> `docs/开发文档.md` 是全项目唯一技术文档，分为五部分：需求分析、方案设计、设计规范、决策与踩坑记录、开发进度。
> 其中**第四部分（决策与踩坑记录）在改动核心代码前必读**，能避免重复踩坑。

## 一句话定位

VidGrab 是一个基于 yt-dlp 的跨平台视频下载 Web 应用：粘贴链接 → 解析清晰度 → 下载到本地，附带任务中心与实时进度。**B站 与 YouTube 的自带字幕会在下载时内嵌进视频**（不额外产生字幕文件），在此基础上还支持 **AI 解读**（总结摘要 / 字幕文本 / 思维导图 / AI 问答四个 Tab，解析完即可用，与是否下载无关）。**本功能不做语音转写（ASR）**，没有字幕轨的视频只给明确提示。视觉风格为**低刺激蓝白主题**，产品结构采用首页、功能中心、会员方案、下载器和任务中心分页。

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
| JavaScript 运行时 | Node.js | **26.10.0**（YouTube EJS；Deno 可替代） |
| 下载引擎 | yt-dlp | 2026.8.19 |
| YouTube 脚本 | yt-dlp-ejs | 0.8.0（与 yt-dlp 匹配） |
| Web 框架 | FastAPI | 0.141.1 |
| ASGI 服务器 | uvicorn[standard] | 0.54.0 |
| 数据校验 | pydantic / pydantic-settings | 2.13.5 / 2.15.0 |
| ffmpeg 引导 | static-ffmpeg | 3.0 |
| 抖音取流 | playwright | 1.63.0（驱动本机 Edge/Chrome，无需下载内核） |
| 直链请求 | curl-cffi | 0.16.3 |
| LLM 调用 | httpx（OpenAI 兼容端点） | 阿里云百炼 DashScope，默认 `qwen3.8-flash` |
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
│   └── 开发文档.md            # 全项目唯一技术文档：需求 / 方案 / 设计规范 / 决策与踩坑 / 开发进度
├── backend/                  # FastAPI 后端
│   ├── main.py               # 应用入口、路由挂载、静态托管
│   ├── config.py             # 配置项（含 PUBLIC_DEPLOY 开关）
│   ├── ffmpeg_env.py         # ffmpeg/ffprobe 引导与校验
│   ├── models.py             # Pydantic 数据模型
│   ├── ytdlp_service.py      # yt-dlp 薄封装：解析 + 下载
│   ├── bilibili_subtitles.py  # B站公开 CC/AI 字幕：view → dm/view → JSON 时间段
│   ├── douyin_browser.py     # 抖音无头浏览器适配器（抖音详情接口要求页面签名）
│   ├── subtitle_parser.py    # 字幕解析：VTT/SRT → 带时间戳的语义段（含轻量压缩）
│   ├── summarizer.py         # 总结提示词组装、结构化解析、字幕截断
│   ├── qa.py                 # AI 问答：提示词组装、时间引用校验与吸附
│   ├── mindmap.py            # 思维导图：层级结构生成与裁剪（按需调用、结果缓存）
│   ├── llm_client.py         # OpenAI 兼容流式客户端（支持取消信号与增量回调）
│   ├── jobs.py               # 任务注册表、线程池、进度、取消（下载与总结共用）
│   └── routers/              # API 路由
├── frontend/                 # React 前端
│   └── src/
│       ├── styles/theme.css  # 蓝白主题设计令牌（改配色只改这里）
│       ├── components/       # layout / ui / home 三层组件
│       ├── views/            # 页面级视图（含 SummaryView.tsx 总结结果页）
│       └── lib/              # api 客户端、SSE hook、格式化工具、saveFile 保存位置选择
├── scripts/                  # setup / dev / build 脚本与回归测试，含 bilibili_login.py（B站 登录）
├── downloads/                # 下载产物（不入版本控制）
├── summaries/                # 总结结果产物 summary.json（不入版本控制）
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

6. **改完后端代码后，要确认 8000 端口上跑的是新进程**。本机曾出现端口上跑着更早启动的**系统 Python** 进程（`D:\python\python.exe`）的情况，导致路由改了却不生效——`POST /api/summaries` 返回 405 而不是 422。用 `curl http://127.0.0.1:8000/openapi.json` 对比路由数量即可一眼看穿（8 条 = 旧，12 条 = 新）。始终用 `.venv\Scripts\python.exe` 启动。

7. **下载任务与总结任务共用任务引擎，前端必须按 `job.kind` 区分**。总结任务没有媒体文件（`filename` / `filesize` 恒为 `null`），给它渲染「下载并选择保存位置」这类按钮必然失败。任务中心的 `ACTIVE_STATUSES` 也必须包含 `fetching_subtitle` / `summarizing`，否则进行中的总结任务不会出现在「进行中」筛选里。

8. **内嵌字幕必须手动注册 `FFmpegEmbedSubtitle` 后处理器**。`embedsubtitles` 这个 ydl_opt 只在 yt-dlp 的**命令行参数层**被翻译成后处理器（`yt_dlp/__init__.py` 的 `get_postprocessors()`）；以库方式调用 `YoutubeDL` 时它不会被读取，表现是字幕下载到了磁盘却始终没嵌进视频（已实测确认）。正确做法见 `backend/ytdlp_service.py` 的 `_subtitle_opts()` 与 `download()`。另外 `already_have_subtitle=False` 才会在嵌入后删掉外挂字幕文件。

## 常见任务指引

| 我要做什么 | 去哪里改 |
|---|---|
| 改配色、圆角、动效参数 | `frontend/src/styles/theme.css` |
| 新增首页区块 | `frontend/src/components/home/`，然后在 `views/HomeView.tsx` 挂载 |
| 新增 API 接口 | `backend/routers/`，数据模型加在 `backend/models.py` |
| 调整下载参数（格式、并发、命名） | `backend/ytdlp_service.py` 的 `_base_opts()` / `_filename_opts()` / `_resolve_format_string()`（旧文档里的 `build_ydl_opts()` 已不存在） |
| 改「保存位置选择」与落盘交互 | `frontend/src/lib/saveFile.ts`。注意 `showSaveFilePicker()` 必须在点击处理器内直接调用，不能等下载结束再弹（浏览器要求瞬时用户激活） |
| 调整并发数、超时、目录 | `backend/config.py` |
| 新增平台支持 | 通常不需要改代码，yt-dlp 自带 1000+ 站点支持 |
| 排查下载失败 | 先看 `docs/开发文档.md` 第四部分，再看后端日志 |
| 排查抖音解析失败 | `backend/douyin_browser.py`（需要本机有 Edge 或 Chrome；缺依赖时自动降级回 yt-dlp）。弹窗式分享链接（`?modal_id=`）会由 `canonical_page_url()` 归一成 `/video/<id>` |
| 改 AI 总结的提示词与输出结构 | `backend/summarizer.py`（提示词、结构化解析、章节时间映射） |
| 改 AI 问答的语气、引用格式或历史轮数 | `backend/qa.py`（`SYSTEM_PROMPT`、`HISTORY_TURNS`、`normalize_citations`） |
| 改思维导图的层级规则 | `backend/mindmap.py`（`SYSTEM_PROMPT`、`MAX_DEPTH`、`MAX_CHILDREN`） |
| 换模型、调超时或截断长度 | `backend/config.py` 的 `LLM_MODEL`、`LLM_TIMEOUT`、`SUMMARY_MAX_CHARS`；密钥填 `.env` 里的 `VIDGRAB_DASHSCOPE_API_KEY`（**刻意带前缀**，避开通用的 `DASHSCOPE_API_KEY`），改后需重启后端 |
| 确认千问密钥格式是否正常 | 官方现行格式是 `sk-ws-` 前缀（工作空间／按量付费）或 `sk-sp-`（Token 套餐），长约 117 字符，与早期约 35 字符的 `sk-` 完全不同，长密钥不是异常 |
| 改字幕轨道的排序与展示名 | `frontend/src/lib/subtitle.ts`（`rankSubtitles()`、`languageLabel()`、`supportedFormats()`；下载内嵌与 AI 解读的默认选中项由同一个排序决定） |
| 改下载时的字幕内嵌行为 | `backend/ytdlp_service.py` 的 `_subtitle_opts()`、`subtitle_embed_supported()`、`_probe_embedded_subtitle()`；任务字段见 `backend/models.py` 的 `JobCreateRequest.subtitle_language` 与 `JobDetail.subtitle_embedded` |
| 排查「下载的视频没有字幕」 | 先看后端日志里的 `字幕未能内嵌`。B站 优先通过 `x/web-interface/view → x/v2/dm/view` 获取 CC/AI 字幕；若公开接口没有返回轨道，再看 `.env` 的 `BILIBILI_COOKIE`（浏览器里的 `SESSDATA`）并重启后端。抖音基本没有字幕轨道；纯音频档位按设计不内嵌。平台限流（429）也会让字幕静默失败，任务本身仍会成功 |
| 排查总结报「没有可用字幕」 | 本功能只吃平台自带字幕、**不做语音转写**，所以这类视频无法生成解读。B站 会优先读取公开的 `dm/view` CC/AI 字幕；若接口提示需要登录或确实无轨道，再配置 `BILIBILI_COOKIE`。抖音没有字幕轨道，只能换视频。 |
| 配置 / 修复 B站 登录态 | 运行 `scripts/bilibili_login.py` 扫码一次，自动写入 `.env` 的 `BILIBILI_COOKIE`（登录态持久化在 `.browser-profile/`，已在 .gitignore）；已配置时用 `--check` 验证是否还有效。注意 `--from-browser` 要求浏览器**完全退出**，Chromium 会独占锁定 Cookie 数据库，运行中必然读不到 |
| 查「取到字幕却报平台未返回字幕」 | `backend/ytdlp_service.py` 的 `_READABLE_SUBTITLE_SUFFIXES`。yt-dlp 按字幕项自身的 `ext` 落盘，`subtitlesformat` 只是偏好：B站 只有 srt，请求 vtt 会写出 `.srt`。收集产物必须按实际后缀匹配，不能按请求格式 |

## 后续扩展方向

已在 `docs/开发文档.md` 第一部分中详细规划，简述：

- **字幕翻译**：yt-dlp 本身支持字幕提取（`writesubtitles` 参数），需要新增字幕处理链路。
- **付费能力**：目前仅 UI 展示层。接入真实支付需新增用户体系与订单表，届时需要引入数据库。

> 注意：**无字幕视频的语音转写（ASR）不在规划内**，这是明确的产品取舍（见 `docs/开发文档.md` 第四部分第 16 条）。
> 没有平台字幕轨的视频就只给可操作的中文提示，不要把它当成「待补的覆盖率缺口」。
