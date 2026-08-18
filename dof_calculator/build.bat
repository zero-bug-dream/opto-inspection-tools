@echo off
REM Build DOF calculator into single-file EXEs (run in this folder)
echo Installing pyinstaller ...
pip install pyinstaller
echo.
echo [1/2] Building GUI version (no console window) ...
pyinstaller -F -w -n DOFCalc dof_calculator.py
echo.
echo [2/2] Building CLI version (with console, for subprocess calls) ...
pyinstaller -F -c -n DOFCalcCLI dof_calculator.py
echo.
echo Done. Output: dist\DOFCalc.exe (GUI) and dist\DOFCalcCLI.exe (CLI)
pause
