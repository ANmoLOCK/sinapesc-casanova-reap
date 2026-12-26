# Sinapesc REAP — Casa Nova

**Sinapesc — Sindicato Dos Aquicultores E Pescadores De Casa Nova**

Programa para Windows usado pela secretaria do sindicato: REAP, Defeso, Consulta RGP e declarações dos pescadores. O associado consulta o CPF pelo celular, sem depender do computador da sede.

## Baixar o programa

### [⬇ Baixar Sinapesc REAP v2.1.0.2 (ZIP)](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.2/SinapescREAP-Windows-v2.1.0.2.zip)

**Já usa o programa?** Feche-o, extraia o ZIP e troque só o `SinapescREAP.exe` da sua pasta pelo novo. As configurações continuam.

**Primeira vez neste computador?**

1. Extraia o ZIP numa pasta, por exemplo `C:\Sinapesc\`.
2. Coloque o `google-credentials.json` na mesma pasta.
3. Abra `SinapescREAP.exe` e use **Configurações → Testar conexão**.

Passo a passo completo: [tutorial](./TUTORIAL_IMPLEMENTACAO.md). Outras versões: [página de downloads](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases).

## Novidades da v2.1.0.2

- **Sincronizar planilhas**: um clique compara Consulta RGP, REAP e Defeso pelo CPF. Nada é comparado sozinho e nenhuma planilha é alterada.
- **Abrir REAP**: lotes **Não cadastrados (RGP ativo)** e **Aguardando análise (RGP)**, com o botão **Cadastrar sócio** já preenchido.
- **Consulta RGP**: etiquetas em cima do nome mostram quem está no REAP e quem deu entrada no Defeso (âmbar = sim, cinza = não), com filtro.
- **EmitirDec**: quem recebe declaração entra na Consulta RGP com nome e CPF.
- **Busca** por nome, CPF ou telefone no Abrir REAP, no Defeso Fácil e na Consulta RGP.

Da v2.1.0.1: auditoria no Defeso Fácil, no EmitirDec e na Consulta RGP, mostrando quem fez o quê e quando.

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
