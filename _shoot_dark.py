# -*- coding: utf-8 -*-
"""临时：深色 UI 截图自检。QSettings 隔离到临时 INI，不碰注册表。"""
import os
import pathlib
import sys
import tempfile

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication, QDialog

import myriadic as M
from myriadic import MainWindow

THEME = os.environ.get("MYR_THEME", "深色")
out = pathlib.Path(__file__).parent / ("shots" if THEME == "深色" else "shots_light")
out.mkdir(exist_ok=True)

ini = pathlib.Path(tempfile.mkdtemp(prefix="myr_shoot_")) / "s.ini"


def isolated(*_a, **_k):
    return QSettings(str(ini), QSettings.Format.IniFormat)


M.QSettings = isolated

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
M.init_db()

pre = isolated()
pre.setValue("theme", THEME)
pre.setValue("show_bookmark_bar", True)
pre.sync()

win = MainWindow()
win.resize(1320, 860)
win.show()

loop = QEventLoop()
QTimer.singleShot(3500, loop.quit)
loop.exec()

win.grab().save(str(out / "01_main.png"))
print("saved main")


def wait(ms):
    l = QEventLoop()
    QTimer.singleShot(ms, l.quit)
    l.exec()


def modal_shot(open_call, name, delay=1300):
    def task():
        dlg = QApplication.activeModalWidget()
        if dlg is None:
            ds = [w for w in app.topLevelWidgets()
                  if isinstance(w, QDialog) and w.isVisible()]
            dlg = ds[-1] if ds else None
        if dlg is not None:
            dlg.grab().save(str(out / name))
            print("saved", name)
            dlg.accept()
        else:
            print("NO DIALOG", name)

    QTimer.singleShot(delay, task)
    open_call()
    wait(400)


# 下载面板展开后截主窗口
try:
    win.download_dock.show()
    wait(900)
    win.grab().save(str(out / "02_downloads.png"))
    print("saved downloads")
    win.download_dock.hide()
except Exception as exc:  # noqa: BLE001
    print("download shot failed", exc)

modal_shot(win.open_settings, "03_settings.png")
modal_shot(win.show_bookmark_manager, "04_bookmarks.png")
modal_shot(win.show_history, "05_history.png")
modal_shot(win.show_password_manager, "06_passwords.png")

wait(300)
print("DONE")
os._exit(0)
