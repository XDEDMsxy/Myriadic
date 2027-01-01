# -*- coding: utf-8 -*-
"""网站证书读取与安全状态判断（V0.3）。

Qt WebEngine 没有直接暴露当前页面的叶子证书链，因此在用户点击地址栏锁形
图标、主动查看证书时，由 Python 对该主机的 443 端口发起一次独立 TLS 握手，
读取对端证书并格式化展示。连接失败不影响网页本身。
"""

from __future__ import annotations

import datetime
from typing import Dict, List, Optional


def _name_list(cert, field) -> List[str]:
    try:
        values = cert.subjectInfo(field)
        result = []
        for item in values or []:
            # PySide6 可能返回 QByteArray / str
            result.append(bytes(item).decode("utf-8", "replace")
                          if not isinstance(item, str) else item)
        return result
    except Exception:
        return []


def _format_dt(value) -> str:
    try:
        if value is None or not value.isValid():
            return "未知"
        dt = value.toPython()
        if isinstance(dt, datetime.datetime):
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        return str(dt)
    except Exception:
        return "未知"


def fetch_cert_info(host: str, port: int = 443,
                    timeout_ms: int = 8000) -> Dict[str, object]:
    """同步获取主机证书。必须在用户主动触发时调用（内部有阻塞等待）。"""
    info: Dict[str, object] = {
        "ok": False, "host": host, "port": port,
        "subject_cn": "", "subject_o": "", "issuer_cn": "", "issuer_o": "",
        "valid_from": "", "valid_to": "", "serial": "", "sha256": "",
        "cipher": "", "bits": "", "protocol": "", "errors": [],
        "expired": False,
    }
    if not host:
        info["errors"] = ["缺少主机名"]
        return info

    try:
        from PySide6.QtNetwork import QSslSocket, QSslCertificate
        from PySide6.QtCore import QCryptographicHash
    except Exception as exc:  # pragma: no cover
        info["errors"] = [f"当前环境不支持 SSL：{exc}"]
        return info

    socket = QSslSocket()
    errors: List[str] = []

    def collect_errors(ssl_errors):
        for err in ssl_errors or []:
            try:
                errors.append(err.errorString())
            except Exception:
                errors.append(str(err))
        # 仅为了读取证书内容；错误已记录并在界面明确标红。
        try:
            socket.ignoreSslErrors()
        except Exception:
            pass

    socket.sslErrors.connect(collect_errors)
    try:
        socket.connectToHostEncrypted(host, int(port))
        if not socket.waitForEncrypted(timeout_ms):
            info["errors"] = errors or [socket.errorString()]
            return info

        cert = socket.peerCertificate()
        if cert is None or cert.isNull():
            info["errors"] = errors or ["服务器未返回证书"]
            return info

        subject_enum = QSslCertificate.SubjectInfo
        CN = subject_enum.CommonName

        def _enum(*names):
            for name in names:
                try:
                    return getattr(subject_enum, name)
                except AttributeError:
                    continue
            return None

        # Qt6 中组织字段枚举名为 Organization；旧资料/部分绑定写作
        # OrganizationName，做兼容，避免取不到枚举导致整张证书失败。
        ORG = _enum("Organization", "OrganizationName")
        info["subject_cn"] = (_name_list(cert, CN) or [""])[0]
        info["subject_o"] = (
            (_name_list(cert, ORG) or [""])[0] if ORG is not None else ""
        )
        info["issuer_cn"] = (
            _name_list(cert, QSslCertificate.SubjectInfo.CommonName) or [""]
        )[0]
        # 颁发者需要单独取 IssuerInfo
        try:
            issuer_cn = cert.issuerInfo(CN)
            issuer_o = cert.issuerInfo(ORG)
            def first(vals):
                vals = list(vals or [])
                if not vals:
                    return ""
                v = vals[0]
                return v if isinstance(v, str) else bytes(v).decode(
                    "utf-8", "replace")
            info["issuer_cn"] = first(issuer_cn)
            info["issuer_o"] = first(issuer_o)
        except Exception:
            pass

        info["valid_from"] = _format_dt(cert.effectiveDate())
        info["valid_to"] = _format_dt(cert.expiryDate())

        try:
            serial = cert.serialNumber()
            if isinstance(serial, str):
                info["serial"] = serial
            else:
                info["serial"] = bytes(serial).hex(":").upper()
        except Exception:
            info["serial"] = ""

        try:
            digest = cert.digest(QCryptographicHash.Algorithm.Sha256)
            info["sha256"] = bytes(digest).hex(":").upper()
        except Exception:
            info["sha256"] = ""

        try:
            cipher = socket.sessionCipher()
            if cipher is not None:
                info["cipher"] = cipher.name()
                info["bits"] = str(cipher.usedBits())
                info["protocol"] = cipher.protocolString()
        except Exception:
            pass

        # 有效期判断
        try:
            expiry = cert.expiryDate()
            if expiry.isValid() and expiry.toPython() < datetime.datetime.now():
                info["expired"] = True
                if "证书已过期" not in errors:
                    errors.append("证书已过期")
        except Exception:
            pass

        info["errors"] = errors
        info["ok"] = True
        # 无 SSL 错误且未过期才视为受信任（主机名匹配由 Qt 校验并体现在 errors）。
        info["trusted"] = not errors and not info["expired"]
        return info
    except Exception as exc:
        info["errors"] = errors + [str(exc)]
        return info
    finally:
        try:
            socket.disconnectFromHost()
        except Exception:
            pass


def security_state(qurl, cert_error: Optional[str] = None) -> Dict[str, str]:
    """根据 URL 与已记录的证书错误返回 (level, 文案, 图标)。

    level: secure / warning / danger / neutral
    """
    try:
        scheme = qurl.scheme().lower()
        host = qurl.host()
    except Exception:
        return {"level": "neutral", "text": "", "icon": ""}

    if scheme == "https":
        if cert_error:
            return {"level": "danger", "text": "证书有问题，连接可能不安全",
                    "icon": "⚠"}
        return {"level": "secure", "text": "连接安全（HTTPS）", "icon": "🔒"}
    if scheme in ("http",):
        return {"level": "warning", "text": "连接不安全（HTTP）", "icon": "⚠"}
    if scheme in ("ftp", "ftps", "sftp"):
        label = {"ftp": "FTP 明文连接", "ftps": "FTPS 加密连接",
                 "sftp": "SFTP 加密连接"}[scheme]
        level = "warning" if scheme == "ftp" else "secure"
        icon = "⚠" if scheme == "ftp" else "🔒"
        return {"level": level, "text": label, "icon": icon}
    return {"level": "neutral", "text": "", "icon": ""}


def cert_html(info: Dict[str, object], host: str) -> str:
    """生成证书详情对话框内的 HTML。"""
    if not info.get("ok"):
        errs = "；".join(info.get("errors") or ["无法建立 TLS 连接"])
        return (
            f"<b style='color:#e5484d'>无法获取 {host} 的证书</b><br><br>"
            f"<span style='color:#888'>{errs}</span><br><br>"
            "网页本身可能仍可访问；该检测是独立连接，失败不代表网页状态。"
        )

    trusted = info.get("trusted")
    if trusted:
        banner = ("<div style='padding:10px 12px;border-radius:8px;"
                  "background:#e7f6ec;color:#1a7f37;font-weight:600'>"
                  "✓ 证书有效，连接受信任</div>")
    else:
        errs = "；".join(info.get("errors") or ["证书不受信任"])
        banner = ("<div style='padding:10px 12px;border-radius:8px;"
                  "background:#fdecec;color:#c0392b;font-weight:600'>"
                  f"⚠ 证书存在问题：{errs}</div>")

    def row(label, value):
        value = str(value or "—")
        return (f"<tr><td style='color:#888;padding:4px 14px 4px 0;"
                f"white-space:nowrap'>{label}</td>"
                f"<td style='padding:4px 0;word-break:break-all'>"
                f"{value}</td></tr>")

    return f"""
    {banner}
    <table style="margin-top:14px;font-size:13px">
      {row("颁发给（CN）", info.get("subject_cn"))}
      {row("组织（O）", info.get("subject_o"))}
      {row("颁发者（CN）", info.get("issuer_cn"))}
      {row("颁发机构（O）", info.get("issuer_o"))}
      {row("有效期起", info.get("valid_from"))}
      {row("有效期止", info.get("valid_to"))}
      {row("序列号", info.get("serial"))}
      {row("SHA-256 指纹", info.get("sha256"))}
      {row("加密套件", f"{info.get('cipher')} ({info.get('bits')} 位)")}
      {row("协议", info.get("protocol"))}
    </table>
    """
