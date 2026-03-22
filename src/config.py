"""
配置加载与校验模块
支持 YAML 配置文件，关键字段支持环境变量覆盖
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Tuple

import yaml

from src.exceptions import ConfigError


@dataclass
class APIConfig:
    provider: str = "amap"
    amap_key: str = ""


@dataclass
class PathsConfig:
    image: str = "input/original.jpg"
    locations: str = "input/locations.txt"
    output: str = "output/"
    font: str = "assets/fonts/NotoSansSC-Bold.ttf"


@dataclass
class WatermarkConfig:
    opacity: float = 0.75
    font_color: Tuple[int, int, int] = (255, 255, 255)
    stroke_color: Tuple[int, int, int] = (0, 0, 0)
    stroke_width: int = 4


@dataclass
class OutputConfig:
    format: str = "JPEG"
    quality: int = 95
    overwrite: bool = True


@dataclass
class LoggingConfig:
    level: str = "INFO"
    dir: str = "logs/"


@dataclass
class AppConfig:
    api: APIConfig = field(default_factory=APIConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    watermark: WatermarkConfig = field(default_factory=WatermarkConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def _to_tuple(value) -> Tuple[int, int, int]:
    """将列表转换为元组"""
    if isinstance(value, (list, tuple)):
        return tuple(int(v) for v in value)
    return value


def load_config(config_path: str = "config.yaml") -> AppConfig:
    """
    加载配置文件，环境变量可覆盖关键字段：
      AMAP_KEY  -> api.amap_key
    """
    path = Path(config_path)
    if not path.exists():
        raise ConfigError(f"配置文件不存在: {config_path}")

    try:
        with path.open("r", encoding="utf-8") as f:
            raw: dict = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"配置文件格式错误: {e}") from e

    cfg = AppConfig()

    # ── API ──────────────────────────────────────────────
    api_raw = raw.get("api", {})
    cfg.api.provider = api_raw.get("provider", cfg.api.provider)
    cfg.api.amap_key = os.environ.get("AMAP_KEY") or api_raw.get("amap_key", "")

    # ── Paths ─────────────────────────────────────────────
    paths_raw = raw.get("paths", {})
    cfg.paths.image = paths_raw.get("image", cfg.paths.image)
    cfg.paths.locations = paths_raw.get("locations", cfg.paths.locations)
    cfg.paths.output = paths_raw.get("output", cfg.paths.output)
    cfg.paths.font = paths_raw.get("font", cfg.paths.font)

    # ── Watermark ─────────────────────────────────────────
    wm_raw = raw.get("watermark", {})
    cfg.watermark.opacity = float(wm_raw.get("opacity", cfg.watermark.opacity))
    cfg.watermark.font_color = _to_tuple(wm_raw.get("font_color", list(cfg.watermark.font_color)))
    cfg.watermark.stroke_color = _to_tuple(wm_raw.get("stroke_color", list(cfg.watermark.stroke_color)))
    cfg.watermark.stroke_width = int(wm_raw.get("stroke_width", cfg.watermark.stroke_width))

    # ── Output ────────────────────────────────────────────
    out_raw = raw.get("output", {})
    cfg.output.format = out_raw.get("format", cfg.output.format).upper()
    cfg.output.quality = int(out_raw.get("quality", cfg.output.quality))
    cfg.output.overwrite = bool(out_raw.get("overwrite", cfg.output.overwrite))

    # ── Logging ───────────────────────────────────────────
    log_raw = raw.get("logging", {})
    cfg.logging.level = log_raw.get("level", cfg.logging.level).upper()
    cfg.logging.dir = log_raw.get("dir", cfg.logging.dir)

    _validate(cfg)
    return cfg


def _validate(cfg: AppConfig) -> None:
    """校验必填字段"""
    if not cfg.api.amap_key or cfg.api.amap_key == "YOUR_AMAP_KEY_HERE":
        raise ConfigError(
            "未设置高德 API Key！\n"
            "请在 config.yaml 中填写 api.amap_key，\n"
            "或设置环境变量 AMAP_KEY=<your_key>"
        )
    if not 0.0 <= cfg.watermark.opacity <= 1.0:
        raise ConfigError("watermark.opacity 必须在 0.0 ~ 1.0 之间")
    if not 1 <= cfg.output.quality <= 95:
        raise ConfigError("output.quality 必须在 1 ~ 95 之间")
