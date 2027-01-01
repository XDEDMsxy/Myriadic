@echo off
chcp 65001 >nul
setlocal

echo ============================================
echo   MyRiadic V0.3.1 build script
echo ============================================

echo [1/3] 安装/检查依赖...
python -m pip install -r requirements.txt pyinstaller pillow || goto :error

echo [2/3] 生成应用图标...
python make_icon.py || goto :error

echo [3/3] PyInstaller 打包目录版（onedir，启动更快，供安装包使用）...
pyinstaller --noconfirm --clean --windowed --name MyRiadic ^
  --icon assets\myriadic.ico ^
  --add-data "newtab.html;." ^
  --version-file version_info.txt ^
  myriadic.py || goto :error

echo.
echo 构建完成：dist\MyRiadic\MyRiadic.exe
echo 如需“单文件便携版”，请在上述命令中加入 --onefile。
echo 如需安装包，请使用 Inno Setup 编译 installer.iss（打包 dist\MyRiadic 目录）。
goto :eof

:error
echo 构建失败，请查看上方日志。
exit /b 1
