"""Cálculo dos relatórios e exportação em arquivos locais."""

import csv
import os
import tempfile
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from sqlalchemy.orm import Session

from loja.db.models import Configuracao
from loja.domain.relatorio import ColunaRelatorio, PeriodoRelatorio, Relatorio
from loja.repositories.relatorios import RelatorioRepository
from loja.services.auth import AuthService, PermissaoNegada
from loja.utils.dinheiro import formatar_reais
from loja.utils.tempo import formatar_data_hora

TIPOS = {
    "estoque": "Estoque atual e valorizado",
    "minimo": "Produtos abaixo do mínimo",
    "vendas": "Vendas por dia",
    "fluxo": "Fluxo de caixa por dia",
    "lucro": "Lucro bruto por produto",
    "produtos_vendidos": "Vendas por produto",
    "categorias_vendidas": "Vendas por categoria",
    "pagamentos": "Pagamentos por caixa",
    "reposicao": "Reposição e vendas em 30 dias",
}


def margem_bps(receita: int, lucro: int) -> int | str:
    if receita == 0:
        return ""
    absoluto = (abs(lucro) * 10_000 + receita // 2) // receita
    return absoluto if lucro >= 0 else -absoluto


def formatar_percentual(valor: int | str) -> str:
    if valor == "":
        return "—"
    assert isinstance(valor, int)
    sinal = "-" if valor < 0 else ""
    inteiro, decimais = divmod(abs(valor), 100)
    return f"{sinal}{inteiro},{decimais:02d}%"


def _limites_utc(periodo: PeriodoRelatorio, fuso: str) -> tuple[str, str]:
    zona = ZoneInfo(fuso)
    inicio = datetime.combine(periodo.inicio, time.min, tzinfo=zona).astimezone(UTC)
    fim = datetime.combine(periodo.fim + timedelta(days=1), time.min, tzinfo=zona).astimezone(UTC)
    return inicio.strftime("%Y-%m-%dT%H:%M:%SZ"), fim.strftime("%Y-%m-%dT%H:%M:%SZ")


def _dia_local(instante: str, zona: ZoneInfo) -> date:
    return datetime.strptime(instante, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).astimezone(zona).date()


def _exibir(valor: str | int, tipo: str) -> str:
    if tipo == "dinheiro" and valor != "":
        return formatar_reais(int(valor))
    if tipo == "percentual":
        return formatar_percentual(valor)
    return str(valor)


def _texto_seguro(valor: str) -> str:
    # CSV e XLSX não devem interpretar dados cadastrados como fórmulas.
    return "'" + valor if valor.lstrip().startswith(("=", "+", "-", "@")) else valor


class RelatorioService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService) -> None:
        self.fabrica = fabrica
        self.auth = auth

    def pode_consultar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            except PermissaoNegada:
                return False
            return True

    def fuso_horario(self, ator_id: int) -> str:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            configuracao = sessao.get(Configuracao, 1)
            return configuracao.fuso_horario if configuracao else "America/Recife"

    def gerar(self, ator_id: int, codigo: str, periodo: PeriodoRelatorio | None = None) -> Relatorio:
        if codigo not in TIPOS:
            raise ValueError("Relatório desconhecido.")
        if codigo not in ("estoque", "minimo", "reposicao"):
            if periodo is None:
                raise ValueError("Informe o período do relatório.")
            periodo.validar()
        with self.fabrica() as sessao, sessao.begin():
            # Snapshot único para todos os dados do relatório.
            sessao.connection().exec_driver_sql("BEGIN")
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
            configuracao = sessao.get(Configuracao, 1)
            fuso = configuracao.fuso_horario if configuracao else "America/Recife"
            repositorio = RelatorioRepository(sessao)
            if codigo in ("estoque", "minimo"):
                return self._estoque(repositorio, codigo)
            if codigo == "reposicao":
                hoje = datetime.now(ZoneInfo(fuso)).date()
                periodo_30 = PeriodoRelatorio(hoje - timedelta(days=29), hoje)
                inicio_30, fim_30 = _limites_utc(periodo_30, fuso)
                return self._reposicao(repositorio, inicio_30, fim_30, periodo_30)
            assert periodo is not None
            inicio, fim = _limites_utc(periodo, fuso)
            if codigo == "vendas":
                return self._vendas(repositorio, inicio, fim, fuso, periodo)
            if codigo == "fluxo":
                return self._fluxo(repositorio, inicio, fim, fuso, periodo)
            if codigo == "produtos_vendidos":
                return self._produtos_vendidos(repositorio, inicio, fim, periodo)
            if codigo == "categorias_vendidas":
                return self._categorias_vendidas(repositorio, inicio, fim, periodo)
            if codigo == "pagamentos":
                return self._pagamentos(repositorio, inicio, fim, fuso, periodo)
            return self._lucro(repositorio, inicio, fim, periodo)

    @staticmethod
    def _estoque(repositorio: RelatorioRepository, codigo: str) -> Relatorio:
        linhas = []
        for sku, nome, minimo, custo, saldo, ativo in repositorio.estoque():
            if codigo == "minimo" and (not ativo or saldo >= minimo):
                continue
            linhas.append((sku, nome, saldo, minimo, custo, saldo * custo, "Ativo" if ativo else "Inativo"))
        colunas = (
            ColunaRelatorio("SKU"), ColunaRelatorio("Produto"),
            ColunaRelatorio("Saldo", "numero"), ColunaRelatorio("Mínimo", "numero"),
            ColunaRelatorio("Custo unitário", "dinheiro"), ColunaRelatorio("Valor", "dinheiro"),
            ColunaRelatorio("Situação"),
        )
        total = ("TOTAL", "", sum(linha[2] for linha in linhas), "", "", sum(linha[5] for linha in linhas), "")
        return Relatorio(codigo, TIPOS[codigo], colunas, tuple(linhas), total)

    @staticmethod
    def _vendas(
        repositorio: RelatorioRepository, inicio: str, fim: str, fuso: str,
        periodo: PeriodoRelatorio,
    ) -> Relatorio:
        dias: dict[date, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
        zona = ZoneInfo(fuso)
        for instante, subtotal, desconto, total_venda in repositorio.vendas(inicio, fim):
            valores = dias[_dia_local(instante, zona)]
            valores[0] += 1
            valores[1] += subtotal
            valores[2] += desconto
            valores[3] += total_venda
        linhas = tuple(
            (dia.strftime("%d/%m/%Y"), valores[0], valores[1], valores[2], valores[3])
            for dia, valores in sorted(dias.items())
        )
        totais: tuple[str | int, ...] = (
            "TOTAL", *(sum(valores[i] for valores in dias.values()) for i in range(4))
        )
        grafico = tuple((dia.strftime("%d/%m"), valores[0]) for dia, valores in sorted(dias.items()))
        return Relatorio(
            "vendas", TIPOS["vendas"],
            (ColunaRelatorio("Data"), ColunaRelatorio("Vendas", "numero"),
             ColunaRelatorio("Subtotal", "dinheiro"), ColunaRelatorio("Descontos", "dinheiro"),
             ColunaRelatorio("Total", "dinheiro")),
            linhas, totais, grafico, periodo,
        )

    @staticmethod
    def _fluxo(
        repositorio: RelatorioRepository, inicio: str, fim: str, fuso: str,
        periodo: PeriodoRelatorio,
    ) -> Relatorio:
        dias: dict[date, list[int]] = defaultdict(lambda: [0, 0])
        zona = ZoneInfo(fuso)
        for instante, direcao, valor in repositorio.financeiro(inicio, fim):
            dias[_dia_local(instante, zona)][0 if direcao == "entrada" else 1] += valor
        acumulado = 0
        linhas = []
        for dia, (entradas, saidas) in sorted(dias.items()):
            liquido = entradas - saidas
            acumulado += liquido
            linhas.append((dia.strftime("%d/%m/%Y"), entradas, saidas, liquido, acumulado))
        entradas_total = sum(linha[1] for linha in linhas)
        saidas_total = sum(linha[2] for linha in linhas)
        return Relatorio(
            "fluxo", TIPOS["fluxo"],
            (ColunaRelatorio("Data"), ColunaRelatorio("Entradas", "dinheiro"),
             ColunaRelatorio("Saídas", "dinheiro"), ColunaRelatorio("Líquido", "dinheiro"),
             ColunaRelatorio("Acumulado no período", "dinheiro")),
            tuple(linhas), ("TOTAL", entradas_total, saidas_total, acumulado, acumulado),
            periodo=periodo,
        )

    @staticmethod
    def _lucro(
        repositorio: RelatorioRepository, inicio: str, fim: str, periodo: PeriodoRelatorio,
    ) -> Relatorio:
        linhas = tuple(
            (sku, nome, quantidade, receita, custo, receita - custo,
             margem_bps(receita, receita - custo))
            for sku, nome, quantidade, receita, custo in repositorio.lucro(inicio, fim)
        )
        total = (
            "TOTAL", "", sum(linha[2] for linha in linhas), sum(linha[3] for linha in linhas),
            sum(linha[4] for linha in linhas), sum(linha[5] for linha in linhas),
            margem_bps(sum(linha[3] for linha in linhas), sum(linha[5] for linha in linhas)),
        )
        return Relatorio(
            "lucro", TIPOS["lucro"],
            (ColunaRelatorio("SKU"), ColunaRelatorio("Produto"),
             ColunaRelatorio("Unidades", "numero"), ColunaRelatorio("Receita", "dinheiro"),
             ColunaRelatorio("Custo histórico", "dinheiro"), ColunaRelatorio("Lucro bruto", "dinheiro"),
             ColunaRelatorio("Margem bruta", "percentual")),
            linhas, total, periodo=periodo,
        )

    @staticmethod
    def _produtos_vendidos(repositorio: RelatorioRepository, inicio: str, fim: str,
                          periodo: PeriodoRelatorio) -> Relatorio:
        linhas = tuple(repositorio.vendas_produtos(inicio, fim))
        total = ("TOTAL", "", "", sum(linha[3] for linha in linhas), sum(linha[4] for linha in linhas))
        return Relatorio(
            "produtos_vendidos", TIPOS["produtos_vendidos"],
            (ColunaRelatorio("Categoria"), ColunaRelatorio("SKU"), ColunaRelatorio("Produto"),
             ColunaRelatorio("Unidades", "numero"), ColunaRelatorio("Faturamento", "dinheiro")),
            linhas, total, periodo=periodo,
        )

    @staticmethod
    def _categorias_vendidas(repositorio: RelatorioRepository, inicio: str, fim: str,
                            periodo: PeriodoRelatorio) -> Relatorio:
        categorias: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for categoria, _sku, _nome, unidades, valor in repositorio.vendas_produtos(inicio, fim):
            categorias[categoria][0] += unidades
            categorias[categoria][1] += valor
        linhas = tuple((categoria, valores[0], valores[1])
                       for categoria, valores in sorted(categorias.items()))
        total = ("TOTAL", sum(linha[1] for linha in linhas), sum(linha[2] for linha in linhas))
        return Relatorio(
            "categorias_vendidas", TIPOS["categorias_vendidas"],
            (ColunaRelatorio("Categoria"), ColunaRelatorio("Unidades", "numero"),
             ColunaRelatorio("Faturamento", "dinheiro")),
            linhas, total, periodo=periodo,
        )

    @staticmethod
    def _pagamentos(repositorio: RelatorioRepository, inicio: str, fim: str, fuso: str,
                    periodo: PeriodoRelatorio) -> Relatorio:
        pagamentos: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for caixa_id, tipo, valor in repositorio.pagamentos_caixa(inicio, fim):
            pagamentos[caixa_id][tipo] += valor
        linhas: list[tuple[str | int, ...]] = []
        totais = [0, 0, 0, 0, 0, 0]
        for caixa_id, aberto, fechado, diferenca in repositorio.sessoes_caixa(inicio, fim):
            por_tipo = pagamentos[caixa_id]
            dinheiro = por_tipo.get("dinheiro", 0)
            pix = por_tipo.get("pix", 0)
            debito = por_tipo.get("debito", 0)
            credito = por_tipo.get("credito", 0)
            valores = (dinheiro, pix, debito, credito,
                       dinheiro + pix + debito + credito,
                       diferenca if diferenca is not None else 0)
            for indice, valor in enumerate(valores):
                totais[indice] += valor
            linhas.append((caixa_id, formatar_data_hora(aberto, fuso),
                           formatar_data_hora(fechado, fuso) if fechado else "Aberto",
                           dinheiro, pix, debito, credito,
                           dinheiro + pix + debito + credito,
                           diferenca if diferenca is not None else ""))
        total: tuple[str | int, ...] = ("TOTAL", "", "", *totais)
        return Relatorio(
            "pagamentos", TIPOS["pagamentos"],
            (ColunaRelatorio("Caixa", "numero"), ColunaRelatorio("Abertura"),
             ColunaRelatorio("Fechamento"), ColunaRelatorio("Dinheiro", "dinheiro"),
             ColunaRelatorio("Pix", "dinheiro"), ColunaRelatorio("Débito", "dinheiro"),
             ColunaRelatorio("Crédito", "dinheiro"), ColunaRelatorio("Total líquido", "dinheiro"),
             ColunaRelatorio("Diferença do caixa", "dinheiro")),
            tuple(linhas), total, periodo=periodo,
        )

    @staticmethod
    def _reposicao(repositorio: RelatorioRepository, inicio: str, fim: str,
                   periodo: PeriodoRelatorio) -> Relatorio:
        vendidas = repositorio.unidades_vendidas(inicio, fim)
        linhas = []
        for produto_id, sku, nome, minimo, saldo in repositorio.reposicao():
            falta = max(minimo - saldo, 0)
            linhas.append((sku, nome, saldo, minimo, vendidas.get(produto_id, 0), falta,
                           "Repor" if falta else "OK"))
        linhas.sort(key=lambda linha: (-linha[5], -linha[4], linha[1]))
        total = ("TOTAL", "", sum(linha[2] for linha in linhas), "", sum(linha[4] for linha in linhas),
                 sum(linha[5] for linha in linhas), "")
        return Relatorio(
            "reposicao", TIPOS["reposicao"],
            (ColunaRelatorio("SKU"), ColunaRelatorio("Produto"),
             ColunaRelatorio("Saldo", "numero"), ColunaRelatorio("Mínimo", "numero"),
             ColunaRelatorio("Vendidas em 30 dias", "numero"),
             ColunaRelatorio("Faltam para o mínimo", "numero"), ColunaRelatorio("Situação")),
            tuple(linhas), total, periodo=periodo,
        )

    def exportar(self, ator_id: int, relatorio: Relatorio, destino: Path) -> None:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "financeiro.consultar")
        sufixo = destino.suffix.lower()
        if sufixo not in (".csv", ".xlsx", ".pdf"):
            raise ValueError("Escolha CSV, XLSX ou PDF.")
        destino.parent.mkdir(parents=True, exist_ok=True)
        fd, temporario = tempfile.mkstemp(prefix="relatorio_", suffix=sufixo, dir=destino.parent)
        os.close(fd)
        arquivo = Path(temporario)
        try:
            if sufixo == ".csv":
                self._csv(relatorio, arquivo)
            elif sufixo == ".xlsx":
                self._xlsx(relatorio, arquivo)
            else:
                self._pdf(relatorio, arquivo)
            arquivo.replace(destino)
        finally:
            arquivo.unlink(missing_ok=True)

    @staticmethod
    def _csv(relatorio: Relatorio, arquivo: Path) -> None:
        with arquivo.open("w", encoding="utf-8-sig", newline="") as saida:
            escritor = csv.writer(saida, delimiter=";")
            escritor.writerow([coluna.titulo for coluna in relatorio.colunas])
            for linha in (*relatorio.linhas, *((relatorio.total,) if relatorio.total else ())):
                escritor.writerow([
                    _texto_seguro(_exibir(valor, coluna.tipo)) if coluna.tipo == "texto"
                    else _exibir(valor, coluna.tipo)
                    for valor, coluna in zip(linha, relatorio.colunas, strict=True)
                ])

    @staticmethod
    def _xlsx(relatorio: Relatorio, arquivo: Path) -> None:
        pasta = Workbook(write_only=True)
        planilha = pasta.create_sheet("Relatório")
        planilha.append([coluna.titulo for coluna in relatorio.colunas])
        from openpyxl.cell import WriteOnlyCell

        for linha in (*relatorio.linhas, *((relatorio.total,) if relatorio.total else ())):
            celulas = []
            for valor, coluna in zip(linha, relatorio.colunas, strict=True):
                if coluna.tipo == "dinheiro" and isinstance(valor, int):
                    celula = WriteOnlyCell(planilha, value=Decimal(valor) / 100)
                    celula.number_format = '"R$" #,##0.00;[Red]("R$" #,##0.00)'
                elif coluna.tipo == "numero" and isinstance(valor, int):
                    celula = WriteOnlyCell(planilha, value=valor)
                elif coluna.tipo == "percentual" and isinstance(valor, int):
                    celula = WriteOnlyCell(planilha, value=Decimal(valor) / 10000)
                    celula.number_format = "0.00%"
                else:
                    celula = WriteOnlyCell(planilha, value=_texto_seguro(str(valor)))
                if linha is relatorio.total:
                    celula.font = Font(bold=True)
                celulas.append(celula)
            planilha.append(celulas)
        pasta.save(arquivo)

    @staticmethod
    def _pdf(relatorio: Relatorio, arquivo: Path) -> None:
        estilos = getSampleStyleSheet()
        celula = estilos["BodyText"]
        celula.fontSize = 7
        celula.leading = 9
        cabecalho = [Paragraph(col.titulo, celula) for col in relatorio.colunas]
        dados = [cabecalho]
        from xml.sax.saxutils import escape

        for linha in (*relatorio.linhas, *((relatorio.total,) if relatorio.total else ())):
            dados.append([
                Paragraph(escape(_exibir(valor, coluna.tipo)), celula)
                for valor, coluna in zip(linha, relatorio.colunas, strict=True)
            ])
        largura = landscape(A4)[0] - 64
        pesos = [1.6 if col.tipo == "texto" and col.titulo in ("Produto",) else 1 for col in relatorio.colunas]
        soma = sum(pesos)
        tabela = Table(dados, colWidths=[largura * peso / soma for peso in pesos], repeatRows=1)
        tabela.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7e7e7")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
        ]))
        documento = SimpleDocTemplate(str(arquivo), pagesize=landscape(A4), leftMargin=32, rightMargin=32)
        titulo = relatorio.titulo
        if relatorio.periodo:
            titulo += f" — {relatorio.periodo.inicio:%d/%m/%Y} a {relatorio.periodo.fim:%d/%m/%Y}"
        documento.build([Paragraph(escape(titulo), estilos["Heading1"]), tabela])

