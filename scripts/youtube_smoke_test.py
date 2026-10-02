"""YouTube 通用 yt-dlp 解析与下载冒烟测试。

用法：
    .venv/Scripts/python.exe scripts/youtube_smoke_test.py
    .venv/Scripts/python.exe scripts/youtube_smoke_test.py --download

该脚本需要网络访问 YouTube。它只验证参考项目采用的普通 yt-dlp 路径，
不依赖 PO Token Provider、第三方解析服务或额外 JavaScript runtime。
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.ytdlp_service import download, probe

TEST_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def main() -> None:
    parser = argparse.ArgumentParser(description="验证 SaveFast 的 YouTube 通用解析与下载")
    parser.add_argument("--download", action="store_true", help="额外下载低清晰度测试文件")
    args = parser.parse_args()

    result = probe(TEST_URL)
    print(f"解析成功：{result.title}")
    print(f"平台：{result.platform}，时长：{result.duration} 秒")
    print(f"清晰度档位：{len(result.formats)}，字幕轨道：{len(result.subtitles)}")

    if not args.download:
        return

    output_dir = Path(tempfile.mkdtemp(prefix="vidgrab-youtube-smoke-"))
    try:
        format_id = next(
            (item.id for item in result.formats if item.height and item.height <= 360),
            "__best__",
        )
        downloaded = download(
            TEST_URL,
            format_id,
            output_dir,
            cancel_event=threading.Event(),
            on_progress=lambda info: None,
        )
        path = Path(downloaded.filepath)
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError("下载完成但输出文件无效")
        print(f"下载成功：{path.name}（{downloaded.filesize} 字节）")
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
        print("临时下载目录已清理")


if __name__ == "__main__":
    main()
