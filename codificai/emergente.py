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


class LibroPropuesto(list):
    """Lista de Codigo que además recuerda su registro (`.registro`) y archivos en reg/."""
    registro: dict = {}
    archivo_meta: str = ""


def _validos(textos) -> list[tuple[int, str]]:
    """(posición, texto) de las respuestas que tienen contenido."""
    return [(i, str(t).strip()) for i, t in enumerate(textos)
            if t is not None and not pd.isna(t) and str(t).strip()]


def muestra_sugerida(textos, cliente: Cliente) -> int:
    """Cuántas respuestas conviene que lea el modelo de una vez.

    Se estima cuántas caben en su memoria de trabajo (contexto), dejando espacio
    para las instrucciones y la respuesta. Los modelos pequeños además se pierden
    con listas muy largas, por eso hay un tope (150 local, 400 en la nube).
    """
    validos = _validos(textos)
    if not validos:
        return 0
    tokens_por_respuesta = sum(len(t) for _, t in validos) / len(validos) / 3.5 + 4
    if cliente.es_local:
        disponible = max(cliente.contexto - TOKENS_PROPUESTA - 800, 500)
        tope = 150
    else:
        disponible, tope = 60000, 400
    n = int(disponible * 0.9 / tokens_por_respuesta)
    return max(min(10, len(validos)), min(len(validos), n, tope))


def proponer_libro(textos, cliente: Cliente, pregunta: str = "", n_min: int = 4, n_max: int = 8,
                   indicaciones: str = "", muestra: int | None = None, semilla: int = 42,
                   registrar: bool = True, proyecto: str | None = None, nombre_datos: str = "",
                   columna: str = "", df: pd.DataFrame | None = None,
                   max_respuestas: int | None = None) -> LibroPropuesto:
    """Propone un libro de códigos a partir de las respuestas.

    muestra: cuántas respuestas lee el modelo. Si hay más, se elige una muestra
             aleatoria (reproducible con `semilla`). Por defecto, `muestra_sugerida`.
    Con `registrar=True` queda en reg/<proyecto>/ (meta + libro propuesto en CSV),
    incluyendo qué filas se leyeron.
    """
    import time
    from . import bitacora
    from .libro import a_tabla
    from .registro import de_propuesta

    muestra = muestra or max_respuestas or muestra_sugerida(textos, cliente)
    validos = _validos(textos)
    if not validos:
        raise ValueError("No hay respuestas con texto para analizar.")
    if len(validos) > muestra:
        validos = sorted(random.Random(semilla).sample(validos, muestra))
    filas = [i for i, _ in validos]
    limpias = [t for _, t in validos]
    t0 = time.time()
    solicitud = bitacora.Solicitud("propuesta", proyecto) if registrar else None
    try:
        r = cliente.chat_json(construir_mensajes(limpias, pregunta, n_min, n_max, indicaciones),
                              ESQUEMA, max_tokens=TOKENS_PROPUESTA)
    except BaseException as e:
        if solicitud is not None:
            solicitud.guardar_meta({"tipo": "propuesta_libro", "error": str(e)[:300]}, estado="error")
        raise
    libro, vistos = LibroPropuesto(), set()
    for cat in r.get("categorias", []):
        cod = normalizar_codigo(cat.get("codigo") or cat.get("nombre", ""))
        base, k = cod, 2
        while cod in vistos:  # códigos repetidos -> DEPORTE_2
            cod, k = f"{base}_{k}", k + 1
        vistos.add(cod)
        libro.append(Codigo(cod, str(cat.get("nombre", cod)).strip(),
                            str(cat.get("descripcion", "")).strip(),
                            _ejemplos(cat.get("ejemplos", ""))))
    libro.registro = de_propuesta(list(textos), libro, cliente, pregunta, n_min, n_max,
                                  indicaciones, muestra, nombre_datos, columna, df,
                                  time.time() - t0, filas_muestra=filas)
    libro.registro["opciones"]["semilla_muestra"] = semilla
    if solicitud is not None:
        solicitud.guardar_meta(libro.registro)
        solicitud.guardar_resultado(a_tabla(libro))
        solicitud.terminar()
        libro.archivo_meta = str(solicitud.ruta_meta)
    return libro
