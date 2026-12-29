@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if not exist "results\青河洪水过程.html" (
    echo 正在生成四场洪水的离线回放，请稍候...
    py -3.13 main.py review
    if errorlevel 1 (
        echo 生成失败，请按 README.md 检查 Python 3.13 和项目依赖。
        popd
        pause
        exit /b 1
    )
)
start "" "%CD%\results\青河洪水过程.html"
popd
endlocal
