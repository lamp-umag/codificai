"""¿Qué modelo conviene? Compara varios modelos contra la codificación humana.

Uso (desde la carpeta del proyecto):

    uv run ejemplos/comparar_modelos.py qwen2.5:3b llama3.2:3b gemma3:4b

Para cada modelo codifica la pregunta p1 de la encuesta de ejemplo, mide el
tiempo y el acuerdo (kappa) con la codificación humana. Cada ejecución y su
validación quedan registradas en reg/comparacion_modelos/.
"""
import sys
import time

import pandas as pd

from pathlib import Path

import codificai as cai
from codificai import bitacora

DATOS = "datos/encuesta_bienestar.csv"
LIBRO = "libros/estresores.csv"
COLUMNA = "p1_estresor"
PREGUNTA = "¿Qué es lo que más te ha estresado este semestre?"
HUMANO = "codigos_humanos_p1"
PROYECTO = "comparacion_modelos"   # todo queda en reg/comparacion_modelos/

modelos = sys.argv[1:] or [cai.MODELO_POR_DEFECTO]
datos = cai.leer_tabla(DATOS)
libro = cai.leer_libro(LIBRO)
filas = []
for m in modelos:
    cliente = cai.Cliente(m)
    if not cliente.modelo_disponible():
        print(f"(salto {m}: no está descargado; usa `ollama pull {m}`)")
        continue
    cai.codificar_respuesta("prueba", libro, cliente)  # cargar el modelo en memoria
    t0 = time.time()
    res = cai.codificar_tabla(datos, COLUMNA, libro, cliente, PREGUNTA, proyecto=PROYECTO,
                              nombre_datos=DATOS.split("/")[-1],
                              progreso=lambda i, n, t: print(f"\r{m}: {i}/{n}", end="", flush=True))
    seg = time.time() - t0
    _, _, resumen = cai.comparar(res, HUMANO, f"{COLUMNA}_llm_codigos", [c.codigo for c in libro],
                                 registrar=True, proyecto=PROYECTO,
                                 origen=Path(res.attrs["archivo_meta"]).name)
    # la validación también se anota en el registro de la codificación
    bitacora.Solicitud.abrir(res.attrs["archivo_meta"]).actualizar_meta(validacion=resumen)
    carpeta = res.attrs["archivo_meta"]
    filas.append({"modelo": m, "segundos_por_respuesta": round(seg / len(datos), 1),
                  "coincidencia_exacta_%": resumen["coincidencia_exacta_%"],
                  "kappa_promedio": resumen["kappa_promedio"], "registro": Path(carpeta).name})
    print(f"\r{m}: {seg:.0f} s, kappa {resumen['kappa_promedio']}")
    cliente.liberar_memoria()  # un modelo a la vez en la RAM

print()
print(pd.DataFrame(filas).to_string(index=False))
