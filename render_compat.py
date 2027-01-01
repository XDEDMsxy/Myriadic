# -*- coding: utf-8 -*-
"""渲染兼容性与高 DPI 适配（V0.3）。

集中处理两类“看起来像网页 BUG、实际是缩放/合成导致”的问题：

1. 分数缩放（125% / 150% / 175%）下 Qt Widgets 与 Chromium 的浮点偏移、
   文字裁切。Qt6 默认 ``PassThrough``，官方文档明确 QWidget 在非整数缩放下
   可能出现绘制异常，可在创建 QApplication 前切换为整数化策略。
2. 快速平移 zoom.earth 一类重度 Canvas/瓦片页面时的图块闪烁、卡顿。
   默认追加保守的合成参数；若本机 GPU 光栅化/合成驱动有问题，可在设置中
   开启“软件渲染兼容模式”，用 CPU 合成做 A/B 验证（需重启）。

所有函数都不得在模块 import 阶段创建 QApplication 或读取 WebEngine，
以免影响离屏测试与 PyInstaller 分析。
"""

from __future__ import annotations

import os
from typing import List

# 进程内记录最终生效的 Chromium 参数，便于“关于/诊断”展示。
_LAST_FLAGS: List[str] = []

# 默认参数：只使用跨多个 Chromium 版本仍存在、风险低的开关。
# - --disable-checker-imaging：瓦片尚未解码时不显示棋盘格占位，
#   快速拖动云图/地图时减少“一格格闪烁”。
# - --enable-smooth-scrolling：部分版本仍识别的平滑滚动开关；
#   Qt WebEngine 同时已打开 ScrollAnimatorEnabled。
DEFAULT_FLAGS = [
    "--disable-checker-imaging",
    "--enable-smooth-scrolling",
]

# 软件渲染兼容模式：关闭 GPU 合成与 GPU 光栅化，必要时完全禁用 GPU。
# 性能/耗电会变差，但可用于确认裁切、闪烁是否来自 GPU 合成路径。
SOFTWARE_FLAGS = [
    "--disable-gpu-compositing",
    "--disable-gpu-rasterization",
    "--disable-gpu",
]

# DPI 舍入策略名 -> Qt 枚举名（延迟解析，避免无 Qt 环境时 import 失败）。
DPI_POLICIES = ("pass", "round", "prefer_floor", "floor", "ceil")
DPI_POLICY_LABELS = {
    "pass": "精确跟随系统（Qt6 默认）",
    "round": "四舍五入到整数倍（Qt5 行为，兼容性最好）",
    "prefer_floor": "优先向下取整（1.75x 及以上才进位）",
    "floor": "始终向下取整",
    "ceil": "始终向上取整",
}


def normalize_policy(value: str | None) -> str:
    value = (value or "pass").strip().lower()
    return value if value in DPI_POLICIES else "pass"


def apply_dpi_policy(policy: str | None = "pass") -> str:
    """在创建 QApplication 前设置高 DPI 缩放舍入策略。

    返回实际生效的策略名。必须在 ``QApplication(...)`` 之前调用。
    """
    name = normalize_policy(policy)
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication

        enum = Qt.HighDpiScaleFactorRoundingPolicy
        mapping = {
            "pass": enum.PassThrough,
            "round": enum.Round,
            "prefer_floor": enum.RoundPreferFloor,
            "floor": enum.Floor,
            "ceil": enum.Ceil,
        }
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(mapping[name])
        # 同步到环境变量，便于子进程/诊断读取。
        os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = {
            "pass": "PassThrough",
            "round": "Round",
            "prefer_floor": "RoundPreferFloor",
            "floor": "Floor",
            "ceil": "Ceil",
        }[name]
    except Exception:
        # 极旧/裁剪版 Qt 缺少枚举时保持系统默认，不影响启动。
        pass
    return name


def build_chromium_flags(software_compat: bool = False,
                         extra: str = "",
                         preserve_existing: bool = True) -> List[str]:
    """组装 QTWEBENGINE_CHROMIUM_FLAGS。

    - preserve_existing：保留外部（测试脚本/高级用户）已设置的参数，
      例如 CI 里的 ``--no-sandbox --disable-gpu``。
    - extra：设置中预留的自定义参数字符串。
    - 环境变量 ``MYRIADIC_CHROMIUM_FLAGS`` 拥有最高追加优先级。
    """
    flags: List[str] = []
    if preserve_existing:
        existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        flags.extend(existing.split())

    flags.extend(DEFAULT_FLAGS)
    if software_compat:
        flags.extend(SOFTWARE_FLAGS)

    if extra:
        flags.extend(str(extra).split())
    env_extra = os.environ.get("MYRIADIC_CHROMIUM_FLAGS", "")
    if env_extra:
        flags.extend(env_extra.split())

    # 去重但保持顺序（后出现的同名开关不强制覆盖，Chromium 通常取首次）。
    seen = set()
    unique: List[str] = []
    for flag in flags:
        if flag and flag not in seen:
            seen.add(flag)
            unique.append(flag)

    _LAST_FLAGS[:] = unique
    return unique


def apply_chromium_flags(software_compat: bool = False, extra: str = "") -> str:
    """把组装好的参数写入环境变量（须在 WebEngine 初始化前调用）。"""
    flags = build_chromium_flags(software_compat=software_compat, extra=extra)
    value = " ".join(flags)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = value
    return value


def last_flags() -> List[str]:
    return list(_LAST_FLAGS)


def dpi_diagnostics() -> dict:
    """返回当前屏幕 DPI/缩放信息（需在 QApplication 创建后调用）。"""
    info = {"screens": [], "rounding": os.environ.get(
        "QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")}
    try:
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is None:
            return info
        for screen in app.screens():
            try:
                geo = screen.geometry()
                info["screens"].append({
                    "name": screen.name(),
                    "geometry": f"{geo.width()}x{geo.height()}",
                    "dpr": round(float(screen.devicePixelRatio()), 3),
                    "logical_dpi": round(screen.logicalDotsPerInch(), 1),
                    "physical_dpi": round(screen.physicalDotsPerInch(), 1),
                })
            except Exception:
                continue
    except Exception:
        pass
    return info
