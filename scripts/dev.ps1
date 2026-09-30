# SaveFast 开发模式启动脚本
#
# 同时启动两个进程：
#   - 后端 FastAPI + uvicorn，监听 127.0.0.1:8000，开启 --reload
#   - 前端 Vite dev server，监听 127.0.0.1:5173
#
# Vite 会把 /api 请求代理到后端（见 frontend/vite.config.ts），
# 所以开发时只需访问 http://127.0.0.1:5173，无需关心跨域。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/dev.ps1 -BackendPort 8001 -FrontendPort 5174
#
# 按 Ctrl+C 会同时结束两个进程。

[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    # 只启动后端
    [switch]$BackendOnly,
    # 只启动前端
    [switch]$FrontendOnly
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$FrontendDir = Join-Path $ProjectRoot "frontend"

if (-not (Test-Path $VenvPython)) {
    Write-Host "未找到虚拟环境：$VenvPython" -ForegroundColor Red
    Write-Host "请先运行：powershell -ExecutionPolicy Bypass -File scripts/setup.ps1" -ForegroundColor Yellow
    exit 1
}

$processes = @()

function Start-Backend {
    Write-Host "[后端] 启动 uvicorn -> http://127.0.0.1:$BackendPort" -ForegroundColor Cyan

    # 用 Start-Process 起独立进程，这样两个服务的日志不会互相穿插。
    # PYTHONIOENCODING 提前写入当前进程环境，子进程会自动继承。
    # 注意：不用 Start-Process 的 -Environment 参数，它需要 PowerShell 7.4+。
    $env:PYTHONIOENCODING = "utf-8"

    $uvicornArgs = @(
        "-m", "uvicorn", "backend.main:app",
        "--host", "127.0.0.1",
        "--port", "$BackendPort",
        "--reload",
        "--log-level", "info"
    )

    $proc = Start-Process -FilePath $VenvPython `
        -ArgumentList $uvicornArgs `
        -WorkingDirectory $ProjectRoot `
        -PassThru

    return $proc
}

function Start-Frontend {
    if (-not (Test-Path $FrontendDir)) {
        Write-Host "[前端] frontend 目录不存在，跳过。" -ForegroundColor Yellow
        return $null
    }
    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Write-Host "[前端] 未安装依赖，正在执行 npm install ..." -ForegroundColor Yellow
        Push-Location $FrontendDir
        try { & npm install } finally { Pop-Location }
    }

    Write-Host "[前端] 启动 Vite -> http://127.0.0.1:$FrontendPort" -ForegroundColor Cyan

    # npm 在 Windows 上是 npm.cmd，Start-Process 需要完整文件名
    $npmCmd = (Get-Command "npm.cmd" -ErrorAction SilentlyContinue).Source
    if (-not $npmCmd) {
        $npmCmd = (Get-Command "npm").Source
    }

    $proc = Start-Process -FilePath $npmCmd `
        -ArgumentList @("run", "dev", "--", "--port", "$FrontendPort", "--strictPort") `
        -WorkingDirectory $FrontendDir `
        -PassThru

    return $proc
}

Write-Host "SaveFast 开发模式" -ForegroundColor Magenta
Write-Host "项目根目录：$ProjectRoot"

try {
    if (-not $FrontendOnly) {
        $backend = Start-Backend
        $processes += $backend
    }
    if (-not $BackendOnly) {
        $frontend = Start-Frontend
        if ($frontend) { $processes += $frontend }
    }

    Write-Host ""
    Write-Host "服务已启动，按 Ctrl+C 停止全部。" -ForegroundColor Green
    if (-not $FrontendOnly) {
        Write-Host "  API 文档  http://127.0.0.1:$BackendPort/docs" -ForegroundColor Gray
    }
    if (-not $BackendOnly) {
        Write-Host "  前端页面  http://127.0.0.1:$FrontendPort" -ForegroundColor Gray
    }
    Write-Host ""

    # 等待任一进程退出，或用户 Ctrl+C
    while ($true) {
        Start-Sleep -Milliseconds 800
        foreach ($p in $processes) {
            if ($p.HasExited) {
                Write-Host "进程 $($p.ProcessName) (PID $($p.Id)) 已退出，停止全部服务。" -ForegroundColor Yellow
                throw "子进程退出"
            }
        }
    }
} finally {
    Write-Host ""
    Write-Host "正在停止服务 ..." -ForegroundColor Yellow
    foreach ($p in $processes) {
        if ($p -and -not $p.HasExited) {
            # /T 连同子进程一起结束，避免 uvicorn 的 reload 子进程残留占用端口
            & taskkill /PID $p.Id /T /F 2>&1 | Out-Null
            Write-Host "  已停止 PID $($p.Id)" -ForegroundColor Gray
        }
    }
    Write-Host "全部服务已停止。" -ForegroundColor Green
}
