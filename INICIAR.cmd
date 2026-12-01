@echo off
chcp 65001 >nul
title Sistema de Provas
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\corretor.ps1" -Acao Iniciar %*
set "CORRETOR_SAIDA=%errorlevel%"
echo.
pause
exit /b %CORRETOR_SAIDA%
