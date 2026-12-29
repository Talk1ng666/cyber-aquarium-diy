@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   赛博鱼缸 25.4mm 棱镜版 - 一键生成一盘 3MF
echo ============================================
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "tools\build_plate.py"
) else (
    python "tools\build_plate.py"
)
set RC=%errorlevel%
if not "%RC%"=="0" (
    echo.
    echo 运行未成功，请确认电脑已安装 Python 3，或检查网络能否访问 GitHub。
)
echo.
pause