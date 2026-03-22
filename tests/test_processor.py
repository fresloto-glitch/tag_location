"""
处理器集成测试
使用 Mock 模拟网络请求，验证流水线端到端
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

from PIL import Image

from src.config import AppConfig, APIConfig, PathsConfig, WatermarkConfig, OutputConfig, LoggingConfig
from src.geo.base import GeoResult
from src.processor import Processor, BatchReport
from src.exceptions import GeoNotFoundError


def _make_config(tmp_dir: str) -> AppConfig:
    cfg = AppConfig()
    cfg.api = APIConfig(provider="amap", amap_key="test_key")
    cfg.paths = PathsConfig(
        image="",
        locations="",
        output=tmp_dir,
        font="nonexistent.ttf",
    )
    cfg.watermark = WatermarkConfig()
    cfg.output = OutputConfig(format="JPEG", quality=85, overwrite=True)
    cfg.logging = LoggingConfig()
    return cfg


def _make_test_image(path: str, w=200, h=200):
    img = Image.new("RGB", (w, h), color=(128, 128, 128))
    img.save(path, format="JPEG")
    return path


class TestProcessor:
    @patch("src.processor.create_geocoder")
    def test_process_one_success(self, mock_factory):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = str(Path(tmp) / "original.jpg")
            _make_test_image(img_path)

            geo_result = GeoResult(
                location_name="北京故宫",
                formatted_name="北京市|故宫博物院",
                latitude=39.9163,
                longitude=116.3972,
            )
            mock_geocoder = MagicMock()
            mock_geocoder.geocode.return_value = geo_result
            mock_factory.return_value = mock_geocoder

            cfg = _make_config(tmp)
            cfg.paths.image = img_path

            processor = Processor(cfg)
            original = processor.load_image(img_path)
            result = processor.process_one(original, "北京故宫")

            assert result.success
            assert Path(result.output_path).exists()
            assert "北京故宫" in result.output_path

    @patch("src.processor.create_geocoder")
    def test_process_one_geo_fail(self, mock_factory):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = str(Path(tmp) / "original.jpg")
            _make_test_image(img_path)

            mock_geocoder = MagicMock()
            mock_geocoder.geocode.side_effect = GeoNotFoundError("未找到")
            mock_factory.return_value = mock_geocoder

            cfg = _make_config(tmp)
            cfg.paths.image = img_path

            processor = Processor(cfg)
            original = processor.load_image(img_path)
            result = processor.process_one(original, "不存在的地方xyz")

            assert not result.success
            assert "未找到" in result.error

    @patch("src.processor.create_geocoder")
    def test_run_batch(self, mock_factory):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = str(Path(tmp) / "original.jpg")
            _make_test_image(img_path)

            def mock_geocode(name):
                return GeoResult(
                    location_name=name,
                    formatted_name=f"地点-{name}",
                    latitude=30.0,
                    longitude=120.0,
                )

            mock_geocoder = MagicMock()
            mock_geocoder.geocode.side_effect = mock_geocode
            mock_factory.return_value = mock_geocoder

            cfg = _make_config(tmp)
            cfg.paths.image = img_path

            processor = Processor(cfg)
            report: BatchReport = processor.run(
                locations=["地点A", "地点B", "地点C"],
                image_path=img_path,
            )

            assert report.total == 3
            assert report.success_count == 3
            assert report.fail_count == 0
