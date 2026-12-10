"""Inicialização local e criação da primeira conta."""

import argparse
import getpass
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from sqlalchemy import select

from loja.db.models import Configuracao, Usuario
from loja.db.session import criar_engine, criar_fabrica, migrar, verificar_integridade
from loja.services.auth import AuthService
from loja.services.backup import BackupService
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.financeiro import FinanceiroService
from loja.services.produtos import ProdutoService
from loja.services.relatorios import RelatorioService
from loja.services.restauracao import RestauracaoService
from loja.services.vendas import VendaService


def pasta_dados() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ClariceLoja"


def configurar_log(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        pasta / "loja.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler])

    def tratar_excecao(
        tipo: type[BaseException], erro: BaseException, traceback: TracebackType | None
    ) -> None:
        logging.critical("Erro inesperado", exc_info=(tipo, erro, traceback))
        from PySide6.QtWidgets import QApplication, QMessageBox

        if QApplication.instance() is not None:
            QMessageBox.critical(
                None, "Erro", "Ocorreu um erro inesperado. Consulte o arquivo de log."
            )
        else:
            sys.__excepthook__(tipo, erro, traceback)

    sys.excepthook = tratar_excecao


def criar_primeira_conta(auth: AuthService) -> None:
    """Repete o cadastro até receber campos válidos."""
    while True:
        login = input("Login da dona: ").strip()
        if not login:
            print("O login não pode ficar vazio.")
            continue
        nome = input("Nome da dona: ").strip()
        if not nome:
            print("O nome não pode ficar vazio.")
            continue
        while True:
            senha = getpass.getpass("Senha (mínimo 8 caracteres; não aparece na tela): ")
            if len(senha) >= 8:
                break
            print(f"A senha recebida tem {len(senha)} caracteres. Digite pelo menos 8.")
        try:
            auth.criar_usuario(login, nome, senha, "dono")
        except ValueError as erro:
            print(f"{erro} Tente novamente.")
            continue
        print("Conta criada.")
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Sistema local da Beauty Makeup")
    parser.add_argument("--criar-dona", action="store_true", help="Cria a primeira conta de acesso")
    parser.add_argument("--banco", type=Path, help="Caminho do banco, para testes ou manutenção")
    argumentos = parser.parse_args()
    pasta = argumentos.banco.parent if argumentos.banco is not None else pasta_dados()
    configurar_log(pasta)
    banco = argumentos.banco or pasta / "loja.db"
    banco.parent.mkdir(parents=True, exist_ok=True)
    migrar(banco)
    engine = criar_engine(banco)
    verificar_integridade(engine)
    fabrica = criar_fabrica(engine)
    if argumentos.criar_dona:
        with fabrica() as sessao:
            if sessao.scalar(select(Usuario.id).limit(1)) is not None:
                parser.error("A conta inicial já existe.")
        criar_primeira_conta(AuthService(fabrica))
        engine.dispose()
        return

    from PySide6.QtWidgets import QApplication, QMessageBox

    from loja.ui.login import JanelaLogin
    from loja.ui.tema import aplicar_tema

    app = QApplication(sys.argv)
    aplicar_tema(app)
    with fabrica() as sessao:
        tem_usuario = sessao.scalar(select(Usuario.id).limit(1)) is not None
        configuracao = sessao.get(Configuracao, 1)
        pasta_backup = (
            Path(configuracao.pasta_backup)
            if configuracao and configuracao.pasta_backup
            else pasta / "backups"
        )
        retencao = configuracao.retencao_backups if configuracao else 30
    if not tem_usuario:
        QMessageBox.information(
            None,
            "Primeiro acesso",
            "Crie a conta da dona pelo terminal com clarice-loja --criar-dona.",
        )
        engine.dispose()
        return
    backup = BackupService(banco)
    try:
        from datetime import date

        if not list(pasta_backup.glob(f"diario_{date.today():%Y%m%d}*.db")):
            backup.criar(pasta_backup, prefixo="diario", retencao=retencao)
    except Exception:
        logging.exception("Falha no backup diário")
        QMessageBox.warning(
            None, "Backup", "Não foi possível criar o backup diário. Verifique a pasta configurada."
        )
    auth = AuthService(fabrica)
    restauracao_pendente: Path | None = None

    def solicitar_restauracao(origem: Path) -> None:
        nonlocal restauracao_pendente
        restauracao_pendente = origem
        app.quit()

    janela = JanelaLogin(
        auth,
        ProdutoService(fabrica, auth),
        EstoqueService(fabrica, auth),
        CaixaService(fabrica, auth),
        VendaService(fabrica, auth),
        FinanceiroService(fabrica, auth),
        RelatorioService(fabrica, auth),
        RestauracaoService(fabrica, auth, banco),
        solicitar_restauracao,
    )
    janela.show()
    app.exec()
    if restauracao_pendente is not None:
        from PySide6.QtCore import QThreadPool

        QThreadPool.globalInstance().waitForDone()
    engine.dispose()
    if restauracao_pendente is not None:
        try:
            copia = backup.restaurar(
                restauracao_pendente, pasta_backup, retencao=retencao
            )
        except Exception as erro:
            logging.exception("Falha na restauração do backup")
            QMessageBox.critical(
                None,
                "Restauração não concluída",
                f"Os dados atuais foram preservados.\n\n{erro}",
            )
        else:
            QMessageBox.information(
                None,
                "Restauração concluída",
                "O backup foi restaurado. Abra o aplicativo novamente.\n\n"
                f"Cópia de segurança dos dados anteriores: {copia}",
            )
        return
    try:
        backup.criar(pasta_backup, prefixo="fechamento", retencao=retencao)
    except Exception:
        logging.exception("Falha no backup ao fechar")


if __name__ == "__main__":
    main()
