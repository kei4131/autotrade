@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "V=.venv\Scripts\python.exe"
echo 正在检查 Python 3.11 x64 和安装包…
set "PY=py -3.11"
%PY% -I -c "import sys,struct;sys.exit(0 if sys.version_info[:2]==(3,11) and struct.calcsize('P')==8 else 1)" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -I -c "import sys,struct;sys.exit(0 if sys.version_info[:2]==(3,11) and struct.calcsize('P')==8 else 1)" || goto fail
%PY% -I -B -X utf8 desktop.py verify || goto fail
if not exist "%V%" %PY% -I -m venv .venv
if not exist "%V%" goto fail
"%V%" -I -m pip --isolated --disable-pip-version-check install --no-index --find-links=wheels --only-binary=:all: --require-hashes -r requirements.txt || goto fail
"%V%" -I -m pip check || goto fail
"%V%" -I -B -X utf8 desktop.py check || goto fail
echo 安装完成。请双击 启动模拟盘.bat
echo.
pause
exit /b 0
:fail
echo 操作失败。请检查上方提示，确认完整解压、使用可写目录并已安装 Python 3.11 x64。
pause
exit /b 1
