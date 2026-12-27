"""Acesso ao que já vem no Windows 10 e 11 (leitor de texto e detector de rostos).

Pelo .NET que a janela do programa já carrega: nada é instalado, nenhum outro programa é
aberto e nada vai para a internet.
"""

from __future__ import annotations

import sys
from typing import Any

_EXT = "System.Runtime.WindowsRuntime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089"


class WindowsSemRecurso(Exception):
    """O Windows deste computador não tem o recurso (ou não é Windows)."""


def tipo(nome: str, modulo: str) -> Any:
    from System import Type

    t = Type.GetType(f"{nome}, {modulo}, ContentType=WindowsRuntime")
    if t is None:
        raise WindowsSemRecurso("Este Windows não tem o leitor de documentos.")
    return t


def preparar() -> None:
    if sys.platform != "win32":
        raise WindowsSemRecurso("A leitura de fotos só funciona no Windows 10 ou 11.")
    import clr

    clr.AddReference("System.Runtime.WindowsRuntime")


def args(*itens: Any) -> Any:
    from System import Array, Object

    return Array[Object](list(itens))


def metodo(t: Any, nome: str, n: int) -> Any:
    return next(m for m in t.GetMethods() if m.Name == nome and m.GetParameters().Length == n)


def esperar(op: Any, t_res: Any) -> Any:
    from System import Array, Type

    t_tarefa = Type.GetType(f"System.WindowsRuntimeSystemExtensions, {_EXT}")
    as_task = next(
        m for m in t_tarefa.GetMethods()
        if m.Name == "AsTask" and m.GetParameters().Length == 1
        and m.GetParameters()[0].ParameterType.Name == "IAsyncOperation`1"
    )
    tarefa = as_task.MakeGenericMethod(Array[Type]([t_res])).Invoke(None, args(op))
    if not tarefa.Wait(30000):
        raise WindowsSemRecurso("O leitor do Windows demorou demais.")
    return tarefa.GetType().GetProperty("Result").GetValue(tarefa, None)


def imagem(png: bytes) -> Any:
    """PNG -> SoftwareBitmap do Windows."""
    from System import Array, Byte, Type
    from System.IO import MemoryStream

    t_decod = tipo("Windows.Graphics.Imaging.BitmapDecoder", "Windows.Graphics")
    t_bitmap = tipo("Windows.Graphics.Imaging.SoftwareBitmap", "Windows.Graphics")
    t_stream = Type.GetType(f"System.IO.WindowsRuntimeStreamExtensions, {_EXT}")
    mem = MemoryStream(Array[Byte](png))
    try:
        fluxo = metodo(t_stream, "AsRandomAccessStream", 1).Invoke(None, args(mem))
        dec = esperar(metodo(t_decod, "CreateAsync", 1).Invoke(None, args(fluxo)), t_decod)
        return esperar(metodo(t_decod, "GetSoftwareBitmapAsync", 0).Invoke(dec, None), t_bitmap)
    finally:
        mem.Dispose()
