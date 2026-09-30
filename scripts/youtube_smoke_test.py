"""YouTube 解析与下载冒烟测试。

用法：
    .venv/Scripts/python.exe scripts/youtube_smoke_test.py

该脚本会访问公开测试视频并执行元数据解析。传入 --download 时还会下载
低清晰度 MP4，完成后自动删除临时目录：
    .venv/Scripts/python.exe scripts/youtube_smoke_test.py --download

脚本需要网络、yt-dlp-ejs 和 Node/Deno；不作为离线回归测试的一部分。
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
    parser = argparse.ArgumentParser(description="验证 SaveFast 的 YouTube 解析与下载")
    parser.add_argument("--download", action="store_true", help="额外下载 360p 测试文件")
    args = parser.parse_args()

    result = probe(TEST_URL)
    print(f"解析成功：{result.title}")
    print(f"平台：{result.platform}，时长：{result.duration} 秒")
    print(f"清晰度档位：{len(result.formats)}，字幕轨道：{len(result.subtitles)}")

    if not args.download:
        return

    output_dir = Path(tempfile.mkdtemp(prefix="vidgrab-youtube-smoke-"))
    try:
        # 18 是 YouTube 常见的 360p MP4 测试格式；服务层会自动处理音频回退。
        downloaded = download(
            TEST_URL,
            "18",
            output_dir,
            cancel_event=threading.Event(),
            on_progress=lambda info: None,
        )
        path = Path(downloaded.filepath)
        assert path.is_file() and path.stat().st_size > 0
        print(f"下载成功：{path.name}（{downloaded.filesize} 字节）")
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
        print("临时下载目录已清理")


if __name__ == "__main__":
    main()
