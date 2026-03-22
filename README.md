# tag_location

批量图片地理位置标记工具 — 将地点名称转换为 GPS 坐标，写入图片 EXIF，并在图片中心添加水印。

## 功能

- 通过高德地图 API 将地点名称（酒店、景点等）转换为 WGS-84 经纬度
- 自动处理 GCJ-02（火星坐标）→ WGS-84 坐标转换
- 将 GPS 坐标写入图片 EXIF 元数据
- 在图片中心叠加半透明文字水印（自动适配图片尺寸，占图片 1/4）
- 输出文件名与地点名称一致，便于识别
- 支持批量处理、交互模式、命令行模式

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置高德 API Key

在 [高德开放平台](https://lbs.amap.com/) 申请 **Web 服务** API Key，然后填入 `config.yaml`：

```yaml
api:
  amap_key: "你的Key"
```

或设置环境变量（优先级更高）：

```bash
$env:AMAP_KEY = "你的Key"   # PowerShell
```

### 3. 准备文件

- 将原始图片放入 `input/original.jpg`
- 编辑 `input/locations.txt`，每行一个地点：

```text
三亚亚特兰蒂斯酒店
北京故宫博物院
成都锦江宾馆
```

### 4. 运行

```bash
# 批量模式（读取 locations.txt）
python main.py

# 交互模式（逐行输入地点）
python main.py --interactive

# 快速模式（命令行直接传入）
python main.py --places "北京故宫,三亚亚特兰蒂斯酒店"

# 指定自定义路径
python main.py --image input/photo.jpg --locations input/spots.txt --output output/
```

## 目录结构

```text
04_tag_location/
├── main.py              # 程序入口
├── config.yaml          # 配置文件
├── requirements.txt     # 依赖清单
├── src/
│   ├── config.py        # 配置加载
│   ├── exceptions.py    # 异常层级
│   ├── processor.py     # 核心流水线
│   ├── geo/
│   │   ├── base.py      # 地理编码抽象基类
│   │   ├── amap_client.py  # 高德 API 实现（含坐标转换）
│   │   └── geocoder.py  # 调度器工厂
│   └── image/
│       ├── exif_writer.py  # EXIF GPS 写入
│       └── watermark.py    # 水印合成
├── input/               # 放置原图和地点列表
├── output/              # 处理后图片输出目录
├── assets/fonts/        # 字体文件（放 NotoSansSC-Bold.ttf）
├── logs/                # 运行日志
└── tests/               # 单元测试
```

## 字体说明

程序优先使用 `assets/fonts/NotoSansSC-Bold.ttf`，如未找到则自动 fallback 至 Windows 系统字体（微软雅黑 → 黑体 → 宋体），无需手动配置。

如需最佳效果，可从 [Google Fonts](https://fonts.google.com/noto/specimen/Noto+Sans+SC) 下载 `NotoSansSC-Bold.ttf` 放入 `assets/fonts/`。

## 运行测试

```bash
pytest tests/ -v
```

## 配置说明

| 字段 | 说明 | 默认值 |
| ---- | ---- | ------ |
| `api.amap_key` | 高德 API Key（必填） | — |
| `watermark.opacity` | 水印不透明度 | 0.75 |
| `output.quality` | JPEG 质量 | 95 |
| `output.overwrite` | 同名文件是否覆盖 | true |
