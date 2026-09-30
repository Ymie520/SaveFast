"""生成 SaveFast 的站点图标与社交分享图。

用途：
    frontend/public/favicon.svg          矢量图标，浏览器标签页优先使用
    frontend/public/favicon.ico          ICO 兜底（16/32/48 三档）
    frontend/public/apple-touch-icon.png iOS 添加到主屏幕使用的图标
    frontend/public/og-cover.png         社交分享图，1200x630

设计说明：
    几何形状与 `frontend/src/components/layout/Logo.tsx` 里的内联 SVG 保持一致
    （视频窗口、播放符号与下载箭头），色值直接取自 `frontend/src/styles/theme.css` 的主题变量，
    改主题色时两边要一起改。

依赖：
    Pillow 只在本脚本执行时需要，产物是提交到版本库的静态文件，
    因此不写入 requirements.txt。

用法（在项目根目录执行）：
    .venv\\Scripts\\python.exe scripts/seo_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# --- 主题色，与 frontend/src/styles/theme.css 保持一致 ---
BRAND = (36, 107, 235)  # --color-brand
BRAND_LIGHT = (112, 164, 255)  # --color-brand-light
SURFACE = (255, 255, 255)  # --color-surface
PRIMARY = (20, 32, 51)  # --color-primary
SECONDARY = (97, 112, 134)  # --color-secondary
ACCENT = (191, 232, 255)  # --color-accent

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "frontend" / "public"

# Windows 自带字体，用于分享图里的中文标题
FONT_BOLD_CANDIDATES = [
    Path("C:/Windows/Fonts/msyhbd.ttc"),
    Path("C:/Windows/Fonts/msyh.ttc"),
]
FONT_REGULAR_CANDIDATES = [
    Path("C:/Windows/Fonts/msyh.ttc"),
    Path("C:/Windows/Fonts/segoeui.ttf"),
]


def load_font(candidates: list[Path], size: int) -> ImageFont.FreeTypeFont:
    """按顺序尝试加载第一个可用字体。全部失败时退回 Pillow 内置位图字体。"""
    for path in candidates:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default(size)


def draw_savefast_glyph(
    draw: ImageDraw.ImageDraw,
    origin: tuple[float, float],
    scale: float,
    color: tuple[int, int, int],
    background: tuple[int, int, int],
) -> None:
    """绘制与 Logo.tsx 一致的视频播放与下载图形。"""
    ox, oy = origin

    def box(values: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        left, top, right, bottom = values
        return (ox + left * scale, oy + top * scale, ox + right * scale, oy + bottom * scale)

    # 外层视频窗口：先绘制实体轮廓，再挖出内部画布。
    draw.rounded_rectangle(box((16, 29, 164, 170)), radius=12 * scale, fill=color)
    draw.rectangle(box((34, 47, 146, 152)), fill=background)
    draw.rectangle(box((34, 152, 110, 170)), fill=background)
    draw.rectangle(box((146, 47, 164, 90)), fill=background)

    # 中间播放按钮采用镂空三角形。
    draw.polygon(
        [(ox + 75 * scale, oy + 67 * scale), (ox + 75 * scale, oy + 129 * scale), (ox + 119 * scale, oy + 101 * scale)],
        fill=color,
    )
    draw.polygon(
        [(ox + 82 * scale, oy + 88 * scale), (ox + 97 * scale, oy + 99 * scale), (ox + 82 * scale, oy + 110 * scale)],
        fill=background,
    )

    # 右下角下载箭头覆盖在视频窗口上。
    draw.rounded_rectangle(box((141, 102, 159, 151)), radius=8 * scale, fill=color)
    draw.polygon(
        [(ox + 128 * scale, oy + 132 * scale), (ox + 150 * scale, oy + 154 * scale), (ox + 172 * scale, oy + 132 * scale),
         (ox + 184 * scale, oy + 144 * scale), (ox + 159 * scale, oy + 169 * scale), (ox + 141 * scale, oy + 169 * scale),
         (ox + 116 * scale, oy + 144 * scale)],
        fill=color,
    )


def render_app_icon(size: int) -> Image.Image:
    """生成方形应用图标：品牌色圆角底 + 白色视频播放与下载图形。"""
    factor = 4
    canvas_size = size * factor
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    radius = int(canvas_size * 0.22)
    draw.rounded_rectangle((0, 0, canvas_size - 1, canvas_size - 1), radius=radius, fill=BRAND)
    draw_savefast_glyph(draw, (0, 0), canvas_size / 200, SURFACE, BRAND)

    return image.resize((size, size), Image.LANCZOS)


def build_favicon_svg() -> str:
    """输出与 Logo.tsx 几何一致的矢量图标，背景用品牌色圆角矩形。"""
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="SaveFast">
  <rect width="200" height="200" rx="42" fill="#246beb" />
  <g fill="#ffffff">
    <path d="M28 29h125c6 0 11 5 11 11v50h-18V47H34v105h76v18H28c-7 0-12-5-12-12V41c0-7 5-12 12-12Z" />
    <path fill-rule="evenodd" d="M75 67c-3-2-6 0-6 4v54c0 5 5 7 9 4l37-27c4-3 4-9 0-12L78 68c-1-1-2-1-3-1Zm7 21 15 11-15 11V88Z" />
    <path d="M150 102c-5 0-9 4-9 9v31l-10-10-13 13 25 25c4 4 10 4 14 0l25-25-13-13-10 10v-31c0-5-4-9-9-9Z" />
  </g>
</svg>
"""


def build_og_cover() -> Image.Image:
    """生成 1200x630 的社交分享图。

    构图：深色品牌底 + 左侧文案区 + 右侧图标，文字只放已确认的产品定位，
    不写任何未实现的能力。
    """
    width, height = 1200, 630
    image = Image.new("RGB", (width, height), PRIMARY)
    draw = ImageDraw.Draw(image)

    # 右下角大范围的品牌色渐变块，用逐行插值模拟，避免引入额外依赖
    glow_center = (width * 0.86, height * 0.18)
    for y in range(height):
        for step in range(0, 4):
            x_start = int(width * (0.52 + step * 0.12))
            ratio = 1 - (abs(y - glow_center[1]) / height)
            if ratio <= 0:
                continue
            alpha_ratio = ratio * 0.16 * (1 - step * 0.22)
            for x in range(x_start, width, 4):
                current = image.getpixel((x, y))
                blended = tuple(
                    int(current[i] + (BRAND_LIGHT[i] - current[i]) * alpha_ratio) for i in range(3)
                )
                draw.point((x, y), fill=blended)

    # 左侧品牌色竖条，呼应站点里的 border-l-2 视觉语言
    draw.rectangle((0, 0, 8, height), fill=BRAND)

    title_font = load_font(FONT_BOLD_CANDIDATES, 68)
    subtitle_font = load_font(FONT_REGULAR_CANDIDATES, 32)
    tag_font = load_font(FONT_BOLD_CANDIDATES, 26)

    margin_x = 84
    cursor_y = 150

    draw.text((margin_x, cursor_y), "SaveFast", font=title_font, fill=SURFACE)
    cursor_y += 100

    draw.text((margin_x, cursor_y), "视频下载与 AI 解读工具", font=subtitle_font, fill=ACCENT)
    cursor_y += 66

    lines = [
        "粘贴链接解析 B站 · YouTube · 抖音 · TikTok",
        "选择清晰度下载视频或纯音频，导出、内嵌平台字幕",
        "基于字幕生成摘要、章节、思维导图与 AI 问答",
    ]
    for line in lines:
        draw.text((margin_x, cursor_y), line, font=tag_font, fill=SECONDARY)
        cursor_y += 48

    # 底部一句边界说明，避免分享场景产生误解
    draw.text(
        (margin_x, height - 78),
        "只使用平台自带字幕，不做语音转写 · 视频文件不上传",
        font=load_font(FONT_REGULAR_CANDIDATES, 24),
        fill=SECONDARY,
    )

    # 右侧 SaveFast 图标，使用与 Logo 一致的视频播放与下载图形。
    glyph_size = 236
    glyph_left = width - glyph_size - 132
    glyph_top = (height - glyph_size) / 2 + 8
    draw.rounded_rectangle(
        (glyph_left, glyph_top, glyph_left + glyph_size, glyph_top + glyph_size),
        radius=int(glyph_size * 0.22),
        fill=BRAND,
    )
    draw_savefast_glyph(
        draw,
        (glyph_left, glyph_top),
        glyph_size / 200,
        SURFACE,
        BRAND,
    )

    return image


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # favicon.svg 直接写文本
    svg_path = OUTPUT_DIR / "favicon.svg"
    svg_path.write_text(build_favicon_svg(), encoding="utf-8")
    print(f"已生成 {svg_path.relative_to(PROJECT_ROOT)}")

    # favicon.ico：一次打包多档尺寸，浏览器按需选择
    ico_sizes = [16, 32, 48]
    ico_base = render_app_icon(256)
    ico_path = OUTPUT_DIR / "favicon.ico"
    ico_base.save(ico_path, format="ICO", sizes=[(size, size) for size in ico_sizes])
    print(f"已生成 {ico_path.relative_to(PROJECT_ROOT)}（{ico_sizes}）")

    # apple-touch-icon：iOS 会自行加圆角，这里给出不透明的方形图
    touch = render_app_icon(180).convert("RGB")
    touch_path = OUTPUT_DIR / "apple-touch-icon.png"
    touch.save(touch_path, format="PNG", optimize=True)
    print(f"已生成 {touch_path.relative_to(PROJECT_ROOT)}（180x180）")

    # 社交分享图
    og_path = OUTPUT_DIR / "og-cover.png"
    build_og_cover().save(og_path, format="PNG", optimize=True)
    size_kb = og_path.stat().st_size / 1024
    print(f"已生成 {og_path.relative_to(PROJECT_ROOT)}（1200x630，{size_kb:.0f} KB）")


if __name__ == "__main__":
    main()
