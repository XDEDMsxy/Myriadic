# MyRiadic Browser

**版本：V0.3.1　|　开发者：Myriadic**

> V0.3.1 修复：
> - **所有页面刷新无效**：PySide6 6.x 的 `QWebEngineView` 没有 `isLoading()`
>   方法，刷新槽每次都抛 `AttributeError`，导致工具栏刷新按钮、`F5`、
>   `Ctrl+R`、右键“重新加载”全部失效；改为用 `loadStarted/loadFinished`
>   自维护加载状态。
> - FTP/SFTP 目录页刷新不再重载不受支持的 `ftp://` 虚拟地址，而是重新进入
>   内置协议层；FTP 数据通道增加 PASV `0.0.0.0` 修正与被动→主动模式回退，
>   失败页给出中文原因和“重试”按钮。
> - FTP/FTPS/SFTP 地址在地址栏与新标签页搜索框回车后空白无反应（在进入内核
>   前由协议层处理，目录链接走内部路由）。
> - 标签关闭 × 不显示（改为自绘关闭按钮）；站点证书全部获取失败（修正 Qt6
>   组织字段枚举名）。

一个用 Python 写的多标签桌面浏览器，基于 **PySide6 + Qt WebEngine**
（Chromium 内核，与新版 Microsoft Edge 同属 Chromium 内核家族）。

## 功能

### 浏览与标签

- **标签栏位于导航栏上方**（Chrome / Edge 式布局），深浅色切换时标签行即时换色
- 网页右键菜单已全部中文化；在图片上可「在新标签页中打开图像 / 将图像另存为 /
  复制图像 / 复制图像链接」
- 地址栏左侧安全标识可查看当前站点证书（主题、颁发者、有效期、指纹、加密套件），
  并区分安全 / HTTP 不安全 / 证书异常
- 地址栏直接输入 `ftp://`、`ftps://`、`sftp://` 可在内置窗口浏览目录并下载文件
  （FTP/FTPS 使用标准库，SFTP 基于 paramiko；凭据仅保存在本次内存中）
- **极简新标签页**：打开即是居中搜索框，默认 Bing，可在页面上一键切换
  Bing / Google / 百度，也可在设置中配置自定义搜索引擎
- 多标签页：新建 / 关闭 / 拖动排序 / 标题与网站图标同步
- 标签右键菜单：重新加载、复制链接、关闭其他 / 右侧标签、
  **在新窗口打开标签**、重开已关闭标签
- `Ctrl+Shift+T` 恢复最近关闭的标签；上次仍开着网页时，启动会**询问是否恢复**
  上次的标签页 / 窗口（仅停留在新标签页时不打扰）
- **多窗口**（`Ctrl+N`）与**无痕窗口**（`Ctrl+Shift+N`，独立内存配置，
  不写历史 / Cookie / 会话）
- 地址栏：自动识别网址或搜索词，历史与书签补全
- 导航：后退、前进、刷新/停止、新标签页

### 书签 / 历史 / 下载

- 书签支持**文件夹嵌套**、新增 / 编辑 / 移动 / 删除；不设常驻书签栏，
  点击工具栏的书签按钮（或右上角 ☰ →「书签」）以弹出菜单访问，文件夹以子菜单展示
- 书签管理器（书签菜单内打开，`Ctrl+Shift+O`）支持树形整理
- 历史记录支持**关键词搜索、单条删除、分页浏览**（不再限制 1000 条）与一键清空
- 下载管理器为**独立窗口**，支持**实时下载速度、剩余时间**显示与
  暂停 / 继续 / 取消 / 重试，并持久化下载记录，可直接打开文件或所在文件夹

### 隐私与安全

- 内置基础**广告 / 跟踪域名拦截**，可在设置中开关并追加自定义规则
- 可设置**退出时自动清除** Cookie、缓存与历史
- **基础密码保管**：登录表单提交时提示保存，密码使用 Windows **DPAPI**
  加密存入本地数据库（仅当前 Windows 用户可解密），下次访问自动填充；
  可在设置中管理 / 删除。它不是专业密码管理器，暂无主密码、跨设备同步与
  复杂表单识别
- 可随时手动清除 Cookie、缓存与历史

### 其他

- 无常驻顶部菜单栏，文件 / 编辑 / 查看 / 历史 / 书签 / 设置 / 帮助等分组
  统一收进右上角 **☰ 主菜单**，常用快捷键保持不变
- **单实例运行**：重复启动时自动聚焦已有窗口，不再开出第二个进程；
  启动首帧使用占位标签，避免“先闪一个空窗口再加载”的跳变
- 启动后自动检查 GitHub Releases 新版本（可在 ☰→帮助→「检查更新」手动检查），
  发现新版时提示并可前往下载；检查失败 / 无新版时静默
- 浅色 / **深色主题**，可跟随系统切换
- 设置中提供**高 DPI 缩放策略**与**软件渲染兼容模式**（关闭 GPU 合成，重启生效），
  用于排查分数缩放下文字裁切、快速拖动地图/云图时的闪烁；URL 高频变化时的书签
  判断已改为内存缓存，减少拖动时的卡顿
- 页内查找（`Ctrl+F`）、页面缩放、全屏、开发者工具（`F12`）
- 导出 PDF、清除 Cookie 与缓存
- Cookie / localStorage / 缓存持久化，登录状态重启后保留

## 直接运行

需要 Python 3.10+（开发环境为 3.13）：

```bash
pip install -r requirements.txt
python myriadic.py
```

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| `Ctrl+T` | 新建标签页 |
| `Ctrl+N` | 新建窗口 |
| `Ctrl+Shift+N` | 新建无痕窗口 |
| `Ctrl+W` | 关闭当前标签 |
| `Ctrl+Shift+T` | 重新打开已关闭标签 |
| `Ctrl+L` / `Alt+D` | 聚焦地址栏 |
| `Ctrl+D` | 添加/移除书签 |
| `Ctrl+Shift+B` | 弹出书签菜单 |
| `Ctrl+Shift+O` | 书签管理器 |
| `Ctrl+F` | 页内查找 |
| `Ctrl+H` | 历史记录 |
| `Ctrl+P` | 导出为 PDF |
| `Ctrl +/- / 0` | 放大 / 缩小 / 重置缩放 |
| `F5` | 刷新 |
| `F11` | 全屏 |
| `F12` | 开发者工具 |
| `Alt+←/→` | 后退/前进 |

## 数据位置

- Windows：`%APPDATA%\MyRiadic\`
  - `myriadic.db`：书签（含文件夹）、历史、下载记录、加密密码
  - `newtab.html`：当前引擎渲染后的新标签页
  - `webdata\`：Cookie、缓存、本地存储（Chromium 在 Windows 下通过
    DPAPI 保护 Cookie 等敏感数据）

## 打包 exe

一键脚本（默认 **onedir 目录版**，启动更快，也是安装包使用的形态）：

```bat
build.bat
```

或手动执行：

```bash
python make_icon.py
pyinstaller --noconfirm --clean --windowed --name MyRiadic ^
  --icon assets\myriadic.ico ^
  --add-data "newtab.html;." ^
  --version-file version_info.txt ^
  myriadic.py
```

产物为 `dist\MyRiadic\MyRiadic.exe`（依赖位于同目录 `_internal`，
整体拷贝该文件夹即可使用）。

如需**单文件便携版**（只有一个 exe，但每次启动需自解压、启动较慢），
在命令中加入 `--onefile`，产物为 `dist\MyRiadic.exe`。

> 启动优化：界面骨架会先显示，Chromium 内核初始化、书签/补全查询与会话
> 恢复延迟到首帧后执行；数据库启用 WAL 降低写历史时的磁盘等待。
> 安装包采用 onedir 展开形态，避免单文件版每次启动解压约 200MB 到临时目录。

## 生成 Windows 安装包

使用 [Inno Setup 6](https://jrsoftware.org/isdl.php)：

1. （可选，已随仓库提供）若需重新生成简体中文语言包：
   `python make_chinese_isl.py`
2. 用 Inno Setup Compiler 打开 `installer.iss` 并编译，或命令行：

   ```bat
   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
   ```

3. 产物：`installer\MyRiadic_V0.3.1_Setup.exe`
   （含开始菜单、可选桌面快捷方式与卸载程序，发布者为 Myriadic）

## 源码结构

```
MyRiadic/
├── myriadic.py            # 浏览器主程序（窗口、标签、书签/历史/下载等）
├── theme.py               # 浅色/深色主题样式
├── privacy.py             # 广告拦截、DPAPI 加解密、表单填充脚本
├── newtab.html            # 内置新标签页（搜索框 + 引擎切换）
├── requirements.txt
├── make_icon.py           # 生成应用图标
├── make_chinese_isl.py    # 生成简体中文安装语言包
├── version_info.txt       # exe 版本资源（V0.3.1 / Myriadic）
├── netprotocols.py        # FTP / FTPS / SFTP 目录与下载
├── certs.py               # 站点证书读取与安全状态
├── render_compat.py       # 高 DPI 与 Chromium 合成参数
├── installer.iss          # Inno Setup 安装包脚本
├── build.bat              # 一键打包脚本
├── docs/
│   └── 内核迁移评估.md     # WebView2 / Electron / CEF 迁移对比
├── assets/myriadic.ico    # 应用图标
└── Languages/             # 安装向导简体中文语言
```

## 关于扩展与内核迁移

MyRiadic 基于通用 Chromium 控件自研外壳，不含微软账号同步、IE 模式、
Copilot、Edge 扩展商店等微软专有服务。Qt WebEngine 对 Chrome 扩展支持有限；
是否迁移到 WebView2 / Electron / CEF 的完整对比见
[`docs/内核迁移评估.md`](docs/内核迁移评估.md)。
