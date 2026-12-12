@echo off
setlocal
cd /d "%~dp0"

title Rui - Assistente de Loja
chcp 65001 >nul

set "PYTHON=python"
where py >nul 2>&1 && set "PYTHON=py -3"

if not exist ".venv\Scripts\python.exe" (
  echo [Rui] A criar ambiente virtual...
  %PYTHON% -m venv .venv
  if errorlevel 1 (
    echo.
    echo [Rui] ERRO: Python nao encontrado. Instale Python 3.10+ e tente novamente.
    pause
    exit /b 1
  )
  echo [Rui] A instalar dependencias...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [Rui] ERRO ao instalar dependencias.
    pause
    exit /b 1
  )
)

echo.
echo [Rui] A iniciar em http://localhost:8000
echo [Rui] PIN de colaborador: 1234  ^(altere com a variavel RUI_PIN^)
echo [Rui] Para parar: Ctrl+C nesta janela.
echo.

start "" "http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

pause
