# Sinapesc REAP — Casa Nova

**Sinapesc — Sindicato Dos Aquicultores E Pescadores De Casa Nova**

Programa para Windows usado pela secretaria do sindicato: REAP, Defeso, Consulta RGP e declarações dos pescadores. O associado consulta o CPF pelo celular, sem depender do computador da sede.

## Baixar o programa

### [⬇ Baixar Sinapesc REAP v2.1.0.30 (ZIP)](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.30/SinapescREAP-Windows-v2.1.0.30.zip)

**Já usa o programa?** Feche-o e extraia o ZIP **na mesma pasta dele**, aceitando substituir. As configurações continuam.

**Já está na v2.1.0.5 ou mais nova?** O programa oferece a atualização com um clique e traz todas as novidades. Baixe o ZIP uma vez só para ele também **abrir mais rápido**: o clique atualiza as telas e as regras, mas não troca o `.exe`.

> O programa é a **pasta inteira**. O `SinapescREAP.exe` só abre com a pasta `_internal` ao lado. Para ter o ícone na Área de Trabalho: botão direito no `SinapescREAP.exe` → **Enviar para** → **Área de trabalho (criar atalho)**.

**Primeira vez neste computador?**

1. Extraia o ZIP numa pasta, por exemplo `C:\Sinapesc\`.
2. Coloque o `google-credentials.json` na mesma pasta.
3. Abra `SinapescREAP.exe` e use **Configurações → Testar conexão**.

Passo a passo completo: [tutorial](./TUTORIAL_IMPLEMENTACAO.md). Outras versões: [página de downloads](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases).

## Novidades da v2.1.0.30

- **Sem lote**, para quem saiu do sindicato: some das listas, dos números e dos lotes novos no Abrir REAP, na Consulta RGP e no Defeso Fácil, sem apagar nada. Dá para tirar de um lugar só ou dos três, um ou vários de uma vez, e também pela Ficha
- Para ver quem está sem lote, escolha «Sem lote» na caixa de lotes (na Consulta RGP, em Filtros). «Voltar» devolve com tudo o que a pessoa já tinha
- Defeso Fácil: corrigido o aviso «A ficha precisa ficar em pelo menos um lote», que não deixava tirar o pescador do único lote dele

## Novidades da v2.1.0.29

- **Assessoria de Recursos completa**: os 14 motivos da lista do Ministério do Trabalho, com o nome igual ao do formulário. Cada um explica por que acontece, como o governo chegou na notificação, o passo a passo, os documentos e em que site do governo tirar cada um, os prazos, o texto pronto do recurso e o que fazer se negarem
- **Procurar atualização**, botão no rodapé de todas as telas: acha a versão nova na hora, sem sair e entrar. Se houver, mostra o que muda e atualiza dali mesmo; se não, avisa que já está na mais nova

## Novidades da v2.1.0.28

- **Declarações com cidade e data já escritas**, com letra de mão, em caneta azul: na declaração do Defeso, na de residência e na de filiação. Vale também no «Juntar PDF» e no Defeso em Massa
- A cidade é a do município do pescador e a data é a de hoje. As duas podem ser trocadas antes de gerar. Sem data, a linha sai em branco, como antes

## Novidades da v2.1.0.27

- **Assessoria de Recursos**, botão novo na tela inicial: o que fazer com cada notificação do seguro-defeso, com passo a passo, documentos, prazos, links e o texto pronto do recurso. O primeiro problema é a divergência de dados com a Receita Federal (RFB) e com o Ministério da Pesca (MPA). Os outros aparecem «Em preparo», e o admin escreve e corrige pela tela
- Assessoria de Recursos: todos veem a lista, mas a solução só abre com acesso. Quem não tem pede ali mesmo, e o admin libera aquele problema por 15 ou 30 minutos, 1 ou 2 horas. Ao sair da solução ou acabar o tempo, é preciso pedir de novo
- Usuários: permissão nova para abrir toda a Assessoria de Recursos sem pedir
- **Atalhos do recadastramento**, na Ficha: escolhe os pescadores por situação, ano, município, mês do aniversário ou lista colada, desmarca quem não entra, e muda todos de uma vez, em vários anos. A lista mostra antes o que muda em cada um, e o admin desfaz com um clique
- **Telefone do pescador**: trocou em um lugar, troca no REAP, na Consulta RGP e no Defeso. Na Ficha, «Trocar número». O telefone do sindicato, na declaração, não é mexido
- Defeso: a declaração já abre com o telefone do pescador. Se for posto outro, o programa pergunta se é o número novo dele
- Recadastramento: mostra quantos dias faltam em cada ano e no próximo prazo
- Recadastramento: o ano novo entra sozinho 30 dias antes do prazo. Quem faz aniversário no começo de janeiro já aparece em dezembro, na ficha, nas listas e no número da tela inicial
- Recadastramento: «+ Outro ano» põe o ano na ficha como «falta fazer». Só entra marcado se o admin escolher «Já foi feito»

## Novidades da v2.1.0.26

- Assinatura do pescador: uma inteligência artificial treinada para isto separa a caneta do papel, dentro do computador. O traço sai com a grossura da caneta, com as letras abertas, inclusive em 150 dpi. No RG, o nome não perde mais o começo
- Assinatura do pescador: o lugar da assinatura agora é achado pela caneta, e não só pelo título. Serve para RG torto, apagado, manchado ou recortado, RG de outro estado e a ficha de inscrição («Ass. Associado»). Quem marca com o mouse pode pegar um nome em duas linhas
- Recadastramento: prazo corrigido. O primeiro é o primeiro aniversário depois da data do RGP, e daí em diante um por ano. RGP de 24/04/2025 e aniversário em 15/11: vence em 15/11/2025, 15/11/2026 e assim por diante. A v2.1.0.25 dava dois anos a mais
- Recadastramento: o admin marca o ano que quiser, em «Outro ano»
- Recadastramento: só marca quem o admin autorizar, em Usuários. Trocar uma data de nascimento já informada segue a mesma regra. Desmarcar continua só com o admin: os outros pedem
- Defeso: «Gerar declaração» procura a assinatura colhida do pescador e gera a folha já assinada, com a data da procuração. O aviso de que a assinatura foi reproduzida por procuração sai sempre no fim da folha. O operador pede e o admin libera, uma declaração por vez
- Declaração do Defeso: o nome e o CPF não saem mais no pé da folha
- Assinatura do pescador: captura melhor no scanner de mesa. RG e CNH também servem, e só são guardados com a autorização confirmada
- Leitura de documentos: a conferência abre sempre, com o documento ao lado e CPF, nome, nascimento e RG para confirmar ou digitar. Lê o RG antigo, em que a data é impressa em cima do título, e papel escaneado em 150 dpi
- Foto do pescador: mostra a da identidade e a da carteira de pesca, e a pessoa escolhe
- Recadastramento: a Ficha tem um lote para cada ano
- Recadastramento: dá para marcar vários de uma vez, corrigir o ano e desfazer. Corrigir é só do admin

## Novidades da v2.1.0.23

- **Data do RGP automática**: ao consultar o pescador no MPA, a data do primeiro registro vem junto e fica salva, tanto na consulta de um só quanto na fila.

## Novidades da v2.1.0.22

- **Cadastro sem digitar de novo**: na Ficha, quem não está na Consulta RGP ganha o botão **Cadastrar na Consulta RGP**. O formulário abre com nome, CPF, telefone e município já preenchidos, e nada é salvo até você confirmar.

## Novidades da v2.1.0.21

- **Data da última alteração na planilha**: a aba Pessoas ganha uma coluna com o dia e a hora em que o cadastro ou o REAP de cada sócio mudou. É só para consultar no Google.

## Novidades da v2.1.0.20

- **Abre sem esperar a planilha**: ao entrar, o programa lê as planilhas uma vez e guarda no computador até você fechar. Os módulos abrem na hora, e só o botão **Atualizar** busca de novo, avisando o que mudou.
- **Tema Padrão novo**: cantos redondos, com cada botão no lugar de costume.
- **Login mais claro**: botão para mostrar a senha e aviso de erro na própria tela.

## Novidades da v2.1.0.19

- **Mouse em cima infla**: em todos os módulos, o botão e a linha do sócio crescem de leve para mostrar onde o mouse está, sem sombra e sem mudar de cor.
- **Tela inicial**: só o desenho e o nome recebem o clique, não o branco em volta.

## Novidades da v2.1.0.18

- **Consulta RGP mais rápida**: a janela do MPA abre uma vez e atende todos os pescadores. Cada consulta é guardada na hora no computador e vai em grupos para a planilha, sem parar a fila.
- **Consulta RGP com tela nova**: os filtros ficam em um botão só, e os números continuam no alto.
- **Ficha impressa** com o nome da presidente embaixo da assinatura.

## Novidades da v2.1.0.17

- **Declaração ao vivo**: na ficha do Defeso e no EmitirDec, a folha aparece ao lado e muda enquanto você digita. O campo que você está preenchendo acende em amarelo na folha, e dá para desligar. O botão **Folha em cima** mostra a parte preenchida ampliada.
- **Visual novo** dentro das ferramentas, com os mesmos botões e filtros.

## Novidades da v2.1.0.16

- **Controle da assinatura da presidente**: o operador pede, o admin libera com um clique ou por tempo, e a impressão abre sozinha na tela de quem pediu.

## Novidades da v2.1.0.15

- **Informe Mensal**: preço novo só vale para os REAPs gerados daí em diante, e o município sai como está no cadastro.

## Novidades da v2.1.0.14

- **Assinaturas**: escaneie as declarações assinadas e o programa tira a assinatura de cada pescador, guarda na pasta dele e mostra na Ficha quem ainda falta.
- **Ficha impressa** já assinada pela presidente e com a assinatura do pescador.
- **EmitirDec**: folha nova da Declaração de Filiação, e só a letra Arial. O admin libera uma vez a assinatura da presidente, e ela passa a sair em todos os computadores.

## Novidades da v2.1.0.13

- **Atualização com um clique funcionando**: o programa baixa, fecha e reabre sozinho na versão nova. Antes, mandava para esta página.

## Novidades da v2.1.0.12

- **RG da identidade nova**: vem com o CPF inteiro. Antes, podia sair sem os dois últimos números.

## Novidades da v2.1.0.11

- **Abre direto do ZIP baixado**: não precisa mais desbloquear o arquivo no Windows.
- **Lê a identidade nova (CIN)**: nome, CPF e nascimento, com um leitor por inteligência artificial que roda no próprio computador, sem internet. Para ter esse leitor, **baixe o ZIP uma vez**; o clique não troca o `.exe`.

## Novidades da v2.1.0.10

- **Temas**: em Configurações → Aparência, escolha entre 8 visuais. Os botões são os mesmos em todos.
- **Números do dia** na tela inicial: recadastramento e pedidos da diretoria.
- **Excluir pescador** agora apaga de todos os módulos. Só o admin exclui; o operador pede.

![Os 8 temas da tela inicial](./docs/img/temas.webp)

## Novidades da v2.1.0.9

- **Defeso em Massa**: escolha o lote, pesquise e selecione os pescadores, e o programa gera a declaração e junta os documentos de todos de uma vez.

## Novidades da v2.1.0.8

- **Documentos em Lote**: escaneie a pilha de documentos e o programa lê, descobre de quem é cada um e guarda na ficha certa, com nascimento, RG e foto.

## O que já veio antes

- **v2.1.0.7**: clicar fora da janela não perde o que foi preenchido, listas em páginas e meses marcados na hora.
- **v2.1.0.6**: Ficha do pescador (chamava-se Tarrafa), recadastramento, leitura de documentos, foto do pescador, termos técnicos e abertura mais rápida.
- **v2.1.0.5**: atualização com um clique.
- **v2.1.0.4**: peixes e preços em uma tela só, valendo em todos os computadores.

Todas as mudanças: [`CHANGELOG`](./CHANGELOG.md) · Versões antigas: [`HISTORICO-VERSOES`](./docs/HISTORICO-VERSOES.md)

## O que o programa faz

| Módulo | Para que serve |
|--------|----------------|
| **Ficha** | Tudo do pescador em uma tela, foto, recadastramento e folha para assinar |
| **Abrir REAP** | Sócios, meses do REAP, pendências, relatório, backup e pedidos da diretoria |
| **Informe Mensal** | REAP mês a mês por sócio, com tabela e PDF |
| **Documentos em Lote** | Guarda uma pilha de documentos escaneados, cada um na ficha certa |
| **Defeso em Massa** | O pacote do seguro-defeso de muitos pescadores de uma vez |
| **Defeso Fácil** | Ficha, declaração, anexos no Google Drive, leitura dos documentos, foto, parcelas e lotes |
| **Consulta RGP** | Cadastro e situação do RGP no MPA, um por um ou em lote |
| **EmitirDec** | Declaração de residência e declaração de filiação em PDF |
| **Administração** | Usuários, permissões e aprovação de exclusões |
| **Aparência** | 8 temas para a tela inicial, em Configurações |

## Consulta pelo celular

Página do associado (QR da sede): https://anmolock.github.io/sinapesc-casanova-reap/consulta.html

Endereço para colar em Configurações, sem `/consulta.html`:

```text
https://anmolock.github.io/sinapesc-casanova-reap
```

## Guias

| Assunto | Documento |
|---------|-----------|
| Instalação passo a passo | [`TUTORIAL_IMPLEMENTACAO`](./TUTORIAL_IMPLEMENTACAO.md) |
| Ligar com o Google | [`COMO_INTEGRAR_API`](./sinapesc-desktop/COMO_INTEGRAR_API.md) |
| Defeso Fácil | [`DEFESO-FACIL`](./docs/DEFESO-FACIL.md) |
| Documentos em Lote | [`DOCUMENTOS-EM-LOTE`](./docs/DOCUMENTOS-EM-LOTE.md) |
| Excluir pescador | [`EXCLUIR-PESCADOR`](./docs/EXCLUIR-PESCADOR.md) |
| Temas | [`TEMAS`](./docs/TEMAS.md) |
| Defeso em Massa | [`DEFESO-EM-MASSA`](./docs/DEFESO-EM-MASSA.md) |
| Informe Mensal | [`INFORME-MENSAL`](./docs/INFORME-MENSAL.md) |
| Publicar o site | [`COMO_PUBLICAR_SITE`](./COMO_PUBLICAR_SITE.md) |

## Pastas do repositório

| Pasta | Conteúdo |
|-------|----------|
| [`sinapesc-desktop/`](./sinapesc-desktop/) | Código do programa Windows |
| [`site-publico/`](./site-publico/) | Site de consulta por CPF |
| [`docs/`](./docs/) | Guias, histórico e documentos legais |

## Segurança

- Não compartilhe `google-credentials.json` nem senhas. Quem copiar a pasta com esse arquivo dentro leva o acesso às planilhas.
- A pasta de anexos guarda documentos e fotos dos pescadores: compartilhe só com quem trabalha no sindicato.
- Cada pessoa deve entrar com o próprio login. É isso que faz a auditoria mostrar quem fez.

## Direitos autorais

© Gabriel Lourran Da Silva Costa — Todos os direitos reservados. O Sindicato recebe licença por prazo indeterminado; o código-fonte permanece de propriedade do autor.

Contato: gabriel730costa@gmail.com · [`LICENSE`](./LICENSE) · [`DIREITOS-AUTORAIS`](./docs/DIREITOS-AUTORAIS.md) · [`CONTRATO`](./docs/CONTRATO-LICENCA-SINAPESC.md)
