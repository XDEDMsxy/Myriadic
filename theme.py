# -*- coding: utf-8 -*-
"""MyRiadic 外观主题：深色覆盖样式与系统配色判断。

浅色基础 QSS 仍在 myriadic.APP_QSS；深色通过在其后追加本样式表实现覆盖。
后续模块拆分时，基础样式也会迁移到本文件。

配色与内置新标签页（newtab.html）的深色变量保持同一套色板：
应用底 #14171f、面板 #1b202b、输入/卡片 #202532、描边 #2e3444、
主文字 #e9edf6、次文字 #9aa6bd、强调色 #4f8cff→#7b5cff。
"""

from __future__ import annotations

import pathlib

DARK_QSS = """
/* ===== 基底 ===== */
QMainWindow, QDialog, QDockWidget { background: #14171f; }
QWidget { color: #e9edf6; }

QToolBar {
    background: #181c26; border: none;
    border-bottom: 1px solid #232838; spacing: 4px; padding: 6px 8px;
}
QToolBar::separator { background: #2a3040; width: 1px; margin: 4px 6px; }

QWidget#findBar {
    background: #181c26; border-bottom: 1px solid #232838;
}

/* ===== 按钮 ===== */
QToolBar QToolButton, QPushButton {
    background: transparent; color: #e9edf6;
    border: 1px solid transparent; border-radius: 8px;
}
QToolBar QToolButton:hover, QPushButton:hover {
    background: #2a3142; border-color: #333b50;
}
QToolBar QToolButton:pressed, QPushButton:pressed { background: #333b50; }
QToolBar QToolButton:checked { background: #2f3d5e; color: #cfe0ff; }
QToolBar QToolButton:disabled, QPushButton:disabled { color: #5d667c; }

QDialog QPushButton {
    background: #262c3a; color: #e9edf6;
    border: 1px solid #333b50; border-radius: 8px;
}
QDialog QPushButton:hover { background: #313a4f; border-color: #414b66; }
QDialog QPushButton:pressed { background: #3a445c; }

/* 主操作按钮使用 #primaryButton（见基础 QSS），深浅色保持一致的强调渐变 */

/* ===== 输入控件 ===== */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background: #202532; border: 1px solid #313848; color: #e9edf6;
    border-radius: 8px; padding: 6px 12px;
    selection-background-color: #3a63c4; selection-color: #ffffff;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QComboBox:focus { border: 1px solid #4f8cff; }
QLineEdit:disabled, QTextEdit:disabled, QSpinBox:disabled {
    background: #1a1e28; color: #6b7488;
}

QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: #202532; border: 1px solid #313848; color: #e9edf6;
    border-radius: 8px; padding: 4px; outline: none;
    selection-background-color: #31405f; selection-color: #ffffff;
}
QComboBox QAbstractItemView::item { min-height: 28px; border-radius: 6px; }

QSpinBox::up-button, QSpinBox::down-button {
    background: #262c3a; border: none; width: 18px;
}

/* ===== 标签页 ===== */
QTabWidget { background: #1b202b; }
QTabWidget::pane {
    background: #1b202b; border: none; border-top: 1px solid #232838;
}
QWidget#tabStrip {
    background: #14171f; border-bottom: 1px solid #232838;
}
QStackedWidget#pageStack { background: #1b202b; }
QTabBar {
    background: transparent; qproperty-drawBase: 0;
}
QTabBar::tab {
    background: #1d222e; color: #93a0b8;
    padding: 7px 14px 8px 14px; min-height: 20px;
    border-top-left-radius: 10px; border-top-right-radius: 10px;
    margin: 4px 3px 0 3px;
}
QTabBar::tab:selected {
    background: #262c3a; color: #f2f5fc; font-weight: 600;
}
QTabBar::tab:hover:!selected { background: #232937; color: #c6cfdf; }
QPushButton#tabClose {
    border: none; border-radius: 6px; background: transparent;
    color: #8b97ad; font-size: 16px; font-weight: 700;
    min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;
    padding: 0; margin: 0 2px 0 4px;
}
QPushButton#tabClose:hover { background: #3a445c; color: #f2f5fc; }

QPushButton#securityBtn[level="secure"] { color: #3fb950; }
QPushButton#securityBtn[level="warning"] { color: #d29922; }
QPushButton#securityBtn[level="danger"] { color: #f85149; }
QPushButton#securityBtn[level="neutral"] { color: #9aa6bd; }
QMainWindow#downloadWindow, QWidget#downloadRow { background: #14171f; }

/* ===== 菜单栏 / 菜单 ===== */
QMenuBar {
    background: #14171f; color: #e9edf6;
    border-bottom: 1px solid #232838;
}
QMenuBar::item { background: transparent; border-radius: 8px; }
QMenuBar::item:selected { background: #2a3142; }
QMenu {
    background: #202532; border: 1px solid #313848; color: #e9edf6;
    border-radius: 10px; padding: 6px;
}
QMenu::item { color: #e9edf6; border-radius: 7px; }
QMenu::item:selected { background: #31405f; color: #dce8ff; }
QMenu::item:disabled { color: #66708a; }
QMenu::separator { background: #2c3242; height: 1px; margin: 6px 8px; }

/* ===== 条目视图：表格 / 树 / 列表 / 补全弹窗 ===== */
QTableWidget, QTreeWidget, QListWidget, QTreeView, QListView {
    background: #1b202b; border: 1px solid #2c3242; color: #e9edf6;
    border-radius: 10px; gridline-color: #262c3a;
    alternate-background-color: #1f2430;
    selection-background-color: #31405f; selection-color: #ffffff;
    outline: none;
}
QTableWidget::item, QTreeWidget::item, QListWidget::item,
QTreeView::item, QListView::item { color: #e9edf6; border: none; }
QTableWidget::item:selected, QTreeWidget::item:selected,
QListWidget::item:selected, QTreeView::item:selected,
QListView::item:selected { background: #31405f; color: #ffffff; }
QTreeView::branch { background: #1b202b; }

QHeaderView::section {
    background: #232937; color: #c6cfdf; padding: 8px;
    border: none; border-bottom: 1px solid #2c3242; font-weight: 600;
}
QTableCornerButton::section { background: #232937; border: none; }

/* ===== 进度条 ===== */
QProgressBar {
    background: #262c3a; border: none; border-radius: 6px;
    height: 8px; text-align: center; color: #c6cfdf;
}
QProgressBar::chunk {
    border-radius: 6px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #4f8cff, stop:1 #7b5cff);
}

/* ===== 滚动条 ===== */
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical {
    background: #39415a; border-radius: 5px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #4a5470; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
QScrollBar::handle:horizontal {
    background: #39415a; border-radius: 5px; min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: #4a5470; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ===== 停靠面板 / 状态栏 / 提示 ===== */
QDockWidget { color: #e9edf6; title-close-icon: none; }
QDockWidget::title {
    background: #232937; color: #e9edf6; padding: 8px 12px;
    border-bottom: 1px solid #2c3242; font-weight: 600;
}
QDockWidget::close-button, QDockWidget::float-button {
    background: transparent; border-radius: 6px; padding: 3px;
}
QDockWidget::close-button:hover, QDockWidget::float-button:hover {
    background: #333b50;
}

QStatusBar {
    background: #14171f; color: #93a0b8; border-top: 1px solid #232838;
}
QStatusBar QLabel { color: #93a0b8; }

QToolTip {
    background: #2b3245; color: #eef1f8;
    border: 1px solid #3a4256; border-radius: 6px; padding: 5px 9px;
}

/* ===== 分组 / 复选 / 文本标签 ===== */
QGroupBox {
    border: 1px solid #2c3242; border-radius: 10px;
    margin-top: 12px; padding: 10px 12px; color: #c6cfdf;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }

QCheckBox, QRadioButton {
    color: #e9edf6; spacing: 8px; background: transparent;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 18px; height: 18px;
}
QCheckBox::indicator {
    border-radius: 5px; border: 1px solid #3a4256; background: #202532;
}
QCheckBox::indicator:hover { border-color: #4f8cff; }
QCheckBox::indicator:checked {
    background: #4f8cff; border-color: #4f8cff;
    image: url("__CHECK_PNG__");
}
QRadioButton::indicator {
    border-radius: 9px; border: 1px solid #3a4256; background: #202532;
}
QRadioButton::indicator:checked {
    border: 5px solid #202532; background: #4f8cff;
}
QLabel { color: #e9edf6; background: transparent; }
QLabel#secondaryLabel { color: #9aa6bd; }
QLabel#tertiaryLabel { color: #828ca3; }
"""


def system_is_dark() -> bool:
    """读取系统当前是否为深色配色；无法判断时返回 False。"""
    try:
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtCore import Qt

        hints = QGuiApplication.styleHints()
        scheme = hints.colorScheme()
        return scheme == Qt.ColorScheme.Dark
    except Exception:
        return False


def resolve_dark(mode: str | None) -> bool:
    mode = mode or "跟随系统"
    if mode == "深色":
        return True
    if mode == "浅色":
        return False
    return system_is_dark()


def ensure_check_asset(asset_dir: pathlib.Path) -> str:
    """生成深色复选框所用的白色对勾 PNG，返回 QSS 可用的正斜杠路径。

    运行时绘制到用户数据目录，避免引入额外打包资源；已存在则直接复用。
    """
    asset_dir = pathlib.Path(asset_dir)
    asset_dir.mkdir(parents=True, exist_ok=True)
    path = asset_dir / "check_light.png"
    if not path.exists():
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QPainter, QPen, QPixmap

        pix = QPixmap(36, 36)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#ffffff"), 4.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline([
                QPointF(9, 18.5), QPointF(15.5, 25), QPointF(27, 11)
            ])
        finally:
            painter.end()
        pix.save(str(path), "PNG")
    return path.as_posix()
