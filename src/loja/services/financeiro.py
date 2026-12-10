"""Lançamentos financeiros manuais e consultas por período."""

from collections.abc import Callable
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from loja.db.models import (
    CategoriaFinanceira,
    Configuracao,
    FormaPagamento,
    LancamentoFinanceiro,
)
from loja.domain.financeiro import (
    CategoriaFinanceiraResumo,
    FiltroFinanceiro,
    LancamentoResumo,
    ResumoFinanceiro,
)
from loja.domain.produto import texto_busca
from loja.repositories.caixa import CaixaRepository
from loja.repositories.financeiro import FinanceiroRepository
from loja.services.auditoria import AuditoriaService
from loja.services.auth import AuthService, PermissaoNegada
from loja.utils.tempo import agora_utc


class FinanceiroService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.auditoria = AuditoriaService()

    @staticmethod
    def _iniciar_escrita(sessao: Session) -> None:
        sessao.connection().exec_driver_sql("BEGIN IMMEDIATE")

    def pode_consultar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            except PermissaoNegada:
                return False
            return True

    def fuso_horario(self, ator_id: int) -> str:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            configuracao = sessao.get(Configuracao, 1)
            return configuracao.fuso_horario if configuracao else "America/Recife"

    def categorias(self, ator_id: int) -> list[CategoriaFinanceiraResumo]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            consulta = (
                select(CategoriaFinanceira)
                .where(CategoriaFinanceira.ativo == 1)
                .order_by(CategoriaFinanceira.nome)
            )
            return [
                CategoriaFinanceiraResumo(item.id, item.nome, item.direcao, item.codigo)
                for item in sessao.scalars(consulta)
            ]

    def formas_pagamento(self, ator_id: int) -> list[tuple[str, str]]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            consulta = (
                select(FormaPagamento)
                .where(FormaPagamento.ativo == 1, FormaPagamento.tipo != "fiado")
                .order_by(FormaPagamento.id)
            )
            return [(item.codigo, item.nome) for item in sessao.scalars(consulta)]

    def criar_categoria(self, ator_id: int, nome: str, direcao: str) -> int:
        nome = nome.strip()
        if not nome or len(nome) > 100:
            raise ValueError("Informe uma categoria com até 100 caracteres.")
        if direcao not in ("entrada", "saida"):
            raise ValueError("Escolha entrada ou saída.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.gerenciar")
            existentes = sessao.scalars(
                select(CategoriaFinanceira).where(CategoriaFinanceira.direcao == direcao)
            )
            if any(texto_busca(item.nome) == texto_busca(nome) for item in existentes):
                raise ValueError("Já existe uma categoria com esse nome e direção.")
            categoria = CategoriaFinanceira(
                codigo=f"manual_{uuid4().hex}", nome=nome, direcao=direcao, ativo=1
            )
            sessao.add(categoria)
            sessao.flush()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="categorias_financeiras",
                entidade_id=categoria.id,
                acao="criar",
                depois={"nome": nome, "direcao": direcao},
            )
            return categoria.id

    def registrar(
        self,
        ator_id: int,
        direcao: str,
        valor_centavos: int,
        descricao: str,
        categoria_id: int,
        forma_codigo: str,
    ) -> int:
        if direcao not in ("entrada", "saida"):
            raise ValueError("Escolha entrada ou saída.")
        if valor_centavos <= 0 or valor_centavos > 2**63 - 1:
            raise ValueError("Informe um valor positivo dentro do limite.")
        descricao = descricao.strip()
        if not descricao:
            raise ValueError("Informe a descrição do lançamento.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.gerenciar")
            categoria = sessao.get(CategoriaFinanceira, categoria_id)
            if (
                categoria is None
                or not categoria.ativo
                or categoria.direcao != direcao
                or not (
                    categoria.codigo.startswith("manual_")
                    or categoria.codigo in ("outras_entradas", "outras_saidas")
                )
            ):
                raise ValueError("Categoria indisponível para este lançamento.")
            forma = sessao.scalar(
                select(FormaPagamento).where(FormaPagamento.codigo == forma_codigo)
            )
            if forma is None or not forma.ativo or forma.tipo == "fiado":
                raise ValueError("Forma de pagamento indisponível.")
            caixa_id = None
            if forma.tipo == "dinheiro":
                repositorio_caixa = CaixaRepository(sessao)
                caixa = repositorio_caixa.aberto()
                if caixa is None:
                    raise ValueError("Abra o caixa para registrar dinheiro físico.")
                if direcao == "saida" and valor_centavos > repositorio_caixa.dinheiro_esperado(
                    caixa
                ):
                    raise ValueError("Dinheiro insuficiente no caixa.")
                caixa_id = caixa.id
            lancamento = LancamentoFinanceiro(
                categoria_financeira_id=categoria.id,
                usuario_id=ator_id,
                data_hora=agora_utc(),
                direcao=direcao,
                tipo="manual",
                valor_centavos=valor_centavos,
                descricao=descricao,
                forma_pagamento_id=forma.id,
                caixa_id=caixa_id,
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
                    "direcao": direcao,
                    "valor_centavos": valor_centavos,
                    "descricao": descricao,
                    "categoria_id": categoria_id,
                    "forma": forma.codigo,
                },
            )
            return lancamento.id

    def estornar(self, ator_id: int, lancamento_id: int, motivo: str) -> int:
        motivo = motivo.strip()
        if not motivo:
            raise ValueError("Informe o motivo do estorno.")
        with self.fabrica() as sessao, sessao.begin():
            self._iniciar_escrita(sessao)
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.gerenciar")
            origem = sessao.get(LancamentoFinanceiro, lancamento_id)
            if origem is None or origem.tipo != "manual":
                raise ValueError("Lançamento manual não encontrado.")
            ja_estornado = sessao.scalar(
                select(LancamentoFinanceiro.id).where(
                    LancamentoFinanceiro.lancamento_origem_id == lancamento_id
                )
            )
            if ja_estornado is not None:
                raise ValueError("Lançamento já estornado.")
            direcao = "saida" if origem.direcao == "entrada" else "entrada"
            forma = sessao.get(FormaPagamento, origem.forma_pagamento_id)
            if forma is None:
                raise RuntimeError("Forma de pagamento original ausente.")
            caixa_id = None
            if forma.tipo == "dinheiro":
                repositorio_caixa = CaixaRepository(sessao)
                caixa = repositorio_caixa.aberto()
                if caixa is None:
                    raise ValueError("Abra o caixa para estornar dinheiro físico.")
                if (
                    direcao == "saida"
                    and origem.valor_centavos > repositorio_caixa.dinheiro_esperado(caixa)
                ):
                    raise ValueError("Dinheiro insuficiente no caixa para o estorno.")
                caixa_id = caixa.id
            reverso = LancamentoFinanceiro(
                categoria_financeira_id=origem.categoria_financeira_id,
                usuario_id=ator_id,
                data_hora=agora_utc(),
                direcao=direcao,
                tipo="estorno",
                valor_centavos=origem.valor_centavos,
                descricao=f"Estorno do lançamento #{origem.id}: {motivo}",
                forma_pagamento_id=origem.forma_pagamento_id,
                caixa_id=caixa_id,
                lancamento_origem_id=origem.id,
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
                    "origem_id": origem.id,
                    "valor_centavos": reverso.valor_centavos,
                    "motivo": motivo,
                },
            )
            return reverso.id

    def listar(
        self,
        ator_id: int,
        filtro: FiltroFinanceiro,
        antes_id: int | None = None,
    ) -> tuple[list[LancamentoResumo], bool]:
        filtro.validar()
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            configuracao = sessao.get(Configuracao, 1)
            fuso = configuracao.fuso_horario if configuracao else "America/Recife"
            return FinanceiroRepository(sessao).listar(filtro, fuso, antes_id)

    def resumo(self, ator_id: int, filtro: FiltroFinanceiro) -> ResumoFinanceiro:
        filtro.validar()
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            configuracao = sessao.get(Configuracao, 1)
            fuso = configuracao.fuso_horario if configuracao else "America/Recife"
            return FinanceiroRepository(sessao).resumir(filtro, fuso)
