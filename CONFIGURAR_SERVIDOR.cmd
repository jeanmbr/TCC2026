@echo off
chcp 65001 >nul
title Dados de acesso ao servidor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\corretor.ps1" -Acao Configurar %*
set "CORRETOR_SAIDA=%errorlevel%"
echo.
pause
exit /b %CORRETOR_SAIDA%
