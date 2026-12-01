@echo off
chcp 65001 >nul
title Sistema de Provas - Local
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\iniciar_local.ps1" %*
set "TCC_LOCAL_SAIDA=%errorlevel%"
echo.
pause
exit /b %TCC_LOCAL_SAIDA%
