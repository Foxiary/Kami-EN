@echo off
REM BUILD_PATCH: writes resources.assets + level0 + global-metadata.dat (if found) into dist\romfs\Data
if not exist "source\Data\resources.assets" (echo [ERROR] source\Data\resources.assets not found & pause & exit /b 1)
set PY=python
where python >nul 2>nul || set PY=py -3
set META=
if exist "source\global-metadata.dat" set META=--meta "source\global-metadata.dat"
if exist "source\Data\global-metadata.dat" set META=--meta "source\Data\global-metadata.dat"
%PY% tools\build_patch.py --res "source\Data\resources.assets" --level0 "source\Data\level0" --xlsx Translation_EN.xlsx --config config.json --variant plain %META% --out "dist\romfs\Data"
if errorlevel 1 (echo [ERROR] build failed & pause & exit /b 1)
echo Build done. Key errors: logs\build_errors.txt ; metadata report: logs\metadata_patch_report.txt
pause
