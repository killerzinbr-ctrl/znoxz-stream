@echo off
cd /d "%~dp0"
title zNoXz Stream
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" desktop.py
) else (
    python desktop.py
)