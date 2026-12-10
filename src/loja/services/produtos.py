"""Cadastro de produtos, categorias e desativação com auditoria."""

from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from loja.db.models import Categoria, Produto
from loja.domain.produto import CategoriaResumo, DadosProduto, ProdutoResumo, texto_busca
from loja.repositories.produtos import ProdutoRepository
from loja.services.auditoria import AuditoriaService
from loja.services.auth import AuthService
from loja.utils.tempo import agora_utc

_FOTO_INALTERADA = object()


class ProdutoService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.auditoria = AuditoriaService()

    def listar(
        self, ator_id: int, busca: str = "", incluir_inativos: bool = False
    ) -> tuple[list[ProdutoResumo], bool]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "produtos.consultar")
            return ProdutoRepository(sessao).listar(busca, incluir_inativos)

    def categorias(self, ator_id: int) -> list[CategoriaResumo]:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "produtos.consultar")
            return ProdutoRepository(sessao).categorias()

    def pode_gerenciar(self, ator_id: int) -> bool:
        from loja.services.auth import PermissaoNegada

        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "produtos.gerenciar")
            except PermissaoNegada:
                return False
            return True

    def criar_categoria(self, ator_id: int, nome: str) -> int:
        nome = nome.strip()
        if not nome or len(nome) > 100:
            raise ValueError("Informe uma categoria com até 100 caracteres.")
        try:
            with self.fabrica() as sessao, sessao.begin():
                self.auth.exigir_permissao(sessao, ator_id, "produtos.gerenciar")
                categoria = Categoria(nome=nome, nome_busca=texto_busca(nome), ativo=1)
                sessao.add(categoria)
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="categorias",
                    entidade_id=categoria.id,
                    acao="criar",
                    depois={"nome": nome},
                )
                return categoria.id
        except IntegrityError as erro:
            raise ValueError("Já existe uma categoria com esse nome.") from erro

    def obter_foto(self, ator_id: int, produto_id: int) -> bytes | None:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "produtos.consultar")
            produto = ProdutoRepository(sessao).por_id(produto_id)
            if produto is None:
                raise ValueError("Produto não encontrado.")
            return produto.foto

    def salvar(
        self, ator_id: int, dados: DadosProduto, produto_id: int | None = None,
        *, foto: bytes | None | object = _FOTO_INALTERADA,
        miniatura: bytes | None = None,
    ) -> int:
        dados.validar()
        if foto is not _FOTO_INALTERADA:
            if foto is not None and (not isinstance(foto, bytes) or len(foto) > 2_000_000):
                raise ValueError("A foto deve ter no máximo 2 MB.")
            if miniatura is not None and len(miniatura) > 100_000:
                raise ValueError("A miniatura da foto é muito grande.")
            if (foto is None) != (miniatura is None):
                raise ValueError("Foto e miniatura devem ser informadas juntas.")
        try:
            with self.fabrica() as sessao, sessao.begin():
                self.auth.exigir_permissao(sessao, ator_id, "produtos.gerenciar")
                if dados.categoria_id is not None:
                    categoria = sessao.get(Categoria, dados.categoria_id)
                    if categoria is None or not categoria.ativo:
                        raise ValueError("Categoria indisponível.")
                produto = ProdutoRepository(sessao).por_id(produto_id) if produto_id else None
                if produto_id and produto is None:
                    raise ValueError("Produto não encontrado.")
                instante = agora_utc()
                antes = self._valores(produto) if produto else None
                if produto is None:
                    produto = Produto(criado_em=instante, ativo=1, unidade="un")
                    sessao.add(produto)
                produto.nome = dados.nome.strip()
                produto.nome_busca = texto_busca(dados.nome)
                produto.sku = dados.sku.strip().upper()
                codigo_barras = dados.codigo_barras.strip() if dados.codigo_barras else ""
                produto.codigo_barras = codigo_barras or None
                produto.categoria_id = dados.categoria_id
                produto.custo_atual_centavos = dados.custo_centavos
                produto.preco_venda_centavos = dados.preco_centavos
                produto.estoque_minimo = dados.estoque_minimo
                if foto is not _FOTO_INALTERADA:
                    assert foto is None or isinstance(foto, bytes)
                    produto.foto = foto
                    produto.foto_miniatura = miniatura
                produto.alterado_em = instante
                sessao.flush()
                self.auditoria.registrar(
                    sessao,
                    usuario_id=ator_id,
                    entidade="produtos",
                    entidade_id=produto.id,
                    acao="editar" if antes else "criar",
                    antes=antes,
                    depois=self._valores(produto),
                )
                return produto.id
        except IntegrityError as erro:
            raise ValueError("SKU ou código de barras já cadastrado.") from erro

    def definir_ativo(self, ator_id: int, produto_id: int, ativo: bool) -> None:
        with self.fabrica() as sessao, sessao.begin():
            self.auth.exigir_permissao(sessao, ator_id, "produtos.gerenciar")
            produto = ProdutoRepository(sessao).por_id(produto_id)
            if produto is None:
                raise ValueError("Produto não encontrado.")
            if bool(produto.ativo) == ativo:
                return
            antes = self._valores(produto)
            produto.ativo = int(ativo)
            produto.alterado_em = agora_utc()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="produtos",
                entidade_id=produto.id,
                acao="reativar" if ativo else "excluir",
                antes=antes,
                depois=self._valores(produto),
            )

    @staticmethod
    def _valores(produto: Produto) -> dict[str, str | int | None]:
        return {
            "nome": produto.nome,
            "sku": produto.sku,
            "codigo_barras": produto.codigo_barras,
            "categoria_id": produto.categoria_id,
            "custo_centavos": produto.custo_atual_centavos,
            "preco_centavos": produto.preco_venda_centavos,
            "estoque_minimo": produto.estoque_minimo,
            "ativo": produto.ativo,
            "tem_foto": produto.foto_miniatura is not None,
        }
