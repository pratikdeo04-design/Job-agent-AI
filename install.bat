@echo off
python -m venv venv
call venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
echo Done. Run start.bat
pause
