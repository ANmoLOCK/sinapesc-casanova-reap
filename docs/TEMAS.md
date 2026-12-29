# Temas

Em **Configurações → Aparência**. A troca é na hora, vale para este computador e qualquer usuário pode fazer. Para voltar à tela original, escolha **Padrão**.

O tema muda **só o visual**. Os botões, os números, as permissões e o rodapé são os mesmos em todos. As telas de trabalho (listas e fichas) continuam claras; nelas mudam só as cores do topo e do rodapé.

![Os 8 temas](./img/temas.webp)

## Como está organizado

| Arquivo | O que tem |
|---------|-----------|
| `web/js/inicio.js` | A tela inicial. **Uma só**, para todos os temas: botões, textos e números |
| `web/js/app.js` (`acoesInicio`) | O que cada botão faz |
| `controle/inicio.py` | A conta dos números |
| `web/js/temas.js` | A lista de temas e a troca |
| `web/temas/base.css` | Posição e tamanho de tudo nos temas novos |
| `web/temas/<tema>.css` | As cores e os detalhes de um tema |
| `web/temas/padrao.css` | A tela original, com cantos redondos e os botões nos mesmos lugares. Não usa a base |

Só um arquivo de tema fica carregado por vez, então um não interfere no outro. Se o arquivo de um tema faltar, o programa abre no Padrão.

## Quero mudar uma coisa em todos

- **Botão ou número novo:** uma linha em `GRUPOS` ou `LEMBRETES`, no `inicio.js`, e a ação em `acoesInicio`. Aparece em todos os temas.
- **Tamanho ou posição:** `base.css`. No Padrão, `padrao.css`.

## Quero um tema novo

1. Crie `web/temas/<nome>.css` começando com `@import url(base.css);` e troque as variáveis.
2. Ponha a miniatura em `web/temas/img/previa-<nome>.webp` (512 × 320).
3. Acrescente uma linha em `TEMAS`, no `temas.js`.

O `test_inicio_temas.py` confere se nada ficou faltando e se nenhum tema esconde botão, número ou rodapé.

## Os números

- **Recadastramento feito** e **vence em 30 dias ou venceu:** contam a aba Recadastramento. Quem não tem data de nascimento não entra, nem quem já foi excluído. O número é igual ao da lista da Ficha.
- **Pedidos da diretoria:** os que esperam resposta, do REAP e do Defeso.

## Dentro das ferramentas

O visual «Rio e areia» fica em `web/css/rio-areia.css`, igual em todos os temas. Ele é desligado na tela inicial e no login (`navigate()` em `web/js/app.js`). A cor do topo e do rodapé continua vindo do tema.
