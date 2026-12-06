@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set ANONYMIZED_TELEMETRY=false
cd /d "%~dp0"
title Revisor de Classroom (no cierres esta ventana mientras usas el panel)
".venv\Scripts\python.exe" panel.py
