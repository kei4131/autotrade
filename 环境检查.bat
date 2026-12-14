@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "V=.venv\Scripts\python.exe"
if not exist "%V%" goto fail
"%V%" -I -B -X utf8 desktop.py check || goto fail
echo.
pause
exit /b 0
:fail
echo 操作失败。请检查上方提示，确认完整解压、使用可写目录并已安装 Python 3.11 x64。
pause
exit /b 1
