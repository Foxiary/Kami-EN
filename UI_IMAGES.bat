@echo off
REM UI_IMAGES: text that is painted INTO the UI textures (README BAN 59).
REM   UI_IMAGES.bat            extract (first time only) -> build -> check
REM   UI_IMAGES.bat preview    only write before/after crops to logs\ui_preview (writes no game file)
REM   UI_IMAGES.bat install    as the first form, then copy the patched files into the emulator mod folder:
REM                              Ryujinx  %APPDATA%\Ryujinx\mods\contents\0100B38021590000\eng\romfs\Data   (preferred when it exists)
REM                              Eden     %APPDATA%\eden\load\0100B38021590000\eng\romfs\Data               (otherwise)
REM                            It refuses to copy while Ryujinx is running: the emulator reads mod files while the game
REM                            runs, and mods are only (re)applied when the game is started again.
REM Needs the full XCI (config.json -> ui_images.xci) and the Switch keys the first time only.
setlocal
set PYTHONUTF8=1
if /I "%~1"=="preview" goto :preview
if exist "source\xci_dump\Data\StreamingAssets\TexAB\texture\ui" if exist "source\xci_dump\Data\sharedassets0.assets.resS" goto :build
echo [1/3] extracting the UI textures from the XCI ...
python -I tools\uitex.py extract
if errorlevel 1 goto :fail
:build
echo [2/3] drawing the English into the textures ...
python -I tools\uitex.py build
if errorlevel 1 goto :fail
echo [3/3] re-reading the patched files ...
python -I tools\uitex.py check
if errorlevel 1 goto :fail
if /I "%~1"=="install" goto :install
goto :end
:preview
python -I tools\uitex.py preview
goto :end
:install
set "MODDATA="
if exist "%APPDATA%\Ryujinx\mods\contents" set "MODDATA=%APPDATA%\Ryujinx\mods\contents\0100B38021590000\eng\romfs\Data"
if not defined MODDATA set "MODDATA=%APPDATA%\eden\load\0100B38021590000\eng\romfs\Data"
tasklist /FI "IMAGENAME eq Ryujinx.exe" 2>nul | find /I "Ryujinx.exe" >nul
if not errorlevel 1 (
  echo.
  echo Ryujinx is running - nothing was copied. Close it, run this again, then start the game.
  goto :end
)
if not exist "%MODDATA%\StreamingAssets\TexAB\texture\ui" mkdir "%MODDATA%\StreamingAssets\TexAB\texture\ui"
xcopy /Y /E /I /Q "dist\romfs\Data\StreamingAssets\TexAB\texture\ui" "%MODDATA%\StreamingAssets\TexAB\texture\ui" >nul
if errorlevel 1 goto :fail
if exist "dist\romfs\Data\sharedassets0.assets.resS" copy /Y "dist\romfs\Data\sharedassets0.assets.resS" "%MODDATA%\sharedassets0.assets.resS" >nul
if errorlevel 1 goto :fail
echo Installed to %MODDATA%
echo Start the game again (mods are applied at launch).
goto :end
:fail
echo.
echo FAILED - see the messages above.
:end
pause
