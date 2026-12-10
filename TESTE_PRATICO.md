# Teste prático da Beauty Makeup

Este roteiro usa o banco separado `ambiente_teste/loja-teste.db`. Os lançamentos aqui são fictícios e não aparecem ao abrir o atalho normal **Abrir Beauty Makeup**. Não registre pagamentos reais: Pix e cartão são apenas informados ao sistema neste teste.

## Começar

1. Abra **Testar Beauty Makeup.lnk** com dois cliques.
2. Entre com usuário **teste_dona** e senha **BeautyTeste2026!**.
3. Use sempre esse atalho durante o roteiro. O banco de teste começa com uma conta de dona, sem produtos e sem vendas.

## 1. Funcionários e produtos

- [ ] Em **Funcionários**, crie `teste_func`, nome `Funcionária Teste`, senha `TesteFunc2026!`. A conta deve aparecer como **Ativo**.
- [ ] Em **Produtos**, cadastre os dois itens abaixo. Crie as categorias pelo botão **Nova categoria** do formulário.

| Campo | Produto 1 | Produto 2 |
|---|---|---|
| Nome | Batom Rosa Teste | Sombra Nude Teste |
| SKU | TESTE-BAT-ROSA | TESTE-SOM-NUDE |
| Categoria | Lábios | Olhos |
| Custo | R$ 10,00 | R$ 8,00 |
| Preço de venda | R$ 25,00 | R$ 18,00 |
| Estoque mínimo | 9 | 5 |
| Código de barras | Deixe vazio | Deixe vazio |
| Foto | Escolha uma imagem JPG, PNG ou WebP | Opcional |

- [ ] Confirme que os dois produtos aparecem na lista e que a miniatura do batom aparece na coluna **Foto**.
- [ ] Tente cadastrar outro produto com SKU `TESTE-BAT-ROSA`. O sistema deve recusar o SKU repetido; cancele o formulário.

## 2. Estoque e caixa

- [ ] Em **Estoque**, selecione o batom e clique **Saldo inicial**: informe **10 unidades**.
- [ ] Selecione a sombra e registre **5 unidades** de saldo inicial.
- [ ] Confira os saldos: batom **10**, sombra **5**. Tentar lançar saldo inicial novamente deve ser recusado.
- [ ] Em **Caixa**, clique **Abrir caixa** e informe **R$ 100,00**. O valor esperado inicial deve ser **R$ 100,00**.
- [ ] Feche o aplicativo. Abra novamente o atalho **Testar Beauty Makeup** e entre como `teste_func` com a senha `TesteFunc2026!`.
- [ ] Confirme que a funcionária consegue consultar produtos, estoque e caixa, mas não vê **Funcionários**, **Financeiro** nem **Relatórios**.

## 3. Venda com dois pagamentos

- [ ] Em **PDV / Vendas**, busque `TESTE-BAT-ROSA` e pressione **Enter**. Ajuste a quantidade no carrinho para **2**.
- [ ] Busque `TESTE-SOM-NUDE` e pressione **Enter**. Mantenha **1** unidade.
- [ ] Confira o total do carrinho: **R$ 68,00**.
- [ ] Clique **Finalizar**. No pagamento, informe **Dinheiro: R$ 30,00 aplicados e R$ 50,00 entregues**; adicione **Pix: R$ 38,00 aplicados**.
- [ ] Clique **Confirmar venda** uma vez. Anote o número da venda: ________. A mensagem deve mostrar **troco de R$ 20,00**.
- [ ] Abra **Vendas registradas** e confira que essa venda aparece **uma vez**, por **R$ 68,00**.
- [ ] Confira em **Estoque**: batom **8** unidades e sombra **4** unidades.
- [ ] Feche o aplicativo e volte a entrar como `teste_dona`.

## 4. Conferência e relatórios

- [ ] Em **Caixa**, confira o dinheiro esperado: **R$ 130,00**. O resumo de vendas da sessão deve mostrar **Dinheiro R$ 30,00** e **Pix R$ 38,00**. Somente a parte em dinheiro entra na conferência física.
- [ ] Em **Financeiro**, confira os lançamentos da venda: entrada de **R$ 30,00 em dinheiro** e entrada de **R$ 38,00 em Pix**.
- [ ] Em **Relatórios**, escolha **Vendas por dia** e filtre pela data de hoje. Deve haver **1 venda**, total **R$ 68,00**.
- [ ] Escolha **Vendas por produto**: batom **2 unidades / R$ 50,00**; sombra **1 unidade / R$ 18,00**.
- [ ] Escolha **Vendas por categoria**: Lábios **R$ 50,00**; Olhos **R$ 18,00**.
- [ ] Escolha **Lucro bruto por produto**: receita **R$ 68,00**, custo histórico **R$ 28,00**, lucro bruto **R$ 40,00**, margem bruta **58,82%**.
- [ ] Escolha **Reposição e vendas em 30 dias**: batom saldo **8**, mínimo **9**, vendidas **2**, faltam **1**; sombra saldo **4**, mínimo **5**, vendidas **1**, faltam **1**.
- [ ] Escolha **Pagamentos por caixa**: dinheiro **R$ 30,00**, Pix **R$ 38,00**, total líquido **R$ 68,00**. A diferença do caixa fica vazia até o fechamento.
- [ ] Exporte um desses relatórios em **Excel ou PDF** e abra o arquivo salvo.

## 5. Fechamento e backup

- [ ] Em **Caixa**, clique **Fechar caixa** e informe **R$ 130,00** contados. A diferença deve ser **R$ 0,00**.
- [ ] Gere novamente **Pagamentos por caixa**. A diferença dessa sessão agora deve ser **R$ 0,00**.
- [ ] Feche o aplicativo. Deve surgir um backup `fechamento_*.db` em `ambiente_teste/backups`.

### Teste opcional de restauração — somente no banco de teste

1. Abra **Testar Beauty Makeup** como `teste_dona` e anote o nome do backup de fechamento mais recente.
2. Em **Estoque**, selecione o batom, clique **Ajuste** e adicione **2 unidades** com motivo `Teste de restauração`. O saldo deve ir para **10**.
3. Em **Restaurar backup**, selecione o backup anotado e confirme. O aplicativo fechará.
4. Abra novamente o **atalho de teste**. O saldo do batom deve voltar a **8** e a venda deve continuar registrada.

Se algum valor diferir, anote a etapa, o valor exibido e, se possível, uma captura da tela. Não use o atalho normal durante este roteiro: ele abre o banco real da loja.
