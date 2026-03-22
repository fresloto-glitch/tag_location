"""
核心流水线处理器
串联 地理编码 → EXIF 写入 → 水印合成 → 文件保存
"""

from __future__ import annotations

import logging
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from PIL import Image

from src.config import AppConfig
from src.exceptions import (
    GeoError,
    ImageError,
    ImageReadError,
    ImageWriteError,
    TagLocationError,
)
from src.geo.geocoder import create_geocoder, GeoResult
from src.image.exif_writer import prepare_gps_exif_bytes
from src.image.watermark import apply_watermark

logger = logging.getLogger(__name__)

# 防止特大图片解压内存攻击 (Decompression Bomb)
Image.MAX_IMAGE_PIXELS = 100_000_000  # 最大限制为 1 亿像素

# 文件名非法字符替换（Windows 兼容）
_ILLEGAL_CHARS_RE = re.compile(r'[\\/*?:"<>|]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def _safe_filename(name: str) -> str:
    """将地点名中的非法字符替换为下划线，并处理保留字"""
    cleaned = _ILLEGAL_CHARS_RE.sub("_", name).strip()
    base_name = cleaned.split(".")[0].upper()
    if base_name in _RESERVED_NAMES:
        return cleaned + "_safe"
    return cleaned or "unknown_location"


@dataclass
class ProcessResult:
    """单个地点处理结果"""
    location_name: str
    success: bool
    output_path: str = ""
    geo_result: GeoResult | None = None
    error: str = ""

    def __str__(self) -> str:
        if self.success:
            return f"✅ {self.location_name} → {self.output_path}"
        return f"❌ {self.location_name} → {self.error}"


@dataclass
class BatchReport:
    """批量处理汇总报告"""
    results: List[ProcessResult] = field(default_factory=list)

    @property
    def success_count(self) -> int:
        return sum(1 for r in self.results if r.success)

    @property
    def fail_count(self) -> int:
        return sum(1 for r in self.results if not r.success)

    @property
    def total(self) -> int:
        return len(self.results)


class Processor:
    """批量处理器"""

    def __init__(self, cfg: AppConfig):
        self._cfg = cfg
        self._geocoder = create_geocoder(cfg.api)
        self._output_dir = Path(cfg.paths.output)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def load_locations(self, locations_file: str | None = None) -> List[str]:
        """
        读取地点列表文件，过滤空行和注释行

        Args:
            locations_file: 可选，指定文件路径；默认使用配置中的路径

        Returns:
            地点名称列表
        """
        path = Path(locations_file or self._cfg.paths.locations)
        if not path.exists():
            raise FileNotFoundError(f"地点列表文件不存在: {path}")

        locations = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    locations.append(line)

        logger.info("读取到 %d 个地点", len(locations))
        return locations

    def load_image(self, image_path: str | None = None) -> Image.Image:
        """加载原始图片"""
        path = Path(image_path or self._cfg.paths.image)

        if path.is_dir():
            valid_exts = {".jpg", ".jpeg", ".png", ".bmp"}
            found_files = [f for f in path.iterdir() if f.is_file() and f.suffix.lower() in valid_exts]
            if not found_files:
                raise ImageReadError(f"目录 {path} 中没有找到支持的图片文件！")
            path = found_files[0]
            logger.info("自动检测到目录，抓取图片: %s", path.name)

        if not path.exists():
            raise ImageReadError(f"原始图片不存在: {path}")
        try:
            img = Image.open(path)
            img.load()  # 强制读入内存
            # 统一转为 RGB（处理 CMYK/P 模式图片）
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            logger.info(
                "加载图片: %s (%d×%d, %s)",
                path.name, img.width, img.height, img.mode
            )
            return img
        except Exception as e:
            raise ImageReadError(f"图片加载失败: {e}") from e

    def process_one(
        self,
        original_image: Image.Image,
        location_name: str,
    ) -> ProcessResult:
        """
        处理单个地点：查询坐标 → 写EXIF → 加水印 → 保存

        Args:
            original_image: 原始图片（不会被修改）
            location_name:  地点名称

        Returns:
            ProcessResult
        """
        result = ProcessResult(location_name=location_name, success=False)

        # Step 1: 地理编码
        try:
            geo = self._geocoder.geocode(location_name)
            result.geo_result = geo
            logger.debug("  坐标: %s", geo)
        except GeoError as e:
            result.error = str(e)
            logger.warning("  [坐标查询失败] %s: %s", location_name, e)
            return result

        # Step 2: 写入 EXIF GPS
        try:
            gps_exif_bytes = prepare_gps_exif_bytes(original_image, geo.latitude, geo.longitude)
        except ImageError as e:
            result.error = str(e)
            logger.warning("  [EXIF生成失败] %s: %s", location_name, e)
            return result

        # Step 3: 原图上直接添加水印
        try:
            img_final = apply_watermark(
                original_image,
                text=location_name,
                cfg=self._cfg.watermark,
                font_path=self._cfg.paths.font,
            )
        except ImageError as e:
            result.error = str(e)
            logger.warning("  [水印合成失败] %s: %s", location_name, e)
            return result

        # Step 4: 保存文件
        try:
            filename = _safe_filename(location_name) + ".jpg"
            output_path = self._output_dir / filename

            if output_path.exists() and not self._cfg.output.overwrite:
                result.error = f"文件已存在且 overwrite=false: {output_path}"
                logger.warning("  [跳过] %s", result.error)
                return result

            img_final.save(
                str(output_path),
                format=self._cfg.output.format,
                quality=self._cfg.output.quality,
                subsampling=0,
                exif=gps_exif_bytes,
            )
            result.output_path = str(output_path)
            result.success = True
            logger.info("  保存完成: %s", output_path.name)

        except Exception as e:
            result.error = str(e)
            logger.error("  [保存失败] %s: %s", location_name, e)

        return result

    def run(
        self,
        locations: List[str],
        image_path: str | None = None,
        progress_callback=None,
    ) -> BatchReport:
        """
        批量处理入口

        Args:
            locations:          地点名称列表
            image_path:         可选，覆盖配置中的图片路径
            progress_callback:  可选，回调函数 fn(current, total, result)

        Returns:
            BatchReport
        """
        report = BatchReport()
        original = self.load_image(image_path)
        total = len(locations)

        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(self.process_one, original, name): name for name in locations}
            
            for idx, future in enumerate(as_completed(futures), start=1):
                name = futures[future]
                try:
                    result = future.result()
                except Exception as e:
                    result = ProcessResult(location_name=name, success=False, error=str(e))
                    logger.error("  [并发未知异常] %s: %s", name, e)
                
                report.results.append(result)
                if progress_callback:
                    progress_callback(idx, total, result)

        return report
