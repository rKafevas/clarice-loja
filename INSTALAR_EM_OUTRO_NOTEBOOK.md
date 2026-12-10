# Instalar a Beauty Makeup em outro notebook (teste com dados novos)

Este pacote não inclui produtos, vendas, usuários nem backups do notebook atual. A instalação cria um banco vazio no novo notebook.

1. No outro notebook Windows, instale **Python 3.14 para Windows 64 bits** pelo site oficial: https://www.python.org/downloads/windows/. Durante a instalação, habilite o uso do Python pelo terminal, se o instalador oferecer essa opção.
2. Copie `Beauty Makeup - Instalacao de Teste.zip` para o outro notebook e extraia tudo em uma pasta de sua escolha, por exemplo `Área de Trabalho\Beauty Makeup`. Mantenha os arquivos juntos nessa pasta.
3. Com internet disponível, dê dois cliques em **Instalar Beauty Makeup.cmd**. Ele criará o ambiente Python, instalará as dependências e pedirá o login, o nome e uma senha de pelo menos 8 caracteres para a dona. A senha não aparece enquanto é digitada.
4. Quando aparecer **Instalacao concluida**, feche a janela e dê dois cliques em **Abrir Beauty Makeup.vbs** para usar o sistema sem PowerShell.

O banco novo e os backups ficarão em `%LOCALAPPDATA%\ClariceLoja` desse notebook. O arquivo `.vbs` deve permanecer na pasta extraída; para ter um ícone na área de trabalho, crie um **atalho** para ele. Se mover a pasta do programa depois da instalação, execute o instalador novamente no novo local.

Se o instalador parar com erro, mantenha a janela aberta e anote a mensagem exibida. Não execute `--criar-dona` novamente depois de criar a conta inicial.

Quando receber uma versão nova do sistema, siga **ATUALIZAR_EM_OUTRO_NOTEBOOK.md**. A atualização usa **Atualizar Beauty Makeup.cmd** e preserva a conta criada aqui.
