"""Separa a caneta do papel com uma rede pequena, treinada para isso. Roda neste computador, sem internet.

Ela só responde, ponto a ponto, quanto é tinta de caneta: não desenha nem completa letra. Foi treinada
com assinaturas inventadas em RG verde, CNH e folha branca, com linha e texto impressos por cima, como
saem do scanner em 110 a 400 dpi. Nenhuma assinatura real entrou no treino.
"""

from __future__ import annotations

import importlib.util
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

MODELO = Path(__file__).resolve().parent.parent / "assets" / "modelos" / "caneta.onnx"
_vez = threading.Lock()


def disponivel() -> bool:
    return MODELO.is_file() and importlib.util.find_spec("onnxruntime") is not None


@lru_cache(maxsize=1)
def _rede() -> Any:
    import onnxruntime as ort

    op = ort.SessionOptions()
    op.enable_cpu_mem_arena = False
    op.log_severity_level = 3
    return ort.InferenceSession(str(MODELO), op, providers=["CPUExecutionProvider"])


def caneta(img: Any) -> Any:
    """Quanto de caneta há em cada ponto, de 0 a 1, no tamanho da imagem. A letra deve ter uns 16 pontos por mm."""
    import numpy as np

    a = np.asarray(img.convert("RGB"), np.float32) / 255
    alt, larg = a.shape[:2]
    a = np.pad(a, ((0, -alt % 16), (0, -larg % 16), (0, 0)), "edge")
    with _vez:
        return _rede().run(None, {"foto": a.transpose(2, 0, 1)[None]})[0][0, 0, :alt, :larg]
