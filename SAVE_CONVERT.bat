@echo off
rem Doi con tro "dang doc toi dau" trong file save cho khop ban mod / ban goc (README BAN 60).
rem   SAVE_CONVERT.bat show    "<thu muc save>"
rem   SAVE_CONVERT.bat convert "<thu muc save>" [--from auto^|orig^|mod^|text^|MAP.json] [--to mod^|orig] [--apply]
rem Khong co --apply thi chi in ke hoach. Dong gia lap truoc khi --apply.
chcp 65001 >nul
cd /d "%~dp0"
python -X utf8 tools\save_convert.py %*
