"""
图像处理模块单元测试
"""

import pytest
from PIL import Image

from src.config import WatermarkConfig
from src.image.exif_writer import prepare_gps_exif_bytes, _to_rational
from src.image.watermark import apply_watermark, _calc_font_size


# ── EXIF 工具函数测试 ─────────────────────────────────────────────────────────

class TestToRational:
    def test_integer_degree(self):
        result = _to_rational(39.0)
        assert result[0] == (39, 1)   # 度
        assert result[1] == (0, 1)    # 分
        assert result[2][0] == 0      # 秒

    def test_decimal_degree(self):
        """18.2103 → 18°12'37.08"（约）"""
        result = _to_rational(18.2103)
        assert result[0] == (18, 1)
        assert result[1] == (12, 1)
        # 秒部分应在合理范围
        seconds_val = result[2][0] / result[2][1]
        assert 36 <= seconds_val <= 38

    def test_negative_handled_by_abs(self):
        """负值部分由调用方处理，_to_rational 只处理绝对值"""
        pos = _to_rational(30.5)
        neg = _to_rational(-30.5)
        assert pos == neg


# ── EXIF 写入测试 ─────────────────────────────────────────────────────────────

class TestWriteGpsExif:
    def _make_image(self, w=800, h=600) -> Image.Image:
        return Image.new("RGB", (w, h), color=(100, 150, 200))

    def test_write_returns_bytes(self):
        img = self._make_image()
        result = prepare_gps_exif_bytes(img, latitude=39.9163, longitude=116.3972)
        assert isinstance(result, bytes)

    def test_exif_contains_gps(self):
        import piexif
        img = self._make_image()
        exif_bytes = prepare_gps_exif_bytes(img, latitude=18.2103, longitude=109.7325)
        assert exif_bytes, "EXIF 应不为空"
        exif_dict = piexif.load(exif_bytes)
        gps = exif_dict.get("GPS", {})
        assert piexif.GPSIFD.GPSLatitude in gps
        assert piexif.GPSIFD.GPSLongitude in gps

    def test_north_latitude_ref(self):
        import piexif
        img = self._make_image()
        exif_bytes = prepare_gps_exif_bytes(img, latitude=39.9, longitude=116.4)
        exif_dict = piexif.load(exif_bytes)
        assert exif_dict["GPS"][piexif.GPSIFD.GPSLatitudeRef] == b"N"

    def test_south_latitude_ref(self):
        import piexif
        img = self._make_image()
        exif_bytes = prepare_gps_exif_bytes(img, latitude=-33.8, longitude=151.2)
        exif_dict = piexif.load(exif_bytes)
        assert exif_dict["GPS"][piexif.GPSIFD.GPSLatitudeRef] == b"S"


# ── 水印测试 ──────────────────────────────────────────────────────────────────

class TestWatermark:
    def _default_cfg(self) -> WatermarkConfig:
        return WatermarkConfig(
            opacity=0.75,
            font_color=(255, 255, 255),
            stroke_color=(0, 0, 0),
            stroke_width=4,
        )

    def _make_image(self, w=1920, h=1080) -> Image.Image:
        return Image.new("RGB", (w, h), color=(50, 100, 150))

    def test_watermark_returns_rgb(self):
        img = self._make_image()
        cfg = self._default_cfg()
        result = apply_watermark(img, "测试地点", cfg, font_path="nonexistent.ttf")
        assert result.mode == "RGB"

    def test_watermark_same_size(self):
        """水印不应改变图片尺寸"""
        img = self._make_image(1920, 1080)
        cfg = self._default_cfg()
        result = apply_watermark(img, "北京故宫博物院", cfg, font_path="nonexistent.ttf")
        assert result.size == img.size

    def test_watermark_changes_pixels(self):
        """水印应使图片整体有像素变化（相对于全黑原图）"""
        img = Image.new("RGB", (1000, 1000), color=(0, 0, 0))
        cfg = self._default_cfg()
        result = apply_watermark(img, "水印测试", cfg, font_path="nonexistent.ttf")
        # 转换为像素序列，检查至少有一个像素不是纯黑（被水印覆盖）
        pixels = list(result.getdata())
        non_black = [p for p in pixels if p != (0, 0, 0)]
        assert len(non_black) > 0, "水印应至少修改一个像素"
