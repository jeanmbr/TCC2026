@echo off
chcp 65001 >nul
title Instalar ou atualizar no servidor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\corretor.ps1" -Acao Instalar %*
set "CORRETOR_SAIDA=%errorlevel%"
echo.
pause
exit /b %CORRETOR_SAIDA%
