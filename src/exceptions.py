"""
自定义异常层级
所有业务异常均继承自 TagLocationError，便于统一捕获
"""


class TagLocationError(Exception):
    """项目根异常"""


# ── 配置相关 ────────────────────────────────────────────
class ConfigError(TagLocationError):
    """配置加载或校验失败"""


# ── 地理编码相关 ────────────────────────────────────────
class GeoError(TagLocationError):
    """地理编码基础异常"""


class GeoAPIError(GeoError):
    """API 请求失败（网络 / HTTP 状态码异常）"""


class GeoNotFoundError(GeoError):
    """地点未找到匹配结果"""


class GeoQuotaError(GeoError):
    """API 配额/限流错误"""


# ── 图像处理相关 ────────────────────────────────────────
class ImageError(TagLocationError):
    """图像处理基础异常"""


class ImageReadError(ImageError):
    """读取原始图片失败"""


class ImageWriteError(ImageError):
    """写入输出图片失败"""


class ExifWriteError(ImageError):
    """EXIF 数据写入失败"""


class WatermarkError(ImageError):
    """水印生成或合成失败"""
