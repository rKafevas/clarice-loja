"""Dados e validações puras de produto."""

import unicodedata
from dataclasses import dataclass


def texto_busca(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.strip())
    sem_acentos = "".join(letra for letra in decomposto if not unicodedata.combining(letra))
    return " ".join(sem_acentos.casefold().split())


@dataclass(frozen=True)
class DadosProduto:
    nome: str
    sku: str
    codigo_barras: str | None
    categoria_id: int | None
    custo_centavos: int
    preco_centavos: int
    estoque_minimo: int

    def validar(self) -> None:
        if not self.nome.strip() or len(self.nome.strip()) > 160:
            raise ValueError("Informe um nome com até 160 caracteres.")
        if not self.sku.strip() or len(self.sku.strip()) > 64:
            raise ValueError("Informe um SKU com até 64 caracteres.")
        if self.codigo_barras and len(self.codigo_barras.strip()) > 64:
            raise ValueError("O código de barras deve ter até 64 caracteres.")
        if self.categoria_id is not None and self.categoria_id < 1:
            raise ValueError("Categoria inválida.")
        if min(self.custo_centavos, self.preco_centavos, self.estoque_minimo) < 0:
            raise ValueError("Custo, preço e estoque mínimo não podem ser negativos.")
        if self.custo_centavos > 20_000 or self.preco_centavos > 20_000:
            raise ValueError("Custo e preço de venda devem ser de até R$ 200,00.")
        if max(self.custo_centavos, self.preco_centavos, self.estoque_minimo) > 2**63 - 1:
            raise ValueError("Um valor do produto excede o limite permitido.")


@dataclass(frozen=True)
class ProdutoResumo:
    id: int
    nome: str
    sku: str
    codigo_barras: str | None
    categoria_id: int | None
    categoria: str
    custo_centavos: int
    preco_centavos: int
    estoque_minimo: int
    ativo: bool
    foto_miniatura: bytes | None = None

    @property
    def lucro_bruto_unitario_centavos(self) -> int:
        """Estimativa pelo cadastro atual, independente de estoque ou vendas."""
        return self.preco_centavos - self.custo_centavos


@dataclass(frozen=True)
class CategoriaResumo:
    id: int
    nome: str
