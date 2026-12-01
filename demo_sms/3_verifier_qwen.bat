@echo off
cd /d "%~dp0"
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\IA_Frugale\.venv\Scripts\python.exe"
if not exist "%PY%" goto introuvable
"%PY%" verifier_qwen.py
echo.
pause
exit /b
:introuvable
echo Python du projet introuvable : mets le dossier demo_sms dans le dossier IA_Frugale.
pause
