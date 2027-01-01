# -*- coding: utf-8 -*-
"""临时复现：运行时切换主题时标签栏刷新、书签栏可见性/几何。"""
import pathlib
import sys
import tempfile

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

import myriadic as M
from myriadic import MainWindow

out = pathlib.Path(__file__).parent / "shots"
out.mkdir(exist_ok=True)
ini = pathlib.Path(tempfile.mkdtemp(prefix="myr_repro_")) / "r.ini"


def isolated(*_a, **_k):
    return QSettings(str(ini), QSettings.Format.IniFormat)


M.QSettings = isolated

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
M.init_db()

win = MainWindow()
win.resize(1320, 860)
win.show()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


wait(3000)


def geom(name):
    bb = win.bookmark_bar
    tb = win.tabs.tabBar()
    print(f"[{name}] bookmark visible={bb.isVisible()} "
          f"y={bb.y()} h={bb.height()} geom={bb.geometry().getRect()} | "
          f"tabbar y={tb.y()} h={tb.height()} geom={tb.geometry().getRect()}")


geom("light-start")
win.grab().save(str(out / "repro_0_light.png"))

win.settings.setValue("theme", "深色")
win.apply_theme()
win.refresh_all_ntp()
wait(900)
geom("to-dark")
win.grab().save(str(out / "repro_1_dark.png"))

win.settings.setValue("theme", "浅色")
win.apply_theme()
win.refresh_all_ntp()
wait(900)
geom("to-light")
win.grab().save(str(out / "repro_2_light.png"))

# 模拟 Ctrl+Shift+B 隐藏再显示书签栏
win.toggle_bookmark_bar_action.setChecked(False)
wait(300)
geom("bm-hidden")
win.toggle_bookmark_bar_action.setChecked(True)
wait(500)
geom("bm-shown")
win.grab().save(str(out / "repro_3_bm_restored.png"))

print("DONE")
import os
os._exit(0)
