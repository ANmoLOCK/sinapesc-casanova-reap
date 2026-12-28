# Excluir pescador

O botão **Excluir** está em Abrir REAP, na Consulta RGP e na Ficha. É o mesmo em todos: tira o pescador de **tudo**.

## O que é apagado

- Cadastro e anos do REAP
- Meses do Informe Mensal
- Consulta RGP, com o histórico
- Ficha do Defeso
- Recadastramento
- Pedidos da diretoria
- Documentos e foto. No Windows vão para a **Lixeira**; se a pasta é do Google Drive, também para a lixeira do Drive
- Cópias geradas neste computador: declarações, pacotes, fichas impressas e QR Code

Antes de confirmar, a janela mostra a quantidade de cada item. Para excluir vários de uma vez, é preciso digitar EXCLUIR.

## Quem pode

| Quem | O que faz |
|------|-----------|
| **Admin** | Exclui na hora |
| **Operador** | Só pede, com o motivo. O admin aprova ou recusa em **Aprovações** |
| **Quem o admin autorizar** | Exclui na hora. É a opção «excluir sem aprovação», em Usuários |
| **Leitura e diretoria** | Não veem o botão |

## Avisos da janela

- **«O mesmo CPF está com nomes diferentes»:** alguém digitou o CPF errado em um dos módulos. Cancele e corrija antes, para não apagar o dado de outra pessoa.
- **«Nada foi apagado»:** uma das planilhas não abriu. Tente de novo.
- **«A exclusão parou no meio»:** caiu a internet, por exemplo. Exclua de novo, que o programa termina.

## O que não é apagado

- A **auditoria**: fica registrado quem excluiu, quando e o quê.
- **Backups** antigos e PDFs com vários pescadores juntos, já gerados.
- Arquivos guardados em **outro computador**, se ele não usa a mesma pasta do Google Drive.

## Excluídos nas versões antigas

Até a v2.1.0.9, excluir no REAP deixava o resto para trás. O recadastramento deles não conta mais na tela inicial. Para apagar de vez, o admin abre a **Ficha** e clica em **Ver e limpar**.

## Para quem mexe no programa

Módulo novo que guarde dado de pescador: acrescente a aba em `ABAS`, no `controle/exclusao.py`. O resto (prévia, contagem, exclusão) funciona sozinho.
