# VidGrab 初始化脚本
#
# 做四件事（全部幂等，可重复执行）：
#   1. 用 Python 3.12 建独立 venv（不要用 Anaconda 的 3.14，见 `docs/开发文档.md` 第四部分第 1 条）
#   2. 安装 requirements.txt 中的后端依赖
#   3. 预热 ffmpeg 与 ffprobe 二进制（首次约 100MB，提前下载避免首次下载视频时卡住）
#   4. 安装前端 npm 依赖
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/setup.ps1 -SkipFrontend

[CmdletBinding()]
param(
    # 跳过前端依赖安装
    [switch]$SkipFrontend,
    # 跳过 ffmpeg 预热
    [switch]$SkipFFmpeg
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvDir = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$FrontendDir = Join-Path $ProjectRoot "frontend"

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host "    [OK] $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Write-Host "    [!] $Message" -ForegroundColor Yellow
}

Write-Host "VidGrab 环境初始化" -ForegroundColor Magenta
Write-Host "项目根目录：$ProjectRoot"

# --------------------------------------------------------------------------
# 1. 定位 Python 3.12
# --------------------------------------------------------------------------
Write-Step "检查 Python 3.12"

$pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
if ($pyLauncher) {
    # py -0p 列出所有已安装的 Python，用于判断 3.12 是否可用
    $installed = & py -0p 2>&1 | Out-String
    if ($installed -notmatch "3\.12") {
        Write-Warn "py 启动器未列出 3.12 版本，尝试直接使用 py -3.12"
    }
} else {
    throw "未找到 py 启动器。请先安装 Python 3.12（https://www.python.org/downloads/），安装时勾选 'py launcher'。"
}

# --------------------------------------------------------------------------
# 2. 建 venv
# --------------------------------------------------------------------------
Write-Step "准备虚拟环境"

if (Test-Path $VenvPython) {
    # 复用已有环境，但校验版本是否为 3.12
    $existing = & $VenvPython --version 2>&1
    Write-Ok "已存在虚拟环境（$existing），跳过创建"
} else {
    Write-Host "    创建 $VenvDir ..."
    & py -3.12 -m venv $VenvDir
    if (-not (Test-Path $VenvPython)) {
        throw "虚拟环境创建失败，请确认已安装 Python 3.12。"
    }
    Write-Ok "虚拟环境创建完成"
}

# 统一用 venv 里的 python，绝不裸敲 python（避免落到 Anaconda）
$version = & $VenvPython --version 2>&1
Write-Host "    使用的解释器：$VenvPython"
Write-Host "    版本：$version"

if ($version -notmatch "3\.12") {
    Write-Warn "虚拟环境不是 3.12（实际 $version）。建议删除 .venv 后重新运行本脚本。"
}

# --------------------------------------------------------------------------
# 3. 安装后端依赖
# --------------------------------------------------------------------------
Write-Step "安装后端依赖"

$env:PYTHONIOENCODING = "utf-8"
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    throw "后端依赖安装失败。"
}
Write-Ok "后端依赖安装完成"

# --------------------------------------------------------------------------
# 4. 预热 ffmpeg / ffprobe
# --------------------------------------------------------------------------
# 为什么单独预热：static-ffmpeg 首次调用才下载，若不预热，
# 用户第一次点下载时会卡住数分钟且没有任何界面提示。
Write-Step "预热 ffmpeg 与 ffprobe"

if ($SkipFFmpeg) {
    Write-Warn "按要求跳过 ffmpeg 预热"
} else {
    $probeScript = @'
from backend.ffmpeg_env import resolve_ffmpeg
import sys

info = resolve_ffmpeg(force_refresh=True)
if info.available:
    print("OK")
    print(info.ffmpeg)
    print(info.ffprobe)
    sys.exit(0)
print("FAIL")
print(info.error or "unknown")
sys.exit(1)
'@

    $tempScript = Join-Path $env:TEMP "vidgrab_ffmpeg_probe.py"
    Set-Content -Path $tempScript -Value $probeScript -Encoding UTF8
    try {
        & $VenvPython $tempScript | ForEach-Object { Write-Host "    $_" }
        if ($LASTEXITCODE -ne 0) {
            Write-Warn "ffmpeg 预热失败。下载视频时可能报错，可稍后重试本脚本。"
            Write-Warn "也可手动设置环境变量 VIDGRAB_FFMPEG_DIR 指向含 ffmpeg 与 ffprobe 的目录。"
        } else {
            Write-Ok "ffmpeg 与 ffprobe 就绪"
        }
    } finally {
        Remove-Item $tempScript -ErrorAction SilentlyContinue
    }
}

# --------------------------------------------------------------------------
# 5. 安装前端依赖
# --------------------------------------------------------------------------
Write-Step "安装前端依赖"

if ($SkipFrontend) {
    Write-Warn "按要求跳过前端依赖安装"
} elseif (-not (Test-Path $FrontendDir)) {
    Write-Warn "frontend 目录不存在，跳过。"
} else {
    $npm = Get-Command "npm" -ErrorAction SilentlyContinue
    if (-not $npm) {
        Write-Warn "未找到 npm。请安装 Node.js 20.19+ 或 22.12+ 后重试。"
    } else {
        Push-Location $FrontendDir
        try {
            # 有 lock 文件时用 npm ci 保证可复现，否则退回 npm install
            $lockFile = Join-Path $FrontendDir "package-lock.json"
            if (Test-Path $lockFile) {
                Write-Host "    检测到 package-lock.json，使用 npm ci"
                & npm ci
            } else {
                Write-Host "    未检测到 lock 文件，使用 npm install"
                & npm install
            }
            if ($LASTEXITCODE -ne 0) {
                Write-Warn "前端依赖安装失败。可尝试切换镜像源：npm config set registry https://registry.npmmirror.com"
            } else {
                Write-Ok "前端依赖安装完成"
            }
        } finally {
            Pop-Location
        }
    }
}

# --------------------------------------------------------------------------
# 6. 检查 YouTube JavaScript runtime
# --------------------------------------------------------------------------
Write-Step "检查 YouTube JavaScript runtime"
$deno = Get-Command "deno" -ErrorAction SilentlyContinue
$node = Get-Command "node" -ErrorAction SilentlyContinue
if ($deno) {
    $denoVersion = & deno --version 2>&1 | Select-Object -First 1
    Write-Ok "检测到 Deno（$denoVersion），YouTube EJS 可用"
} elseif ($node) {
    $nodeVersion = (& node --version 2>&1).ToString().Trim()
    $nodeMajor = 0
    if ($nodeVersion -match '^v(\d+)') {
        $nodeMajor = [int]$Matches[1]
    }
    if ($nodeMajor -ge 22) {
        Write-Ok "检测到 Node（$nodeVersion），YouTube EJS 可用"
    } else {
        Write-Warn "检测到 Node（$nodeVersion），但 yt-dlp YouTube EJS 需要 Node 22+，请升级 Node。"
    }
} else {
    Write-Warn "未检测到 Deno 或 Node。YouTube 解析需要 JavaScript runtime，请安装 Node 22+ 或 Deno 2.3+。"
}

# --------------------------------------------------------------------------
# 7. 检查抖音取流所需的本机浏览器
# --------------------------------------------------------------------------
Write-Step "检查抖音取流浏览器"

# 抖音详情接口要求页面脚本签名，后端改用无头浏览器执行页面脚本。
# Playwright 复用系统已安装的 Edge/Chrome，不需要额外下载浏览器内核。
$browserPaths = @(
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$foundBrowser = $browserPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($foundBrowser) {
    Write-Ok "检测到浏览器：$foundBrowser，抖音解析可用"
} else {
    Write-Warn "未检测到 Edge 或 Chrome。抖音解析需要本机浏览器，其它平台不受影响。"
}

# --------------------------------------------------------------------------
# 完成
# --------------------------------------------------------------------------
Write-Host ""
Write-Host "初始化完成。" -ForegroundColor Green
Write-Host ""
Write-Host "下一步：" -ForegroundColor Cyan
Write-Host "  开发模式  powershell -ExecutionPolicy Bypass -File scripts/dev.ps1"
Write-Host "  生产构建  powershell -ExecutionPolicy Bypass -File scripts/build.ps1"
Write-Host "  API 文档  http://127.0.0.1:8000/docs"
