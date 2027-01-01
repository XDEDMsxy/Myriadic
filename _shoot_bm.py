# -*- coding: utf-8 -*-
"""临时：验证书签栏移除后的 UI（工具栏按钮 + 弹出菜单）。

QSettings 与 DATA_DIR/DB 全部隔离到临时目录，不碰真实配置和书签库。
用法：python _shoot_bm.py [浅色|深色]
"""
import os
import pathlib
import sys
import tempfile

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

import myriadic as M
from myriadic import MainWindow, now_str

THEME = sys.argv[1] if len(sys.argv) > 1 else "深色"
out = pathlib.Path(__file__).parent / "shots_bm"
out.mkdir(exist_ok=True)

tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="myr_bm_"))
ini = tmp_root / "s.ini"
data_dir = tmp_root / "data"
data_dir.mkdir(exist_ok=True)

M.DATA_DIR = data_dir
M.DB_PATH = data_dir / "myriadic.db"


def isolated(*_a, **_k):
    return QSettings(str(ini), QSettings.Format.IniFormat)


M.QSettings = isolated

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
M.init_db()

# 造示例书签：一个文件夹 + 根目录书签
with M.get_db() as conn:
    cur = conn.execute(
        "INSERT INTO bookmark_folders(name, parent_id, created_at) "
        "VALUES (?, NULL, ?)",
        ("常用文件夹", now_str()),
    )
    folder_id = cur.lastrowid
    for title, url, pid in [
        ("Bing", "https://www.bing.com/", None),
        ("GitHub", "https://github.com/", None),
        ("文件夹内示例", "https://example.com/", folder_id),
    ]:
        conn.execute(
            "INSERT INTO bookmarks(title, url, created_at, parent_id) "
            "VALUES (?, ?, ?, ?)",
            (title, url, now_str(), pid),
        )

pre = isolated()
pre.setValue("theme", THEME)
pre.sync()

win = MainWindow()
win.resize(1320, 860)
win.show()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


wait(3200)
win.grab().save(str(out / f"main_{THEME}.png"))
print("saved main", THEME)

# 弹出书签菜单，截全屏（QMenu 是独立顶层，窗口 grab 不含它）
btn = win.bookmarks_btn
pos = btn.mapToGlobal(btn.rect().bottomLeft())
win.bookmarks_menu.popup(pos)
wait(800)
screen = app.primaryScreen()
screen.grabWindow(0).save(str(out / f"menu_{THEME}.png"))
win.bookmarks_menu.grab().save(str(out / f"menu_only_{THEME}.png"))
print("saved menu", THEME, "actions=",
      len(win.bookmarks_menu.actions()))
win.bookmarks_menu.hide()

wait(300)
print("DONE")
os._exit(0)
