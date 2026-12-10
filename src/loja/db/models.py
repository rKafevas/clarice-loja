"""Schema tipado. Valores monetários são centavos e instantes são UTC ISO 8601."""

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Perfil(Base):
    __tablename__ = "perfis"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(32), unique=True)
    nome: Mapped[str] = mapped_column(String(80))


class Permissao(Base):
    __tablename__ = "permissoes"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    nome: Mapped[str] = mapped_column(String(100))


class PerfilPermissao(Base):
    __tablename__ = "perfil_permissoes"
    perfil_id: Mapped[int] = mapped_column(ForeignKey("perfis.id"), primary_key=True)
    permissao_id: Mapped[int] = mapped_column(ForeignKey("permissoes.id"), primary_key=True)


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (CheckConstraint("ativo IN (0, 1)", name="ativo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(80))
    login_normalizado: Mapped[str] = mapped_column(String(80), unique=True)
    nome: Mapped[str] = mapped_column(String(120))
    senha_hash: Mapped[str] = mapped_column(String(255))
    perfil_id: Mapped[int] = mapped_column(ForeignKey("perfis.id"))
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    criado_em: Mapped[str] = mapped_column(String(20))
    alterado_em: Mapped[str] = mapped_column(String(20))


class Categoria(Base):
    __tablename__ = "categorias"
    __table_args__ = (CheckConstraint("ativo IN (0, 1)", name="ativo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    nome_busca: Mapped[str] = mapped_column(String(100), unique=True)
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class CategoriaFinanceira(Base):
    __tablename__ = "categorias_financeiras"
    __table_args__ = (
        CheckConstraint("direcao IN ('entrada', 'saida', 'transferencia')", name="direcao"),
        CheckConstraint("ativo IN (0, 1)", name="ativo"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True)
    nome: Mapped[str] = mapped_column(String(100))
    direcao: Mapped[str] = mapped_column(String(20))
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class Produto(Base):
    __tablename__ = "produtos"
    __table_args__ = (
        CheckConstraint("custo_atual_centavos >= 0", name="custo"),
        CheckConstraint("preco_venda_centavos >= 0", name="preco"),
        CheckConstraint("estoque_minimo >= 0", name="minimo"),
        CheckConstraint("unidade = 'un'", name="unidade"),
        CheckConstraint("ativo IN (0, 1)", name="ativo"),
        Index("ix_produtos_nome_busca", "nome_busca"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    nome_busca: Mapped[str] = mapped_column(String(160))
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    codigo_barras: Mapped[str | None] = mapped_column(String(64), unique=True)
    foto: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    foto_miniatura: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categorias.id"))
    unidade: Mapped[str] = mapped_column(String(8), default="un", server_default="un")
    custo_atual_centavos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    preco_venda_centavos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    estoque_minimo: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    criado_em: Mapped[str] = mapped_column(String(20))
    alterado_em: Mapped[str] = mapped_column(String(20))


class Cliente(Base):
    __tablename__ = "clientes"
    __table_args__ = (
        CheckConstraint("limite_credito_centavos >= 0", name="limite"),
        CheckConstraint("ativo IN (0, 1)", name="ativo"),
        Index("ix_clientes_nome_busca", "nome_busca"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    nome_busca: Mapped[str] = mapped_column(String(160))
    contato: Mapped[str | None] = mapped_column(String(160))
    documento: Mapped[str | None] = mapped_column(String(32), unique=True)
    limite_credito_centavos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    criado_em: Mapped[str] = mapped_column(String(20))
    alterado_em: Mapped[str] = mapped_column(String(20))


class Fornecedor(Base):
    __tablename__ = "fornecedores"
    __table_args__ = (
        CheckConstraint("ativo IN (0, 1)", name="ativo"),
        Index("ix_fornecedores_nome_busca", "nome_busca"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    nome_busca: Mapped[str] = mapped_column(String(160))
    contato: Mapped[str | None] = mapped_column(String(160))
    documento: Mapped[str | None] = mapped_column(String(32), unique=True)
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    criado_em: Mapped[str] = mapped_column(String(20))
    alterado_em: Mapped[str] = mapped_column(String(20))


class FormaPagamento(Base):
    __tablename__ = "formas_pagamento"
    __table_args__ = (
        CheckConstraint("tipo IN ('dinheiro', 'pix', 'debito', 'credito', 'fiado')", name="tipo"),
        CheckConstraint("ativo IN (0, 1)", name="ativo"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True)
    nome: Mapped[str] = mapped_column(String(80))
    tipo: Mapped[str] = mapped_column(String(12))
    ativo: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class Compra(Base):
    __tablename__ = "compras"
    __table_args__ = (
        CheckConstraint("status IN ('rascunho', 'confirmada', 'cancelada')", name="status"),
        CheckConstraint("total_centavos >= 0", name="total"),
        Index("ix_compras_data_hora", "data_hora"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    fornecedor_id: Mapped[int] = mapped_column(ForeignKey("fornecedores.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    documento: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    total_centavos: Mapped[int] = mapped_column(Integer)


class ItemCompra(Base):
    __tablename__ = "itens_compra"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint("custo_unitario_centavos >= 0", name="custo"),
        CheckConstraint("total_centavos >= 0", name="total"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    compra_id: Mapped[int] = mapped_column(ForeignKey("compras.id"), index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), index=True)
    quantidade: Mapped[int] = mapped_column(Integer)
    custo_unitario_centavos: Mapped[int] = mapped_column(Integer)
    total_centavos: Mapped[int] = mapped_column(Integer)


class Caixa(Base):
    __tablename__ = "caixas"
    __table_args__ = (
        CheckConstraint("valor_inicial_centavos >= 0", name="inicial"),
        CheckConstraint("valor_esperado_centavos >= 0", name="esperado"),
        CheckConstraint("valor_contado_centavos >= 0", name="contado"),
        CheckConstraint(
            "(fechado_em IS NULL AND fechado_por_id IS NULL AND valor_esperado_centavos IS NULL "
            "AND valor_contado_centavos IS NULL AND diferenca_centavos IS NULL) OR "
            "(fechado_em IS NOT NULL AND fechado_por_id IS NOT NULL "
            "AND valor_esperado_centavos IS NOT NULL AND valor_contado_centavos IS NOT NULL "
            "AND diferenca_centavos = valor_contado_centavos - valor_esperado_centavos)",
            name="fechamento",
        ),
        Index("uq_caixas_aberto", text("1"), unique=True, sqlite_where=text("fechado_em IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    aberto_por_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    aberto_em: Mapped[str] = mapped_column(String(20))
    valor_inicial_centavos: Mapped[int] = mapped_column(Integer)
    fechado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    fechado_em: Mapped[str | None] = mapped_column(String(20))
    valor_esperado_centavos: Mapped[int | None] = mapped_column(Integer)
    valor_contado_centavos: Mapped[int | None] = mapped_column(Integer)
    diferenca_centavos: Mapped[int | None] = mapped_column(Integer)


class Venda(Base):
    __tablename__ = "vendas"
    __table_args__ = (
        CheckConstraint("status IN ('finalizada', 'estornada')", name="status"),
        CheckConstraint("subtotal_centavos >= 0", name="subtotal"),
        CheckConstraint(
            "desconto_centavos >= 0 AND desconto_centavos <= subtotal_centavos", name="desconto"
        ),
        CheckConstraint("total_centavos = subtotal_centavos - desconto_centavos", name="total"),
        Index("ix_vendas_data_hora", "data_hora"),
        Index("ix_vendas_caixa_data", "caixa_id", "data_hora"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    caixa_id: Mapped[int] = mapped_column(ForeignKey("caixas.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    cliente_id: Mapped[int | None] = mapped_column(ForeignKey("clientes.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12))
    chave_finalizacao: Mapped[str | None] = mapped_column(String(64), unique=True)
    assinatura_finalizacao: Mapped[str | None] = mapped_column(String(64))
    subtotal_centavos: Mapped[int] = mapped_column(Integer)
    desconto_centavos: Mapped[int] = mapped_column(Integer)
    total_centavos: Mapped[int] = mapped_column(Integer)


class ItemVenda(Base):
    __tablename__ = "itens_venda"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint("preco_unitario_centavos >= 0", name="preco"),
        CheckConstraint("custo_unitario_centavos >= 0", name="custo"),
        CheckConstraint("desconto_centavos >= 0", name="desconto"),
        CheckConstraint("total_centavos >= 0", name="total"),
        Index("ix_itens_venda_produto_venda", "produto_id", "venda_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    venda_id: Mapped[int] = mapped_column(ForeignKey("vendas.id"), index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    descricao: Mapped[str] = mapped_column(String(160))
    quantidade: Mapped[int] = mapped_column(Integer)
    preco_unitario_centavos: Mapped[int] = mapped_column(Integer)
    custo_unitario_centavos: Mapped[int] = mapped_column(Integer)
    desconto_centavos: Mapped[int] = mapped_column(Integer)
    total_centavos: Mapped[int] = mapped_column(Integer)


class PagamentoVenda(Base):
    __tablename__ = "pagamentos_venda"
    __table_args__ = (
        CheckConstraint("valor_centavos > 0", name="valor"),
        CheckConstraint("valor_entregue_centavos >= valor_centavos", name="entregue"),
        CheckConstraint("troco_centavos = valor_entregue_centavos - valor_centavos", name="troco"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    venda_id: Mapped[int] = mapped_column(ForeignKey("vendas.id"), index=True)
    forma_pagamento_id: Mapped[int] = mapped_column(ForeignKey("formas_pagamento.id"))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    valor_entregue_centavos: Mapped[int] = mapped_column(Integer)
    troco_centavos: Mapped[int] = mapped_column(Integer)


class EstornoVenda(Base):
    __tablename__ = "estornos_venda"
    id: Mapped[int] = mapped_column(primary_key=True)
    venda_id: Mapped[int] = mapped_column(ForeignKey("vendas.id"), unique=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    caixa_id: Mapped[int] = mapped_column(ForeignKey("caixas.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    motivo: Mapped[str] = mapped_column(Text)


class MovimentacaoEstoque(Base):
    __tablename__ = "movimentacoes_estoque"
    __table_args__ = (
        CheckConstraint("quantidade <> 0", name="quantidade"),
        CheckConstraint(
            "tipo IN ('saldo_inicial', 'compra', 'venda', 'ajuste', 'perda', 'devolucao', 'estorno')",
            name="tipo",
        ),
        CheckConstraint(
            "(tipo IN ('saldo_inicial', 'compra', 'devolucao') AND quantidade > 0) OR "
            "(tipo IN ('venda', 'perda') AND quantidade < 0) OR "
            "tipo IN ('ajuste', 'estorno')",
            name="sinal",
        ),
        CheckConstraint(
            "tipo NOT IN ('ajuste', 'perda', 'estorno') OR length(trim(motivo)) > 0", name="motivo"
        ),
        Index("ix_movimentacoes_produto_data", "produto_id", "data_hora", "id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    tipo: Mapped[str] = mapped_column(String(16))
    quantidade: Mapped[int] = mapped_column(Integer)
    motivo: Mapped[str] = mapped_column(Text, default="", server_default="")
    custo_unitario_centavos: Mapped[int | None] = mapped_column(Integer)
    item_compra_id: Mapped[int | None] = mapped_column(ForeignKey("itens_compra.id"), unique=True)
    item_venda_id: Mapped[int | None] = mapped_column(ForeignKey("itens_venda.id"), unique=True)
    movimentacao_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("movimentacoes_estoque.id"), unique=True
    )


class LancamentoFinanceiro(Base):
    __tablename__ = "lancamentos_financeiros"
    __table_args__ = (
        CheckConstraint("direcao IN ('entrada', 'saida', 'transferencia')", name="direcao"),
        CheckConstraint("valor_centavos > 0", name="valor"),
        CheckConstraint(
            "tipo IN ('venda', 'estorno', 'manual', 'sangria', 'suprimento', 'baixa')", name="tipo"
        ),
        Index("ix_lancamentos_data", "data_hora"),
        Index("ix_lancamentos_caixa_data", "caixa_id", "data_hora"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    categoria_financeira_id: Mapped[int] = mapped_column(ForeignKey("categorias_financeiras.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    direcao: Mapped[str] = mapped_column(String(16))
    tipo: Mapped[str] = mapped_column(String(16))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    descricao: Mapped[str] = mapped_column(Text)
    forma_pagamento_id: Mapped[int | None] = mapped_column(ForeignKey("formas_pagamento.id"))
    caixa_id: Mapped[int | None] = mapped_column(ForeignKey("caixas.id"))
    pagamento_venda_id: Mapped[int | None] = mapped_column(ForeignKey("pagamentos_venda.id"))
    lancamento_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("lancamentos_financeiros.id"), unique=True
    )


class ContaReceber(Base):
    __tablename__ = "contas_receber"
    __table_args__ = (CheckConstraint("total_centavos > 0", name="total"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), index=True)
    pagamento_venda_id: Mapped[int] = mapped_column(ForeignKey("pagamentos_venda.id"), unique=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    total_centavos: Mapped[int] = mapped_column(Integer)
    cancelada_em: Mapped[str | None] = mapped_column(String(20))


class ParcelaReceber(Base):
    __tablename__ = "parcelas_receber"
    __table_args__ = (
        CheckConstraint("numero > 0", name="numero"),
        CheckConstraint("valor_centavos > 0", name="valor"),
        UniqueConstraint("conta_receber_id", "numero"),
        Index("ix_parcelas_receber_vencimento", "vencimento"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    conta_receber_id: Mapped[int] = mapped_column(ForeignKey("contas_receber.id"))
    numero: Mapped[int] = mapped_column(Integer)
    vencimento: Mapped[str] = mapped_column(String(10))
    valor_centavos: Mapped[int] = mapped_column(Integer)


class BaixaReceber(Base):
    __tablename__ = "baixas_receber"
    __table_args__ = (CheckConstraint("valor_centavos <> 0", name="valor"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    parcela_receber_id: Mapped[int] = mapped_column(ForeignKey("parcelas_receber.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    forma_pagamento_id: Mapped[int] = mapped_column(ForeignKey("formas_pagamento.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    lancamento_id: Mapped[int | None] = mapped_column(
        ForeignKey("lancamentos_financeiros.id"), unique=True
    )
    baixa_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("baixas_receber.id"), unique=True
    )


class ContaPagar(Base):
    __tablename__ = "contas_pagar"
    __table_args__ = (
        CheckConstraint("valor_centavos > 0", name="valor"),
        Index("ix_contas_pagar_vencimento", "vencimento"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    fornecedor_id: Mapped[int] = mapped_column(ForeignKey("fornecedores.id"), index=True)
    compra_id: Mapped[int | None] = mapped_column(ForeignKey("compras.id"))
    categoria_financeira_id: Mapped[int] = mapped_column(ForeignKey("categorias_financeiras.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    descricao: Mapped[str] = mapped_column(Text)
    vencimento: Mapped[str] = mapped_column(String(10))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    cancelada_em: Mapped[str | None] = mapped_column(String(20))


class BaixaPagar(Base):
    __tablename__ = "baixas_pagar"
    __table_args__ = (CheckConstraint("valor_centavos <> 0", name="valor"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conta_pagar_id: Mapped[int] = mapped_column(ForeignKey("contas_pagar.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    forma_pagamento_id: Mapped[int] = mapped_column(ForeignKey("formas_pagamento.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    lancamento_id: Mapped[int | None] = mapped_column(
        ForeignKey("lancamentos_financeiros.id"), unique=True
    )
    baixa_origem_id: Mapped[int | None] = mapped_column(ForeignKey("baixas_pagar.id"), unique=True)


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = (
        CheckConstraint("valores_antes IS NULL OR json_valid(valores_antes)", name="antes_json"),
        CheckConstraint("valores_depois IS NULL OR json_valid(valores_depois)", name="depois_json"),
        Index("ix_auditoria_data", "data_hora"),
        Index("ix_auditoria_usuario_data", "usuario_id", "data_hora"),
        Index("ix_auditoria_entidade_data", "entidade", "entidade_id", "data_hora"),
        Index("ix_auditoria_acao_data", "acao", "data_hora"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    data_hora: Mapped[str] = mapped_column(String(20))
    entidade: Mapped[str] = mapped_column(String(60))
    entidade_id: Mapped[int | None] = mapped_column(Integer)
    acao: Mapped[str] = mapped_column(String(40))
    valores_antes: Mapped[str | None] = mapped_column(Text)
    valores_depois: Mapped[str | None] = mapped_column(Text)


class Configuracao(Base):
    __tablename__ = "configuracoes"
    __table_args__ = (
        CheckConstraint("id = 1", name="linha_unica"),
        CheckConstraint("permitir_estoque_negativo IN (0, 1)", name="estoque_negativo"),
        CheckConstraint("retencao_backups > 0", name="retencao"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome_loja: Mapped[str] = mapped_column(String(160), default="Clarice", server_default="Clarice")
    fuso_horario: Mapped[str] = mapped_column(
        String(64), default="America/Recife", server_default="America/Recife"
    )
    permitir_estoque_negativo: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pasta_backup: Mapped[str | None] = mapped_column(Text)
    retencao_backups: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
