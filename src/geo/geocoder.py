"""
统一地理编码调度器
根据 config.api.provider 自动选择地理编码实现
后续接入百度/Google 只需在此处注册即可
"""

from __future__ import annotations

from src.config import APIConfig
from src.exceptions import ConfigError
from src.geo.base import GeocoderBase, GeoResult
from src.geo.amap_client import AmapClient


_PROVIDERS: dict[str, type[GeocoderBase]] = {
    "amap": AmapClient,
}


def create_geocoder(api_cfg: APIConfig) -> GeocoderBase:
    """
    工厂函数：根据配置创建地理编码器实例

    Args:
        api_cfg: APIConfig 实例

    Returns:
        GeocoderBase 实现

    Raises:
        ConfigError: 不支持的提供商
    """
    provider = api_cfg.provider.lower()
    cls = _PROVIDERS.get(provider)
    if cls is None:
        supported = ", ".join(_PROVIDERS.keys())
        raise ConfigError(
            f"不支持的地理编码提供商: {provider!r}，"
            f"当前支持: {supported}"
        )

    if provider == "amap":
        return AmapClient(api_key=api_cfg.amap_key)

    # 预留其他提供商扩展点
    raise ConfigError(f"提供商 {provider!r} 尚未配置初始化参数")


__all__ = ["create_geocoder", "GeoResult"]
