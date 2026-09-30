"""B站 登录助手：把可选的 Cookie 写入 .env，兼容需要登录的 B站 字幕轨道。

B站字幕默认优先走公开的 `x/v2/dm/view` 接口；部分视频或接口限流时仍需要
登录态，因此本脚本作为兼容入口，不再把 Cookie 视为所有 B站 视频的必需项。

两种获取方式
------------
1. **扫码登录（默认）**：打开一个真实浏览器窗口，用 B站 App 扫码登录，
   脚本自动把 Cookie 写入 `.env`。登录态持久化在项目下的
   `.browser-profile/bilibili/`，下次运行无需重新扫码。
2. **读取本机浏览器（`--from-browser`）**：直接从 Edge / Chrome 的
   Cookie 数据库读取。要求浏览器**完全退出**——Chromium 系浏览器会
   独占锁定 Cookie 数据库，浏览器开着时读取必然失败。

用法
----
    .venv\Scripts\python.exe scripts/bilibili_login.py
    .venv\Scripts\python.exe scripts/bilibili_login.py --from-browser
    .venv\Scripts\python.exe scripts/bilibili_login.py --check

改完 `.env` 必须**重启后端**才会生效。
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# 允许以脚本方式直接运行（把项目根目录加入 sys.path）
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import settings  # noqa: E402

# 登录态持久化目录。放在项目内，不污染系统浏览器配置。
PROFILE_DIR = PROJECT_ROOT / ".browser-profile" / "bilibili"

# 需要写进 Cookie 头里的字段。
# SESSDATA 是鉴权主体；bili_jct 供写操作使用；DedeUserID 与 buvid 系列
# 让请求看起来更像真实浏览器，降低被风控拦截的概率。
_WANTED_COOKIES = (
    "SESSDATA",
    "bili_jct",
    "DedeUserID",
    "DedeUserID__ckMd5",
    "buvid3",
    "buvid4",
    "b_nut",
)

# 扫码登录的最长等待时间（秒）。
# 语义是「用户关掉窗口之前一直等」，所以给一个宽松的上限即可：
# 真正的退出条件是「拿到 Cookie」或「用户手动关闭窗口」。
LOGIN_TIMEOUT_SECONDS = 1800

ENV_KEY = "BILIBILI_COOKIE"


def _find_env_line(lines: list[str]) -> int:
    """找出 .env 中 BILIBILI_COOKIE 所在行（含被注释的形式）。

    返回 -1 表示文件里还没有这一项，需要在末尾追加。
    """
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#"):
            stripped = stripped.lstrip("#").strip()
        if stripped.split("=", 1)[0].strip() == ENV_KEY:
            return index
    return -1


def write_cookie_to_env(cookie_header: str) -> Path:
    """把 Cookie 写入 .env。已存在该项时原地替换，不重复追加。"""
    env_path = PROJECT_ROOT / ".env"
    original = env_path.read_text(encoding="utf-8") if env_path.is_file() else ""
    lines = original.splitlines()

    new_line = f"{ENV_KEY}={cookie_header}"
    index = _find_env_line(lines)
    if index >= 0:
        lines[index] = new_line
    else:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("# B站 登录 Cookie，由 scripts/bilibili_login.py 写入")
        lines.append("# 有效期与浏览器登录态一致，过期后重新运行脚本即可")
        lines.append(new_line)

    # 保留结尾换行，避免后续手工编辑时把最后一行和提示粘在一起
    env_path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    return env_path


def cookie_header_from_jar(cookies: list[dict]) -> str:
    """从浏览器 Cookie 列表里挑出需要的字段，拼成 Cookie 请求头的值。"""
    wanted: dict[str, str] = {}
    for item in cookies:
        name = str(item.get("name") or "")
        value = str(item.get("value") or "")
        domain = str(item.get("domain") or "")
        if name in _WANTED_COOKIES and "bilibili.com" in domain and value:
            # 同名 Cookie 可能同时存在于 .bilibili.com 与 www.bilibili.com，
            # 取第一个即可（两者等价），后出现的会覆盖前者
            wanted.setdefault(name, value)
    if "SESSDATA" not in wanted:
        return ""
    # 按固定顺序拼接，便于人工核对与版本对比
    return "; ".join(f"{name}={wanted[name]}" for name in _WANTED_COOKIES if name in wanted)


# --------------------------------------------------------------------------
# 方式一：从本机浏览器读取
# --------------------------------------------------------------------------


def read_from_browser(browser: str) -> str:
    """用 yt-dlp 的 Cookie 提取能力读取本机浏览器登录态。

    浏览器未退出时 Chromium 会独占锁定 Cookie 数据库，这里会失败并给出提示。
    """
    from yt_dlp.cookies import extract_cookies_from_browser

    jar = extract_cookies_from_browser(browser)
    cookies = [
        {"name": c.name, "value": c.value, "domain": c.domain or ""}
        for c in jar
    ]
    return cookie_header_from_jar(cookies)


# --------------------------------------------------------------------------
# 方式二：扫码登录
# --------------------------------------------------------------------------


def scan_login() -> str:
    """打开真实浏览器窗口，等用户扫码登录后取出 Cookie。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的可读提示
        raise SystemExit(
            "缺少 playwright 依赖，无法打开扫码窗口。\n"
            "请先运行：.venv\\Scripts\\python.exe -m pip install playwright\n"
            f"原始错误：{exc}"
        ) from exc

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"登录态将保存在：{PROFILE_DIR}", flush=True)

    with sync_playwright() as p:
        context = None
        for channel in ("msedge", "chrome"):
            try:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=str(PROFILE_DIR),
                    channel=channel,
                    headless=False,
                    viewport={"width": 1180, "height": 820},
                    args=["--no-first-run", "--no-default-browser-check"],
                )
                print(f"已用 {channel} 打开浏览器窗口", flush=True)
                break
            except Exception as exc:  # noqa: BLE001 - 逐个渠道尝试
                print(f"{channel} 启动失败：{str(exc)[:160]}")
        if context is None:
            raise SystemExit(
                "未能启动浏览器。请确认本机已安装 Microsoft Edge 或 Google Chrome。"
            )

        page = context.pages[0] if context.pages else context.new_page()

        # 先看持久化目录里是否已有有效登录态，避免每次都要求重新扫码
        existing = cookie_header_from_jar(context.cookies("https://www.bilibili.com"))
        if existing:
            print("检测到已保存的登录态，无需重新扫码。")
            context.close()
            return existing

        page.goto("https://passport.bilibili.com/login", wait_until="domcontentloaded")
        # flush=True 是必要的：脚本的 stdout 在被工具接管时不是 tty，
        # Python 默认会块缓冲，用户会看不到任何提示，以为脚本卡死了。
        print("=" * 66, flush=True)
        print("请在弹出的浏览器窗口中使用 B站 App 扫码登录（或输入账号密码）。", flush=True)
        print("登录成功会自动继续；想放弃就直接关闭那个浏览器窗口。", flush=True)
        print("=" * 66, flush=True)

        deadline = time.time() + LOGIN_TIMEOUT_SECONDS
        header = ""
        while time.time() < deadline:
            # 每 2 秒轮询一次，登录成功的瞬间就能拿到 Cookie，无需用户确认
            try:
                header = cookie_header_from_jar(context.cookies("https://www.bilibili.com"))
            except Exception:  # noqa: BLE001 - 用户关闭窗口后上下文即失效
                break
            if header:
                break
            if not context.pages:
                break  # 用户手动关掉了窗口
            time.sleep(2)

        try:
            context.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响已取到的 Cookie
            pass

    if not header:
        raise SystemExit(
            "等待超时，没有检测到 B站 登录态。请重新运行脚本并完成扫码登录。"
        )
    return header


def check_configured() -> int:
    """检查 .env 里是否已配置 Cookie，并顺手调用一次接口验证有效性。"""
    raw = (settings.bilibili_cookie or "").strip()
    if not raw:
        print("未配置 BILIBILI_COOKIE —— B站 视频目前拿不到字幕。")
        print("运行下面的命令完成配置：")
        print("  .venv\\Scripts\\python.exe scripts/bilibili_login.py")
        return 1

    print(f"已配置 BILIBILI_COOKIE：{'SESSDATA' if 'SESSDATA' in raw else raw[:24] + '…'}")
    if "SESSDATA" not in raw:
        print("注意：值里没有 SESSDATA，B站 字幕接口很可能仍然拒绝匿名请求。")

    from curl_cffi import requests

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.bilibili.com/",
        "Cookie": raw,
    }
    try:
        payload = requests.get(
            "https://api.bilibili.com/x/web-interface/nav",
            headers=headers,
            impersonate="chrome",
            timeout=30,
        ).json()
    except Exception as exc:  # noqa: BLE001
        print(f"校验失败（网络问题）：{exc}")
        return 2

    data = payload.get("data") or {}
    if data.get("isLogin"):
        print(f"Cookie 有效：已登录 {data.get('uname')}（uid={data.get('mid')}）")
        return 0

    print("Cookie 已失效或无效：B站 未认为当前处于登录状态。")
    print("请重新运行 scripts/bilibili_login.py 获取新的 SESSDATA。")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="B站 登录助手（写入 .env 的 BILIBILI_COOKIE）")
    parser.add_argument(
        "--from-browser",
        metavar="BROWSER",
        nargs="?",
        const="edge",
        help="从本机浏览器读取 Cookie（edge / chrome），要求浏览器已完全退出",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="只检查 .env 中现有的 Cookie 是否有效，不做任何修改",
    )
    args = parser.parse_args()

    if args.check:
        return check_configured()

    if args.from_browser:
        browser = args.from_browser
        print(f"尝试从 {browser} 读取 Cookie…")
        try:
            header = read_from_browser(browser)
        except Exception as exc:  # noqa: BLE001 - 读取失败要给出可操作建议
            print(f"读取失败：{str(exc)[:200]}")
            print()
            print("常见原因是浏览器仍在运行（Chromium 会独占锁定 Cookie 数据库）。")
            print("请彻底退出该浏览器后重试，或改用扫码登录：")
            print("  .venv\\Scripts\\python.exe scripts/bilibili_login.py")
            return 2
        if not header:
            print(f"{browser} 中没有检测到 B站 登录态（缺少 SESSDATA）。")
            print("请先在浏览器里登录 B站，或改用扫码登录。")
            return 2
    else:
        header = scan_login()

    path = write_cookie_to_env(header)
    print()
    print(f"已写入 {path}")
    print("Cookie 预览：" + header[:60] + "…")
    print()
    print("请重启后端使其生效：")
    print("  powershell -ExecutionPolicy Bypass -File scripts/dev.ps1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
