@echo off
REM DICT_LINK: dong bo ban dich tu dien vao sheet Dictionary, roi lien ket voi global-metadata.dat
REM Can: Translation_EN.xlsx cung thu muc voi file nay, va global-metadata.dat o source\Data (hoac source)
set PY=python
where python >nul 2>nul
if errorlevel 1 set PY=py -3

if not exist Translation_EN.xlsx (
  echo [ERROR] Khong thay Translation_EN.xlsx trong thu muc hien tai
  pause
  exit /b 1
)

set META=
if exist "source\Data\global-metadata.dat" set META=source\Data\global-metadata.dat
if exist "source\global-metadata.dat" set META=source\global-metadata.dat
if "%META%"=="" (
  echo [ERROR] Khong thay global-metadata.dat trong source\Data hoac source
  pause
  exit /b 1
)

echo Dang dong bo va lien ket tu dien tu %META% ...
%PY% tools\dict_sync.py --xlsx Translation_EN.xlsx --meta "%META%"
if errorlevel 1 (
  echo [ERROR] dict_sync loi, xem thong bao phia tren
  pause
  exit /b 1
)
echo Xong. Mo Translation_EN.xlsx kiem tra sheet Dictionary_items.
pause
