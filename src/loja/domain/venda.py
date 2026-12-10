"""Dados puros de carrinho, pagamento e rateio de desconto."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LinhaCarrinho:
    produto_id: int
    quantidade: int
    preco_esperado_centavos: int


@dataclass(frozen=True)
class Pagamento:
    forma: str
    valor_centavos: int
    entregue_centavos: int


@dataclass(frozen=True)
class ProdutoPDV:
    id: int
    nome: str
    sku: str
    codigo_barras: str | None
    preco_centavos: int


@dataclass(frozen=True)
class VendaResultado:
    id: int
    total_centavos: int
    troco_centavos: int


@dataclass(frozen=True)
class VendaResumo:
    id: int
    data_hora: str
    total_centavos: int
    status: str
    usuario: str


def ratear_desconto(subtotais: list[int], desconto: int) -> list[int]:
    total = sum(subtotais)
    if desconto < 0 or desconto > total:
        raise ValueError("Desconto inválido.")
    if total == 0:
        return [0] * len(subtotais)
    bases = [valor * desconto // total for valor in subtotais]
    restante = desconto - sum(bases)
    ordem = sorted(
        range(len(subtotais)),
        key=lambda indice: (-(subtotais[indice] * desconto % total), indice),
    )
    for indice in ordem[:restante]:
        bases[indice] += 1
    return bases
