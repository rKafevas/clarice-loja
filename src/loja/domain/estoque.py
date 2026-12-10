"""Tipos de entrada e consulta de estoque."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ItemEntrada:
    sku: str
    quantidade: int
    custo_centavos: int

    def validar(self) -> None:
        if not self.sku.strip():
            raise ValueError("Informe o SKU de cada item.")
        if self.quantidade <= 0:
            raise ValueError("A quantidade da compra deve ser positiva.")
        if self.custo_centavos < 0:
            raise ValueError("O custo da compra não pode ser negativo.")
        if self.custo_centavos > 20_000:
            raise ValueError("O custo unitário da compra deve ser de até R$ 200,00.")


@dataclass(frozen=True)
class SaldoProduto:
    id: int
    nome: str
    sku: str
    saldo: int
    minimo: int
    custo_centavos: int
    ativo: bool


@dataclass(frozen=True)
class MovimentoResumo:
    id: int
    data_hora: str
    tipo: str
    quantidade: int
    motivo: str
    usuario: str
    referencia: str


@dataclass(frozen=True)
class FornecedorResumo:
    id: int
    nome: str
