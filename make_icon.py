# -*- coding: utf-8 -*-
"""生成 MyRiadic 多尺寸应用图标 assets/myriadic.ico（同时输出 PNG）。"""

from pathlib import Path

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import (
    QGuiApplication, QImage, QPainter, QColor, QFont, QLinearGradient,
)
from PIL import Image

SIZE = 256


def main() -> None:
    app = QGuiApplication([])  # noqa: F841（绘制文字需要 GUI 字体引擎）

    out_dir = Path(__file__).resolve().parent / "assets"
    out_dir.mkdir(exist_ok=True)
    png_path = out_dir / "myriadic.png"
    ico_path = out_dir / "myriadic.ico"

    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    gradient = QLinearGradient(0, 0, SIZE, SIZE)
    gradient.setColorAt(0.0, QColor("#4f8cff"))
    gradient.setColorAt(1.0, QColor("#7b5cff"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(
        QRectF(SIZE * 0.06, SIZE * 0.06, SIZE * 0.88, SIZE * 0.88),
        SIZE * 0.24, SIZE * 0.24,
    )

    painter.setPen(QColor("white"))
    font = QFont("Segoe UI", int(SIZE * 0.46), QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(
        QRectF(0, 0, SIZE, SIZE), Qt.AlignmentFlag.AlignCenter, "M"
    )
    painter.end()

    img.save(str(png_path), "PNG")

    pil_image = Image.open(png_path).convert("RGBA")
    pil_image.save(
        ico_path,
        format="ICO",
        sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)],
    )
    print(f"图标已生成：{ico_path}")


if __name__ == "__main__":
    main()
