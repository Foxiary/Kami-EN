@echo off
REM BUILD_AND_INSTALL: build, apply META_FIX, then copy into the Eden mod folder (close the game first).
REM The game reads level0 from Data\ and the metadata from Data\Managed\Metadata\ (dist keeps them elsewhere).
REM The images (UI_IMAGES.bat) and the resS file are not copied here: use UI_IMAGES.bat install for those.
call BUILD_PATCH.bat
python -I tools\metafix.py --apply
set MOD=%APPDATA%\eden\load\0100B38021590000\eng\romfs\Data
if not exist "%MOD%\Managed\Metadata" mkdir "%MOD%\Managed\Metadata"
copy /Y "dist\romfs\Data\resources.assets" "%MOD%\resources.assets" >nul
copy /Y "dist\romfs\level0" "%MOD%\level0" >nul
if exist "dist\romfs\Data\global-metadata.dat" copy /Y "dist\romfs\Data\global-metadata.dat" "%MOD%\Managed\Metadata\global-metadata.dat" >nul
echo Installed to %MOD%
pause
