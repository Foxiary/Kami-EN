@echo off
REM FIX_WORKBOOK: sua Translation_EN.xlsx (nhan nguoi noi %%name%%, the <tips>, tieu de Dictionary_items, so thu tu thua). Tu sao luu truoc khi ghi.
set PY=python
where python >nul 2>nul || set PY=py -3
if not exist Translation_EN.xlsx (echo [ERROR] Translation_EN.xlsx missing & pause & exit /b 1)
set RES=
if exist "source\Data\resources.assets" set RES=--res "source\Data\resources.assets"
%PY% tools\fix_workbook.py --xlsx Translation_EN.xlsx %RES%
echo Done. Backup: Translation_EN.backup_*.xlsx
pause
