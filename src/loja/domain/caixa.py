"""Visões imutáveis da sessão de caixa e seus lançamentos."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SessaoCaixa:
    id: int
    aberto_em: str
    aberto_por: str
    valor_inicial_centavos: int
    esperado_centavos: int
    fechado_em: str | None
    fechado_por: str | None
    contado_centavos: int | None
    diferenca_centavos: int | None


@dataclass(frozen=True)
class MovimentoCaixa:
    id: int
    data_hora: str
    tipo: str
    direcao: str
    valor_centavos: int
    descricao: str
    usuario: str
