"""
EXIF GPS 数据写入模块
使用 piexif 将 WGS-84 经纬度写入 JPEG EXIF GPS IFD
"""

from __future__ import annotations

import struct
from pathlib import Path

import piexif
from PIL import Image

from src.exceptions import ExifWriteError


def _to_rational(value: float) -> tuple[tuple[int, int], ...]:
    """
    将十进制度数转换为 EXIF Rational 格式的 (度, 分, 秒)

    EXIF GPS 坐标格式要求 [(度,1), (分,1), (秒*100,100)] 的 rational 三元组
    """
    value = abs(value)
    degrees = int(value)
    minutes_float = (value - degrees) * 60
    minutes = int(minutes_float)
    seconds = round((minutes_float - minutes) * 60 * 10000)

    return (
        (degrees, 1),
        (minutes, 1),
        (seconds, 10000),
    )


def prepare_gps_exif_bytes(
    image: Image.Image,
    latitude: float,
    longitude: float,
) -> bytes:
    """计算出包含 GPS 的 EXIF 字节数组，准备在保存时挂载"""
    try:
        raw_exif = image.info.get("exif", b"")
        if raw_exif:
            exif_dict = piexif.load(raw_exif)
        else:
            exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}

        lat_ref = b"N" if latitude >= 0 else b"S"
        lon_ref = b"E" if longitude >= 0 else b"W"

        gps_ifd = {
            piexif.GPSIFD.GPSVersionID: (2, 3, 0, 0),
            piexif.GPSIFD.GPSLatitudeRef: lat_ref,
            piexif.GPSIFD.GPSLatitude: _to_rational(latitude),
            piexif.GPSIFD.GPSLongitudeRef: lon_ref,
            piexif.GPSIFD.GPSLongitude: _to_rational(longitude),
        }

        exif_dict["GPS"] = gps_ifd

        exif_bytes = piexif.dump(exif_dict)
        return exif_bytes

    except Exception as e:
        raise ExifWriteError(f"EXIF 生成失败: {e}") from e
