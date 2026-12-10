@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Instalacao anterior nao encontrada nesta pasta. Use Instalar Beauty Makeup.cmd.
    pause
    exit /b 1
)

if not exist "%LOCALAPPDATA%\ClariceLoja\loja.db" (
    echo Banco da loja nao encontrado neste notebook. Use Instalar Beauty Makeup.cmd.
    pause
    exit /b 1
)

echo Criando uma copia dos dados antes da atualizacao...
".venv\Scripts\python.exe" -c "import os; from pathlib import Path; from loja.services.backup import BackupService; p=Path(os.environ['LOCALAPPDATA'])/'ClariceLoja'; print(BackupService(p/'loja.db').criar(p/'backups', prefixo='pre_atualizacao'))"
if errorlevel 1 goto falha

echo Atualizando as dependencias. Internet pode ser necessaria...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto falha

echo Atualizando o banco de dados...
".venv\Scripts\python.exe" -c "import os; from pathlib import Path; from loja.db.session import migrar; migrar(Path(os.environ['LOCALAPPDATA'])/'ClariceLoja'/'loja.db')"
if errorlevel 1 goto falha

echo.
echo Atualizacao concluida. Abra a Beauty Makeup normalmente.
pause
exit /b 0

:falha
echo.
echo A atualizacao nao foi concluida. Os dados foram preservados no backup pre_atualizacao.
pause
exit /b 1
