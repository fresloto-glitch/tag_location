"""
水印生成与合成模块

水印规格：
- 位置：图片正中心
- 尺寸：字体自动缩放，使文字宽度约等于图片宽度的 50%（视觉上占 1/4 区域）
- 样式：白色文字 + 黑色描边，半透明背景遮罩
- 支持中文
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.config import WatermarkConfig
from src.exceptions import WatermarkError

# 当系统字体找不到时的 fallback 字体列表（Windows 内置中文字体）
_FALLBACK_FONTS = [
    "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
    "C:/Windows/Fonts/msyhbd.ttc",    # 微软雅黑 Bold
    "C:/Windows/Fonts/simhei.ttf",    # 黑体
    "C:/Windows/Fonts/simsun.ttc",    # 宋体
]


def _load_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    """加载字体，自动 fallback 到系统字体"""
    # 优先使用配置的字体
    p = Path(font_path)
    if p.exists():
        return ImageFont.truetype(str(p), size)

    # fallback 到系统内置字体
    for fb in _FALLBACK_FONTS:
        if Path(fb).exists():
            return ImageFont.truetype(fb, size)

    # 最后 fallback 到 PIL 默认字体（不支持中文，但不崩溃）
    return ImageFont.load_default()


def _calc_font_size(
    image_width: int,
    image_height: int,
    text: str,
    font_path: str,
    target_ratio: float = 0.5,
) -> int:
    """
    二分查找合适的字体大小，使文字宽度 ≈ 图片宽度 * target_ratio

    水印文字宽度占图片宽度 50% → 视觉上约占图片面积的 1/4
    """
    import logging
    target_width = int(image_width * target_ratio)
    lo, hi = 10, min(image_width, image_height)

    # 先探测一次字体类型
    probe_font = _load_font(font_path, 10)
    if isinstance(probe_font, ImageFont.ImageFont):
        logging.getLogger(__name__).warning("无可用 TrueType 字体，降级为默认点阵字体支持，跳过自适应大小。")
        return 10

    best_size = lo
    while lo <= hi:
        mid = (lo + hi) // 2
        font = _load_font(font_path, mid)
        # 使用 getbbox 获取精准文字边界
        bbox = font.getbbox(text)
        text_w = bbox[2] - bbox[0]
        if text_w <= target_width:
            best_size = mid
            lo = mid + 1
        else:
            hi = mid - 1

    return best_size


def apply_watermark(
    image: Image.Image,
    text: str,
    cfg: WatermarkConfig,
    font_path: str,
) -> Image.Image:
    """
    在图片中心合成水印文字

    Args:
        image:     PIL Image 对象（RGB/RGBA）
        text:      水印文字（通常为地点名称）
        cfg:       WatermarkConfig
        font_path: 字体文件路径

    Returns:
        合成水印后的 PIL Image 对象

    Raises:
        WatermarkError: 水印合成失败
    """
    try:
        img_w, img_h = image.size

        # 确保是 RGBA 以支持透明度
        base = image.convert("RGBA")

        # 计算字体大小
        font_size = _calc_font_size(img_w, img_h, text, font_path)
        font = _load_font(font_path, font_size)

        # 获取文字尺寸
        dummy_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        bbox = dummy_draw.textbbox((0, 0), text, font=font, stroke_width=cfg.stroke_width)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        # 文字绘制起点（居中）
        x = (img_w - text_w) // 2 - bbox[0]
        y = (img_h - text_h) // 2 - bbox[1]

        # 创建透明水印层
        wm_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(wm_layer)

        # 计算 alpha
        alpha = int(cfg.opacity * 255)
        font_color_with_alpha = (*cfg.font_color, alpha)
        stroke_color_with_alpha = (*cfg.stroke_color, alpha)

        draw.text(
            (x, y),
            text,
            font=font,
            fill=font_color_with_alpha,
            stroke_width=cfg.stroke_width,
            stroke_fill=stroke_color_with_alpha,
        )

        # 合并图层
        combined = Image.alpha_composite(base, wm_layer)

        # 转回 RGB（JPEG 不支持 RGBA）
        result = combined.convert("RGB")
        return result

    except Exception as e:
        raise WatermarkError(f"水印合成失败: {e}") from e
