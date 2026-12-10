"""Consultas de lançamentos e totais por período."""

from datetime import UTC, datetime, time, timedelta
from typing import cast
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from loja.db.models import CategoriaFinanceira, FormaPagamento, LancamentoFinanceiro, Usuario
from loja.domain.financeiro import FiltroFinanceiro, LancamentoResumo, ResumoFinanceiro


class FinanceiroRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    @staticmethod
    def _limites_utc(filtro: FiltroFinanceiro, fuso: str) -> tuple[str, str]:
        zona = ZoneInfo(fuso)
        inicio = datetime.combine(filtro.inicio, time.min, tzinfo=zona).astimezone(UTC)
        fim = datetime.combine(filtro.fim + timedelta(days=1), time.min, tzinfo=zona).astimezone(
            UTC
        )
        return inicio.strftime("%Y-%m-%dT%H:%M:%SZ"), fim.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _condicoes(self, filtro: FiltroFinanceiro, fuso: str) -> list[ColumnElement[bool]]:
        inicio, fim = self._limites_utc(filtro, fuso)
        condicoes: list[ColumnElement[bool]] = [
            LancamentoFinanceiro.data_hora >= inicio,
            LancamentoFinanceiro.data_hora < fim,
        ]
        if filtro.direcao:
            condicoes.append(LancamentoFinanceiro.direcao == filtro.direcao)
        if filtro.categoria_id:
            condicoes.append(LancamentoFinanceiro.categoria_financeira_id == filtro.categoria_id)
        return condicoes

    def listar(
        self,
        filtro: FiltroFinanceiro,
        fuso: str,
        antes_id: int | None = None,
        limite: int = 200,
    ) -> tuple[list[LancamentoResumo], bool]:
        consulta = (
            select(
                LancamentoFinanceiro,
                CategoriaFinanceira.nome,
                FormaPagamento.nome,
                Usuario.nome,
            )
            .join(
                CategoriaFinanceira,
                CategoriaFinanceira.id == LancamentoFinanceiro.categoria_financeira_id,
            )
            .outerjoin(FormaPagamento, FormaPagamento.id == LancamentoFinanceiro.forma_pagamento_id)
            .join(Usuario, Usuario.id == LancamentoFinanceiro.usuario_id)
            .where(*self._condicoes(filtro, fuso))
            .order_by(LancamentoFinanceiro.id.desc())
        )
        if antes_id is not None:
            consulta = consulta.where(LancamentoFinanceiro.id < antes_id)
        linhas = self.sessao.execute(consulta.limit(limite + 1)).all()
        ids = [item.id for item, *_ in linhas[:limite]]
        estornados = (
            set(
                self.sessao.scalars(
                    select(LancamentoFinanceiro.lancamento_origem_id).where(
                        LancamentoFinanceiro.lancamento_origem_id.in_(ids)
                    )
                )
            )
            if ids
            else set()
        )
        resultados = [
            LancamentoResumo(
                id=item.id,
                data_hora=item.data_hora,
                direcao=item.direcao,
                tipo=item.tipo,
                valor_centavos=item.valor_centavos,
                descricao=item.descricao,
                categoria=categoria,
                forma=forma or "",
                usuario=usuario,
                estornado=item.id in estornados,
            )
            for item, categoria, forma, usuario in linhas[:limite]
        ]
        return resultados, len(linhas) > limite

    def resumir(self, filtro: FiltroFinanceiro, fuso: str) -> ResumoFinanceiro:
        condicoes = self._condicoes(filtro, fuso)
        condicoes.append(LancamentoFinanceiro.tipo.not_in(("sangria", "suprimento")))
        entradas, saidas = self.sessao.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                LancamentoFinanceiro.direcao == "entrada",
                                LancamentoFinanceiro.valor_centavos,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                LancamentoFinanceiro.direcao == "saida",
                                LancamentoFinanceiro.valor_centavos,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(*condicoes)
        ).one()
        entrada = int(cast(int, entradas))
        saida = int(cast(int, saidas))
        return ResumoFinanceiro(entrada, saida, entrada - saida)
