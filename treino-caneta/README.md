# Treino da rede que separa a caneta do papel

Gera `sinapesc-desktop/assets/modelos/caneta.onnx`, usado por `controle/caneta_ia.py`.

- `gerar.py`: inventa os exemplos. Assinatura de nome inventado, em fonte de letra de mão, por cima de RG verde, CNH ou folha branca, com linha, texto, moldura, foto, digital, mancha, reflexo e sombra; depois passa por um scanner simulado de 110 a 400 dpi. **Nenhuma assinatura ou documento real entra no treino.**
- `rede.py`: a rede (387 mil parâmetros). `treinar.py MINUTOS [pesos.pt]`: treina, ou continua de onde parou.
- `exportar.py SAIDA.onnx`: grava o arquivo do programa.

As fontes ficam em `fontes/*.ttf` e não vão para o repositório: são as de letra de mão do pacote `@fontsource`, de licença aberta. Precisa de `torch`, `onnx`, `scikit-image`, `scipy` e `pillow`. Cerca de três horas em 4 núcleos.
