@echo off
chcp 65001 >nul
title Desafina
cd /d "%~dp0"
set PY=
for %%v in (3.13 3.12 3.14 3.11 3.10) do if not defined PY (py -%%v -c "1" >nul 2>&1 && set PY=py -%%v)
if not defined PY (python -c "import sys;sys.exit(not (3,10)<=sys.version_info[:2]<=(3,14))" >nul 2>&1 && set PY=python)
if not defined PY goto sempython
fc /b requirements.txt .venv\instalado.txt >nul 2>&1 && goto abrir
echo Preparando o Desafina. So na primeira vez, leva alguns minutos.
if not exist .venv\Scripts\python.exe (
  %PY% -m venv .venv || goto erro
)
.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt || goto erro
copy /y requirements.txt .venv\instalado.txt >nul
:abrir
.venv\Scripts\python -m desafina
if errorlevel 1 pause
exit /b
:sempython
echo.
echo O Desafina precisa do Python, que e gratuito.
echo Instale em https://www.python.org/downloads/ (versao 3.13) e abra este arquivo de novo.
pause
exit /b 1
:erro
echo.
echo Nao consegui instalar. Confira a internet e tente de novo.
pause
exit /b 1
