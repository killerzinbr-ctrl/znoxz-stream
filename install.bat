@echo off
setlocal
cd /d "%~dp0"
title zNoXz Stream - instalador

echo ============================================
echo   zNoXz Stream - instalacao (zNoXz Productions)
echo ============================================
echo.

where uv >nul 2>nul
if %errorlevel%==0 (
    echo [1/4] Criando venv Python 3.12 com uv...
    uv venv .venv --python 3.12
) else (
    echo [1/4] uv nao encontrado; tentando py -3.12...
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo ERRO: precisa de Python 3.12 ou uv instalado.
        pause
        exit /b 1
    )
)

echo [2/4] Instalando dependencias base...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO ao instalar requirements.
    pause
    exit /b 1
)

echo [3/4] Instalando libtorrent e pywebview...
".venv\Scripts\python.exe" -m pip install libtorrent pywebview
if errorlevel 1 (
    echo AVISO: libtorrent/pywebview falhou. O app roda sem torrents/janela,
    echo mas o ideal e instalar: pip install libtorrent pywebview
)

echo [4/4] Verificando dependencias...
".venv\Scripts\python.exe" -c "import flask, requests; print('  base OK')" 2>nul
".venv\Scripts\python.exe" -c "import libtorrent; print('  libtorrent OK')" 2>nul || echo   libtorrent NAO instalado
".venv\Scripts\python.exe" -c "import webview; print('  pywebview OK')" 2>nul || echo   pywebview NAO instalado

echo.
echo Instalacao concluida. Use abrir.bat para iniciar.
pause