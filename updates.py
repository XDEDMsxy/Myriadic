# -*- coding: utf-8 -*-
"""MyRiadic 版本更新检查。

通过 GitHub Releases API 异步查询最新正式版；网络失败、超时、仓库尚无
Release 等情况一律静默（自动检查时不应打扰用户），手动检查时由调用方
根据 ``failed`` 信号给出提示。

版本号比较容忍 ``V0.1`` / ``v0.1.0`` 这类前缀与位数差异：缺失的修订号
按 0 处理，因此 ``V0.1`` 与 ``v0.1.0`` 视为同一版本。
"""

from __future__ import annotations

import json
import re

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkReply,
    QNetworkRequest,
)

# GitHub 仓库坐标（owner/repo）。如仓库迁移，只需修改这里。
GITHUB_OWNER = "XDEDMsxy"
GITHUB_REPO = "Myriadic"
RELEASES_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
    "/releases/latest"
)
RELEASES_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases"

# 自动检查超时（毫秒）：GitHub 不可达时不长期占用资源。
CHECK_TIMEOUT_MS = 8000


def version_tuple(value: str | None) -> tuple[int, int, int]:
    """把版本字符串归一化为最多三段的数字元组。

    >>> version_tuple("V0.1")
    (0, 1, 0)
    >>> version_tuple("v0.1.0")
    (0, 1, 0)
    >>> version_tuple("release-1.2.3-beta")
    (1, 2, 3)
    """
    numbers = re.findall(r"\d+", str(value or ""))
    parts = [int(n) for n in numbers[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


def is_newer(latest: str | None, current: str | None) -> bool:
    """``latest`` 是否严格新于 ``current``。"""
    return version_tuple(latest) > version_tuple(current)


class UpdateChecker(QObject):
    """单次异步更新检查；一个实例只使用一次（检查完即废弃）。"""

    # 检查成功。info 字段：
    #   available: bool   是否存在比当前更新的正式版
    #   tag/name/body/html_url/published_at: Release 元数据（可能为空）
    finished = Signal(dict)
    # 网络 / 解析失败（含超时、404 无 Release），message 供手动检查提示。
    failed = Signal(str)

    def __init__(self, current_version: str, parent: QObject | None = None):
        super().__init__(parent)
        self._current = current_version
        self._nam = QNetworkAccessManager(self)
        self._reply: QNetworkReply | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)

    def start(self) -> None:
        request = QNetworkRequest(QUrl(RELEASES_API))
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader, "MyRiadic"
        )
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"X-GitHub-Api-Version", b"2022-11-28")
        self._reply = self._nam.get(request)
        self._timer.start(CHECK_TIMEOUT_MS)
        self._reply.finished.connect(self._on_finished)

    def _abort(self) -> None:
        reply = self._reply
        if reply is not None:
            try:
                reply.abort()
            except RuntimeError:
                # 底层 C++ 对象可能已被释放
                pass

    def _on_timeout(self) -> None:
        self._abort()

    def _on_finished(self) -> None:
        self._timer.stop()
        reply = self._reply
        if reply is None:
            self.failed.emit("未获得响应")
            return

        try:
            error = reply.error()
            if error != QNetworkReply.NetworkError.NoError:
                # 404 通常表示仓库尚未发布任何 Release；自动场景应静默。
                self.failed.emit(reply.errorString() or "网络请求失败")
                return

            raw = bytes(reply.readAll()).decode("utf-8", "ignore")
            data = json.loads(raw)
            if not isinstance(data, dict):
                self.failed.emit("返回数据格式不正确")
                return

            tag = str(data.get("tag_name") or data.get("name") or "").strip()
            info = {
                "available": is_newer(tag, self._current),
                "tag": tag,
                "name": str(data.get("name") or tag).strip(),
                "body": str(data.get("body") or "").strip(),
                "html_url": str(data.get("html_url") or RELEASES_PAGE),
                "published_at": str(data.get("published_at") or ""),
            }
            self.finished.emit(info)
        except (ValueError, TypeError, UnicodeError) as exc:
            self.failed.emit(f"解析版本信息失败：{exc}")
        finally:
            reply.deleteLater()
            self._reply = None
