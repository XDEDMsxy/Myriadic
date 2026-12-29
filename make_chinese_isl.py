# -*- coding: utf-8 -*-
"""
从 Inno Setup 自带的繁体中文语言包生成简体中文语言文件，
并修正 LanguageID / 代码页 / 语言名称。

依赖：pip install opencc-python-reimplemented
输出：Languages/ChineseSimplified.isl（供 installer.iss 引用）
"""

from pathlib import Path
import re

from opencc import OpenCC

SRC = Path(
    r"C:\Program Files (x86)\Inno Setup 6\Languages\ChineseTraditional.isl"
)
DST = (
    Path(__file__).resolve().parent
    / "Languages"
    / "ChineseSimplified.isl"
)


def main() -> None:
    raw = SRC.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp950"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")

    # tw2sp：台湾繁体 -> 大陆简体（含常用术语转换）
    text = OpenCC("tw2sp").convert(text)

    text = re.sub(
        r"^LanguageName=.*$",
        "LanguageName=<7b80><4f53><4e2d><6587>",  # “简体中文”码位转义
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"^LanguageID=.*$", "LanguageID=$0804", text, flags=re.MULTILINE
    )
    text = re.sub(
        r"^LanguageCodepage=.*$",
        "LanguageCodepage=936",
        text,
        flags=re.MULTILINE,
    )
    text = text.replace("Chinese (Traditional)", "Chinese (Simplified)")

    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_text(text, encoding="utf-8-sig")
    print(f"简体语言包已生成：{DST}（{len(text)} 字符）")


if __name__ == "__main__":
    main()
