"""Registro imutável de alterações relevantes."""

import json
from typing import Any

from sqlalchemy.orm import Session

from loja.db.models import Auditoria
from loja.utils.tempo import agora_utc


class AuditoriaService:
    def registrar(
        self,
        sessao: Session,
        *,
        usuario_id: int | None,
        entidade: str,
        entidade_id: int | None,
        acao: str,
        antes: dict[str, Any] | None = None,
        depois: dict[str, Any] | None = None,
    ) -> Auditoria:
        evento = Auditoria(
            usuario_id=usuario_id,
            data_hora=agora_utc(),
            entidade=entidade,
            entidade_id=entidade_id,
            acao=acao,
            valores_antes=json.dumps(antes, ensure_ascii=False) if antes is not None else None,
            valores_depois=json.dumps(depois, ensure_ascii=False) if depois is not None else None,
        )
        sessao.add(evento)
        return evento
