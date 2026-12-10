"""Cenário completo usado pelo roteiro manual, em banco temporário."""

from pathlib import Path

from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.produto import DadosProduto
from loja.domain.venda import LinhaCarrinho, Pagamento
from loja.services.auth import AuthService
from loja.services.backup import BackupService
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.produtos import ProdutoService
from loja.services.relatorios import RelatorioService
from loja.services.vendas import VendaService


def test_fluxo_pratico_da_loja(tmp_path: Path) -> None:
    banco = tmp_path / "loja-teste.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("teste_dona", "Dona Teste", "BeautyTeste2026!", "dono")
    funcionaria = auth.criar_usuario(
        "teste_func", "Funcionária Teste", "TesteFunc2026!", "funcionario", dona
    )
    produtos = ProdutoService(fabrica, auth)
    labios = produtos.criar_categoria(dona, "Lábios")
    olhos = produtos.criar_categoria(dona, "Olhos")
    batom = produtos.salvar(dona, DadosProduto(
        "Batom Rosa Teste", "TESTE-BAT-ROSA", None, labios, 1000, 2500, 9
    ))
    sombra = produtos.salvar(dona, DadosProduto(
        "Sombra Nude Teste", "TESTE-SOM-NUDE", None, olhos, 800, 1800, 5
    ))
    estoque = EstoqueService(fabrica, auth)
    estoque.registrar_saldo_inicial(dona, batom, 10)
    estoque.registrar_saldo_inicial(dona, sombra, 5)
    caixa = CaixaService(fabrica, auth)
    caixa.abrir(dona, 10000)
    vendas = VendaService(fabrica, auth)
    itens = [LinhaCarrinho(batom, 2, 2500), LinhaCarrinho(sombra, 1, 1800)]
    pagamentos = [Pagamento("dinheiro", 3000, 5000), Pagamento("pix", 3800, 3800)]
    venda = vendas.finalizar(funcionaria, itens, 0, pagamentos, chave_finalizacao="teste-pratico")
    assert venda.total_centavos == 6800
    assert venda.troco_centavos == 2000
    assert vendas.finalizar(
        funcionaria, itens, 0, pagamentos, chave_finalizacao="teste-pratico"
    ) == venda
    assert {item.sku: item.saldo for item in estoque.listar_saldos(dona)[0]} == {
        "TESTE-BAT-ROSA": 8, "TESTE-SOM-NUDE": 4,
    }
    assert caixa.atual(dona).esperado_centavos == 13000
    relatorios = RelatorioService(fabrica, auth)
    vendidos = relatorios.gerar(dona, "reposicao")
    assert {linha[0]: (linha[2], linha[4], linha[5]) for linha in vendidos.linhas} == {
        "TESTE-BAT-ROSA": (8, 2, 1), "TESTE-SOM-NUDE": (4, 1, 1),
    }
    assert caixa.fechar(dona, 13000).diferenca_centavos == 0
    copia = BackupService(banco).criar(tmp_path / "backups", prefixo="fechamento")
    estoque.ajustar(dona, batom, 2, "Teste de restauração")
    assert {item.sku: item.saldo for item in estoque.listar_saldos(dona)[0]}[
        "TESTE-BAT-ROSA"
    ] == 10
    engine.dispose()
    BackupService(banco).restaurar(copia, tmp_path / "backups")
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    assert {item.sku: item.saldo for item in EstoqueService(fabrica, auth).listar_saldos(dona)[0]}[
        "TESTE-BAT-ROSA"
    ] == 8
    assert VendaService(fabrica, auth).consultar(dona, venda.id) is not None
    engine.dispose()
