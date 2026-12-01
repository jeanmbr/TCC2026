@echo off
chcp 65001 >nul
title Abrir o servidor no MobaXterm
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\corretor.ps1" -Acao MobaXterm %*
set "CORRETOR_SAIDA=%errorlevel%"
echo.
pause
exit /b %CORRETOR_SAIDA%
