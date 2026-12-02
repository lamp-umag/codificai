"""Codificación inductiva: que las categorías emerjan de los datos.

El modelo lee (una muestra de) las respuestas y PROPONE un libro de códigos.
Ese libro es un borrador: el equipo de investigación lo revisa, fusiona,
renombra o descarta categorías, y recién entonces se aplica a todas las
respuestas con `codificar_tabla` (igual que un libro previo).
"""
from __future__ import annotations

import random

import pandas as pd

from .libro import Codigo, normalizar_codigo
from .llm import Cliente

INSTRUCCION_SISTEMA = (
    "Eres un/a investigador/a cualitativo/a con experiencia en análisis temático "
    "(Braun y Clarke). Lees respuestas abiertas en español de Chile y propones "
    "categorías claras, mutuamente excluyentes en lo posible, y útiles para "
    "codificar. Respondes siempre en JSON."
)

TOKENS_PROPUESTA = 3000  # tope de la respuesta (un libro de ~8 categorías cabe holgado)

ESQUEMA = {
    "type": "object",
    "properties": {
        "categorias": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {  # el orden importa: primero pensar el tema, al final ponerle código
                    "nombre": {"type": "string"},
                    "descripcion": {"type": "string"},
                    "ejemplos": {"type": "string"},
                    "codigo": {"type": "string"},
                },
                "required": ["nombre", "descripcion", "ejemplos", "codigo"],
            },
        }
    },
    "required": ["categorias"],
}


def construir_mensajes(textos: list[str], pregunta: str = "", n_min: int = 4, n_max: int = 8,
                       indicaciones: str = "") -> list[dict]:
    lista = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(textos))
    partes = []
    if pregunta:
        partes.append(f"Pregunta de la encuesta: «{pregunta}»")
    partes.append(f"Respuestas ({len(textos)}):\n{lista}")
    partes.append(
        f"Propón entre {n_min} y {n_max} categorías temáticas que resuman lo que dicen estas "
        "respuestas. Para cada categoría entrega:\n"
        "- nombre: un nombre breve en español corriente, con espacios y tildes (ej. 'Actividad física')\n"
        "- descripcion: qué respuestas entran en la categoría (una o dos frases)\n"
        "- ejemplos: dos citas textuales cortas, copiadas de las respuestas\n"
        "- codigo: una palabra corta en MAYÚSCULAS, sin tildes ni espacios (ej. DEPORTE)\n"
        "Las categorías deben cubrir la mayoría de las respuestas y NO deben solaparse entre sí "
        "(si dos categorías se parecen, únelas). No crees una categoría para respuestas vacías "
        "o sin contenido."
    )
    if indicaciones:
        partes.append("Indicaciones del equipo de investigación: " + indicaciones)
    return [
        {"role": "system", "content": INSTRUCCION_SISTEMA},
        {"role": "user", "content": "\n\n".join(partes)},
    ]


def _ejemplos(valor) -> str:
    if isinstance(valor, list):
        return "; ".join(f'"{str(v).strip()}"' for v in valor if str(v).strip())
    return str(valor).strip()


def proponer_libro(textos, cliente: Cliente, pregunta: str = "", n_min: int = 4, n_max: int = 8,
                   indicaciones: str = "", max_respuestas: int = 80,
                   semilla: int = 42) -> list[Codigo]:
    """Propone un libro de códigos a partir de las respuestas.

    Si hay más de `max_respuestas`, se usa una muestra aleatoria (los modelos
    pequeños tienen memoria de trabajo limitada).
    """
    limpias = [str(t).strip() for t in textos
               if t is not None and not pd.isna(t) and str(t).strip()]
    if not limpias:
        raise ValueError("No hay respuestas con texto para analizar.")
    if len(limpias) > max_respuestas:
        limpias = random.Random(semilla).sample(limpias, max_respuestas)
    r = cliente.chat_json(construir_mensajes(limpias, pregunta, n_min, n_max, indicaciones), ESQUEMA,
                          max_tokens=TOKENS_PROPUESTA)
    libro, vistos = [], set()
    for cat in r.get("categorias", []):
        cod = normalizar_codigo(cat.get("codigo") or cat.get("nombre", ""))
        base, k = cod, 2
        while cod in vistos:  # códigos repetidos -> DEPORTE_2
            cod, k = f"{base}_{k}", k + 1
        vistos.add(cod)
        libro.append(Codigo(cod, str(cat.get("nombre", cod)).strip(),
                            str(cat.get("descripcion", "")).strip(),
                            _ejemplos(cat.get("ejemplos", ""))))
    return libro
