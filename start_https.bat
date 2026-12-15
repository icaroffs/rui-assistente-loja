@echo off
setlocal
cd /d "%~dp0"

title Rui - Assistente de Loja (HTTPS / telemovel)
chcp 65001 >nul

if not exist ".venv\Scripts\python.exe" (
  echo [Rui] A criar ambiente virtual e a instalar dependencias...
  py -3 -m venv .venv >nul 2>&1 || python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [Rui] ERRO ao instalar dependencias.
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" scripts\gerar_certificado.py
if errorlevel 1 (
  echo.
  echo [Rui] ERRO ao gerar o certificado HTTPS.
  pause
  exit /b 1
)

echo.
echo [Rui] A iniciar servidor HTTPS na porta 8443...
echo [Rui] No telemovel, use o endereco https://^<IP-do-PC^>:8443 indicado acima.
echo [Rui] Aguarde alguns segundos e recarregue a pagina (o arranque inicial demora ~5s).
echo [Rui] Se o Windows pedir, permita o acesso a rede privada.
echo [Rui] Para parar: Ctrl+C nesta janela. Evite selecionar texto nesta janela.
echo [Rui] Registos do servidor: data\https.log
echo.

rem Redireciona os registos para ficheiro: evita o bloqueio da consola do
rem Windows quando o utilizador seleciona texto (modo QuickEdit).
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile "data\certs\server.key" --ssl-certfile "data\certs\server.crt" >> "data\https.log" 2>&1

pause
