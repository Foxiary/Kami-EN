set PY=python
where python >nul 2>nul || set PY=py -3
%PY% tools\find_system_text.py --res "source\Data\resources.assets" --level0 "source\Data\level0" --meta "source\global-metadata.dat" --out System_texts.xlsx
echo See System_texts.xlsx and docs\IMAGE_UI_report.txt
pause
