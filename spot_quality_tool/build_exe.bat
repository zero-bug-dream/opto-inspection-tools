@echo off
rem 光斑质量分析工具 EXE 打包脚本（需先: pip install pyinstaller）
cd /d "%~dp0"

echo [1/2] 打包 GUI 版（无控制台窗口）...
pyinstaller -F -w -n SpotQualityGUI --distpath dist_gui spot_analyzer.py

echo [2/2] 打包 CLI 版（带控制台，供 subprocess 调用）...
pyinstaller -F -c -n SpotQualityCLI --distpath dist_cli spot_analyzer.py

echo.
echo 完成:
echo   GUI版: dist_gui\SpotQualityGUI.exe
echo   CLI版: dist_cli\SpotQualityCLI.exe
pause
