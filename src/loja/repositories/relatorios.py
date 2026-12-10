"""Consultas de leitura usadas pelos relatórios."""

from typing import cast

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from loja.db.models import (
    Caixa,
    Categoria,
    FormaPagamento,
    ItemVenda,
    LancamentoFinanceiro,
    MovimentacaoEstoque,
    Produto,
    Venda,
)


class RelatorioRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def estoque(self) -> list[tuple[str, str, int, int, int, int]]:
        saldos = (
            select(
                MovimentacaoEstoque.produto_id.label("produto_id"),
                func.sum(MovimentacaoEstoque.quantidade).label("saldo"),
            )
            .group_by(MovimentacaoEstoque.produto_id)
            .subquery()
        )
        consulta = (
            select(
                Produto.sku,
                Produto.nome,
                Produto.estoque_minimo,
                Produto.custo_atual_centavos,
                func.coalesce(saldos.c.saldo, 0),
                Produto.ativo,
            )
            .outerjoin(saldos, Produto.id == saldos.c.produto_id)
            .order_by(Produto.nome, Produto.sku)
        )
        return [
            (cast(str, sku), cast(str, nome), cast(int, minimo), cast(int, custo), cast(int, saldo), cast(int, ativo))
            for sku, nome, minimo, custo, saldo, ativo in self.sessao.execute(consulta)
        ]

    def vendas(self, inicio: str, fim: str) -> list[tuple[str, int, int, int]]:
        consulta = (
            select(Venda.data_hora, Venda.subtotal_centavos, Venda.desconto_centavos, Venda.total_centavos)
            .where(Venda.status == "finalizada", Venda.data_hora >= inicio, Venda.data_hora < fim)
            .order_by(Venda.data_hora)
        )
        return [
            (data, subtotal, desconto, total)
            for data, subtotal, desconto, total in self.sessao.execute(consulta)
        ]

    def financeiro(self, inicio: str, fim: str) -> list[tuple[str, str, int]]:
        consulta = (
            select(LancamentoFinanceiro.data_hora, LancamentoFinanceiro.direcao, LancamentoFinanceiro.valor_centavos)
            .where(
                LancamentoFinanceiro.data_hora >= inicio,
                LancamentoFinanceiro.data_hora < fim,
                LancamentoFinanceiro.tipo.not_in(("sangria", "suprimento")),
                LancamentoFinanceiro.direcao.in_(("entrada", "saida")),
            )
            .order_by(LancamentoFinanceiro.data_hora)
        )
        return [(data, direcao, valor) for data, direcao, valor in self.sessao.execute(consulta)]

    def lucro(self, inicio: str, fim: str) -> list[tuple[str, str, int, int, int]]:
        consulta = (
            select(
                Produto.sku,
                Produto.nome,
                func.sum(ItemVenda.quantidade),
                func.sum(ItemVenda.total_centavos),
                func.sum(ItemVenda.quantidade * ItemVenda.custo_unitario_centavos),
            )
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .join(Produto, Produto.id == ItemVenda.produto_id)
            .where(Venda.status == "finalizada", Venda.data_hora >= inicio, Venda.data_hora < fim)
            .group_by(Produto.id)
            .order_by(Produto.nome, Produto.sku)
        )
        return [
            (sku, nome, quantidade, receita, custo)
            for sku, nome, quantidade, receita, custo in self.sessao.execute(consulta)
        ]

    def vendas_produtos(self, inicio: str, fim: str) -> list[tuple[str, str, str, int, int]]:
        consulta = (
            select(
                func.coalesce(Categoria.nome, "Sem categoria"), Produto.sku, Produto.nome,
                func.sum(ItemVenda.quantidade), func.sum(ItemVenda.total_centavos),
            )
            .select_from(ItemVenda)
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .join(Produto, Produto.id == ItemVenda.produto_id)
            .outerjoin(Categoria, Categoria.id == Produto.categoria_id)
            .where(Venda.status == "finalizada", Venda.data_hora >= inicio, Venda.data_hora < fim)
            .group_by(Produto.id, Categoria.id)
            .order_by(Categoria.nome, Produto.nome, Produto.sku)
        )
        return [(categoria, sku, nome, unidades, valor)
                for categoria, sku, nome, unidades, valor in self.sessao.execute(consulta)]

    def sessoes_caixa(self, inicio: str, fim: str) -> list[tuple[int, str, str | None, int | None]]:
        consulta = (
            select(Caixa.id, Caixa.aberto_em, Caixa.fechado_em, Caixa.diferenca_centavos)
            .where(Caixa.aberto_em >= inicio, Caixa.aberto_em < fim)
            .order_by(Caixa.aberto_em)
        )
        return [(identificador, aberto, fechado, diferenca)
                for identificador, aberto, fechado, diferenca in self.sessao.execute(consulta)]

    def pagamentos_caixa(self, inicio: str, fim: str) -> list[tuple[int, str, int]]:
        consulta = (
            select(
                LancamentoFinanceiro.caixa_id, FormaPagamento.tipo,
                func.sum(case(
                    (LancamentoFinanceiro.direcao == "entrada", LancamentoFinanceiro.valor_centavos),
                    else_=-LancamentoFinanceiro.valor_centavos,
                )),
            )
            .join(FormaPagamento, FormaPagamento.id == LancamentoFinanceiro.forma_pagamento_id)
            .join(Caixa, Caixa.id == LancamentoFinanceiro.caixa_id)
            .where(LancamentoFinanceiro.tipo.in_(("venda", "estorno")),
                   Caixa.aberto_em >= inicio, Caixa.aberto_em < fim)
            .group_by(LancamentoFinanceiro.caixa_id, FormaPagamento.tipo)
        )
        return [(cast(int, caixa_id), cast(str, tipo), cast(int, valor))
                for caixa_id, tipo, valor in self.sessao.execute(consulta)]

    def unidades_vendidas(self, inicio: str, fim: str) -> dict[int, int]:
        consulta = (
            select(ItemVenda.produto_id, func.sum(ItemVenda.quantidade))
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .where(Venda.status == "finalizada", Venda.data_hora >= inicio, Venda.data_hora < fim)
            .group_by(ItemVenda.produto_id)
        )
        return {produto_id: quantidade for produto_id, quantidade in self.sessao.execute(consulta)}

    def reposicao(self) -> list[tuple[int, str, str, int, int]]:
        saldos = (
            select(MovimentacaoEstoque.produto_id.label("produto_id"),
                   func.sum(MovimentacaoEstoque.quantidade).label("saldo"))
            .group_by(MovimentacaoEstoque.produto_id).subquery()
        )
        consulta = (
            select(Produto.id, Produto.sku, Produto.nome, Produto.estoque_minimo,
                   func.coalesce(saldos.c.saldo, 0))
            .outerjoin(saldos, Produto.id == saldos.c.produto_id)
            .where(Produto.ativo == 1)
            .order_by(Produto.nome, Produto.sku)
        )
        return [(cast(int, identificador), cast(str, sku), cast(str, nome),
                 cast(int, minimo), cast(int, saldo))
                for identificador, sku, nome, minimo, saldo in self.sessao.execute(consulta)]
