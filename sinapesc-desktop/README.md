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

**v2.1.0.4** — Precificação dos peixes refeita no Informe Mensal: preço e kg por peixe, valor fixo ou faixa, com conferência ao salvar.

**Download:** [SinapescREAP-Windows-v2.1.0.4.zip](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.4/SinapescREAP-Windows-v2.1.0.4.zip)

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
| Consulta automática em lote | listar + salvar + audit por CPF | 1 mapa de linhas + 1 update/CPF + audit só no início/fim |

Evita erros **429 / quota / rateLimitExceeded** (~60 writes/min).

## Requisitos (Windows)

- Windows 10 ou 11
- **WebView2 Runtime** (Microsoft Edge) — na maioria dos PCs já está instalado
- Conta de serviço Google + planilha compartilhada

## Desenvolvimento

```bash
pip install -r requirements.txt
python main.py          # UI web (padrão)
python main.py --tk     # Tkinter legado
```

## Build EXE (Windows)

```bash
build_exe.bat
```

Gera `dist\SinapescREAP.exe` e pasta `release\` pronta para zipar.

**Publicar uma versão:** mude `APP_VERSION` em `ui/theme.py`, escreva a seção no `CHANGELOG.md` e envie para a `main`. O [workflow](../.github/workflows/build-windows-exe.yml) roda os testes, gera o EXE, cria a tag e publica o ZIP. Se um teste falhar, nada é publicado.

**Download pronto:** [SinapescREAP-Windows-v2.1.0.4.zip](https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/download/v2.1.0.4/SinapescREAP-Windows-v2.1.0.4.zip)

## Estrutura

| Pasta / arquivo | Função |
|-----------------|--------|
| `web/` | Frontend HTML/CSS/JS (interface principal) |
| `webapp/` | API Python ↔ JavaScript (pywebview) |
| `ui/` | Tkinter legado (`--tk`) |
| `controle/` | Regras: calendário, pendências, relatório, backup, auditoria, Consulta RGP |
| `controle/consulta_rgp_funcoes/` | Fila, alertas, export, vencidos, import, editar lote, excluir |
| `web/js/masks.js` | Máscaras CPF/nome compartilhadas (REAP / Defeso / RGP) |
| `sheets/` | Cliente e serviço Google Sheets |
| `build_exe.spec` | PyInstaller (empacota `web/` + `assets/`) |
