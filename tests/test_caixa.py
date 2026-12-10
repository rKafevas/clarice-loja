"""Abertura, sangria, suprimento e conferência do caixa."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from loja.db.models import (
    Auditoria,
    Caixa,
    CategoriaFinanceira,
    FormaPagamento,
    LancamentoFinanceiro,
)
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.caixa import CaixaService
from loja.utils.tempo import agora_utc


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[CaixaService, AuthService, int, int]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario_id = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona_id)
    yield CaixaService(fabrica, auth), auth, dona_id, funcionario_id
    engine.dispose()


def test_abertura_transferencias_e_fechamento(
    ambiente: tuple[CaixaService, AuthService, int, int],
) -> None:
    caixa, auth, dona_id, funcionario_id = ambiente
    assert caixa.atual(funcionario_id) is None
    caixa_id = caixa.abrir(dona_id, 10000)
    assert caixa.atual(funcionario_id).esperado_centavos == 10000
    with pytest.raises(ValueError, match="Já existe"):
        caixa.abrir(dona_id, 0)
    caixa.suprir(dona_id, 5000, "Troco adicional")
    caixa.sangrar(dona_id, 2000, "Retirada da dona")
    assert caixa.atual(funcionario_id).esperado_centavos == 13000
    movimentos, tem_mais = caixa.movimentos(funcionario_id, caixa_id)
    assert not tem_mais
    assert [item.tipo for item in movimentos] == ["sangria", "suprimento"]
    fechado = caixa.fechar(dona_id, 12800)
    assert fechado.esperado_centavos == 13000
    assert fechado.contado_centavos == 12800
    assert fechado.diferenca_centavos == -200
    assert caixa.atual(funcionario_id) is None
    assert caixa.sessoes(funcionario_id)[0][0].id == caixa_id
    with auth.fabrica() as sessao:
        eventos = sessao.scalars(select(Auditoria).where(Auditoria.entidade == "caixas")).all()
        assert [evento.acao for evento in eventos] == ["abrir_caixa", "fechar_caixa"]
        assert sessao.scalar(select(func.count(LancamentoFinanceiro.id))) == 2
    assert caixa.abrir(dona_id, 0) > caixa_id


def test_validacoes_e_permissao(ambiente: tuple[CaixaService, AuthService, int, int]) -> None:
    caixa, _, dona_id, funcionario_id = ambiente
    assert caixa.pode_gerenciar(dona_id)
    assert not caixa.pode_gerenciar(funcionario_id)
    with pytest.raises(PermissaoNegada):
        caixa.abrir(funcionario_id, 100)
    with pytest.raises(ValueError, match="Abra o caixa"):
        caixa.suprir(dona_id, 100, "Troco")
    caixa.abrir(dona_id, 500)
    with pytest.raises(ValueError, match="motivo"):
        caixa.sangrar(dona_id, 10, " ")
    with pytest.raises(ValueError, match="excede"):
        caixa.sangrar(dona_id, 501, "Muito")
    with pytest.raises(PermissaoNegada):
        caixa.fechar(funcionario_id, 500)
    with pytest.raises(ValueError, match="positivo"):
        caixa.suprir(dona_id, 0, "Troco")
    assert caixa.atual(dona_id).esperado_centavos == 500


def test_saldo_fisico_ignora_pix(ambiente: tuple[CaixaService, AuthService, int, int]) -> None:
    caixa, auth, dona_id, _ = ambiente
    caixa_id = caixa.abrir(dona_id, 1000)
    with auth.fabrica.begin() as sessao:
        categoria_id = sessao.scalar(
            select(CategoriaFinanceira.id).where(CategoriaFinanceira.codigo == "suprimento")
        )
        dinheiro_id = sessao.scalar(
            select(FormaPagamento.id).where(FormaPagamento.codigo == "dinheiro")
        )
        pix_id = sessao.scalar(select(FormaPagamento.id).where(FormaPagamento.codigo == "pix"))
        for forma_id in (dinheiro_id, pix_id):
            sessao.add(
                LancamentoFinanceiro(
                    categoria_financeira_id=categoria_id,
                    usuario_id=dona_id,
                    data_hora=agora_utc(),
                    direcao="entrada",
                    tipo="manual",
                    valor_centavos=700,
                    descricao="Teste",
                    forma_pagamento_id=forma_id,
                    caixa_id=caixa_id,
                )
            )
    assert caixa.atual(dona_id).esperado_centavos == 1700


def test_aberturas_simultaneas(ambiente: tuple[CaixaService, AuthService, int, int]) -> None:
    caixa, _, dona_id, _ = ambiente

    def abrir() -> bool:
        try:
            caixa.abrir(dona_id, 0)
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: abrir(), range(2)))
    assert sorted(resultados) == [False, True]
    assert len(caixa.sessoes(dona_id)[0]) == 1


def test_sangrias_simultaneas_nao_excedem_saldo(
    ambiente: tuple[CaixaService, AuthService, int, int],
) -> None:
    caixa, auth, dona_id, _ = ambiente
    caixa.abrir(dona_id, 1000)

    def sangrar() -> bool:
        try:
            caixa.sangrar(dona_id, 700, "Retirada")
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: sangrar(), range(2)))
    assert sorted(resultados) == [False, True]
    assert caixa.atual(dona_id).esperado_centavos == 300
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(LancamentoFinanceiro.id))) == 1


def test_historico_de_sessoes_carrega_paginas_anteriores(
    ambiente: tuple[CaixaService, AuthService, int, int],
) -> None:
    caixa, auth, dona_id, _ = ambiente
    with auth.fabrica.begin() as sessao:
        sessao.add_all(
            Caixa(
                aberto_por_id=dona_id,
                aberto_em="2026-11-16T10:00:00Z",
                valor_inicial_centavos=0,
                fechado_por_id=dona_id,
                fechado_em="2026-11-16T11:00:00Z",
                valor_esperado_centavos=0,
                valor_contado_centavos=0,
                diferenca_centavos=0,
            )
            for _ in range(105)
        )
    primeira, tem_mais = caixa.sessoes(dona_id)
    assert len(primeira) == 100 and tem_mais
    segunda, tem_mais = caixa.sessoes(dona_id, primeira[-1].id)
    assert len(segunda) == 5 and not tem_mais


def test_migracao_preserva_caixa_anterior(tmp_path: Path) -> None:
    banco = tmp_path / "anterior.db"
    configuracao = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    configuracao.set_main_option("sqlalchemy.url", f"sqlite:///{banco.as_posix()}")
    command.upgrade(configuracao, "8d7e86b432b1")
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    with fabrica.begin() as sessao:
        sessao.add(Caixa(aberto_por_id=dona_id, aberto_em=agora_utc(), valor_inicial_centavos=1000))
    engine.dispose()
    migrar(banco)
    assert list((tmp_path / "backups").glob("pre_migracao_*.db"))
    engine = criar_engine(banco)
    caixa = CaixaService(criar_fabrica(engine), AuthService(criar_fabrica(engine)))
    assert caixa.atual(dona_id).esperado_centavos == 1000
    engine.dispose()
