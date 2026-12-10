@echo off
setlocal
cd /d "%~dp0"

py -3.14 --version >nul 2>&1
if errorlevel 1 (
    echo Python 3.14 nao encontrado. Instale a versao Windows 64 bits em python.org/downloads/windows/.
    pause
    exit /b 1
)

echo Criando o ambiente da Beauty Makeup...
py -3.14 -m venv .venv
if errorlevel 1 goto falha

echo Instalando as dependencias. Esta etapa precisa de internet e pode demorar alguns minutos...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto falha

echo Criando a conta inicial da dona...
".venv\Scripts\clarice-loja.exe" --criar-dona
if errorlevel 1 goto falha

echo.
echo Instalacao concluida. Abra o sistema com Abrir Beauty Makeup.vbs.
pause
exit /b 0

:falha
echo.
echo A instalacao nao foi concluida. Confira a mensagem acima.
pause
exit /b 1
