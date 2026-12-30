# Sinapesc Desktop

Programa Windows (**pywebview** + Google Sheets) para controle REAP da secretaria.

**Licença:** software proprietário de **Gabriel Lourran Da Silva Costa** — ver [`../LICENSE`](../LICENSE).

A interface padrão é **HTML/CSS** dentro da janela (WebView2), idêntica ao mockup aprovado. Tkinter legado: `python main.py --tk`.

| Documento | Link |
|-----------|------|
| README principal (download, site, versões) | [../README.md](../README.md) |
| Changelog | [../CHANGELOG.md](../CHANGELOG.md) |
| API Google | [COMO_INTEGRAR_API.md](./COMO_INTEGRAR_API.md) |
| Site público | [../site-publico/](../site-publico/) |

## Versão

**v2.1.0.30** — «Sem lote» para quem saiu do sindicato, sem apagar nada. Botão «Procurar atualização» em todas as telas. Cidade e data já escritas, com letra de mão, no fim das declarações. Assessoria de Recursos: o que fazer com cada notificação do seguro-defeso, com acesso liberado pelo admin. Prazo do recadastramento corrigido, e só marca quem o admin autorizar. Declaração do Defeso já assinada, por procuração. A leitura do documento sempre abre a conferência. Recadastramento pela data do RGP, com vários de uma vez. Captura da assinatura refeita e cadastro no REAP já preenchido pela Ficha. A data do RGP vem junto na consulta do MPA. Cadastro na Consulta RGP já preenchido pela Ficha. Coluna «Última alteração» na aba Pessoas. Planilhas guardadas no computador até fechar: os módulos abrem na hora. Botões e linhas inflam com o mouse em cima. Consulta RGP com tela nova e fila bem mais rápida. A declaração aparece na tela enquanto você preenche, no Defeso Fácil e no EmitirDec. Visual novo dentro das ferramentas. Controle da assinatura da presidente. Preço novo só vale daí em diante no Informe Mensal. Assinaturas dos pescadores. Folha nova da Declaração de Filiação, só em Arial. Abre direto do ZIP baixado e lê a identidade nova (CIN) com um leitor por inteligência artificial, dentro do computador.

**Download:** [SinapescREAP-Windows-v2.1.0.30.zip](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.30/SinapescREAP-Windows-v2.1.0.30.zip)

Versões anteriores: [CHANGELOG](../CHANGELOG.md) e [histórico](../docs/HISTORICO-VERSOES.md).

## Consulta RGP — filtros

Chips e select usam só:

1. Ativo  
2. Aguardando análise  
3. Finalizada  
4. Rascunho  
5. Aguardando atualização  

O robô (consultar selecionados / todos) **captura a situação real do MPA** e grava na planilha (pode ser Suspenso, Não encontrado, etc.). O filtro não limita o que é salvo.

## Anti-cota (Sheets)

| Operação | Antes | Agora |
|----------|-------|-------|
| Cadastro em lote ~500 | 1 write + audit por linha | `upsert_lote_batch` (poucas chamadas) |
| Abrir as telas | lia a planilha de novo a cada 45 s | lê uma vez ao entrar (1 pedido por planilha); depois, só no «Atualizar». Da Auditoria vêm só as linhas novas |
| Consulta automática em lote | listar + salvar + audit por CPF | 1 mapa de linhas + 1 update/CPF + audit só no início/fim |

Evita erros **429 / quota / rateLimitExceeded** (~60 writes/min).

## Requisitos (Windows)

- Windows 10 ou 11
- **WebView2 Runtime** (Microsoft Edge) — na maioria dos PCs já está instalado
- Conta de serviço Google + planilha compartilhada

## Desenvolvimento

```bash
pip install -r requirements.txt
pip install --no-deps rapidocr==3.10.1   # os modelos do leitor de documentos
python main.py          # UI web (padrão)
python main.py --tk     # Tkinter legado
```

## Build EXE (Windows)

```bash
build_exe.bat
```

Gera `dist\SinapescREAP\` (o `.exe` e a pasta `_internal`, que andam juntos) e a pasta `release\` pronta para zipar. Para um arquivo só, que demora mais a abrir: `set SINAPESC_UM_ARQUIVO=1`.

Conferir as peças de um `.exe` pronto, sem abrir janela: `SinapescREAP.exe --autoteste resultado.json`. A publicação para se alguma falhar.

**Publicar uma versão:** mude `APP_VERSION` em `ui/theme.py`, escreva a seção no `CHANGELOG.md` e envie para a `main`. O [workflow](../.github/workflows/build-windows-exe.yml) roda os testes, gera o EXE, cria a tag e publica o ZIP. Se um teste falhar, nada é publicado.

**Download pronto:** [SinapescREAP-Windows-v2.1.0.30.zip](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.30/SinapescREAP-Windows-v2.1.0.30.zip)

## Estrutura

| Pasta / arquivo | Função |
|-----------------|--------|
| `web/` | Frontend HTML/CSS/JS (interface principal) |
| `webapp/` | API Python ↔ JavaScript (pywebview) |
| `ui/` | Tkinter legado (`--tk`) |
| `controle/` | Regras: calendário, pendências, relatório, backup, auditoria, Consulta RGP |
| `controle/consulta_rgp_funcoes/` | Fila, alertas, export, vencidos, import, editar lote, excluir |
| `web/js/masks.js` | Máscaras CPF/nome compartilhadas (REAP / Defeso / RGP) |
| `controle/tarrafa.py`, `recadastramento.py` | Ficha única do pescador |
| `controle/leitor_documento.py`, `dados_documento.py` | Lê PDF e foto de documento (leitor do Windows) |
| `controle/exclusao.py`, `sheets/exclusao_service.py`, `web/js/exclusao.js` | Excluir pescador de todos os módulos |
| `web/js/inicio.js` | Tela inicial: botões e números, iguais em todos os temas |
| `web/js/temas.js`, `web/temas/` | Temas (só aparência) |
| `controle/defeso_massa.py` | Defeso em Massa |
| `controle/sambura.py` | Documentos em Lote: pilha de documentos |
| `controle/foto_*.py` | Foto do pescador: achar, tirar risco, luz, cor e fundo branco |
| `sheets/` | Cliente e serviço Google Sheets |
| `build_exe.spec` | PyInstaller (empacota `web/` + `assets/`) |
