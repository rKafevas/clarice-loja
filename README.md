# Beauty Makeup

Sistema local de gestão de loja para Windows. As fases Produtos, Estoque, Caixa, PDV, Financeiro e Relatórios oferecem cadastro, compras, movimentações, conferência do dinheiro físico, vendas, lançamentos financeiros e análises, além de login, auditoria e backup.

## Documentação

Consulte a [documentação completa](docs/DOCUMENTACAO_COMPLETA.md) para instalação, rotina de uso, permissões, regras de dados, backup/restauração, arquitetura, testes, limitações e próximos passos. Também estão disponíveis o [teste prático](TESTE_PRATICO.md), o guia de [instalação em outro notebook](INSTALAR_EM_OUTRO_NOTEBOOK.md), o guia de [atualização](ATUALIZAR_EM_OUTRO_NOTEBOOK.md) e as [decisões de arquitetura](DECISIONS.md).

A interface usa tema claro em rosa, navegação lateral com indicação da seção ativa, botões arredondados e destaque para totais e estados do caixa. No login, é possível mostrar ou ocultar a senha. No PDV, a busca informa o resultado e o botão de finalizar só fica disponível com caixa aberto e itens no carrinho.

## Instalar e executar

Requer Python 3.12 ou superior. No PowerShell, dentro desta pasta:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\clarice-loja.exe --criar-dona
.venv\Scripts\clarice-loja.exe
```

Depois da instalação, abra o sistema com dois cliques em **Abrir Beauty Makeup.lnk**, nesta pasta. O atalho usa o Python do ambiente `.venv` sem abrir uma janela do PowerShell. Você pode copiar o atalho para a área de trabalho; mantenha a pasta do projeto no mesmo local para que ele continue funcionando.

Para instalar em outro notebook com dados novos, use o pacote **Beauty Makeup - Instalacao de Teste.zip** e siga **INSTALAR_EM_OUTRO_NOTEBOOK.md**. O pacote contém **Instalar Beauty Makeup.cmd** e o inicializador portátil **Abrir Beauty Makeup.vbs**; o atalho `.lnk` desta máquina não deve ser copiado.

Para versões futuras, extraia o ZIP novo na mesma pasta e execute **Atualizar Beauty Makeup.cmd**, seguindo **ATUALIZAR_EM_OUTRO_NOTEBOOK.md**. O atualizador salva um backup antes de aplicar as migrações e não recria a conta da dona.

Para testar pela interface sem alterar o banco real, abra **Testar Beauty Makeup.lnk** e siga [TESTE_PRATICO.md](TESTE_PRATICO.md). Esse atalho usa `ambiente_teste/loja-teste.db` e guarda seus backups na mesma pasta de teste.

O banco fica em `%LOCALAPPDATA%\ClariceLoja\loja.db`. Os backups iniciais ficam em `%LOCALAPPDATA%\ClariceLoja\backups`. A senha inicial é solicitada sem aparecer no terminal.

Após o login, a dona pode criar e editar produtos, criar categorias e desativar ou reativar cadastros. O funcionário pode consultar a lista. Pesquise por nome, SKU ou código de barras. Preços são digitados em reais, por exemplo `25,90`. A lista exibe até 200 resultados por busca para manter a tela rápida.

Os campos de valores em reais aceitam apenas números com vírgula para os centavos e completam duas casas decimais ao sair do campo (`12,5` vira `12,50`). Letras, pontos e valores negativos são recusados durante a digitação. Custo e preço do produto, assim como o custo unitário de cada compra, têm limite de **R$ 200,00**.

No formulário do produto, a dona pode escolher uma foto JPG, PNG ou WebP, ver a prévia e removê-la depois. A lista mostra uma miniatura para identificar cada item. A imagem é reduzida antes de ser salva dentro do banco de dados, de modo que também é incluída nos backups e restaurações.

Na tela **Funcionários**, disponível somente para a dona, é possível criar contas de funcionários, editar o nome, redefinir a senha e desativar ou reativar o acesso. O nome de usuário não muda após a criação. A senha precisa ter pelo menos 8 caracteres. Funcionários ativos podem finalizar vendas e receber pagamentos, mas não administram outras contas.

Na tela Estoque, selecione um produto para registrar saldo inicial, ajuste ou perda. Ajustes usam diferença positiva ou negativa e exigem motivo. Uma compra registra vários itens por SKU e requer fornecedor. O saldo e o histórico são calculados pelas movimentações. O histórico carrega movimentos anteriores em páginas de 200. O funcionário pode consultar, e a dona registra as operações. O custo atual é atualizado pelo custo médio ponderado nas compras.

Na tela Caixa, a dona informa o valor inicial em dinheiro, registra sangrias e suprimentos com motivo e fecha a sessão informando o valor contado. O sistema mostra o valor esperado e a diferença apurada. O funcionário pode consultar. Sessões e movimentos antigos podem ser carregados em páginas. O esperado considera apenas lançamentos com forma de pagamento em dinheiro vinculados à sessão.

A tela Caixa também mostra as vendas líquidas da sessão separadas em dinheiro, Pix, débito e crédito. Pix e cartões aparecem nesse resumo, mas não aumentam o valor esperado em dinheiro físico.

Na tela PDV / Vendas, abra primeiro o caixa e pesquise um produto por nome, SKU ou código de barras. Um SKU ou código exato seguido de Enter adiciona o produto ao carrinho. Ajuste a quantidade, pressione F4 para finalizar e informe uma ou mais formas de pagamento. Dinheiro aceita valor entregue e calcula troco. F2 foca a busca e Esc limpa o carrinho com confirmação. A dona pode aplicar desconto e estornar uma venda em Vendas registradas, informando o motivo. O funcionário pode finalizar vendas e receber pagamentos. Fiado será incluído em fase futura.

Ao confirmar a venda, o botão fica indisponível durante o registro. Cada tentativa recebe uma chave única gravada na venda: repetir a mesma tentativa devolve o mesmo número de venda sem lançar novamente estoque ou pagamentos. Uma nova venda, mesmo com os mesmos produtos e valores, recebe outra chave e é registrada normalmente.

Na tela Financeiro, a dona consulta lançamentos por período, direção e categoria. O resumo mostra entradas, saídas e saldo, incluindo vendas e estornos e excluindo sangrias e suprimentos por serem transferências internas. Novos lançamentos manuais exigem descrição, categoria, forma e valor. Dinheiro físico exige caixa aberto e atualiza o valor esperado da sessão. O botão Estornar cria um lançamento reverso vinculado ao original, com motivo. O funcionário não tem acesso à tela financeira.

Na tela Relatórios, a dona pode gerar estoque atual e valorizado, produtos abaixo do mínimo, vendas por dia, fluxo de caixa por dia e lucro bruto por produto. Os três últimos usam o período informado no fuso da loja. A tabela permite buscar e ordenar, e o relatório de vendas mostra um gráfico da quantidade diária. A busca filtra apenas as linhas exibidas; o total e a exportação incluem o relatório completo. Para salvar os dados completos, clique em **Exportar relatório completo** e escolha CSV, Excel ou PDF. A geração e a exportação ocorrem em segundo plano. O funcionário não tem acesso aos relatórios financeiros.

Também há vendas por produto e por categoria, pagamentos por sessão de caixa e reposição. Vendas por produto e categoria usam o período escolhido e excluem vendas estornadas. Pagamentos por caixa usa a data de abertura da sessão para o filtro e mostra dinheiro, Pix, débito, crédito, total líquido de recebimentos e estornos e a diferença apurada no fechamento. Um estorno aparece como saída na sessão em que foi feito, sem apagar o recebimento histórico. O lucro bruto inclui margem percentual calculada sobre a receita após descontos. Reposição mostra, para produtos ativos, saldo atual, mínimo, unidades vendidas nos últimos 30 dias (incluindo hoje) e quantidade que falta para atingir o mínimo. Todos podem ser exportados em CSV, Excel e PDF.

Na tela **Restaurar backup**, disponível somente para a dona, escolha uma cópia da lista ou procure um arquivo `.db`. O aplicativo verifica a integridade e a versão do arquivo e pede confirmação. Depois fecha as conexões, salva os dados atuais em `pre_restauracao_*.db` na pasta de backups e substitui o banco. Aguarde a mensagem de conclusão e abra o aplicativo novamente. Backups de versões anteriores conhecidas são migrados na próxima abertura. A restauração é recusada se outra instância mantiver o banco aberto.

O estoque é valorizado pelo custo atual cadastrado. O lucro bruto usa o custo registrado no momento de cada venda e a receita após descontos. Vendas estornadas não entram em vendas e lucro; a devolução aparece como saída no fluxo de caixa na data do estorno. O fluxo soma pagamentos e lançamentos manuais, sem sangrias e suprimentos, que transferem dinheiro internamente. O acumulado começa em zero no início do período selecionado; ele não representa o saldo bancário ou o dinheiro físico disponível.

As versões são fixadas em `requirements.txt` com pip-tools. Ao mudar `pyproject.toml`, execute `.venv\Scripts\pip-compile.exe requirements.in --output-file requirements.txt`.

## Verificações

```powershell
.venv\Scripts\pytest.exe
.venv\Scripts\ruff.exe check .
.venv\Scripts\mypy.exe src
```

As migrações são aplicadas na abertura. Para um banco de manutenção, use `clarice-loja --banco caminho\loja.db`. Antes de cada migração de um banco existente, o aplicativo cria uma cópia consistente.

## Empacotamento

O executável e o instalador serão preparados na fase de Empacotamento, após a implementação e validação das telas de negócio. O formato previsto é PyInstaller `--onedir`.
