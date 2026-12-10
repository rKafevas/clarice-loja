# Beauty Makeup — documentação completa

## 1. Visão geral

O Beauty Makeup é um sistema local de gestão para pequenos negócios. Ele organiza produtos, estoque, caixa, vendas, financeiro e relatórios em um computador Windows, sem depender de um servidor ou de internet para a operação diária.

O sistema é um controle operacional e gerencial. Ele **não emite nota fiscal**, não substitui um contador e não deve ser apresentado como garantia de conformidade fiscal. A empresa deve confirmar com seu contador e com o município/Estado quais obrigações se aplicam ao negócio.

### Público deste documento

- **Dona/administradora:** instalação, rotina diária, permissões, backup e restauração.
- **Funcionário/operador:** login, consulta, estoque, caixa e vendas permitidas.
- **Pessoa responsável pela manutenção:** código, banco, migrações, testes e atualização.

## 2. O que o sistema oferece

| Área | Recursos principais |
|---|---|
| Login | Contas com senha protegida, sessão autenticada e registro de auditoria. |
| Produtos | Cadastro, categorias, SKU, código de barras, preço, custo, estoque mínimo, ativo/inativo e foto. |
| Estoque | Saldo inicial, compras, ajustes, perdas, histórico e custo médio ponderado. |
| Caixa | Abertura, fechamento, sangria, suprimento, valor esperado, valor contado e diferença. |
| PDV/Vendas | Busca, carrinho, quantidade, desconto, múltiplos pagamentos, troco e estorno. |
| Financeiro | Entradas, saídas, categorias, filtros, saldo e estorno de lançamento. |
| Relatórios | Estoque, reposição, vendas, caixa, lucro, produtos, categorias e pagamentos por sessão. |
| Backup | Cópias automáticas, lista de backups, validação e restauração protegida. |
| Auditoria | Histórico de login e de alterações relevantes. |

## 3. Instalação e primeiro acesso

### Requisitos

- Windows com Python **3.12 ou superior**.
- Permissão para criar arquivos na pasta do projeto e em `%LOCALAPPDATA%`.
- Aproximadamente 200 MB para o ambiente Python, dependências e banco local.

### Instalação no primeiro computador

Abra o PowerShell dentro da pasta do projeto e execute:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\clarice-loja.exe --criar-dona
.venv\Scripts\clarice-loja.exe
```

O comando `--criar-dona` pede o nome de usuário e a senha da conta principal. A senha não aparece no terminal. Depois, o programa pode ser aberto com **Abrir Beauty Makeup.lnk**.

### Outro notebook com banco novo

Use [INSTALAR_EM_OUTRO_NOTEBOOK.md](../INSTALAR_EM_OUTRO_NOTEBOOK.md). O pacote de instalação inclui `Instalar Beauty Makeup.cmd` e `Abrir Beauty Makeup.vbs`. O atalho `.lnk` criado em um notebook não deve ser copiado para outro, pois ele pode apontar para o caminho antigo.

### Atualização mantendo os dados

Use [ATUALIZAR_EM_OUTRO_NOTEBOOK.md](../ATUALIZAR_EM_OUTRO_NOTEBOOK.md). A atualização deve ser extraída na mesma pasta, executada por `Atualizar Beauty Makeup.cmd` e feita com o sistema fechado. O atualizador cria uma cópia do banco antes de aplicar as migrações e não recria a conta da dona.

### Banco e backups

- Banco principal: `%LOCALAPPDATA%\ClariceLoja\loja.db`.
- Backups: `%LOCALAPPDATA%\ClariceLoja\backups`.
- Banco de teste: `ambiente_teste\loja-teste.db`.
- O banco de teste não deve ser usado para a operação real.

## 4. Rotina operacional recomendada

1. Faça login com a conta adequada.
2. Confira produtos ativos e itens abaixo do mínimo.
3. Registre compras e perdas antes de vender, quando necessário.
4. Abra o caixa informando o dinheiro inicial.
5. Registre as vendas no PDV.
6. Receba pagamentos e confira o troco antes de concluir.
7. Registre sangrias ou suprimentos com motivo sempre que ocorrerem.
8. Ao encerrar o turno, conte o dinheiro, feche o caixa e analise a diferença.
9. Consulte os relatórios e confirme se o backup foi realizado.

## 5. Telas e procedimentos

### Login

Informe usuário e senha. A opção de mostrar/ocultar senha ajuda a evitar erros de digitação. Contas desativadas não entram no sistema. Tentativas e acessos relevantes ficam disponíveis na auditoria.

### Produtos

A dona pode criar, editar, ativar e desativar produtos e categorias. O funcionário pode consultar os cadastros.

Campos e regras:

- Nome é obrigatório e identifica o produto.
- SKU é obrigatório, único e normalizado em maiúsculas.
- Código de barras é opcional.
- Preço e custo são valores em reais, usando vírgula nos centavos.
- `12,5` é completado para `12,50` ao sair do campo.
- Letras, pontos e números negativos são recusados nos campos monetários.
- Preço, custo e custo unitário de compra têm limite de R$ 200,00.
- Estoque mínimo é usado nos alertas de reposição.
- Fotos JPG, PNG e WebP são reduzidas e salvas no próprio banco, portanto entram no backup.

Use a busca por nome, SKU ou código de barras. A lista mostra até 200 resultados por busca.

### Estoque

O saldo é calculado pela soma das movimentações; o saldo inicial também é registrado como movimentação.

- **Saldo inicial:** use apenas na implantação ou na conferência inicial.
- **Ajuste:** informe a diferença positiva ou negativa e o motivo.
- **Perda:** registre unidades perdidas e o motivo.
- **Compra:** informe fornecedor e vários itens por SKU, com quantidade e custo unitário.
- **Histórico:** carregado em páginas de até 200 movimentos.

A dona registra operações. O funcionário consulta o estoque. Compras atualizam o custo pelo custo médio ponderado. Produtos abaixo do mínimo são destacados para reposição.

### Caixa

A dona abre e fecha sessões e registra sangrias e suprimentos; o funcionário pode consultar e operar vendas conforme a permissão da tela.

Na abertura, informe o dinheiro inicial. No fechamento, o sistema exibe:

- valor esperado em dinheiro;
- valor contado;
- diferença entre esperado e contado;
- vendas líquidas por dinheiro, Pix, débito e crédito.

Somente pagamentos em dinheiro aumentam o valor físico esperado. Pix e cartões aparecem no resumo, mas não entram no dinheiro da gaveta. Sangrias e suprimentos são transferências internas e exigem motivo.

### PDV / Vendas

1. Abra o caixa.
2. Pesquise o produto por nome, SKU ou código de barras.
3. Pressione Enter após um SKU/código exato para adicionar rapidamente.
4. Ajuste a quantidade e confira preço, desconto e total.
5. Pressione F4 ou clique em finalizar.
6. Informe uma ou mais formas de pagamento.
7. Para dinheiro, informe o valor entregue e confira o troco.
8. Confirme somente após revisar o resumo.

Atalhos: F2 foca a busca; F4 finaliza; Esc limpa o carrinho após confirmação. O caixa precisa estar aberto e o carrinho precisa ter itens.

A dona pode aplicar desconto e estornar venda informando motivo. O funcionário pode finalizar vendas e receber pagamentos, mas não administra contas nem acessa financeiro e relatórios restritos. Fiado está previsto no modelo, mas ainda não possui fluxo completo na interface.

O registro da venda é transacional: venda, itens, pagamentos, baixa de estoque, financeiro e auditoria são gravados juntos. Uma chave de idempotência impede que um duplo clique lance a mesma venda duas vezes.

### Financeiro

Área exclusiva da dona. Use filtros por período, direção e categoria. Lançamentos manuais exigem descrição, categoria, forma de pagamento e valor.

- Entrada e saída são separadas.
- Dinheiro exige caixa aberto e altera o esperado físico da sessão.
- Vendas e estornos entram no resumo.
- Sangrias e suprimentos ficam fora do resultado por serem transferências internas.
- **Estornar** cria um lançamento reverso vinculado ao original e exige motivo.

O saldo acumulado começa em zero no período selecionado; ele não representa automaticamente o saldo bancário ou o dinheiro disponível na gaveta.

### Relatórios

Área exclusiva da dona. Relatórios disponíveis:

- estoque atual e estoque valorizado;
- produtos abaixo do mínimo;
- vendas por dia;
- fluxo de caixa por dia;
- lucro bruto por produto;
- vendas por produto e por categoria;
- pagamentos por sessão de caixa;
- reposição.

Nos relatórios por período, use o fuso configurado da loja. A busca e a ordenação filtram a tabela exibida, mas o total e a opção **Exportar relatório completo** usam todas as linhas do relatório. Exportações podem ser CSV, Excel ou PDF e são geradas em segundo plano.

Regras importantes:

- Lucro usa o custo histórico registrado na venda e a receita após descontos.
- Vendas estornadas não entram em vendas nem lucro.
- O estorno aparece como saída na sessão em que foi realizado.
- Reposição considera produtos ativos, saldo atual, mínimo e vendas dos últimos 30 dias.
- Pagamentos por caixa usam a data de abertura da sessão.

### Funcionários

Somente a dona administra contas. É possível criar, editar nome, redefinir senha, desativar e reativar funcionários.

- O nome de usuário não muda depois da criação.
- A senha exige pelo menos 8 caracteres.
- Funcionário ativo pode finalizar vendas e receber pagamentos.
- Funcionário não acessa contas de usuários, financeiro, relatórios restritos ou restauração.

### Restaurar backup

Use somente com a operação encerrada e, de preferência, com uma cópia externa do arquivo escolhido.

1. Abra **Restaurar backup**.
2. Escolha uma cópia da lista ou procure um arquivo `.db`.
3. Aguarde a validação de integridade e versão.
4. Leia a confirmação e prossiga somente se o arquivo estiver correto.
5. O sistema salva o banco atual como `pre_restauracao_*.db`.
6. O banco escolhido substitui o banco principal.
7. Feche e abra novamente o aplicativo.

A restauração é recusada se outra instância estiver usando o banco. Backups de versões conhecidas podem ser migrados na próxima abertura; versões desconhecidas são recusadas.

## 6. Permissões

| Ação | Dona | Funcionário |
|---|:---:|:---:|
| Consultar produtos e estoque | Sim | Sim |
| Criar/editar/desativar produtos | Sim | Não |
| Registrar compra, ajuste ou perda | Sim | Não |
| Consultar caixa | Sim | Sim |
| Abrir/fechar caixa e lançar sangria/suprimento | Sim | Não |
| Finalizar venda e receber pagamento | Sim | Sim |
| Aplicar desconto e estornar venda | Sim | Não |
| Financeiro | Sim | Não |
| Relatórios restritos | Sim | Não |
| Administrar funcionários | Sim | Não |
| Restaurar backup | Sim | Não |

## 7. Regras de dados e formatação

- Valores monetários são armazenados em centavos inteiros, evitando erros de arredondamento.
- A interface usa reais brasileiros: vírgula para centavos e duas casas na confirmação.
- Produtos são vendidos em unidades inteiras.
- Datas civis usam `AAAA-MM-DD`; eventos são armazenados em UTC e exibidos no fuso configurado.
- SKU é obrigatório e único; código de barras pode ficar vazio.
- Nomes e categorias vazios são recusados.
- O sistema valida as regras na interface e novamente no domínio/serviço antes de salvar.

## 8. Dados, banco e arquitetura

O projeto é uma aplicação PySide6 com SQLAlchemy e SQLite local em modo WAL. A estrutura principal é:

```text
src/loja/
├── main.py                 entrada da aplicação e argumentos
├── ui/                     telas, formulários, tema e tarefas
├── domain/                 regras de negócio
├── services/               casos de uso, autenticação, backup e restauração
├── repositories/           acesso e consultas ao banco
├── db/                     modelos, sessão e migrações Alembic
└── utils/                  dinheiro e tempo
```

As migrações ficam em `src/loja/db/alembic/versions`. Elas são aplicadas na abertura do aplicativo. O comando de manutenção permite apontar para outro banco:

```powershell
.venv\Scripts\clarice-loja.exe --banco caminho\loja.db
```

As senhas usam Argon2. Há chaves estrangeiras, verificação de integridade, auditoria e proteção contra alterações indevidas no histórico auditável. O backup usa a API de backup do SQLite, apropriada para o modo WAL.

## 9. Desenvolvimento e validação

### Dependências

As versões estão fixadas em `requirements.txt`, gerado com pip-tools. As bibliotecas principais são Python, PySide6, SQLAlchemy, Alembic, Argon2, openpyxl, reportlab e tzdata.

### Comandos de verificação

```powershell
.venv\Scripts\pytest.exe
.venv\Scripts\ruff.exe check .
.venv\Scripts\mypy.exe src
```

O roteiro manual de ponta a ponta está em [TESTE_PRATICO.md](../TESTE_PRATICO.md). Ele usa um banco separado e deve ser executado após mudanças nas telas, nas regras de venda, no caixa ou nas migrações.

### Alterar dependências

Edite `pyproject.toml` e, depois, regenere o arquivo fixado:

```powershell
.venv\Scripts\pip-compile.exe requirements.in --output-file requirements.txt
```

Não edite `requirements.txt` manualmente sem atualizar a origem correspondente.

## 10. Backup, segurança e continuidade

- Faça backup antes de atualizar, restaurar ou mover o banco.
- Mantenha pelo menos uma cópia fora do computador principal.
- Nunca compartilhe a senha da dona.
- Desative funcionários que não trabalham mais no negócio.
- Não copie `loja.db` enquanto o sistema estiver escrevendo; use a tela de backup ou o serviço próprio.
- Verifique periodicamente se um backup consegue ser restaurado em uma pasta de teste.
- A retenção padrão mantém até 30 backups por tipo; confirme a política que melhor atende ao negócio.

## 11. Limitações conhecidas e próximos passos

O sistema já cobre a operação básica de pequenos negócios, mas ainda não deve ser descrito como ERP ou emissor fiscal. Pontos previstos para evolução:

1. Fluxo completo de venda fiada, clientes e recebimentos futuros.
2. Contas a pagar e receber com telas operacionais.
3. Integração fiscal para emissão de documentos, se necessária ao negócio.
4. Controle de unidades fracionadas (peso, comprimento ou volume).
5. Sincronização entre notebooks, usuários remotos e armazenamento em nuvem.
6. Cadastro de clientes, fornecedores e histórico de relacionamento.
7. Empacotamento final em instalador/executável distribuível.
8. Política configurável para limites de preço/custo e retenção de backup.

## 12. Solução de problemas

### O atalho não abre

Confirme que a pasta `.venv` existe e que o atalho está apontando para a mesma pasta do projeto. Em outro notebook, use o `.vbs` ou recrie o atalho localmente.

### O banco parece antigo após uma atualização

Feche todas as instâncias, abra novamente e aguarde a aplicação das migrações. Nunca apague `loja.db` antes de verificar os backups.

### A venda não finaliza

Confira se o caixa está aberto, se há itens no carrinho, se as quantidades são válidas e se a soma dos pagamentos cobre o total.

### O valor esperado do caixa não bate com as vendas

Verifique se os pagamentos foram realmente em dinheiro. Pix e cartões não aumentam o dinheiro físico esperado. Confira também sangrias, suprimentos e o valor contado no fechamento.

### Uma restauração foi bloqueada

Feche outros Beauty Makeup abertos, confirme que o arquivo é `.db` e aguarde a validação de integridade. Um backup de versão desconhecida precisa ser convertido por uma versão compatível antes da restauração.

## 13. Referências rápidas

- [README](../README.md): instalação e visão geral curta.
- [Instalação em outro notebook](../INSTALAR_EM_OUTRO_NOTEBOOK.md).
- [Atualização em outro notebook](../ATUALIZAR_EM_OUTRO_NOTEBOOK.md).
- [Teste prático](../TESTE_PRATICO.md).
- [Decisões de arquitetura](../DECISIONS.md).
- [Repositório no GitHub](https://github.com/rKafevas/clarice-loja).

