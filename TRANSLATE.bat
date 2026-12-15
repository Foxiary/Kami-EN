@echo off
set PY=python
where python >nul 2>nul || set PY=py -3
if not exist ".env" (echo [ERROR] .env missing - copy .env.example to .env and fill the keys & pause & exit /b 1)
if not exist Translation_EN.xlsx (echo [ERROR] Translation_EN.xlsx missing - run MAKE_WORKBOOK first & pause & exit /b 1)
%PY% tools\translate.py --xlsx Translation_EN.xlsx --config config.json
echo Done. See logs\translate_failed.txt for failed rows.
pause
