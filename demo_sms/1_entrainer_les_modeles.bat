@echo off
cd /d "%~dp0"
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\IA_Frugale\.venv\Scripts\python.exe"
if not exist "%PY%" goto introuvable
echo Entrainement des IA A et B : environ 25 minutes. Laisse le PC branche et ne ferme pas cette fenetre.
echo.
"%PY%" entrainer_modeles.py
echo.
pause
exit /b
:introuvable
echo Python du projet introuvable : mets le dossier demo_sms dans le dossier IA_Frugale.
pause
