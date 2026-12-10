"""Abertura, transferências e fechamento do caixa físico."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from loja.db.models import (
    Caixa,
    CategoriaFinanceira,
    Configuracao,
    FormaPagamento,
    LancamentoFinanceiro,
)
from loja.domain.caixa import MovimentoCaixa, SessaoCaixa
from loja.repositories.caixa import CaixaRepository
from loja.services.auditoria import AuditoriaService
from loja.services.auth import AuthService, PermissaoNegada
from loja.utils.tempo import agora_utc


class CaixaService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.auditoria = AuditoriaService()

    @staticmethod
    def _iniciar_escrita(sessao: Session) -> None:
        sessao.connection().exec_driver_sql("BEGIN IMMEDIATE")

    def pode_gerenciar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "caixa.abrir")
            except PermissaoNegada:
                return False
            return True

    def fuso_horario(self, ator_id: int) -> str:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "caixa.consultar")
            configuracao = sessao.get(Configuracao, 1)
            return configuracao.fuso_horario if configuracao else "America/Recife"

    def atual(self, ator_id: int) -> SessaoCaixa | None:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "caixa.consultar")
            repositorio = CaixaRepository(sessao)
            caixa = repositorio.aberto()
            return repositorio.resumir(caixa) if caixa else None

    def vendas_por_forma(self, ator_id: int, caixa_id: int) -> dict[str, int]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "caixa.consultar")
            if sessao.get(Caixa, caixa_id) is None:
                raise ValueError("Sessão de caixa não encontrada.")
            return CaixaRepository(sessao).vendas_por_forma(caixa_id)

    def sessoes(self, ator_id: int, antes_id: int | None = None) -> tuple[list[SessaoCaixa], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "caixa.consultar")
            return CaixaRepository(sessao).sessoes(antes_id)

    def movimentos(
        self, ator_id: int, caixa_id: int, antes_id: int | None = None
    ) -> tuple[list[MovimentoCaixa], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "caixa.consultar")
            if sessao.get(Caixa, caixa_id) is None:
                raise ValueError("Sessão de caixa não encontrada.")
            return CaixaRepository(sessao).movimentos(caixa_id, antes_id)

    def abrir(self, ator_id: int, valor_inicial_centavos: int) -> int:
        if valor_inicial_centavos < 0:
            raise ValueError("O valor inicial não pode ser negativo.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "caixa.abrir")
            if CaixaRepository(sessao).aberto():
                raise ValueError("Já existe um caixa aberto.")
            caixa = Caixa(
                aberto_por_id=ator_id,
                aberto_em=agora_utc(),
                valor_inicial_centavos=valor_inicial_centavos,
            )
            sessao.add(caixa)
            sessao.flush()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="caixas",
                entidade_id=caixa.id,
                acao="abrir_caixa",
                depois={"valor_inicial_centavos": valor_inicial_centavos},
            )
            return caixa.id

    def sangrar(self, ator_id: int, valor_centavos: int, motivo: str) -> int:
        return self._transferir(ator_id, valor_centavos, motivo, "sangria")

    def suprir(self, ator_id: int, valor_centavos: int, motivo: str) -> int:
        return self._transferir(ator_id, valor_centavos, motivo, "suprimento")

    def _transferir(self, ator_id: int, valor_centavos: int, motivo: str, tipo: str) -> int:
        if valor_centavos <= 0:
            raise ValueError("Informe um valor positivo.")
        motivo = motivo.strip()
        if not motivo:
            raise ValueError("Informe o motivo da movimentação.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, f"caixa.{tipo}")
            repositorio = CaixaRepository(sessao)
            caixa = repositorio.aberto()
            if caixa is None:
                raise ValueError("Abra o caixa antes desta operação.")
            if tipo == "sangria" and valor_centavos > repositorio.dinheiro_esperado(caixa):
                raise ValueError("A sangria excede o dinheiro esperado no caixa.")
            categoria = sessao.scalar(
                select(CategoriaFinanceira).where(CategoriaFinanceira.codigo == tipo)
            )
            dinheiro = sessao.scalar(
                select(FormaPagamento).where(FormaPagamento.codigo == "dinheiro")
            )
            if categoria is None or dinheiro is None:
                raise RuntimeError("Configuração financeira do caixa incompleta.")
            direcao = "saida" if tipo == "sangria" else "entrada"
            lancamento = LancamentoFinanceiro(
                categoria_financeira_id=categoria.id,
                usuario_id=ator_id,
                data_hora=agora_utc(),
                direcao=direcao,
                tipo=tipo,
                valor_centavos=valor_centavos,
                descricao=motivo,
                forma_pagamento_id=dinheiro.id,
                caixa_id=caixa.id,
            )
            sessao.add(lancamento)
            sessao.flush()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="lancamentos_financeiros",
                entidade_id=lancamento.id,
                acao=tipo,
                depois={"caixa_id": caixa.id, "valor_centavos": valor_centavos, "motivo": motivo},
            )
            return lancamento.id

    def fechar(self, ator_id: int, valor_contado_centavos: int) -> SessaoCaixa:
        if valor_contado_centavos < 0:
            raise ValueError("O valor contado não pode ser negativo.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "caixa.fechar")
            repositorio = CaixaRepository(sessao)
            caixa = repositorio.aberto()
            if caixa is None:
                raise ValueError("Não há caixa aberto para fechar.")
            esperado = repositorio.dinheiro_esperado(caixa)
            if esperado < 0:
                raise ValueError("O saldo esperado ficou negativo. Revise os lançamentos.")
            caixa.fechado_por_id = ator_id
            caixa.fechado_em = agora_utc()
            caixa.valor_esperado_centavos = esperado
            caixa.valor_contado_centavos = valor_contado_centavos
            caixa.diferenca_centavos = valor_contado_centavos - esperado
            sessao.flush()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="caixas",
                entidade_id=caixa.id,
                acao="fechar_caixa",
                antes={"aberto": True},
                depois={
                    "esperado_centavos": esperado,
                    "contado_centavos": valor_contado_centavos,
                    "diferenca_centavos": caixa.diferenca_centavos,
                },
            )
            return repositorio.resumir(caixa)
