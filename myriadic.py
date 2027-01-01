# -*- coding: utf-8 -*-
"""
MyRiadic 浏览器
===============
基于 PySide6 / Qt WebEngine（Chromium 内核，与新版 Microsoft Edge 同属
Chromium 渲染内核）的多标签桌面浏览器。

已实现：
  * 多标签页（新建 / 关闭 / 拖动排序 / 标题与图标同步）
  * 地址栏：智能判断网址或搜索，地址补全（历史 + 书签）
  * 前进 / 后退 / 刷新 / 停止 / 主页
  * 书签：添加删除、工具栏书签弹出菜单、顶部书签菜单、书签管理器（SQLite 持久化）
  * 历史记录：自动记录、历史管理器、一键清除
  * 下载管理：进度条、打开文件 / 所在文件夹
  * 页内查找、页面缩放、全屏、开发者工具（F12）
  * 导出 PDF、清除 Cookie 与缓存
  * 主页与搜索引擎设置（Bing / Google / 百度 / 自定义）

运行：python myriadic.py
依赖：pip install PySide6
"""

from __future__ import annotations

import os
import re
import sys
import json
import time
import sqlite3
import datetime
import threading
import urllib.parse
from html import escape as html_escape
from pathlib import Path

from PySide6.QtCore import (
    Qt, QUrl, QUrlQuery, QTimer, QSettings, QStandardPaths, QMarginsF,
    QSize, QStringListModel, Signal, QLibraryInfo, QTranslator, QEvent,
    QObject,
)
from PySide6.QtGui import (
    QAction, QIcon, QPixmap, QPainter, QColor, QFont, QKeySequence,
    QDesktopServices, QPageLayout, QPageSize, QLinearGradient,
    QGuiApplication,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTabWidget, QTabBar, QStackedWidget, QToolBar,
    QMenu, QMessageBox, QFileDialog, QDialog, QTableWidget, QTableWidgetItem,
    QHeaderView, QListWidget, QListWidgetItem, QProgressBar, QComboBox,
    QFormLayout, QDialogButtonBox, QDockWidget, QSizePolicy, QCompleter,
    QStyle, QAbstractItemView, QTreeWidget, QTreeWidgetItem, QTextEdit,
    QSpinBox, QCheckBox, QInputDialog,
)
from PySide6.QtWebEngineCore import (
    QWebEngineProfile, QWebEnginePage, QWebEngineSettings, QWebEngineScript,
    QWebEngineContextMenuRequest,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtNetwork import QLocalServer, QLocalSocket

import theme
import privacy
import updates
import render_compat
import netprotocols
import certs as cert_mod

try:  # Qt 6.2+
    from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
except ImportError:  # pragma: no cover - 极旧版本兼容
    QWebEngineDownloadRequest = None


APP_NAME = "MyRiadic"
APP_VERSION = "V0.3.1"
APP_DEVELOPER = "Myriadic"
# “关于”中展示的开发者联系邮箱
CONTACT_EMAIL = "rylen.sun@outlook.com"
# 单实例命名管道 / 本地服务名（同 Windows 用户会话内唯一）
SINGLE_INSTANCE_KEY = "MyRiadic-SingleInstance"
# 被用户选择“稍后提醒”的版本，自动检查不再重复弹窗
UPDATE_DISMISSED_KEY = "update/dismissed_version"

# 内置新标签页使用的虚拟域名：导航请求会被 Python 拦截，不产生真实网络访问
NTP_HOST = "myriadic.local"
NTP_BASE_URL = QUrl(f"https://{NTP_HOST}/")

SEARCH_ENGINES = {
    "Bing": "https://www.bing.com/search?q={q}",
    "Google": "https://www.google.com/search?q={q}",
    "百度": "https://www.baidu.com/s?wd={q}",
}


def resource_path(filename: str) -> Path:
    """兼容开发环境与 PyInstaller 打包后的资源路径。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / filename
    return Path(__file__).resolve().parent / filename


NTP_HTML_FILE = resource_path("newtab.html")

# 极端情况下 newtab.html 丢失时的兜底页面
NTP_FALLBACK_HTML = """
<!DOCTYPE html><html><head><meta charset="utf-8"><title>新标签页</title></head>
<body style="font-family:sans-serif;text-align:center;margin-top:18vh">
<h2>MyRiadic</h2>
<form action="https://myriadic.local/search" method="get">
<input name="q" autofocus style="width:320px;padding:8px">
<button>搜索</button></form></body></html>
"""

APP_QSS = """
* { font-family: "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif; font-size: 13px; }
QMainWindow, QDialog { background: #f5f7fb; }

QToolBar { background: #f5f7fb; border: none; spacing: 4px; padding: 6px 8px; }
QToolBar QToolButton, QPushButton {
    background: transparent; border: none; border-radius: 8px;
    padding: 6px 10px; color: #2b3040;
}
QToolBar QToolButton:hover, QPushButton:hover { background: #e6ebf5; }
QToolBar QToolButton:pressed, QPushButton:pressed { background: #d8e0f0; }
QToolBar QToolButton:disabled { color: #b6bccb; }

QLineEdit {
    background: #ffffff; border: 1px solid #e0e5ef; border-radius: 17px;
    padding: 7px 14px; selection-background-color: #4f8cff;
}
QLineEdit:focus { border: 1px solid #4f8cff; }

QTabWidget { background: #ffffff; }
QTabWidget::pane {
    border: none; background: #ffffff;
    border-top: 1px solid #e6eaf2;
}
QWidget#tabStrip {
    background: #f5f7fb;
    border-bottom: 1px solid #e9edf5;
}
QStackedWidget#pageStack { background: #ffffff; }
QTabBar {
    background: transparent; qproperty-drawBase: 0;
}
QTabBar::tab {
    background: #eaeef6; color: #5a6172;
    padding: 7px 14px 8px 14px; min-height: 20px;
    border-top-left-radius: 10px; border-top-right-radius: 10px;
    margin: 4px 3px 0 3px; min-width: 120px; max-width: 220px;
}
QTabBar::tab:selected { background: #ffffff; color: #1f2430; font-weight: 600; }
QTabBar::tab:hover:!selected { background: #e0e6f1; }
QPushButton#tabClose {
    border: none; border-radius: 5px; background: transparent;
    color: #8a93a6; font-size: 16px; font-weight: 700;
    min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;
    padding: 0; margin: 0 2px 0 4px;
}
QPushButton#tabClose:hover { background: #d3dbea; color: #1f2430; }

QPushButton#securityBtn {
    font-size: 14px; padding: 4px 8px; border-radius: 8px;
}
QPushButton#securityBtn[level="secure"] { color: #1a7f37; }
QPushButton#securityBtn[level="warning"] { color: #b8860b; }
QPushButton#securityBtn[level="danger"] { color: #d1242f; }
QPushButton#securityBtn[level="neutral"] { color: #7a8194; }

QMainWindow#downloadWindow { background: #f5f7fb; }
QWidget#downloadRow QLabel { background: transparent; }

QMenuBar { background: #f5f7fb; padding: 2px; }
QMenuBar::item { background: transparent; padding: 6px 12px; border-radius: 8px; }
QMenuBar::item:selected { background: #e6ebf5; }
QMenu {
    background: #ffffff; border: 1px solid #e4e8f0; border-radius: 10px;
    padding: 6px;
}
QMenu::item { padding: 8px 24px 8px 16px; border-radius: 7px; min-height: 20px; }
QMenu::item:selected { background: #eaf1ff; color: #2b5fd9; }
QMenu::separator { height: 1px; background: #eef0f5; margin: 6px 8px; }

QTableWidget, QListWidget {
    background: #ffffff; border: 1px solid #e6eaf2; border-radius: 10px;
    gridline-color: #f0f2f7;
}
QHeaderView::section {
    background: #f0f3f9; padding: 8px; border: none;
    border-bottom: 1px solid #e6eaf2; font-weight: 600;
}
QTableWidget { selection-background-color: #e3edff; selection-color: #1f2430; }

QProgressBar {
    background: #e9edf5; border: none; border-radius: 6px;
    height: 8px; text-align: center;
}
QProgressBar::chunk {
    border-radius: 6px;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
        stop:0 #4f8cff, stop:1 #7b5cff);
}

QComboBox {
    background: #fff; border: 1px solid #e0e5ef; border-radius: 8px;
    padding: 6px 10px;
}
QComboBox:focus { border-color: #4f8cff; }
QComboBox QAbstractItemView {
    background: #fff; border: 1px solid #e4e8f0;
    selection-background-color: #eaf1ff; selection-color: #2b5fd9;
}

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cfd6e4; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #b3bccf; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #cfd6e4; border-radius: 5px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: #b3bccf; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QDockWidget::title {
    background: #f0f3f9; padding: 8px 12px; font-weight: 600;
}
QStatusBar { background: #f5f7fb; color: #7a8194; }
QToolTip {
    background: #2b3040; color: #fff; border: none;
    padding: 5px 9px; border-radius: 6px;
}

QDialog QPushButton { background: #eef1f7; padding: 8px 18px; border-radius: 8px; }
QDialog QPushButton:hover { background: #e2e8f3; }

QWidget#findBar { border-bottom: 1px solid #e6eaf2; }
QLabel#secondaryLabel { color: #7a8194; }
QLabel#tertiaryLabel { color: #5a6172; }

QPushButton#primaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #4f8cff, stop:1 #6a63f0);
    color: #ffffff; border: none; font-weight: 600;
}
QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5f97ff, stop:1 #7871f5);
}
QPushButton#primaryButton:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #3f7bf0, stop:1 #5a4fe0);
}
"""

# ---------------------------------------------------------------------------
# 数据存储
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
else:
    DATA_DIR = Path.home() / f".{APP_NAME.lower()}"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "myriadic.db"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    # WAL 模式下用 NORMAL 同步级别，降低频繁写历史时的磁盘等待
    try:
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.Error:
        pass
    return conn


def init_db() -> None:
    # WAL 模式需要在非事务连接上设置，且一次设置后持久生效
    wal_conn = sqlite3.connect(str(DB_PATH))
    try:
        wal_conn.execute("PRAGMA journal_mode=WAL").fetchone()
    except sqlite3.Error:
        pass
    finally:
        wal_conn.close()

    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bookmarks (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                title      TEXT NOT NULL,
                url        TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                url         TEXT NOT NULL UNIQUE,
                title       TEXT,
                visit_count INTEGER DEFAULT 1,
                last_visit  TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bookmark_folders (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                name       TEXT NOT NULL,
                parent_id  INTEGER,
                created_at TEXT NOT NULL
            )
            """
        )
        # 旧版 bookmarks 没有 parent_id，平滑迁移到“文件夹”层级模型
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(bookmarks)")}
        if "parent_id" not in cols:
            conn.execute("ALTER TABLE bookmarks ADD COLUMN parent_id INTEGER")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS downloads (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                url        TEXT,
                filename   TEXT,
                path       TEXT,
                total      INTEGER DEFAULT 0,
                received   INTEGER DEFAULT 0,
                state      TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS passwords (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                host       TEXT NOT NULL,
                username   TEXT,
                secret     BLOB NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(host, username)
            )
            """
        )


def now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def looks_like_url(text: str) -> bool:
    """判断输入是域名/URL 还是搜索关键词。"""
    text = text.strip()
    if not text or " " in text:
        return False
    if text.startswith((
        "http://", "https://", "file://", "about:",
        "ftp://", "ftps://", "sftp://",
    )):
        return True
    if text.startswith("localhost") or text.startswith("127.0.0.1"):
        return True
    # example.com / example.com/path?x=1
    if "." in text:
        host = text.split("/", 1)[0].split("?", 1)[0]
        parts = host.split(".")
        if len(parts) >= 2 and all(parts):
            # 纯数字与点的组合（如 3.14）不是域名；仅合法 IPv4 才按网址处理，
            # 否则交给搜索引擎，避免 QUrl 将其规范化成 3.0.0.14（BUG-007）。
            if re.fullmatch(r"[\d.]+", host):
                segments = host.split(".")
                is_ipv4 = (
                    len(segments) == 4
                    and all(s.isdigit() and 0 <= int(s) <= 255
                            for s in segments)
                )
                return is_ipv4
            return True
    return False


def unique_file_path(folder: Path, filename: str) -> Path:
    """若同名文件已存在，自动追加 (1)、(2)。"""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    if not target.exists():
        return target
    stem, suffix = os.path.splitext(filename)
    i = 1
    while True:
        candidate = folder / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def format_bytes(num: float | int | None) -> str:
    if num is None:
        return "0 B"
    try:
        value = float(num)
    except (TypeError, ValueError):
        return "0 B"
    if value < 1024:
        return f"{int(value)} B"
    units = ("KB", "MB", "GB", "TB")
    value /= 1024.0
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


def format_rate(bytes_per_sec: float) -> str:
    if bytes_per_sec <= 0:
        return "0 KB/s"
    return f"{format_bytes(bytes_per_sec)}/s"


def format_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0 or seconds > 60 * 60 * 99:
        return ""
    seconds = int(seconds)
    if seconds < 60:
        return f"剩余 {seconds} 秒"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"剩余 {minutes} 分 {sec} 秒"
    hours, minutes = divmod(minutes, 60)
    return f"剩余 {hours} 时 {minutes} 分"


def make_app_icon() -> QIcon:
    """用代码绘制一个渐变圆形 M 图标，无需外部资源。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, 64, 64)
    gradient.setColorAt(0.0, QColor("#4f8cff"))
    gradient.setColorAt(1.0, QColor("#7b5cff"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 16, 16)
    painter.setPen(QColor("white"))
    font = QFont("Segoe UI", 30, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "M")
    painter.end()
    return QIcon(pix)


# ---------------------------------------------------------------------------
# 标签容器：标签条位于导航栏上方
# ---------------------------------------------------------------------------

class TabStack(QWidget):
    """用 QTabBar + QStackedWidget 组合，以便在标签条与页面之间插入导航栏。

    对外暴露本项目实际使用到的 QTabWidget 接口（addTab/removeTab/widget/
    tabText/setTabIcon/cornerWidget 等），从而把“标签栏在地址栏上方”的布局
    改动限制在本类与 _setup_* 中，避免重写全部标签逻辑。
    """

    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tabStack")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = QWidget()
        self.header.setObjectName("tabStrip")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(8, 2, 8, 0)
        header_layout.setSpacing(0)

        self.bar = QTabBar()
        self.bar.setDrawBase(False)
        self.bar.setDocumentMode(True)
        self.bar.setExpanding(False)
        self.bar.setUsesScrollButtons(True)
        self.bar.setMovable(True)
        # 不使用 QTabBar 内置关闭按钮：仅用 QSS 设置 ::close-button 而不提供
        # 图片时，部分 Qt 版本不会绘制叉号。改为每个标签放置可控的 ✕ 按钮。
        self._closable = True
        self.bar.setTabsClosable(False)
        header_layout.addWidget(self.bar, 1)

        self._corner = QWidget()
        self._corner_layout = QHBoxLayout(self._corner)
        self._corner_layout.setContentsMargins(0, 0, 0, 0)
        self._corner_layout.setSpacing(2)
        header_layout.addWidget(self._corner, 0, Qt.AlignmentFlag.AlignBottom)

        root.addWidget(self.header)

        # 导航栏 / 查找栏等“标签条之下、页面之上”的控件插入此布局。
        self.chrome = QVBoxLayout()
        self.chrome.setContentsMargins(0, 0, 0, 0)
        self.chrome.setSpacing(0)
        root.addLayout(self.chrome)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")
        root.addWidget(self.stack, 1)

        self.bar.currentChanged.connect(self._on_bar_current_changed)
        self.bar.tabCloseRequested.connect(self.tabCloseRequested)
        self.bar.tabMoved.connect(self._on_tab_moved)
        self._syncing = False

    # -- 布局相关 ----------------------------------------------------------
    def add_chrome_widget(self, widget: QWidget) -> None:
        self.chrome.addWidget(widget)

    def cornerWidget(self):  # noqa: N802 (对齐 QTabWidget API)
        return self._corner

    def setCornerWidget(self, widget, _corner=Qt.Corner.TopRightCorner):  # noqa: N802
        while self._corner_layout.count():
            item = self._corner_layout.takeAt(0)
            old = item.widget()
            if old is not None:
                old.setParent(None)
        if widget is not None:
            self._corner_layout.addWidget(widget)

    def tabBar(self):  # noqa: N802
        return self.bar

    # -- 标签增删改查 ------------------------------------------------------
    def _close_position(self):
        pos = getattr(QTabBar, "ButtonPosition", None)
        if pos is not None:
            return pos.RightSide
        return QTabBar.RightSide  # Qt5 兼容

    def _make_close_button(self) -> QPushButton:
        btn = QPushButton("×")
        btn.setObjectName("tabClose")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setToolTip("关闭标签页")
        btn.clicked.connect(self._on_close_button_clicked)
        return btn

    def _install_close_button(self, index: int) -> None:
        btn = self._make_close_button()
        self.bar.setTabButton(index, self._close_position(), btn)
        btn.setVisible(self._closable)

    def _on_close_button_clicked(self) -> None:
        btn = self.sender()
        if not isinstance(btn, QWidget):
            return
        pos = self._close_position()
        for i in range(self.bar.count()):
            if self.bar.tabButton(i, pos) is btn:
                self.tabCloseRequested.emit(i)
                return

    def addTab(self, widget, text: str) -> int:  # noqa: N802
        index = self.stack.addWidget(widget)
        self.bar.insertTab(index, text)
        self._install_close_button(index)
        return index

    def insertTab(self, index: int, widget, text: str) -> int:  # noqa: N802
        self.stack.insertWidget(index, widget)
        self.bar.insertTab(index, text)
        self._install_close_button(index)
        return index

    def removeTab(self, index: int) -> None:  # noqa: N802
        self.bar.removeTab(index)
        widget = self.stack.widget(index)
        self.stack.removeWidget(widget)

    def count(self) -> int:
        return self.stack.count()

    def widget(self, index: int):
        return self.stack.widget(index)

    def currentWidget(self):  # noqa: N802
        return self.stack.currentWidget()

    def currentIndex(self) -> int:  # noqa: N802
        return self.bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        self.bar.setCurrentIndex(index)
        self.stack.setCurrentIndex(index)

    def indexOf(self, widget) -> int:  # noqa: N802
        return self.stack.indexOf(widget)

    def tabText(self, index: int) -> str:  # noqa: N802
        return self.bar.tabText(index)

    def setTabText(self, index: int, text: str) -> None:  # noqa: N802
        self.bar.setTabText(index, text)

    def setTabToolTip(self, index: int, tip: str) -> None:  # noqa: N802
        self.bar.setTabToolTip(index, tip)

    def setTabIcon(self, index: int, icon) -> None:  # noqa: N802
        self.bar.setTabIcon(index, icon)

    def setMovable(self, movable: bool) -> None:  # noqa: N802
        self.bar.setMovable(movable)

    def setTabsClosable(self, closable: bool) -> None:  # noqa: N802
        self._closable = bool(closable)
        pos = self._close_position()
        for i in range(self.bar.count()):
            btn = self.bar.tabButton(i, pos)
            if btn is not None:
                btn.setVisible(self._closable)

    def setDocumentMode(self, _enabled: bool) -> None:  # noqa: N802
        self.bar.setDocumentMode(True)

    # -- 内部同步 ----------------------------------------------------------
    def _on_bar_current_changed(self, index: int) -> None:
        if self._syncing:
            return
        self.stack.setCurrentIndex(index)
        self.currentChanged.emit(index)

    def _on_tab_moved(self, from_index: int, to_index: int) -> None:
        # QTabBar 拖动只移动标签按钮，QStackedWidget 中的页面顺序需同步。
        if from_index == to_index:
            return
        current = self.bar.currentIndex()
        widget = self.stack.widget(from_index)
        if widget is None:
            return
        self._syncing = True
        try:
            self.stack.removeWidget(widget)
            self.stack.insertWidget(to_index, widget)
            if 0 <= current < self.stack.count():
                self.stack.setCurrentIndex(current)
        finally:
            self._syncing = False


class DownloadWindow(QMainWindow):
    """独立下载管理器窗口：关闭按钮只隐藏，保留所有下载行与进度。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("downloadWindow")
        self.setWindowTitle("下载内容")
        self.resize(580, 620)
        self.download_list = QListWidget()
        self.download_list.setAlternatingRowColors(False)
        self.setCentralWidget(self.download_list)

    def closeEvent(self, event):  # noqa: N802
        event.ignore()
        self.hide()


class RemoteTaskBridge(QObject):
    """把 FTP/SFTP 工作线程的结果排队回 UI 线程。"""

    finished = Signal(object)


# ---------------------------------------------------------------------------
# 浏览器标签视图
# ---------------------------------------------------------------------------

class BrowserPage(QWebEnginePage):
    """拦截内置新标签页虚拟域名上的表单提交与引擎切换。"""

    # 从页面控制台解析出的登录凭据：host, username, password
    pw_captured = Signal(str, str, str)

    def __init__(self, profile: QWebEngineProfile, view: "BrowserView"):
        super().__init__(profile, view)
        self._view = view
        # 最近一次证书错误描述（供地址栏安全标识使用）；None 表示无异常。
        self.cert_error_description: str | None = None
        try:
            self.certificateError.connect(self._on_certificate_error)
        except Exception:
            pass

    def _on_certificate_error(self, error) -> None:
        try:
            self.cert_error_description = error.errorDescription()
        except Exception:
            self.cert_error_description = "证书校验失败"

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        if is_main_frame and netprotocols.is_remote_url(url):
            # Chromium 已不支持 FTP/FTPS/SFTP，交给 Python 协议层渲染。
            QTimer.singleShot(
                0,
                lambda: self._view.win.handle_remote_protocol(self._view, url),
            )
            return False
        if is_main_frame and url.host() == NTP_HOST:
            # 延迟到导航决策之外执行，避免在回调中再次加载导致递归
            QTimer.singleShot(
                0,
                lambda: self._view.win.handle_ntp_action(self._view, url),
            )
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        if message and message.startswith(privacy.CONSOLE_PREFIX):
            try:
                data = json.loads(
                    message[len(privacy.CONSOLE_PREFIX):]
                )
                host = str(data.get("h", ""))
                # 安全校验：只接受来自当前页面真实主机的凭据消息，
                # 防止任意页面伪造 console 消息触发保存密码弹窗（BUG-012）。
                real_host = self._view.url().host()
                if not real_host or host != real_host:
                    return
                self.pw_captured.emit(
                    host,
                    str(data.get("u", "")),
                    str(data.get("p", "")),
                )
            except (ValueError, TypeError):
                pass
            return
        super().javaScriptConsoleMessage(
            level, message, line_number, source_id
        )


class BrowserView(QWebEngineView):
    """单个标签页。重写 createWindow 以支持 target=_blank / window.open。"""

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.win = window
        # FTP/SFTP 虚拟目录页当前对应的真实 URL，供“刷新”重新发起请求；
        # 普通网页为 None（走 Chromium 原生 reload）。
        self.remote_reload_url: str | None = None
        # 所有标签共享同一个持久化 Profile（Cookie / 缓存 / 下载配置）
        page = BrowserPage(window.profile, self)
        self.setPage(page)

        # PySide6 6.x 的 QWebEngineView 没有 isLoading()/loading 属性，
        # 只能通过信号自行维护加载状态，供刷新按钮在“刷新/停止”间切换。
        self._loading = False
        self.loadStarted.connect(
            lambda: setattr(self, "_loading", True)
        )
        self.loadFinished.connect(
            lambda _ok: setattr(self, "_loading", False)
        )

    def createWindow(self, _window_type):  # noqa: N802 (Qt API)
        # 新窗口请求的 URL 由 Qt 自动加载，这里不要预载新标签页
        return self.win.create_tab(load_ntp=False)

    def contextMenuEvent(self, event):  # noqa: N802 (Qt API)
        """自建中文右键菜单，替代 WebEngine 默认英文菜单。"""
        page = self.page()
        req = None
        try:
            req = self.lastContextMenuRequest()
        except Exception:
            req = None

        menu = QMenu(self)
        WA = QWebEnginePage.WebAction

        def add_action(text: str, web_action=None, callback=None,
                       enabled: bool = True):
            act = menu.addAction(text)
            if web_action is not None and page is not None:
                try:
                    source = page.action(web_action)
                    if source is not None:
                        enabled = enabled and source.isEnabled()
                except Exception:
                    pass
                act.triggered.connect(
                    lambda _checked=False, a=web_action: page.triggerAction(a)
                )
            elif callback is not None:
                act.triggered.connect(lambda _checked=False: callback())
            act.setEnabled(enabled)
            return act

        media_type = None
        media_url = QUrl()
        link_url = QUrl()
        selected = ""
        editable = False
        if req is not None:
            try:
                media_type = req.mediaType()
                media_url = req.mediaUrl()
                link_url = req.linkUrl()
                selected = req.selectedText()
                editable = req.isContentEditable()
            except Exception:
                pass

        MT = getattr(QWebEngineContextMenuRequest, "MediaType", None)
        is_image = bool(
            MT is not None and media_type == getattr(MT, "MediaImage", -1)
            and media_url.isValid()
        )
        is_link = link_url.isValid() and not link_url.isEmpty()

        # 1) 图片菜单（对照用户提供的截图顺序）
        if is_image:
            add_action(
                "在新标签页中打开图像",
                callback=lambda u=QUrl(media_url): self.win.create_tab(u),
            )
            add_action("将图像另存为…", WA.DownloadImageToDisk)
            add_action("复制图像", WA.CopyImageToClipboard)
            add_action("复制图像链接", WA.CopyImageUrlToClipboard)
            menu.addSeparator()

        # 2) 链接菜单
        if is_link:
            add_action("在新标签页中打开链接", WA.OpenLinkInNewTab)
            add_action("下载链接内容…", WA.DownloadLinkToDisk)
            add_action("复制链接地址", WA.CopyLinkToClipboard)
            menu.addSeparator()

        # 3) 文本 / 编辑菜单
        if editable:
            add_action("剪切", WA.Cut)
            add_action("复制", WA.Copy)
            add_action("粘贴", WA.Paste)
            add_action("全选", WA.SelectAll)
            menu.addSeparator()
        elif selected:
            add_action("复制", WA.Copy)
            add_action("全选", WA.SelectAll)
            menu.addSeparator()

        # 4) 常规导航 / 页面操作
        add_action("后退", WA.Back)
        add_action("前进", WA.Forward)
        add_action("重新加载", callback=self.win.reload_or_stop)
        menu.addSeparator()
        add_action("将网页另存为…", WA.SavePage)
        add_action("查看网页源代码", WA.ViewSource)

        try:
            menu.exec(event.globalPos())
        except Exception:
            menu.exec(self.mapToGlobal(event.pos()))
        event.accept()


# ---------------------------------------------------------------------------
# 共享 Profile（普通窗口）、隐私规则与下载路由
# ---------------------------------------------------------------------------

_SHARED_STATE: dict = {"profile": None, "interceptor": None}


def apply_privacy_settings(interceptor, settings: QSettings) -> None:
    interceptor.configure(
        settings.value("privacy/adblock", True, type=bool),
        settings.value("privacy/custom_rules", "") or "",
    )


def apply_web_settings(profile: QWebEngineProfile) -> None:
    web_settings = profile.settings()
    attrs = QWebEngineSettings.WebAttribute
    web_settings.setAttribute(attrs.JavascriptEnabled, True)
    web_settings.setAttribute(attrs.LocalStorageEnabled, True)
    web_settings.setAttribute(attrs.PluginsEnabled, True)
    web_settings.setAttribute(attrs.FullScreenSupportEnabled, True)
    web_settings.setAttribute(attrs.ScrollAnimatorEnabled, True)
    if hasattr(attrs, "PdfViewerEnabled"):
        web_settings.setAttribute(attrs.PdfViewerEnabled, True)


def install_capture_script(profile: QWebEngineProfile) -> None:
    """把登录表单捕获脚本注入该 Profile 的所有页面（BUG-001）。"""
    script = QWebEngineScript()
    script.setName("myriadic_password_capture")
    script.setInjectionPoint(
        QWebEngineScript.InjectionPoint.DocumentReady
    )
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setRunsOnSubFrames(False)
    script.setSourceCode(privacy.CAPTURE_JS)
    profile.scripts().insert(script)


def get_shared_profile() -> QWebEngineProfile:
    """所有普通窗口共享同一个持久化 Profile（Cookie / 缓存 / 下载）。"""
    if _SHARED_STATE["profile"] is None:
        storage = DATA_DIR / "webdata"
        storage.mkdir(parents=True, exist_ok=True)

        profile = QWebEngineProfile("myriadic")
        profile.setPersistentStoragePath(str(storage))
        profile.setCachePath(str(storage / "cache"))
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        apply_web_settings(profile)
        install_capture_script(profile)

        interceptor = privacy.AdBlockInterceptor()
        profile.setUrlRequestInterceptor(interceptor)
        profile.downloadRequested.connect(route_download_request)

        _SHARED_STATE["profile"] = profile
        _SHARED_STATE["interceptor"] = interceptor
    return _SHARED_STATE["profile"]


def active_browser_window() -> "MainWindow | None":
    """共享（普通）Profile 的下载请求路由到最近活动的普通窗口。

    无痕窗口使用独立 Profile 并自行连接下载信号，因此这里必须跳过无痕
    窗口，避免普通窗口的下载串到无痕面板（BUG-010）。
    """
    app = QApplication.instance()
    if app is None:
        return None

    def is_normal(widget) -> bool:
        return isinstance(widget, MainWindow) and not widget.incognito

    active = app.activeWindow()
    if is_normal(active):
        return active

    last = getattr(MainWindow, "last_normal_window", None)
    if is_normal(last):
        return last

    for widget in app.topLevelWidgets():
        if is_normal(widget):
            return widget
    return None


def route_download_request(download) -> None:
    """共享 Profile 的下载请求统一路由到当前活动窗口。"""
    win = active_browser_window()
    if win is not None:
        win.handle_download(download)


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    # 持有所有打开的窗口，避免 Python 侧回收顶层窗口
    open_windows: set = set()
    # 仅进程启动后的第一个普通窗口恢复上次会话，后续新窗口只开空白页
    session_restored: bool = False
    # 最近活动的普通窗口（下载路由用）；是否正在整体退出（避免关窗覆盖会话）
    last_normal_window: "MainWindow | None" = None
    _quitting: bool = False
    # 本次进程是否已做过启动后的自动更新检查（任意普通窗口触发一次）
    _update_checked_run: bool = False

    def __init__(self, incognito: bool = False, initial_url: str | None = None,
                 initial_urls: list[str] | None = None,
                 initial_active: int = 0,
                 startup_windows: list | None = None):
        super().__init__()
        self.incognito = incognito
        self.initial_url = initial_url
        self.initial_urls = initial_urls
        self.initial_active = initial_active
        # main() 在显示窗口前完成“是否恢复上次会话”的询问后注入：
        #   list（可为空）= 按该窗口快照启动；None = 走旧的自动恢复逻辑。
        self.startup_windows = startup_windows
        MainWindow.open_windows.add(self)
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.devtools_window: QMainWindow | None = None
        self.devtools_view: QWebEngineView | None = None
        # 最近关闭的标签：[(url 或 "ntp", 标题), ...]，供 Ctrl+Shift+T 恢复
        self.closed_tabs: list[tuple[str, str]] = []
        # 本次运行已询问过保存的凭据键，避免重复弹窗
        self._pw_prompted: set[tuple] = set()
        # 书签 URL 内存集合：URL 高频变化（地图拖动）时避免逐次查 SQLite。
        self._bookmark_urls: set[str] = set()
        # 远程协议（FTP/SFTP）工作线程桥接对象，按标签持有防止被回收。
        self._remote_bridges: list = []
        # 内核 / 会话是否已完成延迟初始化
        self._ready = False

        suffix = " · 无痕" if incognito else ""
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}{suffix}")
        self.setWindowIcon(make_app_icon())
        self.resize(1280, 820)

        # 仅搭建轻量界面骨架；Chromium Profile、数据库查询与会话恢复
        # 延迟到首帧绘制之后，让窗口第一时间显示，缩短可感知启动时间。
        self._setup_tabs()
        self._setup_toolbar()
        self._setup_find_bar()
        self._setup_download_window()
        self._setup_statusbar()
        self._setup_menus()
        self._setup_shortcuts()

        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        # 外观主题（含跟随系统变化）——在首帧前应用，避免浅色闪烁
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(
            self._on_system_scheme_changed
        )

        # 留出一次事件循环让窗口先完成绘制，再初始化内核与标签
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._startup)
        self._startup_timer.start(30)

    def _startup(self) -> None:
        if self._ready:
            return
        self._ready = True

        self._setup_profile()
        self.refresh_bookmarks()
        self.refresh_completer()

        # 真正的标签即将创建，移除首帧静态占位标签。
        self._clear_startup_placeholder()

        # 启动标签：多标签快照 > 单个 URL（标签移出）> 无痕空白 >
        # main() 注入的会话决策 > 旧版自动会话恢复。
        if self.initial_urls:
            self._load_url_list(self.initial_urls, self.initial_active)
        elif self.initial_url is not None:
            if self.initial_url == "ntp":
                self.create_tab()
            else:
                self.create_tab(self.initial_url)
        elif self.incognito:
            self.create_tab()
        elif self.startup_windows is not None:
            # 用户已在启动询问中选择“恢复 / 不恢复”。
            MainWindow.session_restored = True
            self.load_windows_snapshots(self.startup_windows)
        elif not MainWindow.session_restored:
            MainWindow.session_restored = True
            self.restore_session()
        else:
            self.create_tab()

        # 启动后静默检查一次新版本（仅首个普通窗口，每进程最多一次）。
        if not self.incognito and not MainWindow._update_checked_run:
            MainWindow._update_checked_run = True
            QTimer.singleShot(1500, self.auto_check_updates)

    # ------------------------- 初始化 -------------------------------------

    def _setup_profile(self) -> None:
        if self.incognito:
            # 无痕：一次性 off-the-record Profile，不落盘 Cookie / 缓存
            self.profile = QWebEngineProfile(self)
            self.profile.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
            )
            apply_web_settings(self.profile)
            install_capture_script(self.profile)
            self.interceptor = privacy.AdBlockInterceptor(self)
            apply_privacy_settings(self.interceptor, self.settings)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.profile.downloadRequested.connect(self.handle_download)
        else:
            self.profile = get_shared_profile()
            self.interceptor = _SHARED_STATE["interceptor"]
            apply_privacy_settings(self.interceptor, self.settings)

    def _setup_tabs(self) -> None:
        # 结构（自上而下）：标签条 → 导航工具栏 → 查找栏 → 页面堆栈。
        self.tabs = TabStack()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)

        tab_bar = self.tabs.tabBar()
        tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(
            self.show_tab_context_menu
        )

        new_tab_btn = QPushButton("＋")
        new_tab_btn.setToolTip("新建标签页 (Ctrl+T)")
        new_tab_btn.setFlat(True)
        new_tab_btn.clicked.connect(lambda: self.create_tab())
        self.tabs.setCornerWidget(new_tab_btn, Qt.Corner.TopRightCorner)

        self.setCentralWidget(self.tabs)

        # 启动占位标签：Chromium Profile 初始化与会话恢复延迟到首帧之后，
        # 先放一个静态标签，避免窗口刚出现时标签栏/内容区全空、随后再突变，
        # 看起来像“先闪出一个空窗口、又打开真正的浏览器窗口”。
        self._startup_placeholder = QWidget()
        self._startup_placeholder.setObjectName("startupPlaceholder")
        self.tabs.addTab(self._startup_placeholder, "新标签页")

    def _clear_startup_placeholder(self) -> None:
        """移除首帧占位标签（在真正创建标签之前调用一次）。"""
        placeholder = getattr(self, "_startup_placeholder", None)
        if placeholder is None:
            return
        index = self.tabs.indexOf(placeholder)
        if index >= 0:
            self.tabs.removeTab(index)
        placeholder.deleteLater()
        self._startup_placeholder = None

    def _setup_toolbar(self) -> None:
        toolbar = QToolBar("导航工具栏")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(18, 18))
        # 导航栏位于标签条之下、页面之上（TabStack.chrome）。
        self.tabs.add_chrome_widget(toolbar)

        style = self.style()
        self.back_action = QAction(
            style.standardIcon(QStyle.StandardPixmap.SP_ArrowBack), "后退", self
        )
        self.forward_action = QAction(
            style.standardIcon(QStyle.StandardPixmap.SP_ArrowForward), "前进", self
        )
        self.reload_action = QAction(
            style.standardIcon(QStyle.StandardPixmap.SP_BrowserReload), "刷新", self
        )
        self.home_action = QAction(
            style.standardIcon(QStyle.StandardPixmap.SP_DirHomeIcon),
            "新标签页", self
        )
        for act in (self.back_action, self.forward_action,
                    self.reload_action, self.home_action):
            toolbar.addAction(act)

        self.back_action.triggered.connect(lambda: self._view_action("back"))
        self.forward_action.triggered.connect(lambda: self._view_action("forward"))
        self.reload_action.triggered.connect(self.reload_or_stop)
        self.home_action.triggered.connect(self.go_home)

        # QToolBar 不会让直接加入的 QLineEdit 自动占满剩余宽度，
        # 用一个 Expanding 容器包裹（BUG-005）。
        url_container = QWidget()
        url_layout = QHBoxLayout(url_container)
        url_layout.setContentsMargins(0, 0, 0, 0)
        url_layout.setSpacing(2)

        self.security_btn = QPushButton("")
        self.security_btn.setObjectName("securityBtn")
        self.security_btn.setFlat(True)
        self.security_btn.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.security_btn.clicked.connect(self.show_security_info)
        self.security_btn.hide()
        url_layout.addWidget(self.security_btn)

        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("搜索或输入网址")
        self.url_bar.setClearButtonEnabled(True)
        self.url_bar.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Fixed)
        self.url_bar.returnPressed.connect(self.navigate_from_bar)
        url_layout.addWidget(self.url_bar)
        url_container.setSizePolicy(QSizePolicy.Policy.Expanding,
                                    QSizePolicy.Policy.Fixed)
        toolbar.addWidget(url_container)

        # 地址补全
        self.completer = QCompleter(self)
        self.completer.setModel(QStringListModel(self))
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.url_bar.setCompleter(self.completer)
        self.completer.activated[str].connect(self.navigate_to)

        self.star_btn = QPushButton("☆")
        self.star_btn.setToolTip("添加到书签 (Ctrl+D)")
        self.star_btn.setFlat(True)
        self.star_btn.clicked.connect(self.toggle_bookmark)
        toolbar.addWidget(self.star_btn)

        # 书签列表：常驻书签栏已移除，改为点击此按钮弹出书签菜单
        self.bookmarks_btn = QPushButton()
        self.bookmarks_btn.setIcon(
            style.standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        )
        self.bookmarks_btn.setToolTip("书签列表（Ctrl+Shift+B）")
        self.bookmarks_btn.setFlat(True)
        self.bookmarks_menu = QMenu(self)
        self.bookmarks_btn.setMenu(self.bookmarks_menu)
        toolbar.addWidget(self.bookmarks_btn)

        self.download_btn = QPushButton("⬇")
        self.download_btn.setToolTip("下载内容")
        self.download_btn.setFlat(True)
        self.download_btn.clicked.connect(self.toggle_download_panel)
        toolbar.addWidget(self.download_btn)

        self.menu_btn = QPushButton("☰")
        self.menu_btn.setToolTip("菜单")
        self.menu_btn.setFlat(True)
        self.menu_btn.clicked.connect(self.show_main_menu)
        toolbar.addWidget(self.menu_btn)

    def _setup_find_bar(self) -> None:
        self.find_bar = QWidget()
        self.find_bar.setObjectName("findBar")
        bar_layout = QHBoxLayout(self.find_bar)
        bar_layout.setContentsMargins(8, 4, 8, 4)

        bar_layout.addWidget(QLabel("查找："))
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("在本页查找…")
        self.find_input.textChanged.connect(self.find_text)
        self.find_input.returnPressed.connect(self.find_next)
        bar_layout.addWidget(self.find_input)

        prev_btn = QPushButton("上一个")
        next_btn = QPushButton("下一个")
        close_btn = QPushButton("✕")
        prev_btn.clicked.connect(self.find_previous)
        next_btn.clicked.connect(self.find_next)
        close_btn.clicked.connect(self.hide_find_bar)
        for b in (prev_btn, next_btn, close_btn):
            bar_layout.addWidget(b)
        bar_layout.addStretch()

        self.find_bar.hide()
        self.tabs.add_chrome_widget(self.find_bar)

    def _setup_download_window(self) -> None:
        # V0.3：下载管理器改为独立窗口（关闭只隐藏，保留进度与记录）。
        self.download_window = DownloadWindow(self)
        self.download_list = self.download_window.download_list
        self.download_window.hide()
        # 启动时展示历史下载记录（数据库已在 main() 中初始化）
        QTimer.singleShot(0, self.load_download_history)

    def show_download_window(self) -> None:
        self.download_window.show()
        self.download_window.raise_()
        self.download_window.activateWindow()

    def _setup_statusbar(self) -> None:
        self.status = self.statusBar()
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(160)
        self.progress.setRange(0, 100)
        self.progress.hide()
        self.status.addPermanentWidget(self.progress)

    def _setup_menus(self) -> None:
        # 不使用常驻顶部菜单栏：各功能分组收进右上角 ☰ 的弹出主菜单，
        # 少占一整行；静态 QAction 会注册到主窗口以保留快捷键。
        self.main_menu = QMenu(self)

        # 文件
        m_file = self.main_menu.addMenu("文件(&F)")
        self._add_action(m_file, "新建标签页",
                         lambda: self.create_tab(), "Ctrl+T")
        self._add_action(m_file, "新建窗口", self.new_window, "Ctrl+N")
        self._add_action(m_file, "新建无痕窗口",
                         self.new_incognito_window, "Ctrl+Shift+N")
        m_file.addSeparator()
        self._add_action(m_file, "关闭标签页", self.close_current_tab, "Ctrl+W")
        self._add_action(m_file, "重新打开已关闭标签",
                         self.reopen_closed_tab, "Ctrl+Shift+T")
        m_file.addSeparator()
        self._add_action(m_file, "导出为 PDF…", self.save_pdf, "Ctrl+P")
        m_file.addSeparator()
        self._add_action(m_file, "退出", self.quit_application, "Ctrl+Q")

        # 编辑
        m_edit = self.main_menu.addMenu("编辑(&E)")
        self._add_action(m_edit, "在页面中查找…", self.show_find_bar, "Ctrl+F")

        # 查看
        m_view = self.main_menu.addMenu("查看(&V)")
        self._add_action(m_view, "刷新", self.reload_or_stop, "F5")
        self._add_action(m_view, "放大", self.zoom_in, "Ctrl++")
        self._add_action(m_view, "缩小", self.zoom_out, "Ctrl+-")
        self._add_action(m_view, "重置缩放", self.zoom_reset, "Ctrl+0")
        m_view.addSeparator()
        self._add_action(m_view, "全屏", self.toggle_fullscreen, "F11")
        self._add_action(m_view, "开发者工具", self.open_devtools, "F12")

        # 历史
        m_history = self.main_menu.addMenu("历史(&H)")
        self._add_action(m_history, "后退", lambda: self._view_action("back"),
                         "Alt+Left")
        self._add_action(m_history, "前进",
                         lambda: self._view_action("forward"), "Alt+Right")
        self._add_action(m_history, "新标签页", self.go_home, "Alt+Home")
        m_history.addSeparator()
        self._add_action(m_history, "显示全部历史…", self.show_history, "Ctrl+H")
        self._add_action(m_history, "清除浏览数据…", self.clear_browsing_data)

        # 书签
        self.m_bookmarks = self.main_menu.addMenu("书签(&B)")
        # Ctrl+D / Ctrl+Shift+O 由 _setup_shortcuts 的持久动作统一绑定；
        # 这里用 \t 仅作按键提示，且不注册窗口快捷键，避免 refresh 重建重复。
        self._add_action(self.m_bookmarks, "添加本页到书签\tCtrl+D",
                         self.toggle_bookmark, window_shortcut=False)
        self._add_action(self.m_bookmarks, "书签管理器…\tCtrl+Shift+O",
                         self.show_bookmark_manager, window_shortcut=False)
        self.m_bookmarks.addSeparator()
        # 书签条目在 refresh_bookmarks 中动态填充

        # 设置
        m_settings = self.main_menu.addMenu("设置(&S)")
        self._add_action(m_settings, "浏览器设置…", self.open_settings)
        self._add_action(m_settings, "已保存的密码…",
                         self.show_password_manager)
        self._add_action(m_settings, "广告 / 隐私拦截设置…",
                         self.open_settings)

        # 帮助
        m_help = self.main_menu.addMenu("帮助(&A)")
        self._add_action(m_help, "检查更新…", self.manual_check_updates)
        m_help.addSeparator()
        self._add_action(m_help, "关于 MyRiadic", self.show_about)

    def _setup_shortcuts(self) -> None:
        # 菜单 action 已带快捷键；这里补充地址栏聚焦
        focus_action = QAction("聚焦地址栏", self)
        focus_action.setShortcut(QKeySequence("Ctrl+L"))
        focus_action.triggered.connect(self.focus_address_bar)
        self.addAction(focus_action)

        focus_action2 = QAction("聚焦地址栏", self)
        focus_action2.setShortcut(QKeySequence("Alt+D"))
        focus_action2.triggered.connect(self.focus_address_bar)
        self.addAction(focus_action2)

        # 常驻书签栏已移除：Ctrl+Shift+B 改为弹出工具栏书签菜单
        bookmarks_action = QAction("弹出书签菜单", self)
        bookmarks_action.setShortcut(QKeySequence("Ctrl+Shift+B"))
        bookmarks_action.triggered.connect(self.popup_bookmarks_menu)
        self.addAction(bookmarks_action)

        # 书签菜单会在 refresh_bookmarks 中反复清空重建，其快捷键改由
        # 这里的持久窗口动作绑定，避免旧动作残留导致重复触发。
        add_bookmark_action = QAction("添加本页到书签", self)
        add_bookmark_action.setShortcut(QKeySequence("Ctrl+D"))
        add_bookmark_action.triggered.connect(self.toggle_bookmark)
        self.addAction(add_bookmark_action)

        bookmark_manager_action = QAction("书签管理器", self)
        bookmark_manager_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        bookmark_manager_action.triggered.connect(self.show_bookmark_manager)
        self.addAction(bookmark_manager_action)

        # F5 已由“查看”菜单的持久动作绑定；这里补 Ctrl+R 别名，
        # 并确保远程虚拟页刷新走 reload_or_stop 而不是 Chromium reload。
        reload_shortcut_action = QAction("刷新（Ctrl+R）", self)
        reload_shortcut_action.setShortcut(QKeySequence("Ctrl+R"))
        reload_shortcut_action.triggered.connect(self.reload_or_stop)
        self.addAction(reload_shortcut_action)

        # 注：Ctrl+Shift+T 只保留“文件”菜单上的唯一绑定；
        # 此处再注册一个同快捷键 QAction 会造成 ambiguous 而失效（BUG-002）。

    def _add_action(self, menu: QMenu, text: str, callback,
                   shortcut: str | None = None,
                   checkable: bool = False,
                   window_shortcut: bool = True) -> QAction:
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        if checkable:
            action.setCheckable(True)
        action.triggered.connect(callback)
        menu.addAction(action)
        # 顶部菜单栏已移除：仅把动作放进弹出 QMenu 时，菜单未打开其快捷键
        # 不参与匹配，因此静态动作额外注册到主窗口以保留全局快捷键。
        # 会被动态清空重建的菜单（如书签列表）应传 window_shortcut=False，
        # 改由 _setup_shortcuts 中的持久动作绑定。
        if window_shortcut:
            self.addAction(action)
        return action

    # ------------------------- 标签页 -------------------------------------

    def create_tab(self, url: str | QUrl | None = None,
                   load_ntp: bool = True) -> BrowserView:
        view = BrowserView(self)
        index = self.tabs.addTab(view, "新标签页")
        self.tabs.setCurrentIndex(index)

        view.titleChanged.connect(
            lambda title, v=view: self.on_title_changed(v, title)
        )
        view.iconChanged.connect(
            lambda icon, v=view: self.on_icon_changed(v, icon)
        )
        view.urlChanged.connect(
            lambda qurl, v=view: self.on_url_changed(v, qurl)
        )
        view.loadStarted.connect(lambda v=view: self.on_load_started(v))
        view.loadProgress.connect(
            lambda p, v=view: self.on_load_progress(v, p)
        )
        view.loadFinished.connect(
            lambda ok, v=view: self.on_load_finished(v, ok)
        )
        view.page().linkHovered.connect(
            lambda link: self.status.showMessage(link)
        )
        view.page().fullScreenRequested.connect(
            self.on_fullscreen_requested
        )
        view.page().windowCloseRequested.connect(
            lambda v=view: self.on_window_close_requested(v)
        )
        if not self.incognito:
            view.page().pw_captured.connect(
                lambda h, u, p, v=view:
                    self.on_password_captured(v, h, u, p)
            )

        if url is not None:
            if isinstance(url, str):
                url = QUrl(url)
            view.setUrl(url)
        elif load_ntp:
            self.load_ntp(view)
        return view

    # ------------------------- 内置新标签页 -------------------------------

    def is_ntp_url(self, qurl: QUrl) -> bool:
        """判断某个 URL 是否为内置新标签页（虚拟域或本地渲染文件）。"""
        if qurl.host() == NTP_HOST:
            return True
        if qurl.isLocalFile():
            return Path(qurl.toLocalFile()).name == NTP_HTML_FILE.name
        return False

    def load_ntp(self, view: BrowserView) -> None:
        """渲染内置新标签页（仅一个搜索框 + 搜索引擎切换）。

        替换占位符后写入用户数据目录，再以 file:// 加载，
        保证后退 / 刷新 / 打包后的路径都稳定。
        """
        try:
            html = NTP_HTML_FILE.read_text(encoding="utf-8")
        except OSError:
            html = NTP_FALLBACK_HTML
        engine = self.settings.value("search_engine", "Bing") or "Bing"
        theme_mode = self.settings.value("theme", "跟随系统") or "跟随系统"
        ntp_theme = "dark" if theme.resolve_dark(theme_mode) else "light"
        html = (
            html.replace("__VERSION__", APP_VERSION)
                .replace("__DEVELOPER__", APP_DEVELOPER)
                .replace("__ENGINE__", str(engine))
                .replace("__THEME__", ntp_theme)
        )

        rendered = DATA_DIR / NTP_HTML_FILE.name
        try:
            rendered.write_text(html, encoding="utf-8")
            ntp_url = QUrl.fromLocalFile(str(rendered))
            # 加时间戳查询参数，确保切换引擎后相同文件 URL 也会重新加载
            ntp_url.setQuery(
                f"t={int(datetime.datetime.now().timestamp() * 1000)}"
            )
            view.setUrl(ntp_url)
        except OSError:
            view.setHtml(html, NTP_BASE_URL)

    def refresh_all_ntp(self) -> None:
        """搜索引擎变化后，刷新所有仍停留在新标签页的标签。"""
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, BrowserView) and \
                    self.is_ntp_url(widget.url()):
                self.load_ntp(widget)

    def handle_ntp_action(self, view: BrowserView, url: QUrl) -> None:
        """拦截新标签页上的搜索提交与引擎切换。"""
        path = url.path()
        query = QUrlQuery(url)

        if path == "/remote":
            # 远程目录页内的文件/文件夹链接被包装成内部路由，
            # 因为 Chromium 不会把 ftp:// 链接当作普通导航交给拦截器。
            target = query.queryItemValue("u")
            if target and netprotocols.is_remote_url(target):
                self.handle_remote_protocol(view, QUrl(target))
            return

        if path == "/search":
            keyword = query.queryItemValue("q").strip()
            if keyword:
                resolved = self.resolve_input(keyword)
                if netprotocols.is_remote_url(resolved):
                    self.handle_remote_protocol(view, resolved)
                else:
                    view.setUrl(resolved)
        elif path == "/engine":
            engine = query.queryItemValue("name")
            if engine in SEARCH_ENGINES:
                self.settings.setValue("search_engine", engine)
                self.refresh_all_ntp()

    def on_fullscreen_requested(self, request) -> None:
        request.accept()
        if request.toggleOn():
            self.showFullScreen()
        else:
            self.showNormal()

    def on_window_close_requested(self, view: BrowserView) -> None:
        index = self.tabs.indexOf(view)
        if index >= 0:
            self.close_tab(index)

    def close_tab(self, index: int, record: bool = True) -> None:
        if not (0 <= index < self.tabs.count()):
            return
        widget = self.tabs.widget(index)

        # 仅记录用户主动关闭的单个标签；批量关闭不淹没“重开”栈
        if record and isinstance(widget, BrowserView):
            qurl = widget.url()
            if self.is_ntp_url(qurl):
                entry = ("ntp", widget.title() or "新标签页")
            else:
                entry = (qurl.toString(), widget.title() or qurl.toString())
            self.closed_tabs.append(entry)
            if len(self.closed_tabs) > 25:
                self.closed_tabs.pop(0)

        if self.tabs.count() <= 1:
            self.close()
            return
        self.tabs.removeTab(index)
        if widget is not None:
            widget.deleteLater()

    def close_current_tab(self) -> None:
        self.close_tab(self.tabs.currentIndex())

    def reopen_closed_tab(self) -> None:
        if not self.closed_tabs:
            return
        url, _title = self.closed_tabs.pop()
        if url == "ntp":
            self.create_tab()
        else:
            self.create_tab(url)

    def close_other_tabs(self, keep_index: int) -> None:
        for i in reversed(range(self.tabs.count())):
            if i != keep_index:
                self.close_tab(i, record=False)

    def close_tabs_to_the_right(self, index: int) -> None:
        for i in reversed(range(index + 1, self.tabs.count())):
            self.close_tab(i, record=False)

    def reload_tab(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if isinstance(widget, BrowserView):
            widget.reload()

    def copy_tab_url(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if not isinstance(widget, BrowserView):
            return
        qurl = widget.url()
        if self.is_ntp_url(qurl):
            return
        QApplication.clipboard().setText(qurl.toString())
        self.status.showMessage("标签页链接已复制", 2000)

    def show_tab_context_menu(self, pos) -> None:
        bar = self.tabs.tabBar()
        index = bar.tabAt(pos)
        if index < 0:
            return

        menu = QMenu(self)
        menu.addAction("新建标签页", lambda: self.create_tab())
        menu.addAction("重新加载", lambda: self.reload_tab(index))
        copy_action = menu.addAction(
            "复制标签页链接", lambda: self.copy_tab_url(index)
        )
        detach_action = menu.addAction(
            "在新窗口打开标签", lambda: self.detach_tab_to_new_window(index)
        )
        widget = self.tabs.widget(index)
        if isinstance(widget, BrowserView) and self.is_ntp_url(widget.url()):
            copy_action.setEnabled(False)

        menu.addSeparator()
        menu.addAction("关闭标签", lambda: self.close_tab(index))
        others_action = menu.addAction(
            "关闭其他标签", lambda: self.close_other_tabs(index)
        )
        right_action = menu.addAction(
            "关闭右侧标签", lambda: self.close_tabs_to_the_right(index)
        )
        if self.tabs.count() <= 1:
            others_action.setEnabled(False)
        if index >= self.tabs.count() - 1:
            right_action.setEnabled(False)

        menu.addSeparator()
        reopen_action = menu.addAction(
            "重新打开已关闭标签", self.reopen_closed_tab
        )
        reopen_action.setEnabled(bool(self.closed_tabs))

        menu.exec(bar.mapToGlobal(pos))

    # ------------------------- 多窗口 / 标签移出 ---------------------------

    def new_window(self, incognito: bool | None = None,
                   initial_url: str | None = None,
                   initial_urls: list[str] | None = None,
                   initial_active: int = 0) -> "MainWindow":
        if incognito is None:
            incognito = self.incognito
        win = MainWindow(
            incognito=incognito,
            initial_url=initial_url,
            initial_urls=initial_urls,
            initial_active=initial_active,
        )
        win.resize(self.size())
        win.show()
        win.raise_()
        return win

    def new_incognito_window(self) -> None:
        self.new_window(incognito=True)

    def detach_tab_to_new_window(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if not isinstance(widget, BrowserView):
            return
        qurl = widget.url()
        initial = "ntp" if self.is_ntp_url(qurl) else qurl.toString()
        self.new_window(initial_url=initial)
        self.close_tab(index, record=False)

    def current_view(self) -> BrowserView | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, BrowserView) else None

    def on_tab_changed(self, _index: int) -> None:
        view = self.current_view()
        if view is None:
            return
        url = view.url()
        self.url_bar.setText("" if self.is_ntp_url(url) else url.toString())
        self.url_bar.setCursorPosition(0)
        self.update_nav_actions()
        self.update_bookmark_star()
        self.update_security_indicator()
        self.setWindowTitle(
            f"{self.tabs.tabText(self.tabs.currentIndex())} - "
            f"{APP_NAME} {APP_VERSION}"
        )

    def on_title_changed(self, view: BrowserView, title: str) -> None:
        index = self.tabs.indexOf(view)
        if index >= 0:
            short = title if len(title) <= 24 else title[:23] + "…"
            self.tabs.setTabText(index, short or "新标签页")
            self.tabs.setTabToolTip(index, title)
        if view is self.current_view():
            shown = title or APP_NAME
            self.setWindowTitle(f"{shown} - {APP_NAME} {APP_VERSION}")

    def on_icon_changed(self, view: BrowserView, icon: QIcon) -> None:
        index = self.tabs.indexOf(view)
        if index >= 0 and not icon.isNull():
            self.tabs.setTabIcon(index, icon)

    def on_url_changed(self, view: BrowserView, qurl: QUrl) -> None:
        # 真实导航离开远程虚拟页后，刷新交还给 Chromium 原生 reload。
        if not netprotocols.is_remote_url(qurl):
            view.remote_reload_url = None
        if view is self.current_view() and not self.url_bar.hasFocus():
            text = "" if self.is_ntp_url(qurl) else qurl.toString()
            self.url_bar.setText(text)
            self.url_bar.setCursorPosition(0)
        self.update_nav_actions()
        self.update_bookmark_star()
        self.update_security_indicator()

    def on_load_started(self, view: BrowserView) -> None:
        try:
            view.page().cert_error_description = None
        except Exception:
            pass
        if view is self.current_view():
            self.progress.show()
            self.progress.setValue(0)
            self.reload_action.setIcon(
                self.style().standardIcon(
                    QStyle.StandardPixmap.SP_BrowserStop
                )
            )

    def on_load_progress(self, view: BrowserView, value: int) -> None:
        if view is self.current_view():
            self.progress.setValue(value)

    def on_load_finished(self, view: BrowserView, ok: bool) -> None:
        if view is self.current_view():
            self.progress.hide()
            self.reload_action.setIcon(
                self.style().standardIcon(
                    QStyle.StandardPixmap.SP_BrowserReload
                )
            )
        if ok:
            if not self.incognito:
                self.record_history(view)
            self.maybe_autofill(view)
        self.update_security_indicator()

    def update_nav_actions(self) -> None:
        view = self.current_view()
        if view is None:
            return
        history = view.history()
        self.back_action.setEnabled(history.canGoBack())
        self.forward_action.setEnabled(history.canGoForward())

    # ------------------------- 导航 ---------------------------------------

    def search_template(self) -> str:
        engine = self.settings.value("search_engine", "Bing")
        custom = self.settings.value("search_template_custom", "")
        if engine == "自定义" and custom:
            return custom
        return SEARCH_ENGINES.get(engine, SEARCH_ENGINES["Bing"])

    def resolve_input(self, text: str) -> QUrl:
        text = text.strip()
        if looks_like_url(text):
            if text.startswith((
                "http://", "https://", "file://", "about:",
                "ftp://", "ftps://", "sftp://",
            )):
                return QUrl(text)
            return QUrl("https://" + text)
        query = urllib.parse.quote_plus(text)
        return QUrl(self.search_template().format(q=query))

    def navigate_from_bar(self) -> None:
        text = self.url_bar.text().strip()
        if not text:
            return
        self.navigate_to(text)
        self.url_bar.clearFocus()

    def navigate_to(self, text: str) -> None:
        view = self.current_view()
        if view is None:
            view = self.create_tab()
        qurl = self.resolve_input(text)
        # Chromium 已移除 FTP，直接 setUrl(ftp://...) 会得到空白页且不触发
        # 导航拦截；在进入 WebEngine 前改由 Python 协议层处理。
        if netprotocols.is_remote_url(qurl):
            self.handle_remote_protocol(view, qurl)
            return
        view.setUrl(qurl)

    def focus_address_bar(self) -> None:
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def go_home(self) -> None:
        view = self.current_view()
        if view:
            self.load_ntp(view)

    def reload_or_stop(self) -> None:
        view = self.current_view()
        if view is None:
            return
        # 注意：不能调用 view.isLoading()——当前 PySide6 的
        # QWebEngineView 不提供该方法，会让所有刷新入口直接抛异常。
        if getattr(view, "_loading", False):
            try:
                view.stop()
            except Exception:
                pass
            return
        remote_url = getattr(view, "remote_reload_url", None)
        if remote_url and netprotocols.is_remote_url(remote_url):
            # 远程目录是 setHtml 渲染的虚拟页，原生 reload 会去加载
            # Chromium 不支持的 ftp:// URL 而变空白；改为重新请求目录。
            self.handle_remote_protocol(view, QUrl(remote_url))
        else:
            view.reload()

    def _view_action(self, action: str) -> None:
        view = self.current_view()
        if view is None:
            return
        if action == "back":
            view.back()
        elif action == "forward":
            view.forward()

    def zoom_in(self) -> None:
        self._set_zoom(0.1)

    def zoom_out(self) -> None:
        self._set_zoom(-0.1)

    def zoom_reset(self) -> None:
        view = self.current_view()
        if view:
            view.setZoomFactor(1.0)

    def _set_zoom(self, delta: float) -> None:
        view = self.current_view()
        if view:
            factor = min(5.0, max(0.25, view.zoomFactor() + delta))
            view.setZoomFactor(factor)

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    # ------------------------- 书签 ---------------------------------------

    def is_bookmarked(self, url: str) -> bool:
        if not url:
            return False
        # URL 会在地图快速拖动时高频变化，优先查内存集合避免同步 SQLite。
        if getattr(self, "_bookmark_cache_ready", False):
            return url in self._bookmark_urls
        with get_db() as conn:
            row = conn.execute(
                "SELECT 1 FROM bookmarks WHERE url = ?", (url,)
            ).fetchone()
        return row is not None

    def toggle_bookmark(self) -> None:
        view = self.current_view()
        if view is None:
            return
        qurl = view.url()
        url = qurl.toString()
        if not url or url.startswith("about:") or self.is_ntp_url(qurl):
            return
        title = view.title() or url

        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM bookmarks WHERE url = ?", (url,)
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM bookmarks WHERE url = ?", (url,))
                self.status.showMessage("已移除书签", 3000)
            else:
                conn.execute(
                    "INSERT INTO bookmarks(title, url, created_at) "
                    "VALUES (?, ?, ?)",
                    (title, url, now_str()),
                )
                self.status.showMessage(f"已添加书签：{title}", 3000)

        self.refresh_bookmarks()
        self.refresh_completer()
        self.update_bookmark_star()

    def update_bookmark_star(self) -> None:
        view = self.current_view()
        if view is None or self.is_ntp_url(view.url()):
            self.star_btn.setEnabled(False)
            self.star_btn.setText("☆")
            self.star_btn.setStyleSheet("")
            self.star_btn.setToolTip("新标签页无需收藏")
            return
        self.star_btn.setEnabled(True)
        url = view.url().toString()
        if self.is_bookmarked(url):
            self.star_btn.setText("★")
            self.star_btn.setStyleSheet("color: #f5a623; font-size: 16px;")
            self.star_btn.setToolTip("已添加书签 (Ctrl+D)，点击移除")
        else:
            self.star_btn.setText("☆")
            self.star_btn.setStyleSheet("")
            self.star_btn.setToolTip("添加到书签 (Ctrl+D)")

    @staticmethod
    def _short_label(text: str, limit: int = 18) -> str:
        text = text or ""
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _bookmark_rows(self):
        with get_db() as conn:
            folders = conn.execute(
                "SELECT id, name, parent_id FROM bookmark_folders ORDER BY name"
            ).fetchall()
            marks = conn.execute(
                "SELECT id, title, url, parent_id FROM bookmarks ORDER BY id"
            ).fetchall()
        return folders, marks

    def _make_url_action(self, title: str, url: str,
                         shorten: bool = False) -> QAction:
        label = self._short_label(title or url) if shorten else (title or url)
        action = QAction(label, self)
        action.setToolTip(f"{title or url}\n{url}")
        action.triggered.connect(
            lambda checked=False, u=url: self.navigate_to(u)
        )
        return action

    def _fill_bookmark_menu(self, menu: QMenu, parent_id,
                           folders, marks) -> None:
        for folder in folders:
            if folder["parent_id"] == parent_id:
                sub = menu.addMenu("📁 " + folder["name"])
                self._fill_bookmark_menu(
                    sub, folder["id"], folders, marks
                )
        for mark in marks:
            if mark["parent_id"] == parent_id:
                menu.addAction(
                    self._make_url_action(mark["title"], mark["url"])
                )

    def _fill_bookmark_entries(self, menu: QMenu, folders, marks) -> None:
        """向书签菜单递归填充文件夹与书签；空库时显示禁用提示。"""
        if not folders and not marks:
            empty = QAction("（暂无书签，按 Ctrl+D 添加）", self)
            empty.setEnabled(False)
            menu.addAction(empty)
            return
        self._fill_bookmark_menu(menu, None, folders, marks)

    def refresh_bookmarks(self) -> None:
        folders, marks = self._bookmark_rows()

        # 同步书签 URL 内存缓存，供地址栏星标高频判断使用。
        try:
            self._bookmark_urls = {
                str(row["url"]) for row in marks if row["url"]
            }
        except Exception:
            self._bookmark_urls = set()
        self._bookmark_cache_ready = True

        # 顶部“书签”菜单：固定操作 + 动态条目
        self.m_bookmarks.clear()
        # 仅显示快捷键提示；真实快捷键由持久窗口动作处理（见 _setup_shortcuts）
        self._add_action(
            self.m_bookmarks, "添加本页到书签\tCtrl+D",
            self.toggle_bookmark, window_shortcut=False,
        )
        self._add_action(
            self.m_bookmarks, "书签管理器…\tCtrl+Shift+O",
            self.show_bookmark_manager, window_shortcut=False,
        )
        self.m_bookmarks.addSeparator()
        self._fill_bookmark_entries(self.m_bookmarks, folders, marks)

        # 工具栏书签按钮的弹出菜单。这里不重复绑定 Ctrl+D，
        # 避免同一快捷键挂在两个 QAction 上产生歧义。
        popup = getattr(self, "bookmarks_menu", None)
        if popup is not None:
            popup.clear()
            self._fill_bookmark_entries(popup, folders, marks)
            popup.addSeparator()
            manager_action = popup.addAction("书签管理器…")
            manager_action.triggered.connect(self.show_bookmark_manager)

    def popup_bookmarks_menu(self) -> None:
        """在工具栏书签按钮下方弹出书签菜单（Ctrl+Shift+B）。"""
        btn = getattr(self, "bookmarks_btn", None)
        menu = getattr(self, "bookmarks_menu", None)
        if btn is None or menu is None:
            return
        menu.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _folder_descendants(self, folders, root_id: int) -> set:
        result = {root_id}
        changed = True
        while changed:
            changed = False
            for f in folders:
                if f["parent_id"] in result and f["id"] not in result:
                    result.add(f["id"])
                    changed = True
        return result

    def _folder_options(self, folders, exclude_id=None):
        excluded: set = set()
        if exclude_id is not None:
            excluded = self._folder_descendants(folders, exclude_id)
        options = [(0, "书签栏（根目录）", None)]

        def walk(parent_id, depth):
            for f in folders:
                if f["parent_id"] == parent_id and f["id"] not in excluded:
                    options.append((depth, f["name"], f["id"]))
                    walk(f["id"], depth + 1)

        walk(None, 1)
        return options

    def _bookmark_edit_dialog(self, parent, *, is_folder: bool,
                              title: str = "", url: str = "",
                              folders=None, selected_parent=None,
                              exclude_folder_id=None):
        folders = folders or []
        dlg = QDialog(parent)
        dlg.setWindowTitle("编辑文件夹" if is_folder else "编辑书签")
        dlg.setMinimumWidth(440)
        form = QFormLayout(dlg)

        name_edit = QLineEdit(title)
        form.addRow("名称：", name_edit)

        url_edit = None
        if not is_folder:
            url_edit = QLineEdit(url)
            url_edit.setPlaceholderText("https://…")
            form.addRow("网址：", url_edit)

        parent_combo = QComboBox()
        options = self._folder_options(folders, exclude_folder_id)
        selected_index = 0
        for i, (depth, name, fid) in enumerate(options):
            parent_combo.addItem("　" * depth + ("📁 " if fid else "") + name, fid)
            if fid == selected_parent:
                selected_index = i
        parent_combo.setCurrentIndex(selected_index)
        form.addRow("所在文件夹：", parent_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName(
            "primaryButton"
        )
        form.addRow(buttons)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None

        name = name_edit.text().strip()
        if not name:
            QMessageBox.warning(dlg, "提示", "名称不能为空。")
            return None
        result = {
            "name": name,
            "parent_id": parent_combo.currentData(),
        }
        if not is_folder:
            link = (url_edit.text().strip() if url_edit else "")
            if not link:
                QMessageBox.warning(dlg, "提示", "网址不能为空。")
                return None
            if not link.startswith(("http://", "https://", "file://")):
                link = "https://" + link
            result["url"] = link
        return result

    def show_bookmark_manager(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("书签管理器")
        dialog.resize(780, 500)
        layout = QVBoxLayout(dialog)

        hint = QLabel("双击书签可打开；文件夹可嵌套，删除文件夹会把其中内容上移一级。")
        hint.setObjectName("secondaryLabel")
        layout.addWidget(hint)

        tree = QTreeWidget()
        tree.setHeaderLabels(["名称", "网址"])
        tree.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tree.header().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(tree)

        def current_node():
            item = tree.currentItem()
            if item is None:
                return None, None, None
            kind, node_id = item.data(0, Qt.ItemDataRole.UserRole)
            return kind, node_id, item

        def reload_tree(select_kind=None, select_id=None):
            tree.clear()
            folders, marks = self._bookmark_rows()
            folder_items: dict[int, QTreeWidgetItem] = {}

            def make_folder(fid, visiting=None):
                if fid in folder_items:
                    return folder_items[fid]
                visiting = visiting or set()
                if fid in visiting:
                    return None
                visiting.add(fid)
                f = next((x for x in folders if x["id"] == fid), None)
                if f is None:
                    return None
                item = QTreeWidgetItem(["📁 " + f["name"], ""])
                font = item.font(0)
                font.setBold(True)
                item.setFont(0, font)
                item.setData(0, Qt.ItemDataRole.UserRole, ("folder", fid))
                parent_item = None
                if f["parent_id"]:
                    parent_item = make_folder(f["parent_id"], visiting)
                if parent_item is not None:
                    parent_item.addChild(item)
                else:
                    tree.addTopLevelItem(item)
                folder_items[fid] = item
                return item

            for f in folders:
                make_folder(f["id"])

            mark_parent: dict[int, int | None] = {}
            for m in marks:
                mark_parent[m["id"]] = m["parent_id"]
                item = QTreeWidgetItem(
                    [m["title"] or m["url"], m["url"]]
                )
                item.setData(0, Qt.ItemDataRole.UserRole, ("mark", m["id"]))
                parent_item = folder_items.get(m["parent_id"]) \
                    if m["parent_id"] else None
                if parent_item is not None:
                    parent_item.addChild(item)
                else:
                    tree.addTopLevelItem(item)

            tree.expandAll()

            if select_id is not None:
                iterator = tree.findItems(
                    "", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive
                )
                for it in iterator:
                    data = it.data(0, Qt.ItemDataRole.UserRole)
                    if data and data[0] == select_kind and data[1] == select_id:
                        tree.setCurrentItem(it)
                        break
            return folders, marks, mark_parent

        folders, marks, mark_parent = reload_tree()

        def default_parent():
            kind, node_id, _item = current_node()
            if kind == "folder":
                return node_id
            if kind == "mark":
                return mark_parent.get(node_id)
            return None

        def open_selected():
            kind, _id, item = current_node()
            if kind == "mark" and item is not None:
                self.navigate_to(item.text(1))
                dialog.accept()

        def add_folder():
            nonlocal folders, marks, mark_parent
            data = self._bookmark_edit_dialog(
                dialog, is_folder=True, title="新建文件夹",
                folders=folders, selected_parent=default_parent(),
            )
            if not data:
                return
            with get_db() as conn:
                cur = conn.execute(
                    "INSERT INTO bookmark_folders(name, parent_id, created_at)"
                    " VALUES (?, ?, ?)",
                    (data["name"], data["parent_id"], now_str()),
                )
                new_id = cur.lastrowid
            self.refresh_bookmarks()
            folders, marks, mark_parent = reload_tree("folder", new_id)

        def add_bookmark():
            nonlocal folders, marks, mark_parent
            data = self._bookmark_edit_dialog(
                dialog, is_folder=False, title="", url="",
                folders=folders, selected_parent=default_parent(),
            )
            if not data:
                return
            with get_db() as conn:
                cur = conn.execute(
                    "INSERT INTO bookmarks(title, url, parent_id, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (data["name"], data["url"], data["parent_id"], now_str()),
                )
                new_id = cur.lastrowid
            self.refresh_bookmarks()
            self.refresh_completer()
            folders, marks, mark_parent = reload_tree("mark", new_id)

        def edit_selected():
            nonlocal folders, marks, mark_parent
            kind, node_id, _item = current_node()
            if kind is None:
                return
            if kind == "folder":
                f = next((x for x in folders if x["id"] == node_id), None)
                if not f:
                    return
                data = self._bookmark_edit_dialog(
                    dialog, is_folder=True, title=f["name"],
                    folders=folders, selected_parent=f["parent_id"],
                    exclude_folder_id=node_id,
                )
                if not data:
                    return
                with get_db() as conn:
                    conn.execute(
                        "UPDATE bookmark_folders SET name=?, parent_id=?"
                        " WHERE id=?",
                        (data["name"], data["parent_id"], node_id),
                    )
                self.refresh_bookmarks()
                folders, marks, mark_parent = reload_tree("folder", node_id)
            else:
                m = next((x for x in marks if x["id"] == node_id), None)
                if not m:
                    return
                data = self._bookmark_edit_dialog(
                    dialog, is_folder=False, title=m["title"], url=m["url"],
                    folders=folders, selected_parent=m["parent_id"],
                )
                if not data:
                    return
                with get_db() as conn:
                    conn.execute(
                        "UPDATE bookmarks SET title=?, url=?, parent_id=?"
                        " WHERE id=?",
                        (data["name"], data["url"], data["parent_id"], node_id),
                    )
                self.refresh_bookmarks()
                self.refresh_completer()
                self.update_bookmark_star()
                folders, marks, mark_parent = reload_tree("mark", node_id)

        def delete_selected():
            nonlocal folders, marks, mark_parent
            kind, node_id, _item = current_node()
            if kind is None:
                return
            if kind == "mark":
                if QMessageBox.question(dialog, "删除书签", "删除该书签？") \
                        != QMessageBox.StandardButton.Yes:
                    return
                with get_db() as conn:
                    conn.execute("DELETE FROM bookmarks WHERE id=?",
                                 (node_id,))
            else:
                if QMessageBox.question(
                    dialog, "删除文件夹",
                    "删除该文件夹？其中的书签和子文件夹会移动到上一级，"
                    "不会被删除。",
                ) != QMessageBox.StandardButton.Yes:
                    return
                f = next((x for x in folders if x["id"] == node_id), None)
                move_to = f["parent_id"] if f else None
                with get_db() as conn:
                    conn.execute(
                        "UPDATE bookmarks SET parent_id=? WHERE parent_id=?",
                        (move_to, node_id),
                    )
                    conn.execute(
                        "UPDATE bookmark_folders SET parent_id=?"
                        " WHERE parent_id=?",
                        (move_to, node_id),
                    )
                    conn.execute(
                        "DELETE FROM bookmark_folders WHERE id=?", (node_id,)
                    )
            self.refresh_bookmarks()
            self.refresh_completer()
            self.update_bookmark_star()
            folders, marks, mark_parent = reload_tree()

        tree.itemDoubleClicked.connect(lambda *_: open_selected())

        btn_row = QHBoxLayout()
        add_f_btn = QPushButton("新建文件夹")
        add_b_btn = QPushButton("添加书签")
        edit_btn = QPushButton("编辑")
        del_btn = QPushButton("删除")
        open_btn = QPushButton("打开")
        close_btn = QPushButton("关闭")
        for b in (add_f_btn, add_b_btn, edit_btn, del_btn):
            btn_row.addWidget(b)
        btn_row.addStretch()
        btn_row.addWidget(open_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        add_f_btn.clicked.connect(add_folder)
        add_b_btn.clicked.connect(add_bookmark)
        edit_btn.clicked.connect(edit_selected)
        del_btn.clicked.connect(delete_selected)
        open_btn.clicked.connect(open_selected)
        close_btn.clicked.connect(dialog.accept)

        dialog.exec()

    # ------------------------- 历史 ---------------------------------------

    def record_history(self, view: BrowserView) -> None:
        qurl = view.url()
        url = qurl.toString()
        if self.is_ntp_url(qurl):
            return
        if qurl.scheme() not in ("http", "https", "file") or not url:
            return
        title = view.title() or url
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO history(url, title, visit_count, last_visit)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    visit_count = visit_count + 1,
                    last_visit = excluded.last_visit
                """,
                (url, title, now_str()),
            )
        self.refresh_completer()

    def show_history(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("历史记录")
        dialog.resize(860, 540)
        layout = QVBoxLayout(dialog)

        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("搜索："))
        search_edit = QLineEdit()
        search_edit.setPlaceholderText("按标题或网址筛选…")
        search_edit.setClearButtonEnabled(True)
        search_row.addWidget(search_edit, 1)
        layout.addLayout(search_row)

        table = QTableWidget(0, 4)
        table.setHorizontalHeaderLabels(["标题", "网址", "访问次数", "最后访问"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(table)

        page_size = 200
        state = {"page": 0, "total": 0, "keyword": ""}
        page_label = QLabel("")

        def load_rows():
            keyword = state["keyword"]
            like = f"%{keyword}%"
            where = ""
            params: list = []
            if keyword:
                where = "WHERE title LIKE ? OR url LIKE ?"
                params = [like, like]

            with get_db() as conn:
                state["total"] = conn.execute(
                    f"SELECT COUNT(*) AS c FROM history {where}", params
                ).fetchone()["c"]
                rows = conn.execute(
                    f"SELECT id, url, title, visit_count, last_visit "
                    f"FROM history {where} "
                    f"ORDER BY last_visit DESC LIMIT ? OFFSET ?",
                    params + [page_size, state["page"] * page_size],
                ).fetchall()

            table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                title_item = QTableWidgetItem(row["title"] or "")
                title_item.setData(Qt.ItemDataRole.UserRole, row["id"])
                table.setItem(r, 0, title_item)
                table.setItem(r, 1, QTableWidgetItem(row["url"]))
                count_item = QTableWidgetItem(str(row["visit_count"]))
                count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(r, 2, count_item)
                table.setItem(r, 3, QTableWidgetItem(row["last_visit"]))

            total_pages = max(
                1, (state["total"] + page_size - 1) // page_size
            )
            page_label.setText(
                f"共 {state['total']} 条 · 第 {state['page'] + 1}/"
                f"{total_pages} 页"
            )
            prev_btn.setEnabled(state["page"] > 0)
            next_btn.setEnabled(state["page"] < total_pages - 1)

        def on_search_changed(_text):
            state["page"] = 0
            # 简单防抖，避免每个字符都查库
            QTimer.singleShot(250, dialog, lambda: (
                state.update(keyword=search_edit.text().strip()),
                load_rows(),
            ))

        search_edit.textChanged.connect(on_search_changed)

        def open_selected():
            row = table.currentRow()
            if row >= 0:
                self.navigate_to(table.item(row, 1).text())
                dialog.accept()

        def delete_selected():
            row = table.currentRow()
            if row < 0:
                return
            hist_id = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            with get_db() as conn:
                conn.execute("DELETE FROM history WHERE id=?", (hist_id,))
            load_rows()
            self.refresh_completer()

        def clear_all():
            if QMessageBox.question(
                dialog, "清除历史", "确定清空全部历史记录吗？"
            ) == QMessageBox.StandardButton.Yes:
                with get_db() as conn:
                    conn.execute("DELETE FROM history")
                state["page"] = 0
                load_rows()
                self.refresh_completer()

        def prev_page():
            if state["page"] > 0:
                state["page"] -= 1
                load_rows()

        def next_page():
            state["page"] += 1
            load_rows()

        table.cellDoubleClicked.connect(lambda *_: open_selected())
        delete_shortcut = QAction(dialog)
        delete_shortcut.setShortcut(QKeySequence("Delete"))
        delete_shortcut.triggered.connect(delete_selected)
        dialog.addAction(delete_shortcut)

        nav_row = QHBoxLayout()
        prev_btn = QPushButton("上一页")
        next_btn = QPushButton("下一页")
        prev_btn.clicked.connect(prev_page)
        next_btn.clicked.connect(next_page)
        nav_row.addWidget(prev_btn)
        nav_row.addWidget(page_label)
        nav_row.addWidget(next_btn)
        layout.addLayout(nav_row)

        btn_row = QHBoxLayout()
        clear_btn = QPushButton("清空全部")
        del_btn = QPushButton("删除选中")
        open_btn = QPushButton("打开")
        close_btn = QPushButton("关闭")
        clear_btn.clicked.connect(clear_all)
        del_btn.clicked.connect(delete_selected)
        open_btn.clicked.connect(open_selected)
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(clear_btn)
        btn_row.addWidget(del_btn)
        btn_row.addStretch()
        btn_row.addWidget(open_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        load_rows()
        dialog.exec()

    def clear_browsing_data(self) -> None:
        answer = QMessageBox.question(
            self,
            "清除浏览数据",
            "将清除 Cookie、缓存以及全部历史记录，且不可恢复。是否继续？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.profile.cookieStore().deleteAllCookies()
        self.profile.clearHttpCache()
        with get_db() as conn:
            conn.execute("DELETE FROM history")
        self.refresh_completer()
        QMessageBox.information(self, "清除完成", "浏览数据已清除。")

    # --------------------- 密码保管 / 自动填充（基础版） -------------------

    def maybe_autofill(self, view: BrowserView) -> None:
        # 无痕模式不读取本地已保存的个人凭据（BUG-003）
        if self.incognito:
            return
        qurl = view.url()
        host = qurl.host()
        if not host or qurl.scheme() not in ("http", "https"):
            return
        try:
            with get_db() as conn:
                row = conn.execute(
                    "SELECT username, secret FROM passwords WHERE host=?"
                    " ORDER BY id DESC LIMIT 1",
                    (host,),
                ).fetchone()
        except sqlite3.Error:
            return
        if not row:
            return
        password = privacy.decrypt_secret(row["secret"])
        js = privacy.fill_credentials_js(row["username"] or "", password)
        QTimer.singleShot(400, lambda: view.page().runJavaScript(js))

    def on_password_captured(self, _view, host: str,
                             username: str, password: str) -> None:
        if self.incognito or not host or not password:
            return
        username = username or ""
        dedupe_key = (host, username, password)
        if dedupe_key in self._pw_prompted:
            return
        self._pw_prompted.add(dedupe_key)

        with get_db() as conn:
            existing = conn.execute(
                "SELECT id, secret FROM passwords"
                " WHERE host=? AND username=?",
                (host, username),
            ).fetchone()

        if existing:
            if privacy.decrypt_secret(existing["secret"]) == password:
                return
            answer = QMessageBox.question(
                self, "更新密码",
                f"是否更新 {host} 上 {username or '该账号'} 已保存的密码？",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            with get_db() as conn:
                conn.execute(
                    "UPDATE passwords SET secret=?, created_at=? WHERE id=?",
                    (privacy.encrypt_secret(password), now_str(),
                     existing["id"]),
                )
            self.status.showMessage("密码已更新（DPAPI 加密）", 3000)
            return

        answer = QMessageBox.question(
            self, "保存密码",
            f"是否保存 {host} 上 {username or '该账号'} 的密码？\n\n"
            "密码使用 Windows DPAPI 加密，仅当前 Windows 用户可解密。",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        with get_db() as conn:
            conn.execute(
                "INSERT INTO passwords(host, username, secret, created_at)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(host, username) DO UPDATE SET"
                " secret=excluded.secret, created_at=excluded.created_at",
                (host, username, privacy.encrypt_secret(password), now_str()),
            )
        self.status.showMessage("密码已保存（DPAPI 加密）", 3000)

    def show_password_manager(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("已保存的密码")
        dialog.resize(640, 440)
        layout = QVBoxLayout(dialog)

        tip = QLabel(
            "密码通过 Windows DPAPI 加密存储，界面不显示明文；"
            "可删除不需要的条目。这是基础密码保管功能，并非专业密码管理器。"
        )
        tip.setWordWrap(True)
        tip.setObjectName("secondaryLabel")
        layout.addWidget(tip)

        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["网站", "用户名", "保存时间"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        layout.addWidget(table)

        def reload_rows():
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT id, host, username, created_at FROM passwords"
                    " ORDER BY id DESC"
                ).fetchall()
            table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                host_item = QTableWidgetItem(row["host"])
                host_item.setData(Qt.ItemDataRole.UserRole, row["id"])
                table.setItem(r, 0, host_item)
                table.setItem(r, 1, QTableWidgetItem(row["username"] or ""))
                table.setItem(r, 2, QTableWidgetItem(row["created_at"]))

        def delete_selected():
            row = table.currentRow()
            if row < 0:
                return
            pw_id = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if QMessageBox.question(dialog, "删除密码", "删除该条密码记录？") \
                    == QMessageBox.StandardButton.Yes:
                with get_db() as conn:
                    conn.execute("DELETE FROM passwords WHERE id=?", (pw_id,))
                reload_rows()

        reload_rows()

        btn_row = QHBoxLayout()
        del_btn = QPushButton("删除选中")
        close_btn = QPushButton("关闭")
        del_btn.clicked.connect(delete_selected)
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(del_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
        dialog.exec()

    def refresh_completer(self) -> None:
        urls: list[str] = []
        seen: set[str] = set()
        with get_db() as conn:
            for row in conn.execute(
                "SELECT url FROM bookmarks ORDER BY id DESC LIMIT 200"
            ):
                if row["url"] not in seen:
                    seen.add(row["url"])
                    urls.append(row["url"])
            for row in conn.execute(
                "SELECT url FROM history ORDER BY last_visit DESC LIMIT 500"
            ):
                if row["url"] not in seen:
                    seen.add(row["url"])
                    urls.append(row["url"])
        model = self.completer.model()
        if hasattr(model, "setStringList"):
            model.setStringList(urls)

    # ------------------------- 页内查找 -----------------------------------

    def show_find_bar(self) -> None:
        self.find_bar.show()
        self.find_input.setFocus()
        self.find_input.selectAll()

    def hide_find_bar(self) -> None:
        self.find_bar.hide()
        view = self.current_view()
        if view:
            view.page().findText("")
        self.setFocus()

    def find_text(self, text: str) -> None:
        view = self.current_view()
        if view:
            view.page().findText(text)

    def find_next(self) -> None:
        view = self.current_view()
        if view and self.find_input.text():
            view.page().findText(self.find_input.text())

    def find_previous(self) -> None:
        view = self.current_view()
        if view and self.find_input.text():
            view.page().findText(
                self.find_input.text(),
                QWebEnginePage.FindFlag.FindBackward,
            )

    # ------------------------- 下载 ---------------------------------------

    # ------------------------- 下载 ---------------------------------------

    def _download_insert(self, url: str, filename: str, path: str) -> int:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO downloads(url, filename, path, total, received,"
                " state, created_at) VALUES (?, ?, ?, 0, 0, 'progressing', ?)",
                (url, filename, path, now_str()),
            )
            return cur.lastrowid

    def _download_finish(self, download_id: int, state: str,
                         received: int, total: int) -> None:
        if download_id is None:
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE downloads SET state=?, received=?, total=? WHERE id=?",
                (state, received, total, download_id),
            )

    def handle_download(self, download) -> None:
        if QWebEngineDownloadRequest is not None and not isinstance(
            download, QWebEngineDownloadRequest
        ):
            return

        download_dir = Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DownloadLocation
            )
        )
        suggested = download.downloadFileName() or "download"
        target = unique_file_path(download_dir, suggested)

        download.setDownloadDirectory(str(target.parent))
        download.setDownloadFileName(target.name)
        download.accept()

        url = ""
        try:
            url = download.url().toString()
        except Exception:
            pass
        # 无痕下载不写入持久下载历史（BUG-010）
        download_id = (
            None if self.incognito
            else self._download_insert(url, target.name, str(target))
        )

        self.show_download_window()
        self._add_download_row(download, target, download_id)

    def _file_buttons(self, layout, target: Path):
        open_btn = QPushButton("打开文件")
        folder_btn = QPushButton("所在文件夹")
        open_btn.setEnabled(target.exists())
        folder_btn.setEnabled(target.parent.exists())
        open_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        )
        folder_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(target.parent))
            )
        )
        layout.addWidget(open_btn)
        layout.addWidget(folder_btn)
        return open_btn, folder_btn

    def _add_download_row(self, download, target: Path,
                         download_id: int | None = None) -> None:
        item = QListWidgetItem()
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(8, 6, 8, 6)

        top = QHBoxLayout()
        name_label = QLabel(target.name)
        name_label.setToolTip(str(target))
        status_label = QLabel("准备下载…")
        status_label.setObjectName("secondaryLabel")
        top.addWidget(name_label, 1)
        top.addWidget(status_label)
        layout.addLayout(top)

        progress = QProgressBar()
        progress.setRange(0, 100)
        layout.addWidget(progress)

        btn_row = QHBoxLayout()
        pause_btn = QPushButton("暂停")
        cancel_btn = QPushButton("取消")
        retry_btn = QPushButton("重试")
        retry_btn.setVisible(False)
        btn_row.addStretch()
        btn_row.addWidget(pause_btn)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(retry_btn)
        open_btn, folder_btn = self._file_buttons(btn_row, target)
        open_btn.setEnabled(False)
        folder_btn.setEnabled(True)
        layout.addLayout(btn_row)

        item.setSizeHint(row.sizeHint())
        self.download_list.insertItem(0, item)
        self.download_list.setItemWidget(item, row)

        paused = {"value": False}
        finished = {"value": False}
        speed_state = {
            "last_bytes": 0, "last_time": time.monotonic(), "ema": 0.0,
        }

        def current_speed(received: int) -> float:
            now = time.monotonic()
            dt = now - speed_state["last_time"]
            if dt >= 0.4:
                instant = max(
                    0.0,
                    (received - speed_state["last_bytes"]) / dt,
                )
                ema = speed_state["ema"]
                speed_state["ema"] = (
                    instant if ema <= 0 else ema * 0.6 + instant * 0.4
                )
                speed_state["last_bytes"] = received
                speed_state["last_time"] = now
            return speed_state["ema"]

        def render_progress() -> None:
            if paused["value"] or finished["value"]:
                return
            total = download.totalBytes()
            received = download.receivedBytes()
            speed = current_speed(received)
            if total and total > 0:
                progress.setRange(0, 100)
                progress.setValue(int(received * 100 / total))
                eta = (total - received) / speed if speed > 1024 else None
                status_label.setText(
                    f"{format_bytes(received)} / {format_bytes(total)}"
                    f" · {format_rate(speed)}"
                    + (f" · {format_eta(eta)}" if eta else "")
                )
            else:
                progress.setRange(0, 0)
                status_label.setText(
                    f"{format_bytes(received)} · {format_rate(speed)}"
                )

        # 即使内核没有持续发 bytesChanged，也定时刷新速度/剩余时间。
        poll_timer = QTimer(self.download_window)
        poll_timer.setInterval(500)
        poll_timer.timeout.connect(render_progress)
        poll_timer.start()

        def update_progress():
            render_progress()

        def set_finished_ui(ok: bool, text: str, state: str):
            finished["value"] = True
            poll_timer.stop()
            progress.setRange(0, 100)
            if ok:
                progress.setValue(100)
                open_btn.setEnabled(True)
            status_label.setText(text)
            pause_btn.setVisible(False)
            cancel_btn.setVisible(False)
            retry_btn.setVisible(not ok)
            try:
                self._download_finish(
                    download_id, state,
                    download.receivedBytes(), download.totalBytes(),
                )
            except Exception:
                pass

        def on_state_changed(state):
            if QWebEngineDownloadRequest is None:
                return
            D = QWebEngineDownloadRequest.DownloadState
            if state == D.DownloadCompleted:
                set_finished_ui(True, "下载完成", "completed")
            elif state == D.DownloadCancelled:
                set_finished_ui(False, "已取消", "cancelled")
            elif state == D.DownloadInterrupted:
                set_finished_ui(False, "下载失败，可重试", "interrupted")

        def toggle_pause():
            try:
                if paused["value"]:
                    download.resume()
                    paused["value"] = False
                    pause_btn.setText("暂停")
                else:
                    download.pause()
                    paused["value"] = True
                    pause_btn.setText("继续")
                    status_label.setText("已暂停")
            except Exception:
                pass

        def cancel_download():
            try:
                download.cancel()
            except Exception:
                set_finished_ui(False, "已取消", "cancelled")

        def retry_download():
            url = ""
            try:
                url = download.url().toString()
            except Exception:
                pass
            if url:
                self.navigate_to(url)

        download.receivedBytesChanged.connect(update_progress)
        download.totalBytesChanged.connect(update_progress)
        download.stateChanged.connect(on_state_changed)
        # 兼容旧版本：isFinishedChanged 兜底
        try:
            download.isFinishedChanged.connect(
                lambda: on_state_changed(download.state())
                if not finished["value"] else None
            )
        except Exception:
            pass

        pause_btn.clicked.connect(toggle_pause)
        cancel_btn.clicked.connect(cancel_download)
        retry_btn.clicked.connect(retry_download)

    def load_download_history(self) -> None:
        """启动时把最近的下载记录（文件仍存在）展示在面板中。"""
        try:
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT filename, path, state FROM downloads "
                    "ORDER BY id DESC LIMIT 30"
                ).fetchall()
        except sqlite3.Error:
            return

        for row in reversed(rows):
            target = Path(row["path"]) if row["path"] else None
            item = QListWidgetItem()
            widget = QWidget()
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(8, 6, 8, 6)
            status = {
                "completed": "已完成（历史记录）",
                "cancelled": "已取消",
                "interrupted": "失败",
            }.get(row["state"], row["state"] or "")
            label = QLabel(f"{row['filename']}　<span style='color:#888'>"
                           f"{status}</span>")
            label.setTextFormat(Qt.TextFormat.RichText)
            layout.addWidget(label)
            btn_row = QHBoxLayout()
            btn_row.addStretch()
            if target is not None:
                self._file_buttons(btn_row, target)
            layout.addLayout(btn_row)
            item.setSizeHint(widget.sizeHint())
            self.download_list.addItem(item)
            self.download_list.setItemWidget(item, widget)

    def toggle_download_panel(self) -> None:
        if self.download_window.isVisible():
            self.download_window.hide()
        else:
            self.show_download_window()

    # ------------------------- 安全标识 / 证书 ---------------------------

    def update_security_indicator(self) -> None:
        btn = getattr(self, "security_btn", None)
        if btn is None:
            return
        view = self.current_view()
        if view is None:
            btn.hide()
            return
        qurl = view.url()
        if self.is_ntp_url(qurl) or qurl.scheme() in (
            "about", "file", "data",
        ):
            btn.hide()
            return

        cert_error = None
        try:
            cert_error = view.page().cert_error_description
        except Exception:
            pass
        state = cert_mod.security_state(qurl, cert_error)
        if state["level"] == "neutral":
            btn.hide()
            return

        btn.show()
        btn.setText(state["icon"])
        btn.setProperty("level", state["level"])
        btn.setToolTip(state["text"] + "（点击查看详情）")
        try:
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        except Exception:
            pass

    def show_security_info(self) -> None:
        view = self.current_view()
        if view is None:
            return
        qurl = view.url()
        scheme = qurl.scheme().lower()

        if scheme in ("ftp", "ftps", "sftp"):
            text = {
                "ftp": "FTP 为明文协议，账号、密码与传输内容均未加密。",
                "ftps": "FTPS 使用 TLS 加密控制与数据通道。",
                "sftp": "SFTP 基于 SSH 加密传输。",
            }.get(scheme, "")
            QMessageBox.information(
                self, "连接安全", f"{qurl.host()}\n\n{text}"
            )
            return

        if scheme != "https":
            QMessageBox.warning(
                self, "连接不安全",
                f"{qurl.host()} 使用明文 HTTP，数据可能被窃听或篡改。",
            )
            return

        host = qurl.host()
        port = qurl.port(443)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            info = cert_mod.fetch_cert_info(host, port)
        finally:
            QApplication.restoreOverrideCursor()

        dialog = QDialog(self)
        dialog.setWindowTitle(f"证书信息 - {host}")
        dialog.resize(580, 440)
        layout = QVBoxLayout(dialog)
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setHtml(cert_mod.cert_html(info, host))
        layout.addWidget(text_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    # --------------------- FTP / FTPS / SFTP ------------------------------

    def _remote_theme(self) -> str:
        mode = self.settings.value("theme", "跟随系统") or "跟随系统"
        return "dark" if theme.resolve_dark(mode) else "light"

    def _remote_route_url(self, remote_url: str) -> str:
        """把真实 ftp/sftp URL 包装成可被 WebEngine 拦截的内部 https 路由。"""
        routed = QUrl(NTP_BASE_URL)
        routed.setPath("/remote")
        query = QUrlQuery()
        query.addQueryItem("u", remote_url)
        routed.setQuery(query)
        return routed.toString()

    def _remote_key(self, qurl: QUrl, user: str = "") -> str:
        user = user or qurl.userName()
        return (f"{qurl.scheme()}://{user}@{qurl.host()}:"
                f"{qurl.port(netprotocols.DEFAULT_PORTS.get(qurl.scheme(), 21))}")

    def handle_remote_protocol(self, view: BrowserView, qurl: QUrl,
                               password: str | None = None) -> None:
        url_text = qurl.toString()
        th = self._remote_theme()
        view.remote_reload_url = url_text
        if view is self.current_view():
            try:
                self.url_bar.setText(url_text)
                self.url_bar.setCursorPosition(0)
                self.update_security_indicator()
            except Exception:
                pass
        try:
            view.setHtml(
                netprotocols.render_loading(url_text, th), qurl
            )
        except Exception:
            pass

        if password is None:
            password = getattr(self, "_remote_passwords", {}).get(
                self._remote_key(qurl)
            )

        bridge = RemoteTaskBridge(self)
        self._remote_bridges.append(bridge)

        def work():
            try:
                data = netprotocols.list_directory(url_text, password)
                bridge.finished.emit(
                    ("ok", data, url_text, password)
                )
            except netprotocols.AuthRequired as exc:
                bridge.finished.emit(
                    ("auth", str(exc), url_text, password)
                )
            except Exception as exc:  # noqa: BLE001 - 任何网络错误都展示
                bridge.finished.emit(
                    ("error", str(exc), url_text, password)
                )

        bridge.finished.connect(
            lambda payload: self._on_remote_result(view, qurl, payload, bridge)
        )
        threading.Thread(target=work, daemon=True).start()

    def _on_remote_result(self, view, qurl, payload, bridge) -> None:
        kind, data, url_text, password = payload
        try:
            self._remote_bridges.remove(bridge)
        except (ValueError, AttributeError):
            pass
        th = self._remote_theme()

        if kind == "auth":
            user, ok = QInputDialog.getText(
                self, "登录远程服务器",
                f"请输入 {qurl.host()} 的用户名：",
                text=qurl.userName(),
            )
            if not ok:
                view.setHtml(netprotocols.render_error(
                    url_text, "已取消登录。", th, auth=True), qurl)
                return
            pw, ok = QInputDialog.getText(
                self, "登录远程服务器", "密码：",
                QLineEdit.EchoMode.Password,
            )
            if not ok:
                view.setHtml(netprotocols.render_error(
                    url_text, "已取消登录。", th, auth=True), qurl)
                return
            qurl.setUserName(user.strip())
            self.handle_remote_protocol(view, qurl, pw)
            return

        if kind == "error":
            retry_href = self._remote_route_url(url_text)
            view.setHtml(netprotocols.render_error(
                url_text, str(data), th, retry_href=retry_href), qurl)
            return

        # 成功：缓存该主机凭据，方便进入子目录时复用（仅内存，不落盘）。
        if password:
            if not hasattr(self, "_remote_passwords"):
                self._remote_passwords = {}
            self._remote_passwords[self._remote_key(qurl)] = password

        if isinstance(data, dict) and data.get("type") == "file":
            self._download_remote_file(qurl, data, password)
            view.setHtml(netprotocols.render_notice(
                url_text, "开始下载文件",
                "已在下载管理器中创建下载任务，可点击工具栏下载按钮查看进度。",
                th,
            ), qurl)
            return

        path = data.get("path", qurl.path()) if isinstance(data, dict) else "/"
        entries = data.get("entries", []) if isinstance(data, dict) else []
        view.setHtml(netprotocols.render_listing(
            url_text, str(path), entries, th,
            href_for=self._remote_route_url,
        ), qurl)

    def _add_simple_download_row(self, name: str, target: Path,
                                total: int | None = None) -> dict:
        """远程协议下载使用的轻量进度行（无暂停/重试，支持完成后打开）。"""
        item = QListWidgetItem()
        row = QWidget()
        row.setObjectName("downloadRow")
        layout = QVBoxLayout(row)
        layout.setContentsMargins(10, 8, 10, 8)

        name_label = QLabel(name)
        name_label.setToolTip(str(target))
        status_label = QLabel("准备下载…")
        status_label.setObjectName("secondaryLabel")
        top = QHBoxLayout()
        top.addWidget(name_label, 1)
        top.addWidget(status_label)
        layout.addLayout(top)

        progress = QProgressBar()
        if total:
            progress.setRange(0, 100)
        else:
            progress.setRange(0, 0)
        layout.addWidget(progress)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        open_btn = QPushButton("打开")
        folder_btn = QPushButton("所在文件夹")
        open_btn.setEnabled(False)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(folder_btn)
        layout.addLayout(btn_row)

        def open_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

        def open_folder():
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(target.parent))
            )

        open_btn.clicked.connect(open_file)
        folder_btn.clicked.connect(open_folder)

        item.setSizeHint(row.sizeHint())
        self.download_list.insertItem(0, item)
        self.download_list.setItemWidget(item, row)
        return {
            "progress": progress, "status": status_label,
            "open_btn": open_btn,
        }

    def _download_remote_file(self, qurl: QUrl, info: dict,
                              password: str | None) -> None:
        path = str(info.get("path") or qurl.path())
        suggested = Path(path).name or "download"
        download_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        ) or str(Path.home() / "Downloads")
        default_target = unique_file_path(Path(download_dir), suggested)
        chosen, _ = QFileDialog.getSaveFileName(
            self, "保存文件", str(default_target)
        )
        if not chosen:
            return
        target = Path(chosen)
        controls = self._add_simple_download_row(
            target.name, target, info.get("size")
        )
        self.show_download_window()

        bridge = RemoteTaskBridge(self)

        def on_progress(received: int, total: int) -> None:
            progress = controls["progress"]
            status = controls["status"]
            if total and total > 0:
                progress.setRange(0, 100)
                progress.setValue(int(received * 100 / total))
                status.setText(
                    f"{format_bytes(received)} / {format_bytes(total)}"
                )
            else:
                progress.setRange(0, 0)
                status.setText(format_bytes(received))

        def on_done(ok: bool, message: str) -> None:
            controls["progress"].setRange(0, 100)
            if ok:
                controls["progress"].setValue(100)
                controls["status"].setText("下载完成")
                controls["open_btn"].setEnabled(True)
                try:
                    size = target.stat().st_size
                    download_id = self._download_insert(
                        qurl.toString(), target.name, str(target)
                    )
                    self._download_finish(
                        download_id, "completed", size, size
                    )
                except Exception:
                    pass
            else:
                controls["status"].setText(f"下载失败：{message}")

        def dispatcher(payload):
            if isinstance(payload, tuple) and payload and \
                    payload[0] == "progress":
                on_progress(payload[1], payload[2])
            elif isinstance(payload, tuple) and payload and \
                    payload[0] == "done":
                on_done(payload[1], payload[2])

        bridge.finished.connect(dispatcher)

        def work():
            try:
                netprotocols.download_file(
                    qurl.toString(), str(target), password,
                    progress=lambda r, t: bridge.finished.emit(
                        ("progress", r, t)
                    ),
                )
                bridge.finished.emit(("done", True, ""))
            except Exception as exc:  # noqa: BLE001
                bridge.finished.emit(("done", False, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------- DevTools / PDF ----------------------------

    def open_devtools(self) -> None:
        view = self.current_view()
        if view is None:
            return
        if self.devtools_window is None:
            self.devtools_window = QMainWindow(self)
            self.devtools_window.setWindowTitle("开发者工具 - MyRiadic")
            self.devtools_view = QWebEngineView()
            dev_page = QWebEnginePage(self.profile, self.devtools_view)
            self.devtools_view.setPage(dev_page)
            self.devtools_window.setCentralWidget(self.devtools_view)
            self.devtools_window.resize(960, 640)
        view.page().setDevToolsPage(self.devtools_view.page())
        self.devtools_window.show()
        self.devtools_window.raise_()

    def save_pdf(self) -> None:
        view = self.current_view()
        if view is None:
            return
        default_name = (view.title() or "webpage") + ".pdf"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出为 PDF", default_name, "PDF 文件 (*.pdf)"
        )
        if not path:
            return

        layout = QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Portrait,
            QMarginsF(12, 12, 12, 12),
        )

        def callback(data):
            try:
                Path(path).write_bytes(bytes(data))
                QMessageBox.information(self, "导出成功", f"PDF 已保存：\n{path}")
            except OSError as exc:
                QMessageBox.warning(self, "导出失败", str(exc))

        view.page().printToPdf(callback, layout)

    # ------------------------- 设置 / 关于 --------------------------------

    def open_settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{APP_NAME} 设置")
        dialog.setMinimumWidth(520)
        root = QVBoxLayout(dialog)
        form = QFormLayout()

        theme_combo = QComboBox()
        theme_combo.addItems(["跟随系统", "浅色", "深色"])
        theme_combo.setCurrentText(
            self.settings.value("theme", "跟随系统") or "跟随系统"
        )
        form.addRow("外观主题：", theme_combo)

        engine_combo = QComboBox()
        engines = list(SEARCH_ENGINES.keys()) + ["自定义"]
        engine_combo.addItems(engines)
        current_engine = self.settings.value("search_engine", "Bing")
        engine_combo.setCurrentText(
            current_engine if current_engine in engines else "Bing"
        )
        custom_edit = QLineEdit(
            self.settings.value("search_template_custom", "")
        )
        custom_edit.setPlaceholderText(
            "使用 {q} 作为查询占位符，例如 "
            "https://example.com/search?q={q}"
        )

        form.addRow("默认搜索引擎：", engine_combo)
        form.addRow("自定义搜索模板：", custom_edit)
        root.addLayout(form)

        root.addSpacing(8)
        privacy_title = QLabel("<b>隐私与安全</b>")
        root.addWidget(privacy_title)

        adblock_check = QCheckBox("启用广告 / 跟踪域名拦截（基础规则）")
        adblock_check.setChecked(
            self.settings.value("privacy/adblock", True, type=bool)
        )
        root.addWidget(adblock_check)

        rules_edit = QTextEdit()
        rules_edit.setPlaceholderText(
            "追加自定义拦截域名，每行一个，例如 ads.example.com"
        )
        rules_edit.setFixedHeight(64)
        rules_edit.setPlainText(
            self.settings.value("privacy/custom_rules", "") or ""
        )
        root.addWidget(rules_edit)

        clear_exit_check = QCheckBox("退出时自动清除 Cookie、缓存与历史记录")
        clear_exit_check.setChecked(
            self.settings.value("privacy/clear_on_exit", False, type=bool)
        )
        root.addWidget(clear_exit_check)

        root.addSpacing(8)
        render_title = QLabel("<b>渲染与显示（排查文字裁切 / 地图闪烁）</b>")
        root.addWidget(render_title)

        software_render_check = QCheckBox(
            "软件渲染兼容模式（关闭 GPU 合成与光栅化，需重启浏览器生效）"
        )
        software_render_check.setChecked(
            self.settings.value("render/software_compat", False, type=bool)
        )
        root.addWidget(software_render_check)

        dpi_row = QHBoxLayout()
        dpi_row.addWidget(QLabel("高 DPI 缩放策略："))
        dpi_combo = QComboBox()
        current_policy = render_compat.normalize_policy(
            self.settings.value("render/dpi_policy", "pass")
        )
        for key, label in render_compat.DPI_POLICY_LABELS.items():
            dpi_combo.addItem(label, key)
        for i in range(dpi_combo.count()):
            if dpi_combo.itemData(i) == current_policy:
                dpi_combo.setCurrentIndex(i)
                break
        dpi_row.addWidget(dpi_combo, 1)
        root.addLayout(dpi_row)

        render_hint = QLabel(
            "若某些网页文字被裁切或快速拖动云图/地图时闪烁，可尝试："
            "①切换上面的 DPI 策略；②勾选软件渲染兼容模式后重启。"
        )
        render_hint.setWordWrap(True)
        render_hint.setObjectName("secondaryLabel")
        root.addWidget(render_hint)

        password_btn = QPushButton("管理已保存的密码…")
        password_btn.clicked.connect(
            lambda: (dialog.accept(), self.show_password_manager())
        )
        root.addWidget(password_btn)

        hint = QLabel(
            "首页为内置新标签页，只有一个搜索框；"
            "也可以直接在新标签页上切换 Bing / Google / 百度。"
        )
        hint.setWordWrap(True)
        hint.setObjectName("secondaryLabel")
        root.addWidget(hint)

        root.addSpacing(10)
        info = QLabel(
            f"<b>{APP_NAME}</b> {APP_VERSION}<br>"
            f"开发者：{APP_DEVELOPER}<br>"
            f"基于 Python + PySide6 + Qt WebEngine（Chromium 内核）"
        )
        info.setObjectName("tertiaryLabel")
        root.addWidget(info)

        data_btn = QPushButton("清除浏览数据（Cookie / 缓存 / 历史）…")
        data_btn.clicked.connect(
            lambda: (dialog.accept(), self.clear_browsing_data())
        )
        root.addWidget(data_btn)

        root.addStretch()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName(
            "primaryButton"
        )
        root.addWidget(buttons)

        def on_save():
            self.settings.setValue("theme", theme_combo.currentText())
            self.settings.setValue("search_engine",
                                   engine_combo.currentText())
            self.settings.setValue("search_template_custom",
                                   custom_edit.text().strip())
            self.settings.setValue("privacy/adblock",
                                   adblock_check.isChecked())
            self.settings.setValue("privacy/custom_rules",
                                   rules_edit.toPlainText())
            self.settings.setValue("privacy/clear_on_exit",
                                   clear_exit_check.isChecked())
            self.settings.setValue("render/software_compat",
                                   software_render_check.isChecked())
            self.settings.setValue("render/dpi_policy",
                                   dpi_combo.currentData())
            apply_privacy_settings(self.interceptor, self.settings)
            self.apply_theme()
            self.refresh_all_ntp()
            dialog.accept()

        buttons.accepted.connect(on_save)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def show_main_menu(self) -> None:
        # 顶部菜单栏已移除：右上角 ☰ 弹出完整功能分组（文件/编辑/查看/…）
        self.main_menu.exec(
            self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft())
        )

    @staticmethod
    def about_html() -> str:
        return (
            f"<h3>{APP_NAME} Browser</h3>"
            f"<p>版本：{APP_VERSION}</p>"
            f"<p>开发者：{APP_DEVELOPER}</p>"
            f'<p>联系邮箱：<a href="mailto:{CONTACT_EMAIL}">'
            f"{CONTACT_EMAIL}</a></p>"
            f"<p>基于 Python + PySide6 + Qt WebEngine（Chromium 内核），"
            f"与 Microsoft Edge 同属 Chromium 内核。</p>"
            f"<p>数据保存在：<br>{DATA_DIR}</p>"
        )

    def show_about(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(f"关于 {APP_NAME}")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(self.about_html())
        # 确保 mailto 链接可点击调用系统邮件客户端
        for label in box.findChildren(QLabel):
            label.setOpenExternalLinks(True)
        box.exec()

    # ------------------------- 版本更新检查 ---------------------------------

    def auto_check_updates(self) -> None:
        """启动后静默检查：无更新、失败或已选择“稍后”均不打扰。"""
        self._start_update_check(manual=False)

    def manual_check_updates(self) -> None:
        """帮助菜单中的手动检查：任何结果都给明确反馈。"""
        self._start_update_check(manual=True)

    def _start_update_check(self, manual: bool) -> None:
        if getattr(self, "_update_checker", None) is not None:
            return
        checker = updates.UpdateChecker(APP_VERSION, self)
        self._update_checker = checker
        if manual:
            self.status.showMessage("正在检查更新…", 4000)
        checker.finished.connect(
            lambda info, c=checker: self._on_update_finished(info, manual, c)
        )
        checker.failed.connect(
            lambda msg, c=checker: self._on_update_failed(msg, manual, c)
        )
        checker.start()

    def _finish_update_checker(self, checker) -> None:
        if getattr(self, "_update_checker", None) is checker:
            self._update_checker = None
        try:
            checker.deleteLater()
        except RuntimeError:
            pass

    def _update_ui_alive(self) -> bool:
        try:
            return self in MainWindow.open_windows and self._ready
        except RuntimeError:
            return False

    def _on_update_failed(self, message: str, manual: bool, checker) -> None:
        self._finish_update_checker(checker)
        if manual and self._update_ui_alive():
            QMessageBox.warning(
                self,
                "检查更新",
                f"暂时无法检查更新：{message}\n\n"
                f"也可前往发布页手动查看：\n{updates.RELEASES_PAGE}",
            )

    def _on_update_finished(self, info: dict, manual: bool, checker) -> None:
        self._finish_update_checker(checker)
        if not self._update_ui_alive():
            return

        tag = str(info.get("tag") or "")
        if not info.get("available"):
            if manual:
                QMessageBox.information(
                    self, "检查更新",
                    f"当前已是最新版本（{APP_VERSION}）。",
                )
            return

        dismissed = str(self.settings.value(UPDATE_DISMISSED_KEY, "") or "")
        if not manual and tag and tag == dismissed:
            return

        self._present_update_dialog(info, tag)

    def _present_update_dialog(self, info: dict, tag: str) -> None:
        title = str(info.get("name") or tag or "新版本")
        notes = str(info.get("body") or "").strip()
        if len(notes) > 800:
            notes = notes[:800].rstrip() + "…"

        text = (
            f"<h3>发现新版本：{html_escape(title)}</h3>"
            f"<p>当前版本：{APP_VERSION}</p>"
        )
        if notes:
            text += (
                "<p>更新说明：</p>"
                "<pre style='white-space:pre-wrap;max-height:260px;'>"
                f"{html_escape(notes)}</pre>"
            )
        text += "<p>是否前往下载页面？</p>"

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("发现新版本")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(text)
        download_btn = box.addButton(
            "前往下载", QMessageBox.ButtonRole.AcceptRole
        )
        download_btn.setObjectName("primaryButton")
        later_btn = box.addButton(
            "稍后提醒", QMessageBox.ButtonRole.RejectRole
        )
        for label in box.findChildren(QLabel):
            label.setOpenExternalLinks(True)
        box.exec()

        if box.clickedButton() is download_btn:
            url = info.get("html_url") or updates.RELEASES_PAGE
            QDesktopServices.openUrl(QUrl(str(url)))
        elif box.clickedButton() is later_btn and tag:
            # 记录被推迟的版本，启动自动检查不再为同一版本弹窗；
            # 手动“检查更新”仍会提示。
            self.settings.setValue(UPDATE_DISMISSED_KEY, tag)

    # --------------------- 会话恢复 / 主题 / 关闭 --------------------------

    def _load_url_list(self, urls, active: int = 0) -> None:
        """按顺序恢复一组标签，并选中 active 指定的标签。"""
        urls = list(urls or [])
        if not urls:
            self.create_tab()
            return
        for item in urls:
            item = str(item)
            if item == "ntp":
                self.create_tab()
                continue
            qurl = QUrl(item)
            if qurl.isValid() and qurl.scheme() in ("http", "https", "file"):
                self.create_tab(item)
            else:
                self.create_tab()
        try:
            active = int(active or 0)
        except (TypeError, ValueError):
            active = 0
        if 0 <= active < self.tabs.count():
            self.tabs.setCurrentIndex(active)

    def snapshot_tabs(self) -> dict:
        urls = []
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, BrowserView):
                qurl = widget.url()
                urls.append(
                    "ntp" if self.is_ntp_url(qurl) else qurl.toString()
                )
        return {"urls": urls, "active": self.tabs.currentIndex()}

    @classmethod
    def save_windows_session(cls) -> list:
        """把当前所有普通窗口的标签以窗口列表结构持久化（BUG-009）。"""
        settings = QSettings(APP_NAME, APP_NAME)
        snapshots = []
        for win in list(cls.open_windows):
            if not isinstance(win, MainWindow) or win.incognito:
                continue
            if not getattr(win, "_ready", False):
                continue
            try:
                snap = win.snapshot_tabs()
            except Exception:
                continue
            if snap["urls"]:
                snapshots.append(snap)

        if snapshots:
            settings.setValue("session/windows", json.dumps(snapshots))
            # 同时镜像首个窗口到旧键，兼容旧版本与既有检查脚本
            settings.setValue("session/urls", snapshots[0]["urls"])
            settings.setValue("session/active", snapshots[0]["active"])
        settings.sync()
        return snapshots

    @staticmethod
    def parse_windows(raw) -> list:
        """解析 session/windows 的 JSON 字符串为窗口快照列表。"""
        if isinstance(raw, str) and raw.strip():
            try:
                parsed = json.loads(raw)
            except (ValueError, TypeError):
                return []
            if isinstance(parsed, list):
                return [w for w in parsed if isinstance(w, dict)]
        return []

    @staticmethod
    def snapshot_has_web_page(snap) -> bool:
        """该窗口快照中是否包含至少一个真实网页（而非内置新标签页）。"""
        if not isinstance(snap, dict):
            return False
        for item in snap.get("urls") or []:
            text = str(item)
            if text == "ntp":
                continue
            qurl = QUrl(text)
            if qurl.isValid() and qurl.scheme() in ("http", "https", "file"):
                return True
        return False

    @classmethod
    def peek_restorable_windows(cls, settings=None) -> list:
        """返回值得询问“是否恢复”的已保存窗口快照。

        仅当存在至少一个真实网页时才返回；只有内置新标签页（NTP）的
        会话不询问，避免用户每次只留一个空白标签关闭后、下次启动都被
        弹窗打扰。同时兼容旧版单窗口 ``session/urls`` 键。
        """
        if settings is None:
            settings = QSettings(APP_NAME, APP_NAME)

        windows = cls.parse_windows(settings.value("session/windows"))
        if any(cls.snapshot_has_web_page(w) for w in windows):
            return windows

        saved = settings.value("session/urls", [])
        if isinstance(saved, str):
            saved = [saved]
        if isinstance(saved, (list, tuple)) and saved:
            try:
                active = int(settings.value("session/active", 0) or 0)
            except (TypeError, ValueError):
                active = 0
            snap = {"urls": [str(u) for u in saved], "active": active}
            if cls.snapshot_has_web_page(snap):
                return [snap]
        return []

    @staticmethod
    def clear_saved_session(settings=None) -> None:
        if settings is None:
            settings = QSettings(APP_NAME, APP_NAME)
        settings.remove("session/windows")
        settings.remove("session/urls")
        settings.remove("session/active")
        settings.sync()

    def load_windows_snapshots(self, windows) -> None:
        """把窗口快照列表还原为当前窗口 + 若干独立窗口。"""
        windows = [w for w in (windows or []) if isinstance(w, dict)]
        if not windows:
            self.create_tab()
            return

        first = windows[0]
        if first.get("urls"):
            self._load_url_list(first["urls"], first.get("active", 0))
        else:
            self.create_tab()

        # 其余窗口逐个还原为独立窗口
        for snap in windows[1:]:
            if snap.get("urls"):
                self.new_window(
                    initial_urls=[str(u) for u in snap["urls"]],
                    initial_active=snap.get("active", 0),
                )

    def restore_session(self) -> None:
        windows = self.parse_windows(self.settings.value("session/windows"))
        if windows:
            self.load_windows_snapshots(windows)
            return

        # 兼容 V0.1 旧的单窗口会话键
        saved = self.settings.value("session/urls", [])
        if isinstance(saved, str):
            saved = [saved]
        if isinstance(saved, (list, tuple)) and saved:
            try:
                active = int(self.settings.value("session/active", 0) or 0)
            except (TypeError, ValueError):
                active = 0
            self._load_url_list([str(u) for u in saved], active)
        else:
            self.create_tab()

    def quit_application(self) -> None:
        """菜单 / Ctrl+Q 整体退出：先保存全部窗口，再关闭所有窗口。"""
        if MainWindow._quitting:
            return
        MainWindow._quitting = True
        clear_on_exit = self.settings.value(
            "privacy/clear_on_exit", False, type=bool
        )
        if not clear_on_exit:
            try:
                MainWindow.save_windows_session()
            except Exception:
                pass
        QApplication.closeAllWindows()

    def changeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().changeEvent(event)
        # 记录最近活动的普通窗口，供共享下载路由使用（BUG-010）
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() \
                and not self.incognito:
            MainWindow.last_normal_window = self

    def apply_theme(self) -> None:
        mode = self.settings.value("theme", "跟随系统") or "跟随系统"
        dark = theme.resolve_dark(mode)
        qss = APP_QSS
        if dark:
            try:
                check_png = theme.ensure_check_asset(DATA_DIR)
                qss += theme.DARK_QSS.replace("__CHECK_PNG__", check_png)
            except Exception:
                # 图标生成失败时退回不含自定义指示器图标的深色样式
                qss += theme.DARK_QSS.replace("__CHECK_PNG__", "")
        QApplication.instance().setStyleSheet(qss)
        # 同步 Chromium 的配色偏好，使内置新标签页及网页的
        # prefers-color-scheme 跟随手动主题，避免外壳深、页面亮（BUG-004）。
        hints = QGuiApplication.styleHints()
        if mode == "跟随系统":
            # 跟随系统时必须解除显式覆盖：否则 setColorScheme 会锁定在
            # Dark/Light，系统切换深浅色后不再实时跟随，只能重启（回归修复）。
            if hasattr(hints, "unsetColorScheme"):
                hints.unsetColorScheme()
            elif hasattr(hints, "setColorScheme") and hasattr(Qt, "ColorScheme"):
                hints.setColorScheme(Qt.ColorScheme.Unknown)
        elif hasattr(hints, "setColorScheme") and hasattr(Qt, "ColorScheme"):
            hints.setColorScheme(
                Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light
            )

        self._repolish_chrome()

    def _repolish_chrome(self) -> None:
        """换肤后强制重绘标签栏等表面。

        QTabWidget 使用 document 模式时，仅替换全局 QSS 后 QTabBar 的
        原生底座与 corner 区域可能仍保留上一套配色，需要显式
        unpolish/polish 并请求重绘（切换深浅色标签行残留的修复）。
        """
        for win in list(MainWindow.open_windows):
            tabs = getattr(win, "tabs", None)
            if tabs is None:
                continue
            bar = tabs.tabBar()
            targets = (
                tabs,
                bar,
                getattr(tabs, "header", None),
                getattr(tabs, "stack", None),
                tabs.cornerWidget(),
            )
            for widget in targets:
                if widget is None:
                    continue
                try:
                    widget.style().unpolish(widget)
                    widget.style().polish(widget)
                    widget.update()
                except Exception:
                    pass

    def _on_system_scheme_changed(self, *_args) -> None:
        mode = self.settings.value("theme", "跟随系统") or "跟随系统"
        if mode == "跟随系统":
            self.apply_theme()
            # 内置 NTP 的主题由 Python 注入，需随系统切换重新渲染
            self.refresh_all_ntp()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        was_ready = getattr(self, "_ready", False)
        MainWindow.open_windows.discard(self)
        self.settings.setValue("geometry", self.saveGeometry())

        # 延迟初始化尚未完成时（如启动瞬间被关闭），停止定时器即可，
        # 不触碰会话，避免用空标签覆盖上次恢复数据。
        if not was_ready:
            timer = getattr(self, "_startup_timer", None)
            if timer is not None:
                timer.stop()
            super().closeEvent(event)
            return

        # 无痕窗口不参与会话保存
        if self.incognito:
            super().closeEvent(event)
            return

        clear_on_exit = (
            self.settings.value(
                "privacy/clear_on_exit", False, type=bool
            )
            and not MainWindow.open_windows
        )
        if clear_on_exit:
            # 最后一个普通窗口关闭且开启了退出清理：清除站点数据与会话
            try:
                self.profile.cookieStore().deleteAllCookies()
                self.profile.clearHttpCache()
            except Exception:
                pass
            with get_db() as conn:
                conn.execute("DELETE FROM history")
            self.settings.remove("session/windows")
            self.settings.remove("session/urls")
            self.settings.remove("session/active")
            super().closeEvent(event)
            return

        # 整体退出（Ctrl+Q / 菜单退出）时，多窗口会话已由
        # quit_application 统一保存，这里不再用单个窗口覆盖。
        if MainWindow._quitting:
            super().closeEvent(event)
            return

        other_normal = [
            w for w in MainWindow.open_windows
            if isinstance(w, MainWindow) and not w.incognito
        ]
        if other_normal:
            # 单独关闭某个窗口、但还有其他窗口：只持久化剩余窗口，
            # 被手动关闭的本窗口不进入下次会话（BUG-009）。
            MainWindow.save_windows_session()
        else:
            # 最后一个窗口关闭：保存其单窗口快照（同时写新旧两种键）
            snap = self.snapshot_tabs()
            self.settings.setValue(
                "session/windows", json.dumps([snap])
            )
            self.settings.setValue("session/urls", snap["urls"])
            self.settings.setValue("session/active", snap["active"])

        super().closeEvent(event)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def acquire_single_instance():
    """防止重复启动产生多个进程 / 窗口。

    返回：
      * ``False``：已有活动实例，当前进程应立即退出；
      * ``QLocalServer``：本进程成为唯一实例的监听端（需保持引用）；
      * ``None``：监听失败但不阻塞使用，按普通方式继续启动。
    """
    probe = QLocalSocket()
    probe.connectToServer(SINGLE_INSTANCE_KEY)
    if probe.waitForConnected(300):
        # 通知已有实例把窗口提到前台，然后当前进程退出。
        try:
            probe.write(b"raise")
            probe.flush()
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
        except (OSError, RuntimeError):
            pass
        return False

    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server = QLocalServer()
    if server.listen(SINGLE_INSTANCE_KEY):
        return server
    return None


def bring_existing_windows_to_front() -> None:
    """第二个实例启动时，把已有窗口恢复并前置。"""
    for win in list(MainWindow.open_windows):
        if not isinstance(win, MainWindow) or win.incognito:
            continue
        try:
            if win.isMinimized():
                win.showNormal()
            win.show()
            win.raise_()
            win.activateWindow()
        except RuntimeError:
            pass


def prompt_restore_session(windows: list) -> bool:
    """启动时询问是否恢复上次未关闭的标签页；返回用户是否选择恢复。"""
    total_tabs = 0
    for snap in windows:
        try:
            total_tabs += len(snap.get("urls") or [])
        except AttributeError:
            pass
    window_count = len(windows)

    if window_count > 1:
        summary = (
            f"上次关闭时打开了 {total_tabs} 个标签页，"
            f"分布在 {window_count} 个窗口中。"
        )
    else:
        summary = f"上次关闭时打开了 {total_tabs} 个标签页。"

    box = QMessageBox()
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("恢复上次的标签页？")
    box.setText(f"{summary}\n是否恢复这些页面？")
    restore_btn = box.addButton(
        "恢复", QMessageBox.ButtonRole.AcceptRole
    )
    restore_btn.setObjectName("primaryButton")
    box.addButton("不恢复", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(restore_btn)
    box.exec()
    return box.clickedButton() is restore_btn


def main() -> int:
    # 渲染/DPI 兼容参数必须在 QApplication 与 WebEngine 初始化之前设置。
    pre_settings = QSettings(APP_NAME, APP_NAME)
    dpi_policy = pre_settings.value("render/dpi_policy", "pass") or "pass"
    render_compat.apply_dpi_policy(dpi_policy)
    software_compat = pre_settings.value(
        "render/software_compat", False, type=bool
    )
    render_compat.apply_chromium_flags(software_compat=software_compat)

    init_db()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION.lstrip("V"))
    app.setOrganizationName(APP_DEVELOPER)
    app.setWindowIcon(make_app_icon())
    app.setStyleSheet(APP_QSS)

    # Qt 标准对话框按钮（Save/Cancel/Yes/No 等）中文化（BUG-006）
    translator = QTranslator(app)
    translations_dir = QLibraryInfo.path(
        QLibraryInfo.LibraryPath.TranslationsPath
    )
    if translator.load("qtbase_zh_CN", translations_dir):
        app.installTranslator(translator)
    app._myriadic_translator = translator  # 保持引用防止被回收

    # 单实例：重复双击 / 安装后误启动两次时，只保留一个浏览器进程。
    guard = acquire_single_instance()
    if guard is False:
        return 0
    if guard is not None:
        guard.newConnection.connect(bring_existing_windows_to_front)
        app._myriadic_single_server = guard  # 保持引用防止被回收

    # 在主窗口显示之前完成会话恢复询问，避免“先闪主窗、再弹询问框”。
    settings = QSettings(APP_NAME, APP_NAME)
    saved_windows = MainWindow.peek_restorable_windows(settings)
    if saved_windows:
        if prompt_restore_session(saved_windows):
            startup_windows = saved_windows
        else:
            MainWindow.clear_saved_session(settings)
            startup_windows = []
    else:
        # 没有需要询问的网页会话：直接打开一个干净的新标签页，
        # 不自动还原仅含内置新标签页的旧会话。
        startup_windows = []

    window = MainWindow(startup_windows=startup_windows)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
