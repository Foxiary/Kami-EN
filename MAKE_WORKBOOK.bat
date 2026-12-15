@echo off
set PY=python
where python >nul 2>nul || set PY=py -3
if not exist "source\Data\resources.assets" (echo [ERROR] source\Data\resources.assets not found & pause & exit /b 1)
%PY% tools\make_workbook.py --res "source\Data\resources.assets" --level0 "source\Data\level0" --kami "data\kami_xung_ho.csv" --variant plain --out Translation_EN.xlsx
if errorlevel 1 (echo [ERROR] make_workbook failed & pause & exit /b 1)
echo Done. Close Excel before translating.
pause
