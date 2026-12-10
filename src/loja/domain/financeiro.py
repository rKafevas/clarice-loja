"""Filtros e resultados financeiros independentes do banco e da interface."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FiltroFinanceiro:
    inicio: date
    fim: date
    direcao: str | None = None
    categoria_id: int | None = None

    def validar(self) -> None:
        if self.fim < self.inicio:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        if self.direcao not in (None, "entrada", "saida"):
            raise ValueError("Direção financeira inválida.")
        if self.categoria_id is not None and self.categoria_id < 1:
            raise ValueError("Categoria inválida.")


@dataclass(frozen=True)
class CategoriaFinanceiraResumo:
    id: int
    nome: str
    direcao: str
    codigo: str


@dataclass(frozen=True)
class LancamentoResumo:
    id: int
    data_hora: str
    direcao: str
    tipo: str
    valor_centavos: int
    descricao: str
    categoria: str
    forma: str
    usuario: str
    estornado: bool


@dataclass(frozen=True)
class ResumoFinanceiro:
    entradas_centavos: int
    saidas_centavos: int
    saldo_centavos: int
