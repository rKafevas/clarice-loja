"""Instantes UTC com representação ordenável no SQLite."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def agora_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def formatar_data_hora(instante_utc: str, fuso: str) -> str:
    instante = datetime.strptime(instante_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return instante.astimezone(ZoneInfo(fuso)).strftime("%d/%m/%Y %H:%M")
