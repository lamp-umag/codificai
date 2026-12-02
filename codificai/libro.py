"""Libro de códigos: la lista de categorías con las que se codifican las respuestas.

Un libro de códigos es simplemente una tabla (CSV o Excel) con columnas:

    codigo       identificador corto, sin espacios (ej. ACAD)
    nombre       nombre legible (ej. "Exigencia académica")
    descripcion  qué entra (y qué no entra) en la categoría
    ejemplos     (opcional) frases de ejemplo

Mientras mejor la descripción, mejor codifica el modelo: escríbela como se la
explicarías a un/a ayudante de investigación nuevo/a.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict

import pandas as pd


@dataclass
class Codigo:
    codigo: str
    nombre: str
    descripcion: str = ""
    ejemplos: str = ""


def normalizar_codigo(texto: str, largo: int = 12) -> str:
    """'Apoyo social!' -> 'APOYO_SOCIAL' (sin tildes ni espacios, para usar como nombre de variable)."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_").upper()
    return (t or "COD")[:largo].rstrip("_")


def desde_tabla(tabla: pd.DataFrame) -> list[Codigo]:
    cols = {c.lower().strip(): c for c in tabla.columns}
    if "codigo" not in cols and "código" in cols:
        cols["codigo"] = cols["código"]
    if "descripcion" not in cols and "descripción" in cols:
        cols["descripcion"] = cols["descripción"]
    if "codigo" not in cols:
        raise ValueError("El libro de códigos necesita al menos una columna 'codigo'.")
    libro, vistos = [], set()
    for _, fila in tabla.iterrows():
        bruto = fila[cols["codigo"]]
        if pd.isna(bruto) or not str(bruto).strip():
            continue
        cod = normalizar_codigo(bruto)
        if cod in vistos:
            raise ValueError(f"El código '{cod}' aparece dos veces en el libro.")
        vistos.add(cod)

        def campo(nombre):
            c = cols.get(nombre)
            v = fila[c] if c is not None else ""
            return "" if pd.isna(v) else str(v).strip()

        libro.append(Codigo(cod, campo("nombre") or cod, campo("descripcion"), campo("ejemplos")))
    if not libro:
        raise ValueError("El libro de códigos está vacío.")
    return libro


def a_tabla(libro: list[Codigo]) -> pd.DataFrame:
    return pd.DataFrame([asdict(c) for c in libro],
                        columns=["codigo", "nombre", "descripcion", "ejemplos"])


def leer(ruta) -> list[Codigo]:
    from .datos import leer_tabla
    return desde_tabla(leer_tabla(ruta))


def guardar(libro: list[Codigo], ruta) -> None:
    a_tabla(libro).to_csv(ruta, index=False, encoding="utf-8-sig")


def como_texto(libro: list[Codigo]) -> str:
    """Formato en que el libro se le muestra al modelo dentro del prompt."""
    lineas = []
    for c in libro:
        linea = f"- {c.codigo} ({c.nombre})"
        if c.descripcion:
            linea += f": {c.descripcion}"
        if c.ejemplos:
            linea += f" Ejemplos: {c.ejemplos}"
        lineas.append(linea)
    return "\n".join(lineas)
