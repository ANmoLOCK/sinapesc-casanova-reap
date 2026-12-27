# Sinapesc REAP — Casa Nova

**Sinapesc — Sindicato Dos Aquicultores E Pescadores De Casa Nova**

Programa para Windows usado pela secretaria do sindicato: REAP, Defeso, Consulta RGP e declarações dos pescadores. O associado consulta o CPF pelo celular, sem depender do computador da sede.

## Baixar o programa

### [⬇ Baixar Sinapesc REAP v2.1.0.8 (ZIP)](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.8/SinapescREAP-Windows-v2.1.0.8.zip)

**Já usa o programa?** Feche-o e extraia o ZIP **na mesma pasta dele**, aceitando substituir. As configurações continuam.

**Já está na v2.1.0.5 ou mais nova?** O programa oferece a atualização com um clique e traz todas as novidades. Baixe o ZIP uma vez só para ele também **abrir mais rápido**: o clique atualiza as telas e as regras, mas não troca o `.exe`.

> O programa é a **pasta inteira**. O `SinapescREAP.exe` só abre com a pasta `_internal` ao lado. Para ter o ícone na Área de Trabalho: botão direito no `SinapescREAP.exe` → **Enviar para** → **Área de trabalho (criar atalho)**.

**Primeira vez neste computador?**

1. Extraia o ZIP numa pasta, por exemplo `C:\Sinapesc\`.
2. Coloque o `google-credentials.json` na mesma pasta.
3. Abra `SinapescREAP.exe` e use **Configurações → Testar conexão**.

Passo a passo completo: [tutorial](./TUTORIAL_IMPLEMENTACAO.md). Outras versões: [página de downloads](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases).

## Novidades da v2.1.0.8

- **Documentos em Lote**: escaneie a pilha de documentos e o programa lê, descobre de quem é cada um e guarda na ficha certa, com nascimento, RG e foto.

## Novidades da v2.1.0.7

- **Não perde mais o que foi preenchido**: clicar fora da janela não fecha um cadastro ou uma declaração já começados.
- **Listas em páginas** e busca sem travar, mesmo com muitos pescadores.
- **Marcar mês na hora**, com bem menos uso da planilha.

## Novidades da v2.1.0.6

- **Ficha**, a ficha única do pescador: REAP, RGP, Defeso, Informe e documentos em uma tela só, com uma folha para a presidente assinar.
- **Recadastramento**: prazo no aniversário, dias que faltam e lista de quem está pendente. Só o admin desmarca.
- **Leitura de documentos**: ao anexar a identidade ou a carteira de pesca, o programa lê nome, CPF, RG e nascimento e confere com o cadastro. Tudo no próprio computador.
- **Foto do pescador**: em um clique, tira a foto da identidade, retira o risco do plástico, corrige luz e cor e põe fundo branco.
- **Consulta RGP**: campo Data do RGP e exclusão do histórico.
- **Termos técnicos**: botão «?» para o admin e para os operadores que ele escolher.
- **Telas mais limpas**: login simples e menos textos repetidos.
- **Abre bem mais rápido**: o programa agora vem em pasta e não precisa se desempacotar a cada abertura.

## Novidades da v2.1.0.5

- **Atualização com um clique:** ao abrir, o programa avisa quando há versão nova e se atualiza sozinho, sem trocar arquivos à mão. Não baixa nenhum programa novo (só as telas e as regras), então o antivírus não barra, e não pede senha de administrador.

## Novidades da v2.1.0.4

- **Peixes e preços** (Informe Mensal) agora é uma tela só, com um único Salvar: marcar o peixe, preço e kg, com valor fixo ou faixa. O programa confere na planilha se o valor novo ficou gravado e avisa se não ficou.
- **Salvar e atualizar REAPs já gerados**: leva a tabela aos meses que já existem. Meses editados à mão não mudam.
- **Configurações para todos**: o que um computador muda (peixes, fonte da declaração, contatos do Defeso, site) aparece nos outros ao entrar.
- **Editar mês**: o preço e o kg digitados valem, mesmo fora da tabela.

Da v2.1.0.3: relatórios em HTML sob medida e senha Gov.br no cadastro em lote. Da v2.1.0.2: botão **Sincronizar planilhas**, lotes de não cadastrados no Abrir REAP, etiquetas REAP/Defeso na Consulta RGP e cadastro pelo EmitirDec. Da v2.1.0.1: auditoria nos três módulos.

Todas as mudanças: [`CHANGELOG`](./CHANGELOG.md) · Versões antigas: [`HISTORICO-VERSOES`](./docs/HISTORICO-VERSOES.md)

## O que o programa faz

| Módulo | Para que serve |
|--------|----------------|
| **Ficha** | Tudo do pescador em uma tela, foto, recadastramento e folha para assinar |
| **Abrir REAP** | Sócios, meses do REAP, pendências, relatório, backup e pedidos da diretoria |
| **Informe Mensal** | REAP mês a mês por sócio, com tabela e PDF |
| **Documentos em Lote** | Guarda uma pilha de documentos escaneados, cada um na ficha certa |
| **Defeso Fácil** | Ficha, declaração, anexos no Google Drive, leitura dos documentos, foto, parcelas e lotes |
| **Consulta RGP** | Cadastro e situação do RGP no MPA, um por um ou em lote |
| **EmitirDec** | Declaração de residência e declaração de filiação em PDF |
| **Administração** | Usuários, permissões e aprovação de exclusões |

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
