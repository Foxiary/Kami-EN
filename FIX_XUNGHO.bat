@echo off
set PY=python
where python >nul 2>nul || set PY=py -3
if not exist Translation_EN.xlsx (echo [ERROR] Translation_EN.xlsx missing & pause & exit /b 1)
%PY% tools\fix_xungho.py --xlsx Translation_EN.xlsx --kami "data\kami_xung_ho.csv"
echo See sheet XungHo_log in Excel.
pause
