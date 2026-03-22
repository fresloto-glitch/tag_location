"""
地理编码模块单元测试
"""

import pytest
from unittest.mock import patch, MagicMock

from src.geo.amap_client import AmapClient, gcj02_to_wgs84
from src.geo.geocoder import create_geocoder
from src.config import APIConfig
from src.exceptions import GeoNotFoundError, GeoAPIError, GeoQuotaError, ConfigError


# ── GCJ-02 → WGS-84 转换测试 ────────────────────────────────────────────────

class TestGcj02ToWgs84:
    def test_beijing(self):
        """北京坐标转换应有微小偏差"""
        gcj_lat, gcj_lon = 39.9163, 116.3972
        wgs_lat, wgs_lon = gcj02_to_wgs84(gcj_lat, gcj_lon)
        # WGS-84 与 GCJ-02 偏差通常在 0.001 度以内
        assert abs(wgs_lat - gcj_lat) < 0.01
        assert abs(wgs_lon - gcj_lon) < 0.01
        # WGS-84 应与 GCJ-02 不相同（中国境内）
        assert wgs_lat != gcj_lat or wgs_lon != gcj_lon

    def test_out_of_china(self):
        """境外坐标不应做偏移"""
        lat, lon = 35.6762, 139.6503  # 东京
        wgs_lat, wgs_lon = gcj02_to_wgs84(lat, lon)
        assert wgs_lat == lat
        assert wgs_lon == lon


# ── AmapClient 测试 ──────────────────────────────────────────────────────────

MOCK_SUCCESS = {
    "status": "1",
    "info": "OK",
    "geocodes": [{
        "formatted_address": "海南省三亚市|亚特兰蒂斯酒店",
        "location": "109.7325,18.2103",
    }]
}

MOCK_NOT_FOUND = {
    "status": "1",
    "info": "OK",
    "geocodes": []
}

MOCK_ERROR = {
    "status": "0",
    "info": "INVALID_USER_KEY",
    "infocode": "10001"
}


class TestAmapClient:
    def _client(self):
        return AmapClient(api_key="test_key", retry=1)

    @patch("src.geo.amap_client.requests.Session.get")
    def test_geocode_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_SUCCESS
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        result = self._client().geocode("三亚亚特兰蒂斯酒店")
        assert result.location_name == "三亚亚特兰蒂斯酒店"
        assert abs(result.latitude - 18.2103) < 0.01
        assert abs(result.longitude - 109.7325) < 0.01

    @patch("src.geo.amap_client.requests.Session.get")
    def test_geocode_not_found(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NOT_FOUND
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with pytest.raises(GeoNotFoundError):
            self._client().geocode("不存在的地方xyz")

    @patch("src.geo.amap_client.requests.Session.get")
    def test_geocode_api_error(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_ERROR
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with pytest.raises(GeoAPIError):
            self._client().geocode("任意地点")


# ── Geocoder 工厂测试 ─────────────────────────────────────────────────────────

class TestCreateGeocoder:
    def test_amap_provider(self):
        cfg = APIConfig(provider="amap", amap_key="test")
        geocoder = create_geocoder(cfg)
        assert isinstance(geocoder, AmapClient)

    def test_unknown_provider(self):
        cfg = APIConfig(provider="unknown_provider", amap_key="test")
        with pytest.raises(ConfigError):
            create_geocoder(cfg)
