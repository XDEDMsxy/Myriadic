# -*- coding: utf-8 -*-
"""临时：验证顶部菜单栏移除后的 UI（工具栏上移 + ☰ 完整主菜单）。"""
import pathlib
import sys
import tempfile

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

import myriadic as M
from myriadic import MainWindow

THEME = sys.argv[1] if len(sys.argv) > 1 else "深色"
out = pathlib.Path(__file__).parent / "shots_menu"
out.mkdir(exist_ok=True)

tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="myr_menu_"))
data_dir = tmp_root / "data"
data_dir.mkdir(exist_ok=True)
M.DATA_DIR = data_dir
M.DB_PATH = data_dir / "myriadic.db"
ini = tmp_root / "s.ini"


def isolated(*_a, **_k):
    return QSettings(str(ini), QSettings.Format.IniFormat)


M.QSettings = isolated

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
M.init_db()
isolated().setValue("theme", THEME)

win = MainWindow()
win.resize(1320, 860)
win.show()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


wait(3200)
win.grab().save(str(out / f"main_{THEME}.png"))

btn = win.menu_btn
win.main_menu.popup(btn.mapToGlobal(btn.rect().bottomLeft()))
wait(800)
app.primaryScreen().grabWindow(0).save(str(out / f"menu_{THEME}.png"))
win.main_menu.grab().save(str(out / f"menu_only_{THEME}.png"))
print("groups=", [a.text() for a in win.main_menu.actions() if a.menu()])
win.main_menu.hide()
wait(200)
print("DONE")
import os
os._exit(0)
