"""Resultados de relatórios independentes da interface e dos formatos de arquivo."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PeriodoRelatorio:
    inicio: date
    fim: date

    def validar(self) -> None:
        if self.fim < self.inicio:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")


@dataclass(frozen=True)
class ColunaRelatorio:
    titulo: str
    tipo: str = "texto"  # texto, numero ou dinheiro (centavos)


@dataclass(frozen=True)
class Relatorio:
    codigo: str
    titulo: str
    colunas: tuple[ColunaRelatorio, ...]
    linhas: tuple[tuple[str | int, ...], ...]
    total: tuple[str | int, ...] | None = None
    grafico: tuple[tuple[str, int], ...] = ()
    periodo: PeriodoRelatorio | None = None
