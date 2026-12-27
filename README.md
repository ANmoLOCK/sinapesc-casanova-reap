# Sinapesc REAP — Casa Nova

**Sinapesc — Sindicato Dos Aquicultores E Pescadores De Casa Nova**

Programa para Windows usado pela secretaria do sindicato: REAP, Defeso, Consulta RGP e declarações dos pescadores. O associado consulta o CPF pelo celular, sem depender do computador da sede.

## Baixar o programa

### [⬇ Baixar Sinapesc REAP v2.1.0.6 (ZIP)](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.6/SinapescREAP-Windows-v2.1.0.6.zip)

**Já usa o programa?** Feche-o, extraia o ZIP e troque só o `SinapescREAP.exe` da sua pasta pelo novo. As configurações continuam.

**A partir da v2.1.0.5, só precisa fazer isso uma vez.** Depois, quando sair versão nova, o próprio programa avisa ao abrir e se atualiza com um clique, sem baixar nada à mão e sem o antivírus barrar.

**Primeira vez neste computador?**

1. Extraia o ZIP numa pasta, por exemplo `C:\Sinapesc\`.
2. Coloque o `google-credentials.json` na mesma pasta.
3. Abra `SinapescREAP.exe` e use **Configurações → Testar conexão**.

Passo a passo completo: [tutorial](./TUTORIAL_IMPLEMENTACAO.md). Outras versões: [página de downloads](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases).

## Novidades da v2.1.0.6

- **Tarrafa**: a ficha única do pescador, com REAP, RGP, Defeso, Informe e documentos em uma tela só, e uma folha para a presidente assinar.
- **Consulta RGP**: campo Data do RGP e exclusão do histórico.
- **Termos técnicos**: botão «?» para o admin e para os operadores que ele escolher.
- **Telas mais limpas**: login simples e menos textos repetidos.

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
| **Abrir REAP** | Sócios, meses do REAP, pendências, relatório, backup e pedidos da diretoria |
| **Informe Mensal** | REAP mês a mês por sócio, com tabela e PDF |
| **Defeso Fácil** | Ficha, declaração, anexos no Google Drive, parcelas e lotes |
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

- Não compartilhe `google-credentials.json` nem senhas.
- Cada pessoa deve entrar com o próprio login. É isso que faz a auditoria mostrar quem fez.

## Direitos autorais

© Gabriel Lourran Da Silva Costa — Todos os direitos reservados. O Sindicato recebe licença por prazo indeterminado; o código-fonte permanece de propriedade do autor.

Contato: gabriel730costa@gmail.com · [`LICENSE`](./LICENSE) · [`DIREITOS-AUTORAIS`](./docs/DIREITOS-AUTORAIS.md) · [`CONTRATO`](./docs/CONTRATO-LICENCA-SINAPESC.md)
