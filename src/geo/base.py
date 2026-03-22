"""
地理编码抽象基类
所有地理编码提供商必须实现此接口
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GeoResult:
    """地理编码结果（WGS-84 坐标）"""
    location_name: str   # 原始输入地点名
    formatted_name: str  # API 返回的标准化地点名
    latitude: float      # 纬度，正数为北纬
    longitude: float     # 经度，正数为东经

    def __str__(self) -> str:
        lat_dir = "N" if self.latitude >= 0 else "S"
        lon_dir = "E" if self.longitude >= 0 else "W"
        return (
            f"{self.formatted_name} "
            f"({abs(self.longitude):.4f}°{lon_dir}, {abs(self.latitude):.4f}°{lat_dir})"
        )


class GeocoderBase(ABC):
    """地理编码器抽象基类"""

    @abstractmethod
    def geocode(self, location_name: str) -> GeoResult:
        """
        将地点名称转换为 WGS-84 经纬度坐标

        Args:
            location_name: 地点名称，如"三亚亚特兰蒂斯酒店"

        Returns:
            GeoResult 对象

        Raises:
            GeoNotFoundError: 地点未找到
            GeoAPIError: API 请求失败
            GeoQuotaError: 配额超限
        """
