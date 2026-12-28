@echo off
cd /d "%~dp0"
if not exist streamlit_ui\.venv\Scripts\python.exe (
 echo Complete the Streamlit setup in README.md first.
 pause
 exit /b 1
)
streamlit_ui\.venv\Scripts\python.exe streamlit_ui\launch.py
if errorlevel 1 pause
