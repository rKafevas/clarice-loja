"""Consultas de sessões e dinheiro físico do caixa."""

from typing import cast

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, aliased

from loja.db.models import Caixa, FormaPagamento, LancamentoFinanceiro, Usuario
from loja.domain.caixa import MovimentoCaixa, SessaoCaixa


class CaixaRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def aberto(self) -> Caixa | None:
        return self.sessao.scalar(select(Caixa).where(Caixa.fechado_em.is_(None)))

    def dinheiro_esperado(self, caixa: Caixa) -> int:
        movimento = case(
            (LancamentoFinanceiro.direcao == "entrada", LancamentoFinanceiro.valor_centavos),
            (LancamentoFinanceiro.direcao == "saida", -LancamentoFinanceiro.valor_centavos),
            else_=0,
        )
        variacao = self.sessao.scalar(
            select(func.coalesce(func.sum(movimento), 0))
            .join(FormaPagamento, FormaPagamento.id == LancamentoFinanceiro.forma_pagamento_id)
            .where(
                LancamentoFinanceiro.caixa_id == caixa.id,
                FormaPagamento.tipo == "dinheiro",
            )
        )
        return caixa.valor_inicial_centavos + int(variacao or 0)

    def vendas_por_forma(self, caixa_id: int) -> dict[str, int]:
        valor_liquido = case(
            (LancamentoFinanceiro.direcao == "entrada", LancamentoFinanceiro.valor_centavos),
            else_=-LancamentoFinanceiro.valor_centavos,
        )
        consulta = (
            select(FormaPagamento.tipo, func.sum(valor_liquido))
            .join(FormaPagamento, FormaPagamento.id == LancamentoFinanceiro.forma_pagamento_id)
            .where(
                LancamentoFinanceiro.caixa_id == caixa_id,
                LancamentoFinanceiro.tipo.in_(("venda", "estorno")),
            )
            .group_by(FormaPagamento.tipo)
        )
        return {cast(str, tipo): cast(int, valor) for tipo, valor in self.sessao.execute(consulta)}

    def resumir(self, caixa: Caixa) -> SessaoCaixa:
        abertura = self.sessao.get(Usuario, caixa.aberto_por_id)
        fechamento = (
            self.sessao.get(Usuario, caixa.fechado_por_id) if caixa.fechado_por_id else None
        )
        esperado = (
            caixa.valor_esperado_centavos
            if caixa.fechado_em is not None and caixa.valor_esperado_centavos is not None
            else self.dinheiro_esperado(caixa)
        )
        return SessaoCaixa(
            id=caixa.id,
            aberto_em=caixa.aberto_em,
            aberto_por=abertura.nome if abertura else "Usuário removido",
            valor_inicial_centavos=caixa.valor_inicial_centavos,
            esperado_centavos=esperado,
            fechado_em=caixa.fechado_em,
            fechado_por=fechamento.nome if fechamento else None,
            contado_centavos=caixa.valor_contado_centavos,
            diferenca_centavos=caixa.diferenca_centavos,
        )

    def sessoes(
        self, antes_id: int | None = None, limite: int = 100
    ) -> tuple[list[SessaoCaixa], bool]:
        consulta = select(Caixa).order_by(Caixa.id.desc())
        if antes_id is not None:
            consulta = consulta.where(Caixa.id < antes_id)
        caixas = self.sessao.scalars(consulta.limit(limite + 1)).all()
        return [self.resumir(caixa) for caixa in caixas[:limite]], len(caixas) > limite

    def movimentos(
        self, caixa_id: int, antes_id: int | None = None, limite: int = 200
    ) -> tuple[list[MovimentoCaixa], bool]:
        usuario = aliased(Usuario)
        consulta = (
            select(LancamentoFinanceiro, usuario.nome)
            .join(FormaPagamento, FormaPagamento.id == LancamentoFinanceiro.forma_pagamento_id)
            .join(usuario, usuario.id == LancamentoFinanceiro.usuario_id)
            .where(
                LancamentoFinanceiro.caixa_id == caixa_id,
                FormaPagamento.tipo == "dinheiro",
            )
        )
        if antes_id is not None:
            consulta = consulta.where(LancamentoFinanceiro.id < antes_id)
        linhas = self.sessao.execute(
            consulta.order_by(LancamentoFinanceiro.id.desc()).limit(limite + 1)
        ).all()
        movimentos = [
            MovimentoCaixa(
                id=item.id,
                data_hora=item.data_hora,
                tipo=item.tipo,
                direcao=item.direcao,
                valor_centavos=item.valor_centavos,
                descricao=item.descricao,
                usuario=nome,
            )
            for item, nome in linhas[:limite]
        ]
        return movimentos, len(linhas) > limite
