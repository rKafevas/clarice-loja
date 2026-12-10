"""Consultas de vendas recentes e seus detalhes."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from loja.db.models import Usuario, Venda
from loja.domain.venda import VendaResumo


class VendaRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def por_id(self, venda_id: int) -> Venda | None:
        return self.sessao.get(Venda, venda_id)

    def resumo_por_id(self, venda_id: int) -> VendaResumo | None:
        linha = self.sessao.execute(
            select(Venda, Usuario.nome).join(Usuario).where(Venda.id == venda_id)
        ).one_or_none()
        if linha is None:
            return None
        venda, nome = linha
        return VendaResumo(
            id=venda.id,
            data_hora=venda.data_hora,
            total_centavos=venda.total_centavos,
            status=venda.status,
            usuario=nome,
        )

    def recentes(
        self, antes_id: int | None = None, limite: int = 100
    ) -> tuple[list[VendaResumo], bool]:
        consulta = select(Venda, Usuario.nome).join(Usuario).order_by(Venda.id.desc())
        if antes_id is not None:
            consulta = consulta.where(Venda.id < antes_id)
        linhas = self.sessao.execute(consulta.limit(limite + 1)).all()
        return [
            VendaResumo(
                id=venda.id,
                data_hora=venda.data_hora,
                total_centavos=venda.total_centavos,
                status=venda.status,
                usuario=nome,
            )
            for venda, nome in linhas[:limite]
        ], len(linhas) > limite
