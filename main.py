"""
tag_location - 批量图片地理位置标记工具
==========================================
入口文件，提供 CLI 接口

用法：
  # 批量模式（默认）
  python main.py

  # 交互模式
  python main.py --interactive

  # 指定参数
  python main.py --image input/photo.jpg --locations input/spots.txt --output output/

  # 快速模式（命令行直接传入地点）
  python main.py --places "三亚亚特兰蒂斯酒店,北京故宫博物院"
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import click

from src.config import load_config
from src.exceptions import ConfigError, TagLocationError
from src.processor import Processor, BatchReport, ProcessResult

# ── 日志初始化 ────────────────────────────────────────────────────────────────

from logging.handlers import RotatingFileHandler

def _setup_logging(level: str, log_dir: str) -> None:
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    log_file = log_path / "tag_location.log"
    file_handler = RotatingFileHandler(
        str(log_file), maxBytes=5*1024*1024, backupCount=3, encoding="utf-8"
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.WARNING)

    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    formatter = logging.Formatter(fmt)
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logging.basicConfig(level=getattr(logging, level, "INFO"), handlers=[file_handler, console_handler])


# ── 终端输出美化 ───────────────────────────────────────────────────────────────

BANNER = """
╔══════════════════════════════════════════╗
║       Tag Location  v1.0.0               ║
║       批量图片地理位置标记工具            ║
╚══════════════════════════════════════════╝
"""

def _print_banner():
    click.echo(click.style(BANNER, fg="cyan", bold=True))


def _print_separator():
    click.echo("─" * 50)


def _print_progress(idx: int, total: int, result: ProcessResult) -> None:
    """进度回调：打印每个地点的处理结果"""
    prefix = click.style(f"[{idx}/{total}]", fg="blue", bold=True)
    name = click.style(result.location_name, bold=True)

    if result.success:
        geo = result.geo_result
        coord = f"{abs(geo.longitude):.4f}°{'E' if geo.longitude >= 0 else 'W'}, {abs(geo.latitude):.4f}°{'N' if geo.latitude >= 0 else 'S'}"
        click.echo(f"\n{prefix} {name}")
        click.echo(f"      › 坐标: {click.style(coord, fg='green')}")
        click.echo(f"      › 保存: {click.style(result.output_path, fg='green')} ✓")
    else:
        click.echo(f"\n{prefix} {name}")
        click.echo(f"      › {click.style('失败: ' + result.error, fg='red')} ✗")


def _print_report(report: BatchReport, elapsed: float) -> None:
    """打印最终汇总报告"""
    _print_separator()
    total_str = click.style(str(report.total), bold=True)
    ok_str = click.style(str(report.success_count), fg="green", bold=True)
    fail_str = click.style(str(report.fail_count), fg="red" if report.fail_count else "white", bold=True)

    click.echo(f"✅ 完成！成功 {ok_str} / 失败 {fail_str} / 共 {total_str}")
    click.echo(f"   耗时: {elapsed:.1f}s")

    if report.fail_count > 0:
        click.echo(click.style("\n失败列表:", fg="yellow"))
        for r in report.results:
            if not r.success:
                click.echo(f"  • {r.location_name}: {r.error}")


# ── CLI 命令 ──────────────────────────────────────────────────────────────────

@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--config", "-c", default="config.yaml", show_default=True,
              help="配置文件路径")
@click.option("--image", "-i", default=None,
              help="原始图片路径（覆盖配置文件设置）")
@click.option("--locations", "-l", default=None,
              help="地点列表文件路径（覆盖配置文件设置）")
@click.option("--output", "-o", default=None,
              help="输出目录（覆盖配置文件设置）")
@click.option("--places", "-p", default=None,
              help="直接输入地点名，用英文逗号分隔，例 \"北京故宫,三亚亚特兰蒂斯\"")
@click.option("--interactive", is_flag=True, default=False,
              help="交互模式，逐行输入地点名称")
def cli(config, image, locations, output, places, interactive):
    """
    tag_location — 批量图片地理位置标记工具

    \b
    将地点名称转换为 GPS 坐标，写入图片 EXIF，并添加水印。
    输出文件名与地点名称一致。
    """
    _print_banner()

    # 加载配置
    try:
        cfg = load_config(config)
    except ConfigError as e:
        click.echo(click.style(f"[配置错误] {e}", fg="red", bold=True), err=True)
        sys.exit(1)

    # 覆盖路径配置
    if image:
        cfg.paths.image = image
    if locations:
        cfg.paths.locations = locations
    if output:
        cfg.paths.output = output

    # 设置日志
    _setup_logging(cfg.logging.level, cfg.logging.dir)

    # 创建处理器
    try:
        processor = Processor(cfg)
    except TagLocationError as e:
        click.echo(click.style(f"[初始化失败] {e}", fg="red", bold=True), err=True)
        sys.exit(1)

    # 获取地点列表
    location_list = []

    if places:
        # 命令行直接传入
        location_list = [p.strip() for p in places.split(",") if p.strip()]

    elif interactive:
        # 交互模式
        click.echo(click.style("请输入地点名称（每行一个，输入空行结束）:", fg="yellow"))
        while True:
            try:
                line = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                break
            location_list.append(line)

    else:
        # 读取文件
        try:
            location_list = processor.load_locations(locations)
        except FileNotFoundError as e:
            click.echo(click.style(f"[错误] {e}", fg="red", bold=True), err=True)
            sys.exit(1)

    if not location_list:
        click.echo(click.style("⚠️  地点列表为空，请检查输入", fg="yellow"))
        sys.exit(0)

    # 打印基本信息
    click.echo(f"[INFO] 原始图片   : {cfg.paths.image}")
    click.echo(f"[INFO] 地点数量   : {len(location_list)} 个")
    click.echo(f"[INFO] 输出目录   : {cfg.paths.output}")
    _print_separator()

    # 执行批量处理
    start = time.time()
    try:
        report = processor.run(
            locations=location_list,
            image_path=image,
            progress_callback=_print_progress,
        )
    except TagLocationError as e:
        click.echo(click.style(f"\n[致命错误] {e}", fg="red", bold=True), err=True)
        sys.exit(1)

    elapsed = time.time() - start
    _print_report(report, elapsed)

    sys.exit(0 if report.fail_count == 0 else 1)


if __name__ == "__main__":
    cli()
