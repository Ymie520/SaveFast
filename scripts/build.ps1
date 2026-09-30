# SaveFast 生产构建脚本
#
# 流程：
#   1. 类型检查（可跳过）—— 提前暴露类型错误，避免 build 中途才失败
#   2. npm run build -> frontend/dist
#   3. 提示如何单端口启动
#
# 重要：backend/main.py 里 `_dist = settings.frontend_dist` 与 `_dist.is_dir()`
# 是在**模块导入时**求值的。所以必须先构建前端、再启动后端，
# 否则后端会走「前端尚未构建」分支，只返回一段 JSON 提示。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/build.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/build.ps1 -SkipTypeCheck
#   powershell -ExecutionPolicy Bypass -File scripts/build.ps1 -Serve

[CmdletBinding()]
param(
    # 跳过 tsc 类型检查
    [switch]$SkipTypeCheck,
    # 构建完成后直接启动单端口服务
    [switch]$Serve
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $ProjectRoot "frontend"
$DistDir = Join-Path $FrontendDir "dist"
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

if (-not (Test-Path $FrontendDir)) {
    Write-Host "frontend 目录不存在：$FrontendDir" -ForegroundColor Red
    exit 1
}

Write-Host "SaveFast 生产构建" -ForegroundColor Magenta

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Step "安装前端依赖"
    Push-Location $FrontendDir
    try { & npm install } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "前端依赖安装失败。" }
}

Push-Location $FrontendDir
try {
    # ----------------------------------------------------------------------
    # 1. 类型检查
    # ----------------------------------------------------------------------
    if ($SkipTypeCheck) {
        Write-Host ""
        Write-Host "==> 按要求跳过类型检查" -ForegroundColor Yellow
    } else {
        Write-Step "类型检查（tsc --noEmit）"
        & npx tsc --noEmit
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "类型检查未通过，构建中止。" -ForegroundColor Red
            Write-Host "修复后重试，或用 -SkipTypeCheck 跳过（不推荐，Vite 不做类型检查）。" -ForegroundColor Yellow
            exit 1
        }
        Write-Host "    类型检查通过" -ForegroundColor Green
    }

    # ----------------------------------------------------------------------
    # 2. 构建
    # ----------------------------------------------------------------------
    Write-Step "构建前端（vite build）"
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "前端构建失败。" }

    # ----------------------------------------------------------------------
    # 3. SEO 预渲染
    # 先构建 Node 端 bundle，再逐路由生成带独立 TDK 的静态 HTML，
    # 同时产出 robots.txt、sitemap.xml、llms.txt 和 llms-full.txt。详见 frontend/scripts/prerender.mjs
    # ----------------------------------------------------------------------
    Write-Step "SEO 预渲染（SSR bundle + 各路由 HTML + robots/sitemap）"
    & npm run build:ssr
    if ($LASTEXITCODE -ne 0) { throw "SSR 构建失败，预渲染无法继续。" }
    & npm run prerender
    if ($LASTEXITCODE -ne 0) { throw "预渲染失败。" }
} finally {
    Pop-Location
}

# --------------------------------------------------------------------------
# 4. 校验产物
# --------------------------------------------------------------------------
Write-Step "校验构建产物"

$indexHtml = Join-Path $DistDir "index.html"
if (-not (Test-Path $indexHtml)) {
    throw "构建产物缺少 index.html：$indexHtml"
}

# 预渲染产物与 SEO 文件的检查清单
$requiredArtifacts = @(
    "robots.txt",
    "sitemap.xml",
    "llms.txt",
    "llms-full.txt",
    "og-cover.png",
    "favicon.svg",
    "favicon.ico",
    "apple-touch-icon.png",
    "features\index.html",
    "about\index.html",
    "guide\index.html",
    "faq\index.html",
    "plans\index.html",
    "privacy\index.html",
    "terms\index.html",
    "summary\index.html",
    "guide\bilibili-download\index.html",
    "guide\youtube-download\index.html",
    "guide\video-ai-summary\index.html",
    "guide\douyin-download\index.html",
    "guide\subtitle-export\index.html"
)

$missing = @()
foreach ($artifact in $requiredArtifacts) {
    if (-not (Test-Path (Join-Path $DistDir $artifact))) {
        $missing += $artifact
    }
}

$totalSize = (Get-ChildItem $DistDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
$fileCount = (Get-ChildItem $DistDir -Recurse -File).Count

Write-Host "    产物目录：$DistDir"
Write-Host "    文件数：$fileCount，总大小：$([math]::Round($totalSize / 1KB, 1)) KB"

if ($missing.Count -gt 0) {
    Write-Host "    以下预渲染产物缺失：" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "      $_" -ForegroundColor Red }
    throw "预渲染产物不完整，请检查 prerender 步骤的输出。"
}

Write-Host "    SEO/GEO 产物完整：robots.txt、sitemap.xml、llms.txt、llms-full.txt、图标与 16 份路由 HTML" -ForegroundColor Green

# SPA fallback 依赖后端正确加载 dist，这里确认后端能识别到
if (Test-Path $VenvPython) {
    $check = @"
from backend.config import settings
print('OK' if settings.frontend_dist.is_dir() else 'MISSING')
print(settings.frontend_dist)
"@
    $result = $check | & $VenvPython - 2>&1
    if ($result -match "OK") {
        Write-Host "    后端已能识别前端产物（单端口模式可用）" -ForegroundColor Green
    } else {
        Write-Host "    后端未能识别前端产物，请检查 config.py 的 frontend_dist 配置" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "构建完成。" -ForegroundColor Green
Write-Host ""
Write-Host "本机自用（单端口，推荐）：" -ForegroundColor Cyan
Write-Host "  .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
Write-Host "  然后访问 http://127.0.0.1:8000"
Write-Host ""
Write-Host "注意：改动前端代码后需要重新执行本脚本，后端不会热更新前端。" -ForegroundColor Gray
Write-Host "SEO 说明：页面标题与描述统一在 frontend/src/lib/seo.ts 维护；" -ForegroundColor Gray
Write-Host "          上线前请用 VITE_SITE_URL 环境变量指定正式域名，再重新构建。" -ForegroundColor Gray

if ($Serve) {
    Write-Host ""
    Write-Host "==> 启动单端口服务（Ctrl+C 停止）" -ForegroundColor Cyan
    $env:PYTHONIOENCODING = "utf-8"
    & $VenvPython -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --log-level info
}
