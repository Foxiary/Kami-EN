@echo off
REM META_FIX: short UI labels that BUILD_PATCH leaves in Japanese ("ロード", "セーブ", "システムデータの読込"...), README BAN 60.
REM Run it AFTER BUILD_PATCH: BUILD_PATCH rewrites dist\romfs\Data\global-metadata.dat from scratch, which undoes this step.
REM   META_FIX.bat            only show what would change in dist\romfs\Data\global-metadata.dat
REM   META_FIX.bat apply      patch dist\romfs\Data\global-metadata.dat (a copy of the old file goes to dist_backup_metafix_<time>)
REM   META_FIX.bat install    as apply, and patch the copy in the Ryujinx mod folder too (only these literals change there;
REM                           if Ryujinx has the file open the bytes are written over it - restart the game to see it)
REM The list of strings is data\metadata_extra.json.
setlocal
set PYTHONUTF8=1
set "MODMETA=%APPDATA%\Ryujinx\mods\contents\0100B38021590000\eng\romfs\Data\Managed\Metadata\global-metadata.dat"
if /I "%~1"=="apply" goto :apply
if /I "%~1"=="install" goto :install
python -I tools\metafix.py
goto :end
:apply
python -I tools\metafix.py --apply
goto :end
:install
if not exist "%MODMETA%" (
  echo No Ryujinx mod copy at %MODMETA%
  goto :end
)
python -I tools\metafix.py --apply --overwrite --target "dist\romfs\Data\global-metadata.dat" --target "%MODMETA%"
:end
pause
