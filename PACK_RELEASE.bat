@echo off
REM PACK_RELEASE: pack dist\romfs into release\KamiEN-v<version>.zip (+ SHA256SUMS, offset_map.json).
REM   PACK_RELEASE.bat 0.1.0-test
REM Run BUILD_PATCH, META_FIX apply and UI_IMAGES first; the script refuses to pack a stale build.
setlocal
set PYTHONUTF8=1
if "%~1"=="" (
  echo Usage: PACK_RELEASE.bat ^<version^>   for example 0.1.0-test
  goto :end
)
python -I tools\PACK_RELEASE.py --version %1
:end
pause
