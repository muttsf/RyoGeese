@echo off
setlocal
"%SystemRoot%\System32\chcp.com" 65001 >nul
cd /d "%~dp0" || exit /b 1
echo RyoGeese 正在检查显卡、图像复制和文字识别。无需启动游戏。
"runtime\dotnet\dotnet.exe" "reader\bin\GpuDash.dll" --offline-adapter
if errorlevel 1 (
  echo 自检失败。请检查显卡驱动及安装文件，保留上面的提示。
  pause
  exit /b 1
)
echo 离线自检通过。请再进游戏确认推荐能持续刷新。
pause
exit /b 0
