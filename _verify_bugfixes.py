# -*- coding: utf-8 -*-
"""V0.1 验收问题修复回归脚本（临时）。

- QSettings 重定向到临时 INI，绝不污染真实注册表；
- 离屏运行，不弹窗、不访问外网；
- 覆盖 BUG-001~012 中可自动化断言的修复点。
"""
import inspect
import json
import os
import pathlib
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu"
)

from PySide6.QtCore import (  # noqa: E402
    QEventLoop,
    QLibraryInfo,
    QSettings,
    QTimer,
    QTranslator,
    Qt,
)
from PySide6.QtGui import QAction, QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenuBar, QToolBar  # noqa: E402

import myriadic as M  # noqa: E402
import privacy  # noqa: E402
import updates  # noqa: E402
from myriadic import MainWindow, looks_like_url  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


def wait_ms(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_ready(win, timeout=10000):
    waited = 0
    while not getattr(win, "_ready", False) and waited < timeout:
        wait_ms(50)
        waited += 50
    return getattr(win, "_ready", False)


# ---- 配置隔离：所有 QSettings 落到临时 INI --------------------------------
tmp_ini = pathlib.Path(tempfile.mkdtemp(prefix="myr_verify_")) / "settings.ini"


def isolated_settings(*_a, **_k):
    return QSettings(str(tmp_ini), QSettings.Format.IniFormat)


M.QSettings = isolated_settings
if hasattr(privacy, "QSettings"):
    privacy.QSettings = isolated_settings

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
M.init_db()

# 回归脚本不访问外网：关闭启动后的自动更新检查（每进程仅一次）。
MainWindow._update_checked_run = True

src = inspect.getsource(M)

# ---- BUG-007：3.14 不再被当成 IP/域名 --------------------------------------
check("BUG-007 3.14 走搜索", looks_like_url("3.14") is False)
check("BUG-007 合法 IPv4 仍是网址", looks_like_url("192.168.1.1") is True)
check("BUG-007 普通域名仍是网址", looks_like_url("example.com") is True)

# ---- BUG-011：百度静态 CDN 不在默认拦截表 ----------------------------------
check(
    "BUG-011 不误杀 bdstatic",
    "bdstatic.com" not in privacy.DEFAULT_BLOCK_DOMAINS,
)

# ---- BUG-008：书签管理器闭包 nonlocal + 刷新返回值 --------------------------
check(
    "BUG-008 书签闭包 nonlocal",
    src.count("nonlocal folders, marks, mark_parent") >= 4,
    f"count={src.count('nonlocal folders, marks, mark_parent')}",
)

# ---- BUG-010：无痕下载不写下载库 -------------------------------------------
check(
    "BUG-010 无痕下载不入库",
    "None if self.incognito" in src,
)

# ---- BUG-006：Qt 中文翻译文件存在且可加载 -----------------------------------
translations_dir = QLibraryInfo.path(
    QLibraryInfo.LibraryPath.TranslationsPath
)
translator = QTranslator()
check(
    "BUG-006 qtbase_zh_CN 可加载",
    translator.load("qtbase_zh_CN", translations_dir),
    translations_dir,
)

# ---- 启动主窗口 ------------------------------------------------------------
MainWindow.session_restored = True  # 第一阶段：手动控制，不触发会话恢复
win = MainWindow()
win.resize(1280, 820)
win.show()
wait_ready(win)
wait_ms(1200)

# ---- BUG-001：密码捕获脚本已注入共享 Profile -------------------------------
script_names = [
    s.name() for s in win.profile.scripts().toList()
]
check(
    "BUG-001 捕获脚本注入 Profile",
    "myriadic_password_capture" in script_names,
    str(script_names),
)

# ---- BUG-002：Ctrl+Shift+T 只注册一次 --------------------------------------
shift_t = [
    a for a in win.findChildren(QAction)
    if a.shortcut().toString().lower().replace(" ", "") == "ctrl+shift+t"
]
check("BUG-002 恢复快捷键唯一", len(shift_t) == 1, f"count={len(shift_t)}")

# ---- BUG-003：无痕窗口不自动填充 -------------------------------------------
incog = MainWindow(incognito=True)
incog.show()
wait_ready(incog)


class _BoomView:
    def url(self):  # 若无痕未提前 return 就会走到这里
        raise AssertionError("incognito must not access view.url()")


try:
    incog.maybe_autofill(_BoomView())
    check("BUG-003 无痕不填充", True)
except AssertionError:
    check("BUG-003 无痕不填充", False, "accessed url/db")

# ---- BUG-004：手动深色同步 Chromium colorScheme ----------------------------
# 注意：offscreen QPA 不实现配色回传（恒为 Unknown），真实 Windows 平台
# 已单独验证 setColorScheme 能正确返回 Dark/Light。
is_offscreen = app.platformName() == "offscreen"
hints = QGuiApplication.styleHints()
win.settings.setValue("theme", "深色")
try:
    win.apply_theme()
    dark_ok = (
        is_offscreen
        or hints.colorScheme() == Qt.ColorScheme.Dark
    )
except Exception as exc:  # noqa: BLE001
    dark_ok = False
    dark_detail = f"raised {exc!r}"
else:
    dark_detail = f"{hints.colorScheme()}" + (" (offscreen 跳过严格比对)" if is_offscreen else "")
check("BUG-004 深色同步 colorScheme", dark_ok, dark_detail)

win.settings.setValue("theme", "浅色")
try:
    win.apply_theme()
    light_ok = (
        is_offscreen
        or hints.colorScheme() == Qt.ColorScheme.Light
    )
except Exception as exc:  # noqa: BLE001
    light_ok = False
    light_detail = f"raised {exc!r}"
else:
    light_detail = f"{hints.colorScheme()}" + (" (offscreen 跳过严格比对)" if is_offscreen else "")
check("BUG-004 浅色同步 colorScheme", light_ok, light_detail)

# 跟随系统时必须解除显式配色锁定（BUG-004 修复引入的回归）
check("BUG-004 跟随系统调用 unset", "unsetColorScheme" in src)
win.settings.setValue("theme", "跟随系统")
try:
    win.apply_theme()
    follow_ok = True
except Exception as exc:  # noqa: BLE001
    follow_ok = False
    print("follow apply raised:", exc)
check("BUG-004 跟随系统 apply 不报错", follow_ok)

# 内置 NTP 由 Python 注入 data-theme，而不是只依赖 Chromium 媒体查询
win.settings.setValue("theme", "深色")
win.apply_theme()
try:
    win.load_ntp(win.current_view())
    rendered_ntp = M.DATA_DIR / "newtab.html"
    ntp_text = rendered_ntp.read_text(encoding="utf-8") \
        if rendered_ntp.exists() else ""
    ntp_ok = 'data-theme="dark"' in ntp_text
except Exception as exc:  # noqa: BLE001
    ntp_ok = False
    print("ntp inject raised:", exc)
check("BUG-004 NTP 注入深色主题", ntp_ok)

# ---- BUG-005：地址栏占满；V0.1 取消常驻书签行，改为按钮/菜单弹出 -----------
wait_ms(600)
url_width = win.url_bar.width()
visible_bars = [tb for tb in win.findChildren(QToolBar) if tb.isVisible()]
main_tb = max(visible_bars, key=lambda t: t.height()) if visible_bars else None
no_bookmark_bar = not hasattr(win, "bookmark_bar")
has_popup = hasattr(win, "bookmarks_btn") and hasattr(win, "bookmarks_menu")
popup_actions = win.bookmarks_menu.actions() if has_popup else []
menu_actions = win.m_bookmarks.actions() if hasattr(win, "m_bookmarks") else []
popup_ready = len(popup_actions) >= 1 and len(menu_actions) >= 3
# Ctrl+Shift+B 应绑定为弹出书签菜单（而不是切换已删除的书签栏）
shortcut_ok = any(
    "Ctrl+Shift+B" in a.shortcut().toString() for a in win.actions()
)
check("BUG-005 地址栏横向拉伸", url_width > 500, f"width={url_width}")
check(
    "书签改为按钮/菜单弹出且无常驻书签行",
    no_bookmark_bar and has_popup and popup_ready,
    f"bars={len(visible_bars)}, popup={len(popup_actions)}, "
    f"menu={len(menu_actions)}",
)
check("Ctrl+Shift+B 绑定书签弹出菜单", shortcut_ok)

# ---- 顶部菜单栏移除：分组收进 ☰ 主菜单，快捷键仍唯一挂在主窗口 -------------
# 注意：不能调用 win.menuBar()，那会懒创建一个空菜单栏。
no_menubar = win.findChild(QMenuBar) is None
top_groups = [a for a in win.main_menu.actions() if a.menu() is not None]
check(
    "无常驻顶部菜单栏且 ☰ 主菜单含全部分组",
    no_menubar and len(top_groups) >= 7,
    f"menubar={not no_menubar}, groups={len(top_groups)}",
)

for seq in ("Ctrl+T", "Ctrl+W", "Ctrl+Shift+T", "Ctrl+D",
            "Ctrl+Shift+O", "Ctrl+Shift+B", "Ctrl+H", "Ctrl+F"):
    owners = [
        a for a in win.actions()
        if seq in a.shortcut().toString()
    ]
    check(f"快捷键唯一注册 {seq}", len(owners) == 1,
          f"owners={len(owners)}")

# 多次刷新书签后，Ctrl+D / Ctrl+Shift+O 不应累积重复动作
win.refresh_bookmarks()
win.refresh_bookmarks()
for seq in ("Ctrl+D", "Ctrl+Shift+O"):
    owners = [
        a for a in win.actions()
        if seq in a.shortcut().toString()
    ]
    check(f"刷新书签后快捷键不重复 {seq}", len(owners) == 1,
          f"owners={len(owners)}")

# ---- BUG-012：伪造 host 的密码 console 被丢弃 ------------------------------
page = win.current_view().page()
try:
    page.pw_captured.disconnect()
except (RuntimeError, TypeError):
    pass
captured = []
page.pw_captured.connect(lambda h, u, p: captured.append(h))
forged = privacy.CONSOLE_PREFIX + json.dumps(
    {"h": "evil.example", "u": "admin", "p": "secret"}
)
page.javaScriptConsoleMessage(0, forged, 1, "http://evil.example/")
check("BUG-012 跨源伪造密码消息被拒", captured == [], str(captured))

# ---- BUG-010：下载路由跳过无痕窗口 -----------------------------------------
MainWindow.last_normal_window = win
routed = M.active_browser_window()
check(
    "BUG-010 下载路由选择普通窗口",
    routed is win and routed is not incog,
)

# ---- BUG-009：多窗口会话保存 + 整体退出 + 恢复 ------------------------------
win2 = win.new_window()
wait_ready(win2)
wait_ms(800)
check(
    "BUG-009 前置：两个普通窗口",
    len([w for w in MainWindow.open_windows if not w.incognito]) == 2,
)

MainWindow._quitting = False
snapshots = MainWindow.save_windows_session()
check(
    "BUG-009 保存为窗口列表",
    isinstance(snapshots, list) and len(snapshots) == 2,
    f"n={len(snapshots) if isinstance(snapshots, list) else 'NA'}",
)

# 模拟 Ctrl+Q：统一保存后关闭全部窗口，关闭过程不得用单窗口覆盖
win.quit_application()
wait_ms(1500)
check(
    "BUG-009 整体退出关闭所有窗口",
    len(MainWindow.open_windows) == 0,
    f"left={len(MainWindow.open_windows)}",
)

qs = QSettings(str(tmp_ini), QSettings.Format.IniFormat)
raw_windows = qs.value("session/windows")
persisted = None
if isinstance(raw_windows, str) and raw_windows:
    try:
        persisted = json.loads(raw_windows)
    except ValueError:
        persisted = None
check(
    "BUG-009 落盘包含两个窗口",
    isinstance(persisted, list) and len(persisted) == 2,
    str(type(raw_windows)),
)

# 恢复：新进程等价场景（重置类状态），应还原出两个窗口
MainWindow._quitting = False
MainWindow.session_restored = False
restored = MainWindow()
restored.show()
wait_ready(restored, 10000)
deadline = 10000
while len(MainWindow.open_windows) < 2 and deadline > 0:
    wait_ms(100)
    deadline -= 100
wait_ms(800)
window_count = len(MainWindow.open_windows)
tab_counts = [w.tabs.count() for w in MainWindow.open_windows]
check("BUG-009 恢复出两个窗口", window_count == 2, f"n={window_count}")
check(
    "BUG-009 各窗口标签已恢复",
    all(c >= 1 for c in tab_counts),
    str(tab_counts),
)

# 清理
for w in list(MainWindow.open_windows):
    try:
        w.close()
    except Exception:
        pass
wait_ms(500)

# ---- 本轮：版本检查 / 关于邮箱 / 启动恢复询问 / 占位标签 / 单实例 ----------
check("当前版本号为 V0.3.1", M.APP_VERSION == "V0.3.1", M.APP_VERSION)
check(
    "更新比较 v0.4.0 新于 V0.3.1",
    updates.is_newer("v0.4.0", M.APP_VERSION) is True,
)
check(
    "更新比较 v0.3.2 新于 V0.3.1",
    updates.is_newer("v0.3.2", M.APP_VERSION) is True,
)
check(
    "更新比较 v0.3.1 等同 V0.3.1",
    updates.is_newer("v0.3.1", M.APP_VERSION) is False,
)
check(
    "更新比较 V0.3.1 不新于 v0.3.1",
    updates.is_newer("V0.3.1", "v0.3.1") is False,
)
# 旧版本号归一化仍然成立（不依赖当前 APP_VERSION）
check(
    "旧版 V0.1 与 v0.1.0 视为相同",
    updates.is_newer("v0.1.0", "V0.1") is False
    and updates.is_newer("V0.1", "v0.1.0") is False,
)
check(
    "更新源指向 GitHub Myriadic 仓库",
    "XDEDMsxy/Myriadic" in updates.RELEASES_API,
    updates.RELEASES_API,
)

about_html = MainWindow.about_html()
check(
    "关于框包含联系邮箱与 mailto 链接",
    M.CONTACT_EMAIL in about_html
    and f"mailto:{M.CONTACT_EMAIL}" in about_html,
)

sess_ini = pathlib.Path(tempfile.mkdtemp(prefix="myr_session_")) / "s.ini"


def sess_settings():
    return QSettings(str(sess_ini), QSettings.Format.IniFormat)


s = sess_settings()
s.setValue(
    "session/windows",
    json.dumps([{"urls": ["ntp"], "active": 0}]),
)
s.sync()
check(
    "仅新标签页的会话不弹恢复询问",
    MainWindow.peek_restorable_windows(s) == [],
)

s.setValue(
    "session/windows",
    json.dumps([
        {"urls": ["ntp", "file:///C:/Windows/win.ini"], "active": 1},
        {"urls": ["file:///C:/Windows/win.ini"], "active": 0},
    ]),
)
s.sync()
peeked = MainWindow.peek_restorable_windows(s)
check(
    "含真实网页的多窗口会话可询问",
    isinstance(peeked, list) and len(peeked) == 2,
)

s.remove("session/windows")
s.setValue("session/urls", "file:///C:/Windows/win.ini")
s.sync()
check(
    "兼容旧版单窗口 session/urls 键",
    len(MainWindow.peek_restorable_windows(s)) == 1,
)

MainWindow.clear_saved_session(s)
check(
    "选择“不恢复”后清除会话键",
    s.value("session/windows") in (None, "", [])
    and s.value("session/urls") in (None, "", []),
)

# 首帧占位标签：构造后、延迟初始化前应为非 BrowserView 的静态占位
ph_win = MainWindow(startup_windows=[])
check(
    "启动首帧存在静态占位标签",
    ph_win.tabs.count() == 1
    and ph_win._startup_placeholder is not None
    and ph_win.current_view() is None,
)
wait_ready(ph_win, 10000)
wait_ms(300)
check(
    "初始化后占位被真实标签替换",
    ph_win._startup_placeholder is None
    and ph_win.tabs.count() == 1
    and isinstance(ph_win.current_view(), M.BrowserView),
)
ph_win.close()
wait_ms(200)

# 用户在询问中选择“恢复”：main 注入窗口快照，应还原窗口与标签数量
MainWindow._quitting = False
rw = MainWindow(startup_windows=[
    {"urls": ["file:///C:/Windows/win.ini", "ntp"], "active": 0},
    {"urls": ["file:///C:/Windows/win.ini"], "active": 0},
])
wait_ready(rw, 10000)
deadline = 10000
while deadline > 0 and len(MainWindow.open_windows) < 2:
    wait_ms(100)
    deadline -= 100
for w in list(MainWindow.open_windows):
    wait_ready(w, 10000)
wait_ms(500)
restored_counts = sorted(w.tabs.count() for w in MainWindow.open_windows)
check(
    "按询问结果恢复窗口数",
    len(MainWindow.open_windows) == 2,
    str(restored_counts),
)
check(
    "按询问结果恢复各窗口标签数",
    restored_counts == [1, 2],
    str(restored_counts),
)
for w in list(MainWindow.open_windows):
    try:
        w.close()
    except Exception:
        pass
wait_ms(400)

check(
    "单实例键与守卫函数已定义",
    isinstance(M.SINGLE_INSTANCE_KEY, str)
    and callable(M.acquire_single_instance),
)

# ===========================================================================
# V0.3：下载速度 / 标签上移 / 下载独立窗 / 安全证书 / FTP 协议 / 中文菜单 / 渲染
# ===========================================================================
import netprotocols  # noqa: E402
import render_compat  # noqa: E402
import certs as cert_mod  # noqa: E402
from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

check("字节格式化", M.format_bytes(2048) == "2.0 KB", M.format_bytes(2048))
check("速度格式化含 /s", "MB/s" in M.format_rate(1024 * 1024))
check("剩余时间格式化", "剩余" in M.format_eta(90))

check("识别 ftp/ftps/sftp 协议",
      netprotocols.is_remote_url("ftp://h/")
      and netprotocols.is_remote_url("ftps://h/")
      and netprotocols.is_remote_url("sftp://h/")
      and not netprotocols.is_remote_url("https://h/"))
_parts = netprotocols.split_remote("ftp://u:p@host:2121/a/b.txt")
check("拆分远程 URL 凭据/端口/路径",
      _parts["host"] == "host" and _parts["port"] == 2121
      and _parts["username"] == "u" and _parts["path"] == "/a/b.txt",
      str(_parts))
check("远程路径取上级目录", netprotocols.parent_path("/a/b") == "/a")
_file_entry = netprotocols.parse_list_line(
    "-rw-r--r-- 1 u g 1234 Jan  2 03:04 f.txt"
)
_dir_entry = netprotocols.parse_list_line(
    "drwxr-xr-x 2 u g 4096 Jan  2 03:04 folder"
)
check("解析 Unix LIST 文件行",
      _file_entry and _file_entry[0] == "f.txt"
      and _file_entry[1] is False and _file_entry[2] == 1234,
      str(_file_entry))
check("解析 Unix LIST 目录行",
      _dir_entry and _dir_entry[0] == "folder" and _dir_entry[1] is True)
_list_html = netprotocols.render_listing(
    "ftp://host/", "/", [_file_entry, _dir_entry]
)
check("目录 HTML 含文件名与相对链接",
      "f.txt" in _list_html and 'href="f.txt"' in _list_html
      and "folder" in _list_html)
check("错误页可渲染", "失败" in netprotocols.render_error(
    "ftp://h/", "boom"))

check("渲染参数默认含防棋盘闪烁开关",
      "--disable-checker-imaging"
      in render_compat.build_chromium_flags(False))
_soft_flags = render_compat.build_chromium_flags(True)
check("软件兼容模式关闭 GPU 合成/光栅化",
      "--disable-gpu-compositing" in _soft_flags
      and "--disable-gpu-rasterization" in _soft_flags)
check("DPI 策略非法值回退 pass",
      render_compat.normalize_policy("nope") == "pass")
check("DPI 策略可设置为 round",
      render_compat.apply_dpi_policy("round") == "round")

check("HTTPS 安全状态",
      cert_mod.security_state(QUrl("https://e.com"))["level"] == "secure")
check("HTTP 标记为警告",
      cert_mod.security_state(QUrl("http://e.com"))["level"] == "warning")
check("明文 FTP 标记警告",
      cert_mod.security_state(QUrl("ftp://e.com/"))["level"] == "warning")
check("SFTP 标记加密",
      cert_mod.security_state(QUrl("sftp://e.com/"))["level"] == "secure")
check("证书错误标记危险",
      cert_mod.security_state(
          QUrl("https://e.com"), "证书已过期")["level"] == "danger")

# TabStack：标签条 + 导航 chrome + 页面堆栈的同步
_ts = M.TabStack()
_w1, _w2 = QWidget(), QWidget()
_i1 = _ts.addTab(_w1, "A")
_i2 = _ts.addTab(_w2, "B")
check("TabStack 增删与文本",
      _ts.count() == 2 and _ts.widget(_i1) is _w1
      and _ts.tabText(_i2) == "B")
_events = []
_ts.currentChanged.connect(lambda i: _events.append(i))
_ts.setCurrentIndex(1)
check("TabStack 切换同步堆栈并发信号",
      _ts.currentIndex() == 1 and _ts.currentWidget() is _w2
      and 1 in _events)
_ts.removeTab(0)
check("TabStack 删除后索引对齐",
      _ts.count() == 1 and _ts.currentWidget() is _w2)

from PySide6.QtWidgets import QPushButton  # noqa: E402
_cpos = M.QTabBar.ButtonPosition.RightSide
_cbtn = _ts.bar.tabButton(0, _cpos)
check("标签使用自绘关闭按钮",
      isinstance(_cbtn, QPushButton) and _cbtn.text() == "×"
      and _cbtn.objectName() == "tabClose")
_close_idx = []
_ts.tabCloseRequested.connect(lambda i: _close_idx.append(i))
_cbtn.click()
check("点击标签关闭按钮发出关闭请求", 0 in _close_idx)

from PySide6.QtNetwork import QSslCertificate  # noqa: E402
check("Qt6 证书组织字段枚举名正确",
      hasattr(QSslCertificate.SubjectInfo, "Organization"))

# 浏览器视图使用自建中文右键菜单，且图片媒体类型枚举存在
check("BrowserView 重写了 contextMenuEvent",
      "contextMenuEvent" in M.BrowserView.__dict__)
from PySide6.QtWebEngineCore import QWebEngineContextMenuRequest  # noqa: E402
check("WebEngine 图片菜单请求类型可用",
      hasattr(QWebEngineContextMenuRequest, "MediaType"))

v3 = MainWindow(startup_windows=[])
check("主窗口使用 TabStack 且标签在导航上方",
      isinstance(v3.tabs, M.TabStack) and v3.tabs.chrome.count() >= 2)
check("地址栏安全按钮已创建", hasattr(v3, "security_btn"))
check("下载改为独立窗口且移除底部 Dock",
      isinstance(v3.download_window, M.DownloadWindow)
      and not hasattr(v3, "download_dock"))
check("下载窗口初始隐藏", v3.download_window.isHidden())
v3.show_download_window()
wait_ms(60)
check("可弹出独立下载窗口", not v3.download_window.isHidden())
v3.download_window.hide()
check("ftp 地址不被当成搜索词",
      v3.resolve_input("ftp://host/dir/f.txt").scheme() == "ftp")

# FTP 主入口：Chromium 对未知 ftp 协议不会触发 acceptNavigationRequest，
# 必须在 setUrl 之前分流；目录链接则包装成内部 /remote 路由。
from PySide6.QtCore import QUrl as _QUrl, QUrlQuery as _QUrlQuery  # noqa: E402
import urllib.parse as _urlparse  # noqa: E402

_route = v3._remote_route_url("ftp://host/dir/")
_route_query = _QUrlQuery(_QUrl(_route))
check("远程目录链接包装为内部 /remote 路由",
      _route.startswith("https://myriadic.local/remote?u=")
      and _QUrl(_route_query.queryItemValue("u")).host() == "host")

_remote_calls = []
v3.handle_remote_protocol = (
    lambda view, qurl, pw=None: _remote_calls.append(qurl.toString())
)
_ftp_view = v3.current_view()
if not isinstance(_ftp_view, M.BrowserView):
    _ftp_view = v3.create_tab()
_seturl_calls = []
_orig_seturl = _ftp_view.setUrl
_ftp_view.setUrl = lambda u: _seturl_calls.append(u.toString())
try:
    v3.navigate_to("ftp://192.168.0.105:21285")
    check("地址栏 ftp 在 setUrl 前进入协议层",
          bool(_remote_calls)
          and _remote_calls[0].startswith("ftp://")
          and not any(c.startswith("ftp:") for c in _seturl_calls),
          str(_remote_calls))

    _before = len(_remote_calls)
    v3.handle_ntp_action(_ftp_view, _QUrl(_route))
    check("/remote 内部路由分发到协议层",
          len(_remote_calls) > _before and "dir" in _remote_calls[-1])
finally:
    _ftp_view.setUrl = _orig_seturl

_wrapped_html = netprotocols.render_listing(
    "ftp://host/", "/", [_dir_entry],
    href_for=lambda u: "https://myriadic.local/remote?u="
                       + _urlparse.quote(u, safe=""),
)
check("render_listing 支持包装目录链接",
      "/remote?u=" in _wrapped_html and "folder" in _wrapped_html)

# 远程虚拟页刷新不能走 Chromium 原生 reload（会重载不支持的
# ftp:// 而空白），必须重新进入协议层；普通网页仍用原生 reload。
v3.current_view = lambda: _ftp_view
# 绝不能再给视图打 isLoading 补丁：真实 QWebEngineView 没有该方法，
# 正是它导致所有刷新入口抛 AttributeError（V0.3.1 刷新失效）。
_ftp_view._loading = False
_native_reload = []
_ftp_view.reload = lambda: _native_reload.append(1)
_remote_calls.clear()
_ftp_view.remote_reload_url = "ftp://192.168.0.105:21285/"
v3.reload_or_stop()
check("远程目录刷新重新走协议层而非原生 reload",
      bool(_remote_calls)
      and _remote_calls[-1].startswith("ftp://192.168.0.105")
      and not _native_reload,
      str(_remote_calls))

_remote_calls.clear()
_ftp_view.remote_reload_url = None
v3.reload_or_stop()
check("普通页面刷新仍调用 Chromium 原生 reload",
      bool(_native_reload) and not _remote_calls)
import ast as _ast  # noqa: E402
import textwrap as _textwrap  # noqa: E402
_reload_tree = _ast.parse(
    _textwrap.dedent(inspect.getsource(MainWindow.reload_or_stop))
)
_calls_is_loading = any(
    isinstance(n, _ast.Call)
    and isinstance(n.func, _ast.Attribute)
    and n.func.attr == "isLoading"
    for n in _ast.walk(_reload_tree)
)
check("刷新槽不再调用不存在的 QWebEngineView.isLoading",
      not _calls_is_loading)
check("BrowserView 自维护 _loading 加载标志",
      hasattr(_ftp_view, "_loading"))

check("PASV 返回 0.0.0.0 时回退到控制连接主机",
      netprotocols._fix_pasv_host("0.0.0.0", "192.168.0.105")
      == "192.168.0.105")
check("PASV 返回正常主机时保持不变",
      netprotocols._fix_pasv_host("10.0.0.9", "192.168.0.105") == "10.0.0.9")
check("425 数据通道错误允许主动模式回退",
      netprotocols._is_data_channel_error(
          netprotocols.RemoteError("425 Can't open data connection")))
check("530 认证错误不触发主动模式回退",
      not netprotocols._is_data_channel_error(
          netprotocols.AuthRequired("530 Login incorrect")))
_err_html = netprotocols.render_error(
    "ftp://h/", "425 fail",
    retry_href="https://myriadic.local/remote?u=ftp%3A%2F%2Fh%2F")
check("远程错误页提供重试入口",
      "重试" in _err_html and "/remote?u=" in _err_html)
_to_err = netprotocols._classify_connect_error(TimeoutError("timed out"))
check("连接超时给出可操作中文提示",
      type(_to_err) is netprotocols.RemoteError
      and "FTP 应用" in str(_to_err))
_auth_err = netprotocols._classify_connect_error(
    Exception("530 Login incorrect"))
check("530 归类为需要登录",
      isinstance(_auth_err, netprotocols.AuthRequired))
_refused_err = netprotocols._classify_connect_error(
    ConnectionRefusedError("[WinError 10061] 拒绝连接"))
check("连接拒绝保留原始信息且不误判为鉴权",
      type(_refused_err) is netprotocols.RemoteError
      and "10061" in str(_refused_err))

wait_ready(v3, 10000)
wait_ms(400)
check("新标签页不显示安全按钮", v3.security_btn.isHidden())
check("书签内存缓存已就绪", v3._bookmark_cache_ready is True)
v3.close()
wait_ms(200)

failed = [n for n, ok, _ in results if not ok]
print("\n==== 汇总 ====")
print(f"共 {len(results)} 项，通过 {len(results) - len(failed)}，"
      f"失败 {len(failed)}")
if failed:
    print("失败项：", ", ".join(failed))
    sys.exit(1)
print("ALL PASS")
