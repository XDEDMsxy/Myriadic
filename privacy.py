# -*- coding: utf-8 -*-
"""
隐私与安全子系统（V0.1 新增）
============================

* :class:`AdBlockInterceptor` —— 基于域名后缀的广告 / 跟踪请求拦截器。
* :func:`encrypt_secret` / :func:`decrypt_secret` —— Windows 下使用 DPAPI
  （CryptProtectData，绑定当前 Windows 用户）加密密码；非 Windows 平台
  退化为 Base64 混淆（仅保证不被肉眼直接看到，并非强加密）。
* 页面表单捕获 / 自动填充注入脚本。

说明：这是“基础版”隐私能力，不是专业密码管理器，也不替代 uBlock 等
完整过滤引擎（不支持 cosmetic 过滤、元素隐藏规则与复杂正则）。
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import json
import sys
from urllib.parse import urlparse

from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor

# 少量常见广告 / 分析 / 跟踪域名（后缀匹配，命中其子域也拦截）。
# 保持克制，避免误杀正常登录与支付流程；可在设置中关闭或追加自定义规则。
DEFAULT_BLOCK_DOMAINS = {
    "doubleclick.net",
    "googleadservices.com",
    "googlesyndication.com",
    "google-analytics.com",
    "googletagmanager.com",
    "googletagservices.com",
    "adservice.google.com",
    "scorecardresearch.com",
    "quantserve.com",
    "hotjar.com",
    "mixpanel.com",
    "segment.io",
    "segment.com",
    "cnzz.com",
    "umeng.com",
    "umeng.co",
    # 注意：不要加入 bdstatic.com —— 它是百度静态资源 CDN，
    # 整域拦截会导致百度搜索页面脚本/样式/图片异常（BUG-011）。
}

CONSOLE_PREFIX = "__MYRIADIC_PW__"


def normalize_domain(line: str) -> str:
    """把用户输入的 URL / 域名规则归一化为纯主机名。"""
    text = (line or "").strip().lower()
    if not text or text.startswith("#"):
        return ""
    if "://" in text:
        text = urlparse(text).hostname or ""
    else:
        text = text.split("/", 1)[0].split("?", 1)[0]
    return text.strip().lstrip(".")


class AdBlockInterceptor(QWebEngineUrlRequestInterceptor):
    """按域名黑名单拦截子资源请求。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = True
        self._domains: set[str] = set(DEFAULT_BLOCK_DOMAINS)

    def configure(self, enabled: bool, custom_rules: str = "") -> None:
        self.enabled = bool(enabled)
        domains = set(DEFAULT_BLOCK_DOMAINS)
        for line in (custom_rules or "").splitlines():
            domain = normalize_domain(line)
            if domain:
                domains.add(domain)
        self._domains = domains

    def interceptRequest(self, info) -> None:  # noqa: N802 (Qt API)
        if not self.enabled:
            return
        try:
            host = (info.requestUrl().host() or "").lower()
        except Exception:  # pragma: no cover - 防御性
            return
        if not host:
            return
        for domain in self._domains:
            if host == domain or host.endswith("." + domain):
                info.block(True)
                return


# ---------------------------------------------------------------------------
# DPAPI 密码加密
# ---------------------------------------------------------------------------

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wt.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_call(data: bytes, encrypt: bool) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    pointer_t = ctypes.POINTER(ctypes.c_char)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.c_wchar_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wt.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(ctypes.c_wchar_p),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wt.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    # create_string_buffer 自动预留结尾 NUL；cbData 仍取原始长度
    buffer_in = ctypes.create_string_buffer(data)
    blob_in = _DATA_BLOB(len(data), ctypes.cast(buffer_in, pointer_t))
    blob_out = _DATA_BLOB()

    if encrypt:
        ok = crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out),
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out),
        )
    if not ok:
        raise ctypes.WinError()
    try:
        length = int(blob_out.cbData)
        return ctypes.string_at(blob_out.pbData, length)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def encrypt_secret(plaintext: str) -> bytes:
    """加密明文密码。Windows 使用 DPAPI；其它平台退化为 Base64。"""
    if plaintext is None:
        plaintext = ""
    raw = plaintext.encode("utf-8")
    if sys.platform == "win32":
        return b"DPAPI:" + _dpapi_call(raw, True)
    return b"B64:" + base64.b64encode(raw)


def decrypt_secret(blob: bytes) -> str:
    """解密 :func:`encrypt_secret` 产生的字节串。"""
    if not blob:
        return ""
    if isinstance(blob, str):
        blob = blob.encode("latin-1", errors="ignore")
    try:
        if blob.startswith(b"DPAPI:"):
            return _dpapi_call(blob[6:], False).decode("utf-8")
        if blob.startswith(b"B64:"):
            return base64.b64decode(blob[4:]).decode("utf-8")
        # 兼容早期直接存储的明文（V0.1 之前并未实现密码库，仅作兜底）
        return blob.decode("utf-8", errors="ignore")
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# 页面脚本
# ---------------------------------------------------------------------------

# 捕获登录表单提交：找到密码框与同表单的用户名框，通过 console 前缀回传。
CAPTURE_JS = r"""
(function () {
    if (window.__myriadicPwHooked) return;
    window.__myriadicPwHooked = true;
    function findUserInput(form, pwd) {
        var candidates = [];
        var inputs = form ? form.querySelectorAll('input')
                          : document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            var el = inputs[i];
            if (el === pwd || el.type === 'password' || el.type === 'hidden'
                || el.type === 'submit' || el.type === 'button') continue;
            if (el.type === 'text' || el.type === 'email' || el.type === 'tel'
                || el.type === '' || el.type === 'number') {
                candidates.push(el);
            }
        }
        if (!candidates.length) return null;
        for (var j = 0; j < candidates.length; j++) {
            var n = ((candidates[j].name || '') + ' ' +
                     (candidates[j].id || '') + ' ' +
                     (candidates[j].autocomplete || '')).toLowerCase();
            if (n.indexOf('user') >= 0 || n.indexOf('name') >= 0 ||
                n.indexOf('email') >= 0 || n.indexOf('account') >= 0 ||
                n.indexOf('手机') >= 0 || n.indexOf('用户') >= 0) {
                return candidates[j];
            }
        }
        return candidates[0];
    }
    function report(pwd) {
        try {
            var form = pwd.form;
            var userEl = findUserInput(form, pwd);
            var payload = {
                u: userEl ? userEl.value : '',
                p: pwd.value,
                h: location.hostname
            };
            if (payload.p) {
                console.log('__MYRIADIC_PW__' + JSON.stringify(payload));
            }
        } catch (e) {}
    }
    document.addEventListener('submit', function (e) {
        try {
            var form = e.target;
            if (!form || !form.querySelectorAll) return;
            var pwds = form.querySelectorAll('input[type=password]');
            for (var i = 0; i < pwds.length; i++) report(pwds[i]);
        } catch (err) {}
    }, true);
    document.addEventListener('change', function (e) {
        var t = e.target;
        if (t && t.type === 'password' && t.value) report(t);
    }, true);
})();
"""


def fill_credentials_js(username: str, password: str) -> str:
    """生成在页面中填充已保存凭据的脚本（触发框架可识别的 input 事件）。"""
    data = json.dumps({"u": username or "", "p": password or ""})
    return r"""
(function (cred) {
    function setValue(el, value) {
        if (!el) return;
        var proto = el.tagName === 'TEXTAREA'
            ? window.HTMLTextAreaElement.prototype
            : window.HTMLInputElement.prototype;
        var setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
        setter.call(el, value);
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
    }
    var pwds = document.querySelectorAll('input[type=password]');
    if (!pwds.length) return;
    var pwd = pwds[0];
    var form = pwd.form;
    var userEl = null;
    if (form) {
        var inputs = form.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            var el = inputs[i];
            if (el === pwd || el.type === 'password' || el.type === 'hidden'
                || el.type === 'submit' || el.type === 'button') continue;
            if (el.type === 'text' || el.type === 'email' || el.type === 'tel'
                || el.type === '' || el.type === 'number') { userEl = el; break; }
        }
    }
    if (cred.u && userEl) setValue(userEl, cred.u);
    if (cred.p) setValue(pwd, cred.p);
})(%s);
""" % data
