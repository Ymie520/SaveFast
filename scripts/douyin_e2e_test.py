"""抖音端到端验证：解析推荐流弹窗链接 → 建任务 → 下载 → ffprobe 校验。

用法：.venv\\Scripts\\python.exe scripts/douyin_e2e_test.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"
TEST_URL = "https://www.douyin.com/jingxuan?modal_id=7689371847216893193"
FFPROBE = Path(".venv/Lib/site-packages/static_ffmpeg/bin/win32/ffprobe.exe")


def _post(path: str, payload: dict) -> dict:
    body = json.dumps(payload).encode()
    request = Request(
        f"{BASE}{path}", data=body, headers={"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=180) as response:
        return json.loads(response.read())


def _get(path: str, timeout: int = 30) -> dict:
    with urlopen(f"{BASE}{path}", timeout=timeout) as response:
        return json.loads(response.read())


def main() -> int:
    print(f"[1/4] 解析：{TEST_URL}")
    start = time.monotonic()
    parsed = _post("/api/parse", {"url": TEST_URL})
    print(f"      标题：{parsed.get('title')}")
    print(f"      作者：{parsed.get('uploader')}  时长：{parsed.get('duration')}s")
    print(f"      平台：{parsed.get('platform')}  封面：{str(parsed.get('thumbnail'))[:60]}")
    formats = parsed.get("formats") or []
    print(f"      档位 {len(formats)} 个，解析耗时 {time.monotonic() - start:.1f}s")
    if len(formats) < 2:
        print("      失败：档位数量异常")
        return 1
    for item in formats:
        print(
            f"        - {item.get('label')}  {item.get('resolution')}  "
            f"{item.get('filesize')} 字节  {item.get('note')}"
        )

    # 选中间档位，验证非最高清晰度也能下载
    chosen = formats[min(2, len(formats) - 1)]
    print(f"\n[2/4] 建任务：选定 {chosen.get('label')}")
    job = _post(
        "/api/jobs",
        {
            "url": TEST_URL,
            "format_id": chosen["id"],
            "mode": "center",
            "title": parsed.get("title"),
            "thumbnail": parsed.get("thumbnail"),
            "platform": parsed.get("platform"),
            "format_label": chosen.get("label"),
        },
    )
    job_id = job.get("job_id") or job.get("id")
    print(f"      job_id={job_id}")

    print("\n[3/4] 等待下载完成…")
    deadline = time.monotonic() + 300
    snapshot: dict = {}
    while time.monotonic() < deadline:
        snapshot = _get(f"/api/jobs/{job_id}")
        status = snapshot.get("status")
        progress = snapshot.get("progress") or 0
        if status in ("finished", "failed", "cancelled"):
            print(f"      终态：{status}  进度 {progress:.1f}%")
            break
        time.sleep(2)
    else:
        print("      失败：超时未完成")
        return 1

    if snapshot.get("status") != "finished":
        print(f"      失败：{snapshot.get('error') or snapshot.get('message')}")
        return 1

    filename = snapshot.get("filename")
    filesize = snapshot.get("filesize") or 0
    print(f"      产物：{filename}  {filesize} 字节")

    # 从 API 拉回产物，确认下载端点可用
    path = f"/api/jobs/{job_id}/file?disposition=attachment"
    with urlopen(f"{BASE}{path}", timeout=120) as response:
        data = response.read()
    print(f"      HTTP 拉取：{len(data)} 字节，状态 {response.status}")

    print("\n[4/4] ffprobe 校验产物")
    job_dir = Path("downloads") / job_id
    produced = list(job_dir.glob("*")) if job_dir.is_dir() else []
    target = next((p for p in produced if p.suffix.lower() == ".mp4"), None)
    if target is None:
        print(f"      失败：{job_dir} 下没有 mp4")
        return 1
    result = subprocess.run(
        [
            str(FFPROBE),
            "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height",
            "-show_entries", "format=duration,size",
            "-of", "json",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        print(f"      失败：ffprobe 退出码 {result.returncode}\n{result.stderr[:400]}")
        return 1
    info = json.loads(result.stdout)
    for stream in info.get("streams", []):
        print(f"      {stream.get('codec_type')}: {stream.get('codec_name')} "
              f"{stream.get('width')}x{stream.get('height')}")
    fmt = info.get("format", {})
    print(f"      时长 {fmt.get('duration')}s，容器体积 {fmt.get('size')} 字节")

    expected = chosen.get("filesize")
    if expected and abs(len(data) - expected) > max(4096, expected * 0.02):
        print(f"      警告：档位标注 {expected} 字节，实际 {len(data)} 字节")

    print("\n抖音端到端验证通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())