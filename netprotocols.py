# -*- coding: utf-8 -*-
"""FTP / FTPS / SFTP 内置浏览与下载支持（V0.3，实验性）。

背景：Chromium 已彻底移除原生 FTP，Qt WebEngine 无法像旧版 Edge/资源管理器
那样直接打开 ``ftp://``，更不支持 FTPS/SFTP。本模块在 Python 侧用
``ftplib``（FTP / 显式 FTPS）与可选依赖 ``paramiko``（SFTP）完成目录列举和
文件下载，再由界面层渲染成中文 HTML 列表。

本模块尽量不依赖 Qt，目录解析、大小格式化、URL 拆分与 HTML 生成都可离线单测；
真正的网络访问函数为阻塞式，界面层必须放到工作线程中调用。
"""

from __future__ import annotations

import os
import re
import stat
import datetime
import urllib.parse
from html import escape as _esc
from typing import Callable, Dict, List, Optional, Tuple

SCHEMES = ("ftp", "ftps", "sftp")

DEFAULT_PORTS = {"ftp": 21, "ftps": 21, "sftp": 22}

# 目录条目：(名称, 是否目录, 字节数或 None, 修改时间文本)
Entry = Tuple[str, bool, Optional[int], str]


class RemoteError(Exception):
    """连接、列举或传输失败（非鉴权类）。"""


class AuthRequired(RemoteError):
    """需要用户名/密码，或凭据无效。"""


def is_remote_url(url) -> bool:
    """接受字符串或带 scheme() 方法的 QUrl。"""
    try:
        scheme = url.scheme().lower() if hasattr(url, "scheme") else \
            urllib.parse.urlsplit(str(url)).scheme.lower()
    except Exception:
        return False
    return scheme in SCHEMES


def split_remote(url: str) -> Dict[str, object]:
    """拆分远程 URL，路径做 percent-decode，凭据单独保留。"""
    if hasattr(url, "toString"):
        url = url.toString()
    parts = urllib.parse.urlsplit(str(url))
    scheme = (parts.scheme or "ftp").lower()
    path = urllib.parse.unquote(parts.path or "/")
    if not path.startswith("/"):
        path = "/" + path
    return {
        "scheme": scheme,
        "host": parts.hostname or "",
        "port": parts.port or DEFAULT_PORTS.get(scheme, 21),
        "username": urllib.parse.unquote(parts.username or ""),
        "password": urllib.parse.unquote(parts.password or ""),
        "path": path,
    }


def parent_path(path: str) -> str:
    if path in ("", "/"):
        return "/"
    path = path.rstrip("/")
    parent = path.rsplit("/", 1)[0]
    return parent or "/"


def human_size(num: Optional[int]) -> str:
    if num is None:
        return ""
    try:
        size = float(num)
    except (TypeError, ValueError):
        return ""
    if size < 1024:
        return f"{int(size)} B"
    units = ("KB", "MB", "GB", "TB")
    value = size / 1024.0
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


_MONTHS = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05",
    "Jun": "06", "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10",
    "Nov": "11", "Dec": "12",
}

_UNIX_RE = re.compile(
    r"^([dlsbcprwxSTt-]{10})\s+\d+\s+\S+\s+\S+\s+(\d+)\s+"
    r"(\w{3})\s+(\d{1,2})\s+(\d{4}|\d{1,2}:\d{2})\s+(.+)$"
)
_DOS_RE = re.compile(
    r"^(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\s+"
    r"(\d{1,2}:\d{2}(?:\s*[AP]M)?)\s+"
    r"(<DIR>|\d+)\s+(.+)$",
    re.IGNORECASE,
)


def parse_list_line(line: str) -> Optional[Entry]:
    """解析一行 LIST 输出，兼容 Unix 与常见 DOS/IIS 格式。"""
    line = (line or "").strip()
    if not line or line.lower().startswith("total "):
        return None

    m = _UNIX_RE.match(line)
    if m:
        perms, size, month, day, year_or_time, name = m.groups()
        is_dir = perms[0] == "d"
        if " -> " in name:  # 符号链接：显示链接名，去掉箭头目标
            name = name.split(" -> ", 1)[0]
        date = f"{month} {day} {year_or_time}"
        return (name, is_dir, int(size), date)

    m = _DOS_RE.match(line)
    if m:
        date, _time, size_or_dir, name = m.groups()
        is_dir = size_or_dir.upper() == "<DIR>"
        size = None if is_dir else int(size_or_dir)
        return (name, is_dir, size, date)

    # 无法识别的行：至少把名称返回，避免文件“消失”。
    if " " in line:
        name = line.split()[-1]
        return (name, False, None, "")
    return (line, False, None, "")


# ---------------------------------------------------------------------------
# 网络访问（阻塞，需在工作线程调用）
# ---------------------------------------------------------------------------

def list_directory(url: str, password: Optional[str] = None) -> Dict[str, object]:
    """列举目录。

    返回 ``{"type": "dir", "path": ..., "entries": [...]}``；
    若路径实际是文件则返回 ``{"type": "file", "path": ..., "size": ...}``。
    鉴权失败抛 :class:`AuthRequired`，其它失败抛 :class:`RemoteError`。
    """
    info = split_remote(url)
    scheme = info["scheme"]
    if scheme == "sftp":
        return _sftp_list(info, password)
    return _ftp_list(info, password, tls=(scheme == "ftps"))


def download_file(url: str, dest_path: str,
                  password: Optional[str] = None,
                  progress: Optional[Callable[[int, int], None]] = None) -> str:
    """下载单个远程文件到本地路径，progress(已收字节, 总字节或-1)。"""
    info = split_remote(url)
    scheme = info["scheme"]
    if scheme == "sftp":
        return _sftp_download(info, dest_path, password, progress)
    return _ftp_download(info, dest_path, password,
                         tls=(scheme == "ftps"), progress=progress)


def _effective_password(info: Dict[str, object],
                       password: Optional[str]) -> str:
    if password is not None:
        return password
    return str(info.get("password") or "")


def _fix_pasv_host(pasv_host: str, control_host: str) -> str:
    """修正 PASV 应答中的不可达主机地址。

    部分手机/家用 FTP 服务在 227 响应里返回 ``0.0.0.0`` 等通配地址，
    客户端若直接连接会失败；此时回退到控制连接使用的主机。
    """
    if not pasv_host or pasv_host.strip() in ("0.0.0.0", "::", "[::]"):
        return control_host
    return pasv_host


class _PasvHostMixin:
    def makepasv(self):  # noqa: N802 (ftplib API)
        host, port = super().makepasv()
        return _fix_pasv_host(host, self.host), port


def _ftp_classes():
    import ftplib

    class PlainFTP(_PasvHostMixin, ftplib.FTP):
        pass

    class TLSFTP(_PasvHostMixin, ftplib.FTP_TLS):
        pass

    return PlainFTP, TLSFTP


def _is_data_channel_error(exc: BaseException) -> bool:
    """判断是否为“登录成功但数据连接建立/传输失败”，可尝试主动模式。"""
    if isinstance(exc, AuthRequired):
        return False
    if isinstance(exc, (TimeoutError, ConnectionRefusedError,
                        ConnectionResetError, ConnectionAbortedError,
                        EOFError, BrokenPipeError, OSError)):
        return True
    text = str(exc)
    # 425 Can't open data connection；426 Connection closed; transfer aborted
    return "425" in text or "426" in text


_DATA_HINT = (
    "账号验证已通过，但无法建立目录/文件传输的数据连接。"
    "请让手机上的 FTP 应用保持在前台、确认电脑与手机处于同一 Wi-Fi，"
    "并关闭路由器/热点的“AP 隔离”；程序已尝试被动与主动两种模式，"
    "可稍后点“重试”。"
)

_CONNECT_TIMEOUT_HINT = (
    "连接超时：电脑已能访问该地址，但服务器在限定时间内没有完成响应。\n"
    "请确认手机与电脑在同一 Wi-Fi、FTP 应用仍停留在前台且未被系统省电冻结；"
    "若刚刚反复刷新，旧连接可能占满了服务器连接数，可在手机上关闭后重新打开 "
    "FTP 服务，再点下方“重试”。"
)


def _classify_connect_error(exc: BaseException) -> Exception:
    """把控制连接/登录阶段的异常转换为面向用户的中文错误。"""
    text = str(exc)
    low = text.lower()
    if "530" in text or "auth" in low or "login incorrect" in low:
        return AuthRequired(text)
    if (isinstance(exc, TimeoutError) or "timed out" in low
            or "timeout" in low):
        return RemoteError(_CONNECT_TIMEOUT_HINT)
    return RemoteError(text)


def _ftp_connect(info: Dict[str, object], password: Optional[str],
                 tls: bool, passive: bool = True):
    import ftplib

    host = str(info["host"])
    port = int(info["port"])
    user = str(info["username"]) or "anonymous"
    secret = _effective_password(info, password) or "anonymous@myriadic.local"
    plain_cls, tls_cls = _ftp_classes()
    ftp = None
    try:
        cls = tls_cls if tls else plain_cls
        ftp = cls()
        ftp.connect(host, port, timeout=20)
        ftp.login(user, secret)
        try:
            ftp.set_pasv(passive)
        except Exception:
            pass
        if tls:
            # 显式 FTPS：登录后切换到受保护数据通道。
            try:
                ftp.prot_p()
            except Exception:
                pass
        # 尽量使用 UTF-8，失败则退回服务器默认编码。
        try:
            ftp.encoding = "utf-8"
        except Exception:
            pass
        return ftp
    except Exception as exc:  # ftplib 异常类型较多，统一归类
        if ftp is not None:
            try:
                ftp.close()
            except Exception:
                pass
        raise _classify_connect_error(exc) from exc


def _run_ftp(info: Dict[str, object], password: Optional[str], tls: bool, op):
    """执行一次 FTP 操作；数据通道失败时换主动模式重连重试。

    控制连接/登录阶段失败（含超时、530）不做主动模式重试——主动/被动
    只影响登录后的 LIST/RETR 数据连接，重试只会让用户多等一个超时周期。
    """
    try:
        ftp = _ftp_connect(info, password, tls, passive=True)
    except AuthRequired:
        raise
    except Exception:
        raise

    try:
        result = op(ftp)
        _quit_ftp(ftp)
        return result
    except AuthRequired:
        _quit_ftp(ftp)
        raise
    except Exception as first_exc:  # noqa: BLE001
        _quit_ftp(ftp)
        if not _is_data_channel_error(first_exc):
            raise
        # 被动数据通道失败：重新建立控制连接并以主动模式再试一次。
        ftp2 = None
        try:
            ftp2 = _ftp_connect(info, password, tls, passive=False)
            result = op(ftp2)
            _quit_ftp(ftp2)
            return result
        except Exception as second_exc:  # noqa: BLE001
            if ftp2 is not None:
                _quit_ftp(ftp2)
            raise second_exc from first_exc


def _quit_ftp(ftp) -> None:
    try:
        ftp.quit()
    except Exception:
        try:
            ftp.close()
        except Exception:
            pass


def _ftp_list(info, password, tls: bool) -> Dict[str, object]:
    import ftplib

    path = str(info["path"])

    def op(ftp):
        is_dir = True
        try:
            ftp.cwd(path)
        except ftplib.Error:
            is_dir = False

        if not is_dir:
            size = None
            try:
                size = ftp.size(path)
            except Exception:
                pass
            return {"type": "file", "path": path, "size": size}

        lines: List[str] = []
        ftp.retrlines("LIST", lines.append)
        entries = []
        for line in lines:
            parsed = parse_list_line(line)
            if parsed and parsed[0] not in (".", ".."):
                entries.append(parsed)
        entries.sort(key=lambda e: (not e[1], e[0].lower()))
        return {"type": "dir", "path": path, "entries": entries}

    try:
        return _run_ftp(info, password, tls, op)
    except AuthRequired:
        raise
    except Exception as exc:
        if _is_data_channel_error(exc):
            raise RemoteError(f"{_DATA_HINT}\n服务器返回：{exc}") from exc
        raise RemoteError(str(exc)) from exc


def _ftp_download(info, dest_path: str, password, tls: bool,
                  progress) -> str:
    path = str(info["path"])

    def op(ftp):
        total = -1
        try:
            total = ftp.size(path) or -1
        except Exception:
            total = -1
        received = 0
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        with open(dest_path, "wb") as fh:
            def block(data: bytes):
                nonlocal received
                fh.write(data)
                received += len(data)
                if progress:
                    progress(received, total)

            ftp.retrbinary(f"RETR {path}", block, blocksize=65536)
        return dest_path

    try:
        return _run_ftp(info, password, tls, op)
    except Exception as exc:
        if _is_data_channel_error(exc):
            raise RemoteError(f"{_DATA_HINT}\n服务器返回：{exc}") from exc
        raise RemoteError(str(exc)) from exc


def _sftp_transport(info, password):
    try:
        import paramiko
    except ImportError as exc:
        raise RemoteError(
            "SFTP 支持需要 paramiko 组件（打包版应已内置；源码运行请执行 "
            "pip install paramiko）。"
        ) from exc

    host = str(info["host"])
    port = int(info["port"])
    user = str(info["username"]) or ""
    secret = _effective_password(info, password)
    try:
        transport = paramiko.Transport((host, port))
        transport.connect(username=user or None, password=secret or None)
        return transport
    except Exception as exc:
        text = str(exc)
        if "Authentication" in type(exc).__name__ or "auth" in text.lower():
            raise AuthRequired(text) from exc
        raise RemoteError(text) from exc


def _sftp_list(info, password) -> Dict[str, object]:
    import stat as stat_mod

    path = str(info["path"])
    transport = _sftp_transport(info, password)
    try:
        sftp = transport.open_sftp_client()
        try:
            try:
                st = sftp.stat(path)
                is_dir = stat_mod.S_ISDIR(st.st_mode or 0)
            except IOError:
                is_dir = False

            if not is_dir:
                size = None
                try:
                    size = st.st_size
                except Exception:
                    pass
                return {"type": "file", "path": path, "size": size}

            entries: List[Entry] = []
            for attr in sftp.listdir_attr(path):
                mode = attr.st_mode or 0
                name = getattr(attr, "filename", "")
                if name in (".", ".."):
                    continue
                is_dir = stat_mod.S_ISDIR(mode)
                mtime = ""
                try:
                    mtime = datetime.datetime.fromtimestamp(
                        attr.st_mtime
                    ).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass
                entries.append((name, is_dir, attr.st_size, mtime))
            entries.sort(key=lambda e: (not e[1], e[0].lower()))
            return {"type": "dir", "path": path, "entries": entries}
        finally:
            sftp.close()
    except AuthRequired:
        raise
    except Exception as exc:
        raise RemoteError(str(exc)) from exc
    finally:
        try:
            transport.close()
        except Exception:
            pass


def _sftp_download(info, dest_path, password, progress) -> str:
    path = str(info["path"])
    transport = _sftp_transport(info, password)
    try:
        sftp = transport.open_sftp_client()
        try:
            total = -1
            try:
                total = sftp.stat(path).st_size or -1
            except Exception:
                pass
            os.makedirs(os.path.dirname(os.path.abspath(dest_path)),
                        exist_ok=True)

            def callback(done: int, total_bytes: int):
                if progress:
                    progress(done, total_bytes if total_bytes else total)

            sftp.get(path, dest_path, callback=callback)
            return dest_path
        finally:
            sftp.close()
    except Exception as exc:
        raise RemoteError(str(exc)) from exc
    finally:
        try:
            transport.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# HTML 渲染（由界面层 setHtml，base URL 为当前远程地址，相对链接可直接点击）
# ---------------------------------------------------------------------------

def _page_shell(title: str, body: str, theme: str = "light") -> str:
    dark = theme == "dark"
    bg = "#14171f" if dark else "#f5f7fb"
    card = "#1b202b" if dark else "#ffffff"
    fg = "#e9edf6" if dark else "#1f2430"
    muted = "#9aa6bd" if dark else "#7a8194"
    border = "#2c3242" if dark else "#e6eaf2"
    accent = "#4f8cff"
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="{theme}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:{bg}; color:{fg};
    font-family:"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;
    font-size:14px; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:28px 24px 60px; }}
  h1 {{ font-size:18px; margin:0 0 4px; word-break:break-all; }}
  .sub {{ color:{muted}; font-size:12px; margin-bottom:18px; }}
  .card {{ background:{card}; border:1px solid {border}; border-radius:12px;
    overflow:hidden; }}
  table {{ width:100%; border-collapse:collapse; }}
  th, td {{ text-align:left; padding:10px 16px; border-bottom:1px solid {border};
    white-space:nowrap; }}
  th {{ color:{muted}; font-weight:600; font-size:12px; }}
  tr:last-child td {{ border-bottom:none; }}
  td.name {{ white-space:normal; word-break:break-all; }}
  td.size, td.date {{ color:{muted}; width:130px; text-align:right; }}
  a {{ color:{accent}; text-decoration:none; }}
  a:hover {{ text-decoration:underline; }}
  .icon {{ width:22px; display:inline-block; }}
  .state {{ padding:40px 20px; text-align:center; color:{muted}; }}
  .err {{ color:#ff6b6b; }}
  .btn {{ display:inline-block; margin-top:14px; padding:8px 18px;
    background:{accent}; color:#fff !important; border-radius:8px; }}
</style>
</head>
<body><div class="wrap">{body}</div></body></html>"""


def render_loading(url: str, theme: str = "light") -> str:
    body = f"""
    <h1>正在连接远程服务器…</h1>
    <div class="sub">{_esc(url)}</div>
    <div class="card"><div class="state">正在列举目录，请稍候。</div></div>
    """
    return _page_shell("远程目录", body, theme)


def render_notice(url: str, title: str, message: str,
                  theme: str = "light") -> str:
    body = f"""
    <h1>{_esc(title)}</h1>
    <div class="sub">{_esc(url)}</div>
    <div class="card"><div class="state">{_esc(message)}</div></div>
    """
    return _page_shell(title, body, theme)


def render_error(url: str, message: str, theme: str = "light",
                 auth: bool = False, retry_href: Optional[str] = None) -> str:
    tip = ("需要登录或用户名/密码不正确。" if auth else
           "无法访问该地址，请检查主机、端口、协议与网络。")
    message_html = _esc(message).replace("\n", "<br>")
    retry_btn = (
        f'<a class="btn" href="{_esc(retry_href, quote=True)}">重试</a>'
        if retry_href else ""
    )
    body = f"""
    <h1>远程连接失败</h1>
    <div class="sub">{_esc(url)}</div>
    <div class="card"><div class="state err">{_esc(tip)}</div>
      <div class="state" style="padding-top:0">{message_html}</div></div>
    {retry_btn}
    """
    return _page_shell("连接失败", body, theme)


def render_listing(url: str, path: str, entries: List[Entry],
                   theme: str = "light", href_for=None) -> str:
    """渲染目录列表。

    ``href_for`` 可选：接收条目的**绝对远程 URL**（如
    ``ftp://host/dir/file``），返回页面里实际使用的 href。界面层用它把
    ftp/sftp 链接包装成 Chromium 一定能拦截的内部 http 路由；为 None 时
    退回相对链接（便于离线测试与其它调用方）。
    """
    info = split_remote(url)
    scheme_label = {"ftp": "FTP", "ftps": "FTPS（加密）",
                    "sftp": "SFTP（SSH）"}.get(info["scheme"], "远程")
    host_label = f"{info['host']}:{info['port']}"

    # 当前目录的绝对基准 URL，用于拼接子项 / 上级目录。
    parts = urllib.parse.urlsplit(url)
    dir_path = path if str(path).endswith("/") else f"{path}/"
    base_url = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, dir_path, "", "")
    )

    def to_href(abs_remote: str, fallback: str) -> str:
        if href_for is not None:
            try:
                wrapped = href_for(abs_remote)
                if wrapped:
                    return str(wrapped)
            except Exception:
                pass
        return fallback

    rows = []
    if path != "/":
        parent_abs = urllib.parse.urljoin(base_url, "../")
        parent_href = to_href(parent_abs, "../")
        rows.append(
            '<tr><td class="name"><span class="icon">📁</span>'
            f'<a href="{_esc(parent_href, quote=True)}">..（上级目录）</a></td>'
            '<td class="size"></td><td class="date"></td></tr>'
        )
    for name, is_dir, size, date in entries:
        rel = urllib.parse.quote(name) + ("/" if is_dir else "")
        child_abs = urllib.parse.urljoin(base_url, rel)
        href = to_href(child_abs, rel)
        icon = "📁" if is_dir else "📄"
        size_text = "—" if is_dir else human_size(size)
        rows.append(
            f'<tr><td class="name"><span class="icon">{icon}</span>'
            f'<a href="{_esc(href, quote=True)}">{_esc(name)}</a></td>'
            f'<td class="size">{size_text}</td>'
            f'<td class="date">{_esc(date or "")}</td></tr>'
        )

    table = (
        '<div class="card"><table><thead><tr>'
        '<th>名称</th><th class="size">大小</th>'
        '<th class="date">修改时间</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        if rows else
        '<div class="card"><div class="state">此目录为空。</div></div>'
    )
    body = f"""
    <h1>{_esc(path)}</h1>
    <div class="sub">{scheme_label} · {_esc(host_label)}</div>
    {table}
    """
    return _page_shell(path, body, theme)
