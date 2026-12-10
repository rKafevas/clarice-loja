"""Venda e estorno integrais com estoque e financeiro atômicos."""

import hashlib
import json
from collections.abc import Callable, Sequence
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from loja.db.models import (
    CategoriaFinanceira,
    Configuracao,
    EstornoVenda,
    FormaPagamento,
    ItemVenda,
    LancamentoFinanceiro,
    MovimentacaoEstoque,
    PagamentoVenda,
    Produto,
    Venda,
)
from loja.domain.venda import (
    LinhaCarrinho,
    Pagamento,
    ProdutoPDV,
    VendaResultado,
    VendaResumo,
    ratear_desconto,
)
from loja.repositories.caixa import CaixaRepository
from loja.repositories.estoque import EstoqueRepository
from loja.repositories.produtos import ProdutoRepository
from loja.repositories.vendas import VendaRepository
from loja.services.auditoria import AuditoriaService
from loja.services.auth import AuthService, PermissaoNegada
from loja.utils.tempo import agora_utc


class VendaService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.auditoria = AuditoriaService()

    @staticmethod
    def _iniciar_escrita(sessao: Session) -> None:
        sessao.connection().exec_driver_sql("BEGIN IMMEDIATE")

    def _pode(self, ator_id: int, codigo: str) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, codigo)
            except PermissaoNegada:
                return False
            return True

    def pode_desconto(self, ator_id: int) -> bool:
        return self._pode(ator_id, "vendas.desconto")

    def pode_estornar(self, ator_id: int) -> bool:
        return self._pode(ator_id, "vendas.estornar")

    def buscar_produtos(self, ator_id: int, busca: str) -> list[ProdutoPDV]:
        if not busca.strip():
            return []
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "vendas.finalizar")
            termo = busca.strip()
            exato = sessao.scalar(
                select(Produto).where(
                    Produto.ativo == 1,
                    or_(Produto.sku == termo.upper(), Produto.codigo_barras == termo),
                )
            )
            if exato:
                return [
                    ProdutoPDV(
                        id=exato.id,
                        nome=exato.nome,
                        sku=exato.sku,
                        codigo_barras=exato.codigo_barras,
                        preco_centavos=exato.preco_venda_centavos,
                    )
                ]
            produtos, _ = ProdutoRepository(sessao).listar(busca, False, limite=30)
            return [
                ProdutoPDV(
                    id=item.id,
                    nome=item.nome,
                    sku=item.sku,
                    codigo_barras=item.codigo_barras,
                    preco_centavos=item.preco_centavos,
                )
                for item in produtos
            ]

    def formas_pagamento(self, ator_id: int) -> list[tuple[str, str]]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "pagamentos.receber")
            formas = sessao.scalars(
                select(FormaPagamento)
                .where(FormaPagamento.ativo == 1, FormaPagamento.tipo != "fiado")
                .order_by(FormaPagamento.id)
            )
            return [(forma.codigo, forma.nome) for forma in formas]

    def recentes(self, ator_id: int, antes_id: int | None = None) -> tuple[list[VendaResumo], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "vendas.finalizar")
            return VendaRepository(sessao).recentes(antes_id)

    def consultar(self, ator_id: int, venda_id: int) -> VendaResumo | None:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "vendas.finalizar")
            return VendaRepository(sessao).resumo_por_id(venda_id)

    def finalizar(
        self,
        ator_id: int,
        linhas: Sequence[LinhaCarrinho],
        desconto_centavos: int,
        pagamentos: Sequence[Pagamento],
        *,
        chave_finalizacao: str | None = None,
    ) -> VendaResultado:
        if not linhas:
            raise ValueError("Adicione produtos ao carrinho.")
        if desconto_centavos < 0:
            raise ValueError("O desconto não pode ser negativo.")
        agrupadas: dict[int, LinhaCarrinho] = {}
        for linha in linhas:
            if (
                linha.produto_id < 1
                or linha.quantidade <= 0
                or linha.quantidade > 2**63 - 1
                or linha.preco_esperado_centavos < 0
            ):
                raise ValueError("Item do carrinho inválido.")
            anterior = agrupadas.get(linha.produto_id)
            if anterior and anterior.preco_esperado_centavos != linha.preco_esperado_centavos:
                raise ValueError("O mesmo produto aparece com preços diferentes no carrinho.")
            agrupadas[linha.produto_id] = LinhaCarrinho(
                linha.produto_id,
                linha.quantidade + (anterior.quantidade if anterior else 0),
                linha.preco_esperado_centavos,
            )
            if agrupadas[linha.produto_id].quantidade > 2**63 - 1:
                raise ValueError("Quantidade do carrinho excede o limite permitido.")
        chave = uuid4().hex if chave_finalizacao is None else chave_finalizacao
        if not chave or len(chave) > 64:
            raise ValueError("Identificador da venda inválido.")
        assinatura = hashlib.sha256(json.dumps({
            "itens": sorted((item.produto_id, item.quantidade, item.preco_esperado_centavos)
                            for item in agrupadas.values()),
            "desconto": desconto_centavos,
            "pagamentos": sorted((p.forma, p.valor_centavos, p.entregue_centavos)
                                 for p in pagamentos),
        }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "vendas.finalizar")
            self.auth.exigir_permissao(sessao, ator_id, "pagamentos.receber")
            existente = sessao.scalar(select(Venda).where(Venda.chave_finalizacao == chave))
            if existente is not None:
                if existente.usuario_id != ator_id or existente.assinatura_finalizacao != assinatura:
                    raise ValueError("Esta tentativa de venda já foi usada com outros dados.")
                if existente.status != "finalizada":
                    raise ValueError("Esta venda já foi estornada.")
                pagamentos_originais = sessao.scalars(
                    select(PagamentoVenda).where(PagamentoVenda.venda_id == existente.id)
                )
                troco = sum(p.troco_centavos for p in pagamentos_originais)
                return VendaResultado(existente.id, existente.total_centavos, troco)
            if desconto_centavos:
                self.auth.exigir_permissao(sessao, ator_id, "vendas.desconto")
            caixa = CaixaRepository(sessao).aberto()
            if caixa is None:
                raise ValueError("Abra o caixa antes de finalizar uma venda.")
            configuracao = sessao.get(Configuracao, 1)
            permite_negativo = bool(configuracao and configuracao.permitir_estoque_negativo)
            itens: list[tuple[Produto, int, int]] = []
            estoque = EstoqueRepository(sessao)
            for linha in agrupadas.values():
                produto = sessao.get(Produto, linha.produto_id)
                if produto is None or not produto.ativo:
                    raise ValueError("Há um produto inativo ou inexistente no carrinho.")
                if produto.preco_venda_centavos != linha.preco_esperado_centavos:
                    raise ValueError(f"O preço de {produto.nome} mudou. Atualize o carrinho.")
                if not permite_negativo and estoque.saldo(produto.id) < linha.quantidade:
                    raise ValueError(f"Estoque insuficiente para {produto.nome}.")
                itens.append(
                    (produto, linha.quantidade, produto.preco_venda_centavos * linha.quantidade)
                )
            subtotais = [item[2] for item in itens]
            subtotal = sum(subtotais)
            if subtotal > 2**63 - 1:
                raise ValueError("O total da venda excede o limite permitido.")
            descontos = ratear_desconto(subtotais, desconto_centavos)
            total = subtotal - desconto_centavos
            if sum(pagamento.valor_centavos for pagamento in pagamentos) != total:
                raise ValueError("A soma dos pagamentos deve ser igual ao total da venda.")
            formas: list[tuple[Pagamento, FormaPagamento]] = []
            troco_total = 0
            for pagamento in pagamentos:
                if (
                    pagamento.valor_centavos <= 0
                    or pagamento.valor_centavos > 2**63 - 1
                    or pagamento.entregue_centavos > 2**63 - 1
                ):
                    raise ValueError("Valor de pagamento inválido ou fora do limite.")
                forma = sessao.scalar(
                    select(FormaPagamento).where(FormaPagamento.codigo == pagamento.forma)
                )
                if forma is None or not forma.ativo or forma.tipo == "fiado":
                    raise ValueError("Forma de pagamento indisponível.")
                if forma.tipo == "dinheiro":
                    if pagamento.entregue_centavos < pagamento.valor_centavos:
                        raise ValueError("O dinheiro entregue é insuficiente.")
                    troco_total += pagamento.entregue_centavos - pagamento.valor_centavos
                elif pagamento.entregue_centavos != pagamento.valor_centavos:
                    raise ValueError("Troco é permitido apenas em dinheiro.")
                formas.append((pagamento, forma))
            categoria = sessao.scalar(
                select(CategoriaFinanceira).where(CategoriaFinanceira.codigo == "venda")
            )
            if categoria is None:
                raise RuntimeError("Categoria financeira de venda ausente.")
            instante = agora_utc()
            venda = Venda(
                caixa_id=caixa.id,
                usuario_id=ator_id,
                data_hora=instante,
                status="finalizada",
                chave_finalizacao=chave,
                assinatura_finalizacao=assinatura,
                subtotal_centavos=subtotal,
                desconto_centavos=desconto_centavos,
                total_centavos=total,
            )
            sessao.add(venda)
            sessao.flush()
            for (produto, quantidade, bruto), desconto_item in zip(itens, descontos, strict=True):
                item = ItemVenda(
                    venda_id=venda.id,
                    produto_id=produto.id,
                    descricao=produto.nome,
                    quantidade=quantidade,
                    preco_unitario_centavos=produto.preco_venda_centavos,
                    custo_unitario_centavos=produto.custo_atual_centavos,
                    desconto_centavos=desconto_item,
                    total_centavos=bruto - desconto_item,
                )
                sessao.add(item)
                sessao.flush()
                movimento = MovimentacaoEstoque(
                    produto_id=produto.id,
                    usuario_id=ator_id,
                    data_hora=instante,
                    tipo="venda",
                    quantidade=-quantidade,
                    motivo="",
                    custo_unitario_centavos=produto.custo_atual_centavos,
                    item_venda_id=item.id,
                )
                sessao.add(movimento)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="movimentacoes_estoque",
                    entidade_id=movimento.id,
                    acao="criar",
                    depois={
                        "venda_id": venda.id,
                        "produto_id": produto.id,
                        "quantidade": -quantidade,
                    },
                )
            for pagamento, forma in formas:
                troco = pagamento.entregue_centavos - pagamento.valor_centavos
                registro = PagamentoVenda(
                    venda_id=venda.id,
                    forma_pagamento_id=forma.id,
                    valor_centavos=pagamento.valor_centavos,
                    valor_entregue_centavos=pagamento.entregue_centavos,
                    troco_centavos=troco,
                )
                sessao.add(registro)
                sessao.flush()
                lancamento = LancamentoFinanceiro(
                    categoria_financeira_id=categoria.id,
                    usuario_id=ator_id,
                    data_hora=instante,
                    direcao="entrada",
                    tipo="venda",
                    valor_centavos=pagamento.valor_centavos,
                    descricao=f"Venda #{venda.id} — {forma.nome}",
                    forma_pagamento_id=forma.id,
                    caixa_id=caixa.id,
                    pagamento_venda_id=registro.id,
                )
                sessao.add(lancamento)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="lancamentos_financeiros",
                    entidade_id=lancamento.id,
                    acao="criar",
                    depois={
                        "venda_id": venda.id,
                        "forma": forma.codigo,
                        "valor_centavos": pagamento.valor_centavos,
                    },
                )
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="vendas",
                entidade_id=venda.id,
                acao="criar",
                depois={"total_centavos": total, "desconto_centavos": desconto_centavos},
            )
            return VendaResultado(venda.id, total, troco_total)

    def estornar(self, ator_id: int, venda_id: int, motivo: str) -> None:
        motivo = motivo.strip()
        if not motivo:
            raise ValueError("Informe o motivo do estorno.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "vendas.estornar")
            venda = VendaRepository(sessao).por_id(venda_id)
            if venda is None or venda.status != "finalizada":
                raise ValueError("Venda não encontrada ou já estornada.")
            caixa = CaixaRepository(sessao).aberto()
            if caixa is None:
                raise ValueError("Abra o caixa para registrar a devolução financeira.")
            lancamentos = sessao.scalars(
                select(LancamentoFinanceiro)
                .join(PagamentoVenda)
                .where(
                    PagamentoVenda.venda_id == venda_id,
                    LancamentoFinanceiro.tipo == "venda",
                )
            ).all()
            dinheiro_id = sessao.scalar(
                select(FormaPagamento.id).where(FormaPagamento.tipo == "dinheiro")
            )
            dinheiro_devolver = sum(
                lancamento.valor_centavos
                for lancamento in lancamentos
                if lancamento.forma_pagamento_id == dinheiro_id
            )
            if dinheiro_devolver > CaixaRepository(sessao).dinheiro_esperado(caixa):
                raise ValueError(
                    "Dinheiro insuficiente no caixa para o estorno. Registre um suprimento."
                )
            categoria = sessao.scalar(
                select(CategoriaFinanceira).where(CategoriaFinanceira.codigo == "estorno_venda")
            )
            if categoria is None:
                raise RuntimeError("Categoria financeira de estorno ausente.")
            instante = agora_utc()
            estorno = EstornoVenda(
                venda_id=venda_id,
                usuario_id=ator_id,
                caixa_id=caixa.id,
                data_hora=instante,
                motivo=motivo,
            )
            sessao.add(estorno)
            venda.status = "estornada"
            itens = sessao.scalars(select(ItemVenda).where(ItemVenda.venda_id == venda_id)).all()
            for item in itens:
                origem = sessao.scalar(
                    select(MovimentacaoEstoque).where(MovimentacaoEstoque.item_venda_id == item.id)
                )
                if origem is None:
                    raise RuntimeError("Movimentação original da venda ausente.")
                retorno = MovimentacaoEstoque(
                    produto_id=item.produto_id,
                    usuario_id=ator_id,
                    data_hora=instante,
                    tipo="estorno",
                    quantidade=item.quantidade,
                    motivo=motivo,
                    custo_unitario_centavos=item.custo_unitario_centavos,
                    movimentacao_origem_id=origem.id,
                )
                sessao.add(retorno)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="movimentacoes_estoque",
                    entidade_id=retorno.id,
                    acao="criar",
                    depois={
                        "venda_id": venda_id,
                        "quantidade": item.quantidade,
                        "origem_id": origem.id,
                    },
                )
            for lancamento in lancamentos:
                reverso = LancamentoFinanceiro(
                    categoria_financeira_id=categoria.id,
                    usuario_id=ator_id,
                    data_hora=instante,
                    direcao="saida",
                    tipo="estorno",
                    valor_centavos=lancamento.valor_centavos,
                    descricao=f"Estorno da venda #{venda_id}: {motivo}",
                    forma_pagamento_id=lancamento.forma_pagamento_id,
                    caixa_id=caixa.id,
                    lancamento_origem_id=lancamento.id,
                )
                sessao.add(reverso)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="lancamentos_financeiros",
                    entidade_id=reverso.id,
                    acao="estornar",
                    depois={
                        "venda_id": venda_id,
                        "origem_id": lancamento.id,
                        "valor_centavos": reverso.valor_centavos,
                    },
                )
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="vendas",
                entidade_id=venda_id,
                acao="estornar",
                antes={"status": "finalizada"},
                depois={"status": "estornada", "motivo": motivo},
            )
