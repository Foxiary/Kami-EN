@echo off
set PY=python
where python >nul 2>nul || set PY=py -3
if not exist Translation_EN.xlsx (echo [ERROR] Translation_EN.xlsx missing & pause & exit /b 1)
%PY% tools\fit_check.py --xlsx Translation_EN.xlsx --config config.json
echo See sheet Fit_check.
pause
