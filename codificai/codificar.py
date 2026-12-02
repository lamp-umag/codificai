"""Codificación deductiva: aplicar un libro de códigos a cada respuesta.

Por cada fila, el modelo lee la respuesta y el libro de códigos y devuelve
qué códigos aplican y una breve justificación. Al final, la tabla original
recibe columnas nuevas:

    <prefijo>_<CODIGO>        1 si el código aplica, 0 si no (una por código)
    <prefijo>_codigos         lista de códigos asignados, separados por ";"
    <prefijo>_justificacion   por qué el modelo eligió esos códigos
"""
from __future__ import annotations

import time
from typing import Callable

import pandas as pd

from .libro import Codigo, como_texto
from .llm import Cliente, ErrorLLM, RespuestaTruncada

INSTRUCCION_SISTEMA = (
    "Eres un/a asistente de investigación en psicología. Tu tarea es codificar "
    "respuestas abiertas de una encuesta usando un libro de códigos. Lees con "
    "atención, entiendes el español de Chile (modismos como 'pega', 'plata', "
    "'pololo', 'carrete', 'estar chato') y nunca inventas códigos que no estén "
    "en el libro. Respondes siempre en JSON."
)


def construir_mensajes(texto: str, libro: list[Codigo], pregunta: str = "",
                       multiple: bool = True, indicaciones: str = "") -> list[dict]:
    reglas = (
        "Asigna TODOS los códigos que apliquen claramente a la respuesta (puede ser más de uno). "
        "Si la respuesta no menciona nada que calce con el libro, o está vacía o es una broma, "
        "devuelve una lista vacía."
        if multiple else
        "Asigna el ÚNICO código que mejor represente la respuesta. "
        "Si ninguno calza, usa NINGUNO."
    )
    partes = []
    if pregunta:
        partes.append(f"Pregunta de la encuesta: «{pregunta}»")
    partes.append("Libro de códigos:\n" + como_texto(libro))
    partes.append("Instrucciones: " + reglas + " Primero escribe una justificación breve "
                  "(una o dos frases, máximo 40 palabras) y luego los códigos.")
    if indicaciones:
        partes.append("Indicaciones adicionales del equipo de investigación: " + indicaciones)
    partes.append(f'Respuesta a codificar:\n"""{texto}"""')
    return [
        {"role": "system", "content": INSTRUCCION_SISTEMA},
        {"role": "user", "content": "\n\n".join(partes)},
    ]


def construir_esquema(libro: list[Codigo], multiple: bool = True) -> dict:
    """JSON Schema que restringe la respuesta: el modelo SOLO puede elegir códigos del libro."""
    codigos = [c.codigo for c in libro]
    if multiple:
        campo = {"codigos": {"type": "array", "items": {"type": "string", "enum": codigos}}}
    else:
        campo = {"codigo": {"type": "string", "enum": codigos + ["NINGUNO"]}}
    return {
        "type": "object",
        "properties": {"justificacion": {"type": "string"}, **campo},
        "required": ["justificacion", *campo.keys()],
        "additionalProperties": False,
    }


def codificar_respuesta(texto, libro: list[Codigo], cliente: Cliente, pregunta: str = "",
                        multiple: bool = True, indicaciones: str = "",
                        reintentos: int = 1) -> dict:
    """Codifica UNA respuesta. Devuelve {'codigos': [...], 'justificacion': '...'}."""
    if texto is None or pd.isna(texto) or not str(texto).strip():
        return {"codigos": [], "justificacion": "(respuesta vacía)"}
    mensajes = construir_mensajes(str(texto).strip(), libro, pregunta, multiple, indicaciones)
    esquema = construir_esquema(libro, multiple)
    validos = {c.codigo for c in libro}
    for intento in range(reintentos + 1):
        try:
            r = cliente.chat_json(mensajes, esquema)
            break
        except RespuestaTruncada:
            raise  # repetir daría lo mismo (temperatura 0): se marca como error
        except ErrorLLM:
            if intento == reintentos:
                raise
            time.sleep(1)
    if multiple:
        brutos = r.get("codigos", []) or []
    else:
        brutos = [r.get("codigo", "NINGUNO")]
    # sin duplicados, en el orden del libro, y solo códigos válidos
    elegidos = [c.codigo for c in libro if c.codigo in set(brutos) & validos]
    return {"codigos": elegidos, "justificacion": str(r.get("justificacion", "")).strip()}


def codificar_tabla(df: pd.DataFrame, columna: str, libro: list[Codigo], cliente: Cliente,
                    pregunta: str = "", prefijo: str | None = None, multiple: bool = True,
                    indicaciones: str = "", justificar: bool = True,
                    progreso: Callable[[int, int, str], None] | None = None) -> pd.DataFrame:
    """Codifica toda una columna y devuelve una COPIA de la tabla con las variables nuevas."""
    if columna not in df.columns:
        raise KeyError(f"La tabla no tiene una columna llamada '{columna}'.")
    prefijo = prefijo or f"{columna}_llm"
    # Reproducibilidad: partir siempre con el modelo recién cargado. Si no, Ollama reutiliza
    # cálculos en caché de lo que se haya corrido antes y el resultado puede variar levemente.
    cliente.liberar_memoria()
    salida = df.copy()
    resultados, errores = [], []
    total = len(df)
    for i, texto in enumerate(df[columna].tolist()):
        try:
            res = codificar_respuesta(texto, libro, cliente, pregunta, multiple, indicaciones)
            errores.append("")
        except ErrorLLM as e:
            res = {"codigos": None, "justificacion": ""}
            errores.append(str(e))
        resultados.append(res)
        if progreso:
            progreso(i + 1, total, str(texto)[:80])

    for c in libro:
        salida[f"{prefijo}_{c.codigo}"] = [
            pd.NA if r["codigos"] is None else int(c.codigo in r["codigos"]) for r in resultados
        ]
    salida[f"{prefijo}_codigos"] = [
        pd.NA if r["codigos"] is None else ";".join(r["codigos"]) for r in resultados
    ]
    if not multiple:
        salida[f"{prefijo}_codigo"] = [
            pd.NA if r["codigos"] is None else (r["codigos"][0] if r["codigos"] else "NINGUNO")
            for r in resultados
        ]
    if justificar:
        salida[f"{prefijo}_justificacion"] = [r["justificacion"] for r in resultados]
    if any(errores):
        salida[f"{prefijo}_error"] = errores
    return salida


def frecuencias(df: pd.DataFrame, libro: list[Codigo], prefijo: str) -> pd.DataFrame:
    """Tabla de cuántas respuestas recibió cada código."""
    filas = []
    n = len(df)
    for c in libro:
        col = f"{prefijo}_{c.codigo}"
        if col in df:
            k = int(pd.to_numeric(df[col], errors="coerce").fillna(0).sum())
            filas.append({"codigo": c.codigo, "nombre": c.nombre, "n": k,
                          "porcentaje": round(100 * k / n, 1) if n else 0.0})
    return pd.DataFrame(filas)
