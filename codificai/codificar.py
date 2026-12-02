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


def _columnas_nuevas(res: dict, error: str, libro: list[Codigo], prefijo: str,
                     multiple: bool, justificar: bool) -> dict:
    """Las variables nuevas de UNA fila. Siempre las mismas columnas, en el mismo orden."""
    cods = res["codigos"]
    fila = {f"{prefijo}_{c.codigo}": (pd.NA if cods is None else int(c.codigo in cods))
            for c in libro}
    fila[f"{prefijo}_codigos"] = pd.NA if cods is None else ";".join(cods)
    if not multiple:
        fila[f"{prefijo}_codigo"] = pd.NA if cods is None else (cods[0] if cods else "NINGUNO")
    if justificar:
        fila[f"{prefijo}_justificacion"] = res["justificacion"]
    fila[f"{prefijo}_error"] = error
    return fila


def _armar_salida(df: pd.DataFrame, filas: list[dict], libro: list[Codigo], prefijo: str) -> pd.DataFrame:
    """Tabla original + variables nuevas (los códigos 0/1 como enteros que admiten vacíos)."""
    nuevas = pd.DataFrame(filas, index=df.index)
    for c in libro:
        nuevas[f"{prefijo}_{c.codigo}"] = pd.to_numeric(nuevas[f"{prefijo}_{c.codigo}"],
                                                       errors="coerce").astype("Int64")
    col_err = f"{prefijo}_error"
    nuevas[col_err] = nuevas[col_err].fillna("").astype(str)
    if not (nuevas[col_err] != "").any():
        nuevas = nuevas.drop(columns=col_err)  # sin errores: no hace falta la columna
    return pd.concat([df, nuevas], axis=1)


def _ejecutar(df, columna, libro, cliente, pregunta, prefijo, multiple, indicaciones, justificar,
              progreso, solicitud, desde: int = 0) -> list[dict]:
    """Codifica las filas desde `desde` en adelante; registra cada una apenas termina."""
    filas = []
    total = len(df)
    textos = df[columna].tolist()
    for i in range(desde, total):
        try:
            res = codificar_respuesta(textos[i], libro, cliente, pregunta, multiple, indicaciones)
            error = ""
        except ErrorLLM as e:
            res, error = {"codigos": None, "justificacion": ""}, str(e)
        nuevas = _columnas_nuevas(res, error, libro, prefijo, multiple, justificar)
        filas.append(nuevas)
        if solicitud is not None:
            # se escribe de inmediato: si el proceso se corta, lo avanzado queda guardado
            fila = df.iloc[[i]].copy()
            for k, v in nuevas.items():
                fila[k] = [v]
            solicitud.agregar_filas(fila)
            solicitud.actualizar_meta(avance={"hechas": i + 1, "total": total})
        if progreso:
            progreso(i + 1, total, str(textos[i])[:80])
    return filas


def _cerrar(solicitud, df, salida, libro, prefijo, t0, cliente) -> None:
    from .registro import resultado_codificacion
    if solicitud is None:
        return
    res = resultado_codificacion(df, salida, libro, prefijo, time.time() - t0)
    extra = {"resultado": res}
    if cliente.uso:
        costos = [u.get("costo_usd") for u in cliente.uso if u.get("costo_usd") is not None]
        extra["uso_nube"] = {"llamadas": len(cliente.uso),
                             "costo_usd_total": round(sum(costos), 6) if costos else None}
    solicitud.terminar("completa" if not res["errores"] else "completa con errores", **extra)
    salida.attrs["registro"] = solicitud.meta
    salida.attrs["archivo_meta"] = str(solicitud.ruta_meta)
    salida.attrs["archivo_resultado"] = str(solicitud.ruta_resultado)


def codificar_tabla(df: pd.DataFrame, columna: str, libro: list[Codigo], cliente: Cliente,
                    pregunta: str = "", prefijo: str | None = None, multiple: bool = True,
                    indicaciones: str = "", justificar: bool = True,
                    progreso: Callable[[int, int, str], None] | None = None,
                    registrar: bool = True, proyecto: str | None = None,
                    nombre_datos: str = "", meta_extra: dict | None = None,
                    tipo_solicitud: str = "codificacion") -> pd.DataFrame:
    """Codifica toda una columna y devuelve una COPIA de la tabla con las variables nuevas.

    Con `registrar=True` (por defecto) la solicitud queda en `reg/<proyecto>/`:
    un `_meta.json` (qué se pidió y cómo) y un `_resultado.csv` que se escribe
    fila a fila. Si se corta, se puede seguir con `retomar(<ruta del meta>)`.
    El registro completo queda también en `salida.attrs["registro"]`.
    `tipo_solicitud="prueba"` se usa para las pruebas rápidas de la interfaz.
    """
    from . import bitacora
    from .registro import huella_tabla, meta_codificacion

    if columna not in df.columns:
        raise KeyError(f"La tabla no tiene una columna llamada '{columna}'.")
    prefijo = prefijo or f"{columna}_llm"
    df = df.reset_index(drop=True)
    cliente.uso.clear()
    t0 = time.time()
    solicitud = None
    if registrar:
        solicitud = bitacora.Solicitud(tipo_solicitud, proyecto)
        meta = meta_codificacion(df, columna, libro, cliente, pregunta, prefijo, multiple,
                                 indicaciones, nombre_datos)
        huella = huella_tabla(df)
        meta["datos"]["copia"] = bitacora.ruta_relativa(bitacora.guardar_entrada(df, proyecto, huella))
        meta["opciones"]["justificar"] = justificar
        meta["avance"] = {"hechas": 0, "total": len(df)}
        meta.update(meta_extra or {})
        solicitud.guardar_meta(meta)
    # Reproducibilidad: partir siempre con el modelo recién cargado. Si no, Ollama reutiliza
    # cálculos en caché de lo que se haya corrido antes y el resultado puede variar levemente.
    cliente.liberar_memoria()
    try:
        filas = _ejecutar(df, columna, libro, cliente, pregunta, prefijo, multiple, indicaciones,
                          justificar, progreso, solicitud)
    except BaseException as e:  # incluye Ctrl+C y la detención desde la interfaz
        if solicitud is not None:
            solicitud.terminar("interrumpida", error=f"{type(e).__name__}: {e}"[:300])
        raise
    salida = _armar_salida(df, filas, libro, prefijo)
    _cerrar(solicitud, df, salida, libro, prefijo, t0, cliente)
    return salida


def estimar_tiempo(df: pd.DataFrame, columna: str, libro: list[Codigo], cliente: Cliente,
                   pregunta: str = "", prefijo: str | None = None, multiple: bool = True,
                   indicaciones: str = "", n: int = 3, semilla: int = 0,
                   avisar: Callable[[str, float], None] | None = None,
                   proyecto: str | None = None, nombre_datos: str = "") -> dict:
    """Codifica unas pocas respuestas al azar y extrapola cuánto tardaría la tabla completa.

    Mide por separado la CARGA del modelo (solo ocurre una vez por codificación) y el tiempo
    por respuesta, con la configuración actual. En la nube, estima también el costo.
    `avisar(mensaje, fraccion)` recibe el avance para mostrarlo en pantalla.
    Queda registrado como solicitud "estimacion" en reg/<proyecto>/.
    """
    import statistics

    validas = df[df[columna].notna() & (df[columna].astype(str).str.strip() != "")]
    if validas.empty:
        raise ValueError("No hay respuestas con texto para estimar.")
    muestra = validas.sample(min(n, len(validas)), random_state=semilla)
    marcas = []

    def progreso(i, total, texto):
        marcas.append(time.time())
        if avisar:
            avisar(f"Respuesta de prueba {i}/{total} lista: «{texto[:50]}»", i / total)

    if avisar:
        avisar("Cargando el modelo en memoria (esto pasa una vez al inicio de cada codificación)…", 0.0)
    t0 = time.time()
    prueba = codificar_tabla(muestra, columna, libro, cliente, pregunta, prefijo, multiple,
                             indicaciones, progreso=progreso, proyecto=proyecto,
                             nombre_datos=nombre_datos, tipo_solicitud="estimacion")
    tiempos = [b - a for a, b in zip([t0] + marcas[:-1], marcas)]
    # la primera respuesta incluye la carga del modelo: se separa usando las siguientes
    por_respuesta = statistics.median(tiempos[1:]) if len(tiempos) > 1 else tiempos[0]
    carga = max(tiempos[0] - por_respuesta, 0.0)
    total_filas = int(len(validas))
    estimado = carga + por_respuesta * total_filas
    resultado = {"n_prueba": len(muestra), "carga_modelo_seg": round(carga, 1),
                 "seg_por_respuesta": round(por_respuesta, 1), "respuestas_totales": total_filas,
                 "total_estimado_seg": round(estimado), "local": cliente.es_local}
    costos = [u.get("costo_usd") for u in cliente.uso if u.get("costo_usd") is not None]
    if costos:
        resultado["costo_estimado_usd"] = round(sum(costos) / len(costos) * total_filas, 4)
    prefijo = prefijo or f"{columna}_llm"
    resultado["errores_en_prueba"] = int(prueba.get(f"{prefijo}_error", pd.Series(dtype=str))
                                         .fillna("").astype(bool).sum())
    if prueba.attrs.get("archivo_meta"):
        from .bitacora import Solicitud
        Solicitud.abrir(prueba.attrs["archivo_meta"]).actualizar_meta(estimacion=resultado)
    if avisar:
        avisar("Listo", 1.0)
    return resultado


def formatear_duracion(seg: float) -> str:
    """123 -> '2 min 3 s'; 5400 -> '1 h 30 min'."""
    seg = int(round(seg))
    if seg < 60:
        return f"{seg} s"
    if seg < 3600:
        return f"{seg // 60} min {seg % 60} s"
    return f"{seg // 3600} h {(seg % 3600) // 60} min"


def retomar(ruta_meta, cliente: Cliente | None = None,
            progreso: Callable[[int, int, str], None] | None = None, clave_api: str = "") -> pd.DataFrame:
    """Continúa una codificación interrumpida desde donde quedó.

    Lee el `_meta.json`, recupera la copia de los datos (reg/<proyecto>/entradas/),
    cuenta las filas ya escritas en `_resultado.csv` y codifica solo las que faltan,
    con el mismo modelo, libro, prompt y parámetros. Devuelve la tabla completa.
    """
    from . import bitacora
    from .datos import leer_tabla
    from .libro import Codigo
    from .registro import cliente_desde_registro, sha256_bytes

    s = bitacora.Solicitud.abrir(ruta_meta)
    meta = s.meta
    if meta.get("tipo") != "codificacion":
        raise ValueError("Solo se pueden retomar codificaciones.")
    if meta["solicitud"].get("estado", "").startswith("completa"):
        raise ValueError("Esta codificación ya está completa.")
    d, op = meta["datos"], meta["opciones"]
    copia = bitacora.resolver(d["copia"])
    if not copia.exists():
        raise FileNotFoundError(f"No encuentro la copia de los datos: {copia}")
    if sha256_bytes(copia.read_bytes()) != d["sha256_tabla"]:
        raise ValueError("La copia de los datos fue modificada; no se puede retomar con seguridad.")
    df = leer_tabla(copia)
    libro = [Codigo(**c) for c in meta["libro"]]
    cliente, avisos = cliente_desde_registro(meta, cliente)
    if clave_api:
        cliente.clave_api = clave_api
    prefijo = op["prefijo"]
    hechas = pd.read_csv(s.ruta_resultado) if s.ruta_resultado.exists() else pd.DataFrame()
    desde = len(hechas)
    cols = [c for c in hechas.columns if c.startswith(prefijo + "_")]
    previas = []
    for r in hechas[cols].to_dict("records"):
        r = {k: (pd.NA if pd.isna(v) else v) for k, v in r.items()}
        if f"{prefijo}_justificacion" in r and r[f"{prefijo}_justificacion"] is pd.NA:
            r[f"{prefijo}_justificacion"] = ""
        if f"{prefijo}_error" in r and r[f"{prefijo}_error"] is pd.NA:
            r[f"{prefijo}_error"] = ""
        previas.append(r)
    sol = meta["solicitud"]
    sol.setdefault("retomada", []).append(
        {"fecha": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "desde_fila": desde,
         "avisos": avisos})
    sol["estado"] = "en curso"
    s.actualizar_meta()
    t0 = time.time()
    cliente.liberar_memoria()
    try:
        nuevas = _ejecutar(df, d["columna_texto"], libro, cliente, d.get("pregunta", ""), prefijo,
                           op["multiple"], op.get("indicaciones", ""), op.get("justificar", True),
                           progreso, s, desde=desde)
    except BaseException as e:
        s.terminar("interrumpida", error=f"{type(e).__name__}: {e}"[:300])
        raise
    salida = _armar_salida(df, previas + nuevas, libro, prefijo)
    _cerrar(s, df, salida, libro, prefijo, t0, cliente)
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
