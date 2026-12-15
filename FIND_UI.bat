set PY=python
where python >nul 2>nul || set PY=py -3
%PY% tools\find_ui.py "source\Data\level0"
pause
