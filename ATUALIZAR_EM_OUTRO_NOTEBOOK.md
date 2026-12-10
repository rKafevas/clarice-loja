# Atualizar a Beauty Makeup em outro notebook

Use este procedimento quando receber um **novo ZIP da Beauty Makeup**. A atualização preserva produtos, fotos, funcionários, vendas e backups, que ficam em `%LOCALAPPDATA%\ClariceLoja` do notebook.

1. Feche a Beauty Makeup e mantenha uma cópia do ZIP da versão anterior.
2. Extraia o novo ZIP **na mesma pasta** em que a versão anterior foi instalada. Aceite substituir os arquivos do programa. Não apague a pasta `.venv`.
3. Dê dois cliques em **Atualizar Beauty Makeup.cmd**. Ele criará um backup `pre_atualizacao_*.db`, instalará as dependências necessárias e aplicará as migrações do banco.
4. Aguarde **Atualizacao concluida**. Depois abra **Abrir Beauty Makeup.vbs** e entre com as contas que já existiam.

Não execute **Instalar Beauty Makeup.cmd** para atualizar: ele tenta criar a primeira conta da dona novamente. Se a atualização parar com erro, anote a mensagem exibida na janela antes de fechá-la.
