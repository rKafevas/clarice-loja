"""Conversão BRL sem ponto flutuante."""

import re

VALOR_BRL = re.compile(r"(?:0|[1-9]\d*|[1-9]\d{0,2}(?:\.\d{3})+)(?:,\d{1,2})?")


def ler_centavos(texto: str) -> int:
    valor = texto.strip().removeprefix("R$").strip()
    if not VALOR_BRL.fullmatch(valor):
        raise ValueError("Informe um valor em reais, como 12,50.")
    reais, _, centavos = valor.replace(".", "").partition(",")
    resultado = int(reais) * 100 + int(centavos.ljust(2, "0") or "0")
    if resultado > 2**63 - 1:
        raise ValueError("O valor excede o limite permitido.")
    return resultado


def formatar_reais(centavos: int) -> str:
    sinal = "-" if centavos < 0 else ""
    reais, centavos_restantes = divmod(abs(centavos), 100)
    reais_formatados = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {reais_formatados},{centavos_restantes:02d}"
