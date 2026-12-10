"""Entradas, ajustes e perdas de estoque em transações atômicas."""

from collections.abc import Callable, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from loja.db.models import (
    Compra,
    Configuracao,
    Fornecedor,
    ItemCompra,
    MovimentacaoEstoque,
    Produto,
)
from loja.domain.estoque import FornecedorResumo, ItemEntrada, MovimentoResumo, SaldoProduto
from loja.domain.produto import texto_busca
from loja.repositories.estoque import EstoqueRepository
from loja.services.auditoria import AuditoriaService
from loja.services.auth import AuthService, PermissaoNegada
from loja.utils.tempo import agora_utc


class EstoqueService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.auditoria = AuditoriaService()

    @staticmethod
    def _iniciar_escrita(sessao: Session) -> None:
        # A reserva de escrita vem antes de consultar o saldo.
        sessao.connection().exec_driver_sql("BEGIN IMMEDIATE")

    def pode_gerenciar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "estoque.gerenciar")
            except PermissaoNegada:
                return False
            return True

    def listar_saldos(
        self, ator_id: int, busca: str = "", incluir_inativos: bool = False
    ) -> tuple[list[SaldoProduto], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "estoque.consultar")
            return EstoqueRepository(sessao).listar_saldos(busca, incluir_inativos)

    def historico(
        self, ator_id: int, produto_id: int, antes_id: int | None = None
    ) -> tuple[list[MovimentoResumo], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "estoque.consultar")
            if sessao.get(Produto, produto_id) is None:
                raise ValueError("Produto não encontrado.")
            return EstoqueRepository(sessao).historico(produto_id, antes_id)

    def fornecedores(self, ator_id: int) -> list[FornecedorResumo]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "estoque.consultar")
            return EstoqueRepository(sessao).fornecedores()

    def fuso_horario(self, ator_id: int) -> str:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "estoque.consultar")
            configuracao = sessao.get(Configuracao, 1)
            return configuracao.fuso_horario if configuracao else "America/Recife"

    def criar_fornecedor(self, ator_id: int, nome: str) -> int:
        nome = nome.strip()
        if not nome or len(nome) > 160:
            raise ValueError("Informe o nome do fornecedor com até 160 caracteres.")
        try:
            with self.fabrica() as sessao, sessao.begin():
                self._iniciar_escrita(sessao)
                self.auth.exigir_permissao(sessao, ator_id, "estoque.gerenciar")
                instante = agora_utc()
                fornecedor = Fornecedor(
                    nome=nome,
                    nome_busca=texto_busca(nome),
                    ativo=1,
                    criado_em=instante,
                    alterado_em=instante,
                )
                sessao.add(fornecedor)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="fornecedores",
                    entidade_id=fornecedor.id,
                    acao="criar",
                    depois={"nome": nome},
                )
                return fornecedor.id
        except IntegrityError as erro:
            raise ValueError("Não foi possível cadastrar o fornecedor.") from erro

    def comprar(
        self,
        ator_id: int,
        fornecedor_id: int,
        itens: Sequence[ItemEntrada],
        documento: str | None = None,
    ) -> int:
        if not itens:
            raise ValueError("Inclua pelo menos um item na compra.")
        if documento and len(documento.strip()) > 80:
            raise ValueError("O número do documento deve ter até 80 caracteres.")
        for item in itens:
            item.validar()
        total = sum(item.quantidade * item.custo_centavos for item in itens)
        if total > 2**63 - 1:
            raise ValueError("O total da compra excede o limite permitido.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "estoque.gerenciar")
            fornecedor = sessao.get(Fornecedor, fornecedor_id)
            if fornecedor is None or not fornecedor.ativo:
                raise ValueError("Fornecedor indisponível.")
            instante = agora_utc()
            numero_documento = documento.strip() if documento else ""
            compra = Compra(
                fornecedor_id=fornecedor_id,
                usuario_id=ator_id,
                data_hora=instante,
                documento=numero_documento or None,
                status="confirmada",
                total_centavos=total,
            )
            sessao.add(compra)
            sessao.flush()
            repositorio = EstoqueRepository(sessao)
            detalhes: list[dict[str, str | int]] = []
            for entrada in itens:
                sku = entrada.sku.strip().upper()
                produto = sessao.scalar(select(Produto).where(Produto.sku == sku))
                if produto is None or not produto.ativo:
                    raise ValueError(f"Produto com SKU {sku} não encontrado ou inativo.")
                saldo_anterior = repositorio.saldo(produto.id)
                linha_compra = ItemCompra(
                    compra_id=compra.id,
                    produto_id=produto.id,
                    quantidade=entrada.quantidade,
                    custo_unitario_centavos=entrada.custo_centavos,
                    total_centavos=entrada.quantidade * entrada.custo_centavos,
                )
                sessao.add(linha_compra)
                sessao.flush()
                movimento = MovimentacaoEstoque(
                    produto_id=produto.id,
                    usuario_id=ator_id,
                    data_hora=instante,
                    tipo="compra",
                    quantidade=entrada.quantidade,
                    motivo="",
                    custo_unitario_centavos=entrada.custo_centavos,
                    item_compra_id=linha_compra.id,
                )
                sessao.add(movimento)
                # Inclui o movimento pendente no saldo da próxima linha do mesmo produto.
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="movimentacoes_estoque",
                    entidade_id=movimento.id,
                    acao="criar",
                    depois={
                        "produto_id": produto.id,
                        "tipo": "compra",
                        "quantidade": entrada.quantidade,
                        "compra_id": compra.id,
                    },
                )
                custo_anterior = produto.custo_atual_centavos
                if saldo_anterior > 0:
                    soma = (
                        saldo_anterior * custo_anterior
                        + entrada.quantidade * entrada.custo_centavos
                    )
                    produto.custo_atual_centavos = (
                        soma + (saldo_anterior + entrada.quantidade) // 2
                    ) // (saldo_anterior + entrada.quantidade)
                else:
                    produto.custo_atual_centavos = entrada.custo_centavos
                produto.alterado_em = instante
                if custo_anterior != produto.custo_atual_centavos:
                    self.auditoria.registrar(
                        sessao,
                        usuario_id=ator_id,
                        entidade="produtos",
                        entidade_id=produto.id,
                        acao="editar_custo",
                        antes={"custo_centavos": custo_anterior},
                        depois={"custo_centavos": produto.custo_atual_centavos},
                    )
                detalhes.append(
                    {
                        "sku": sku,
                        "quantidade": entrada.quantidade,
                        "custo_centavos": entrada.custo_centavos,
                    }
                )
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="compras",
                entidade_id=compra.id,
                acao="criar",
                depois={"fornecedor_id": fornecedor_id, "total_centavos": total, "itens": detalhes},
            )
            return compra.id

    def registrar_saldo_inicial(self, ator_id: int, produto_id: int, quantidade: int) -> int:
        if quantidade <= 0:
            raise ValueError("O saldo inicial deve ser positivo.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "estoque.gerenciar")
            produto = sessao.get(Produto, produto_id)
            if produto is None or not produto.ativo:
                raise ValueError("Produto não encontrado ou inativo.")
            if (
                sessao.scalar(
                    select(MovimentacaoEstoque.id)
                    .where(MovimentacaoEstoque.produto_id == produto_id)
                    .limit(1)
                )
                is not None
            ):
                raise ValueError("Este produto já possui movimentações. Use Ajuste.")
            return self._registrar_movimento(
                sessao, ator_id, produto, "saldo_inicial", quantidade, "Cadastro inicial"
            )

    def ajustar(self, ator_id: int, produto_id: int, diferenca: int, motivo: str) -> int:
        if diferenca == 0:
            raise ValueError("Informe uma diferença diferente de zero.")
        return self._alterar_saldo(ator_id, produto_id, "ajuste", diferenca, motivo)

    def registrar_perda(self, ator_id: int, produto_id: int, quantidade: int, motivo: str) -> int:
        if quantidade <= 0:
            raise ValueError("A quantidade perdida deve ser positiva.")
        return self._alterar_saldo(ator_id, produto_id, "perda", -quantidade, motivo)

    def _alterar_saldo(
        self,
        ator_id: int,
        produto_id: int,
        tipo: str,
        diferenca: int,
        motivo: str,
    ) -> int:
        motivo = motivo.strip()
        if not motivo:
            raise ValueError("Informe o motivo da movimentação.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "estoque.gerenciar")
            produto = sessao.get(Produto, produto_id)
            if produto is None:
                raise ValueError("Produto não encontrado.")
            saldo = EstoqueRepository(sessao).saldo(produto_id)
            configuracao = sessao.get(Configuracao, 1)
            permite_negativo = bool(configuracao and configuracao.permitir_estoque_negativo)
            if saldo + diferenca < 0 and not permite_negativo:
                raise ValueError(f"Estoque insuficiente. Saldo atual: {saldo} un.")
            return self._registrar_movimento(sessao, ator_id, produto, tipo, diferenca, motivo)

    def _registrar_movimento(
        self,
        sessao: Session,
        ator_id: int,
        produto: Produto,
        tipo: str,
        quantidade: int,
        motivo: str,
    ) -> int:
        movimento = MovimentacaoEstoque(
            produto_id=produto.id,
            usuario_id=ator_id,
            data_hora=agora_utc(),
            tipo=tipo,
            quantidade=quantidade,
            motivo=motivo,
            custo_unitario_centavos=produto.custo_atual_centavos,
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
                "produto_id": produto.id,
                "tipo": tipo,
                "quantidade": quantidade,
                "motivo": motivo,
            },
        )
        return movimento.id
