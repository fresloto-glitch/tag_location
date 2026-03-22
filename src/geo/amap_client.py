"""
高德地图地理编码客户端

API 文档: https://lbs.amap.com/api/webservice/guide/api/georegeo
返回坐标系: GCJ-02（火星坐标）
本模块自动转换为 WGS-84 供 EXIF 写入使用
"""

from __future__ import annotations

import math
import time
from typing import Optional

import requests

from src.exceptions import GeoAPIError, GeoNotFoundError, GeoQuotaError
from src.geo.base import GeocoderBase, GeoResult

# 高德地理编码接口
_GEOCODE_URL = "https://restapi.amap.com/v3/geocode/geo"

# GCJ-02 → WGS-84 偏移参数
_PI = math.pi
_EARTH_RADIUS = 6378245.0
_EE = 0.00669342162296594323


class AmapClient(GeocoderBase):
    """高德地图地理编码实现"""

    def __init__(self, api_key: str, timeout: int = 10, retry: int = 3):
        import threading
        self._key = api_key
        self._timeout = timeout
        self._retry = retry
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "tag_location/1.0"})
        self._rate_limiter_lock = threading.Lock()
        self._last_req_time = 0.0
        self._min_interval = 1.0 / 3.0  # Limit QPS to 3

    def geocode(self, location_name: str) -> GeoResult:
        """查询地点坐标并转换为 WGS-84"""
        raw = self._request(location_name)
        gcj_lon, gcj_lat = self._parse(raw, location_name)
        formatted = raw["geocodes"][0].get("formatted_address", location_name)

        # GCJ-02 → WGS-84
        wgs_lat, wgs_lon = gcj02_to_wgs84(gcj_lat, gcj_lon)
        return GeoResult(
            location_name=location_name,
            formatted_name=formatted,
            latitude=wgs_lat,
            longitude=wgs_lon,
        )

    def _request(self, location_name: str) -> dict:
        """带重试的 HTTP 请求"""
        sleep_time = 0.0
        with self._rate_limiter_lock:
            now = time.time()
            predicted_req_time = max(now, self._last_req_time + self._min_interval)
            sleep_time = predicted_req_time - now
            self._last_req_time = predicted_req_time

        if sleep_time > 0:
            time.sleep(sleep_time)

        params = {
            "key": self._key,
            "address": location_name,
            "output": "JSON",
        }
        last_err: Optional[Exception] = None
        for attempt in range(1, self._retry + 1):
            try:
                resp = self._session.get(
                    _GEOCODE_URL, params=params, timeout=self._timeout
                )
                resp.raise_for_status()
                data = resp.json()

                # 高德状态码校验
                status = data.get("status")
                info = data.get("info", "")
                if status != "1":
                    if "DAILY_QUERY_OVER_LIMIT" in info or "USER_DAILY_QUERY_OVER_LIMIT" in info:
                        raise GeoQuotaError(f"高德 API 配额超限: {info}")
                    raise GeoAPIError(f"高德 API 返回错误: {info} (infocode={data.get('infocode')})")

                return data

            except (GeoQuotaError, GeoNotFoundError):
                raise
            except GeoAPIError as e:
                last_err = e
                if attempt < self._retry:
                    time.sleep(attempt)
            except requests.RequestException as e:
                err_msg = str(e)
                if self._key in err_msg:
                    err_msg = err_msg.replace(self._key, "***MASKED***")
                last_err = GeoAPIError(f"网络请求失败: {err_msg}")
                if attempt < self._retry:
                    time.sleep(attempt)

        raise last_err or GeoAPIError("未知请求错误")

    @staticmethod
    def _parse(data: dict, location_name: str):
        """解析 API 响应，提取经纬度"""
        geocodes = data.get("geocodes") or []
        if not geocodes:
            raise GeoNotFoundError(f"未找到地点: {location_name!r}")

        location_str: str = geocodes[0].get("location", "")
        if not location_str:
            raise GeoNotFoundError(f"地点坐标为空: {location_name!r}")

        try:
            lon_str, lat_str = location_str.split(",")
            return float(lon_str), float(lat_str)
        except (ValueError, AttributeError) as e:
            raise GeoAPIError(f"坐标解析失败: {location_str!r}") from e


# ── GCJ-02 → WGS-84 坐标转换 ──────────────────────────────────────────────────

def _transform_lat(x: float, y: float) -> float:
    ret = (-100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y
           + 0.1 * x * y + 0.2 * math.sqrt(abs(x)))
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * _PI) + 40.0 * math.sin(y / 3.0 * _PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * _PI) + 320 * math.sin(y * _PI / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = (300.0 + x + 2.0 * y + 0.1 * x * x
           + 0.1 * x * y + 0.1 * math.sqrt(abs(x)))
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * _PI) + 40.0 * math.sin(x / 3.0 * _PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * _PI) + 300.0 * math.sin(x / 30.0 * _PI)) * 2.0 / 3.0
    return ret


def _out_of_china(lat: float, lon: float) -> bool:
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def gcj02_to_wgs84(gcj_lat: float, gcj_lon: float):
    """GCJ-02（火星坐标）→ WGS-84，返回 (wgs_lat, wgs_lon)"""
    if _out_of_china(gcj_lat, gcj_lon):
        return gcj_lat, gcj_lon

    dlat = _transform_lat(gcj_lon - 105.0, gcj_lat - 35.0)
    dlon = _transform_lon(gcj_lon - 105.0, gcj_lat - 35.0)

    rad_lat = gcj_lat / 180.0 * _PI
    magic = math.sin(rad_lat)
    magic = 1 - _EE * magic * magic
    sqrt_magic = math.sqrt(magic)

    dlat = (dlat * 180.0) / ((_EARTH_RADIUS * (1 - _EE)) / (magic * sqrt_magic) * _PI)
    dlon = (dlon * 180.0) / (_EARTH_RADIUS / sqrt_magic * math.cos(rad_lat) * _PI)

    return gcj_lat - dlat, gcj_lon - dlon
