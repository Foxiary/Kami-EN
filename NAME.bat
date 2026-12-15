@echo off
REM NAME: auto-fix names in one run.
REM 1) fix near-miss spellings, 2) clear cells still missing a name and re-translate only those,
REM 3) final check and fix. Cells still wrong after that stay red.
if not exist Translation_EN.xlsx (echo [ERROR] Translation_EN.xlsx not found & pause & exit /b 1)
set PY=python
where python >nul 2>nul || set PY=py -3
%PY% tools\name_check.py --xlsx Translation_EN.xlsx --kami "data\kami_xung_ho.csv" --extra "data\names_extra.csv" --fix --on-missing clear
for %%F in (logs\name_cleared.txt) do if %%~zF GTR 0 (
  echo Re-translating cells that were missing a name...
  %PY% tools\translate.py --xlsx Translation_EN.xlsx --config config.json --only-ids logs\name_cleared.txt
)
%PY% tools\name_check.py --xlsx Translation_EN.xlsx --kami "data\kami_xung_ho.csv" --extra "data\names_extra.csv" --fix --on-missing mark
pause
