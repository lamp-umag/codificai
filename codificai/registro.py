"""Registro reproducible: qué se hizo, con qué, y cómo repetirlo.

Cada ejecución (codificar, proponer un libro, transcribir) produce un
`registro.json` con TODO lo necesario para repetirla:

- los datos (nombre, número de filas y una "huella" SHA-256 que permite
  verificar que otra persona usa exactamente la misma tabla),
- el modelo (nombre, **digest** = huella exacta de los pesos, tamaño,
  cuantización) y la versión de Ollama,
- los parámetros (temperatura, semilla, memoria de contexto),
- el libro de códigos completo, las instrucciones (prompt) y el esquema JSON,
- las versiones de codificai, Python y sistema operativo,
- el resultado (códigos por fila), para poder comparar una réplica.

El registro NO incluye el texto de las respuestas (puede contener datos
sensibles). Ojo: los *ejemplos* de un libro de códigos propuesto por el
modelo sí pueden ser citas textuales; revísalos antes de compartir.

Además se genera un `LEEME.md` con un párrafo listo para la sección de
Método de un artículo.
"""
from __future__ import annotations

import hashlib
import io
import json
import platform
import sys
import zipfile
from datetime import datetime
from importlib import metadata
from pathlib import Path

import pandas as pd
import requests

from .libro import Codigo, a_tabla as libro_a_tabla

FORMATO = 1


# ------------------------------------------------------------------ huellas
def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def huella_tabla(df: pd.DataFrame) -> str:
    """Huella del CONTENIDO de la tabla (igual aunque venga de CSV o de Excel)."""
    return sha256_bytes(df.to_csv(index=False).encode("utf-8"))


def _version(paquete: str) -> str | None:
    try:
        return metadata.version(paquete)
    except metadata.PackageNotFoundError:
        return None


def info_entorno(cliente=None) -> dict:
    ent = {
        "codificai": _version("codificai"),
        "python": sys.version.split()[0],
        "sistema": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "pandas": _version("pandas"),
    }
    if cliente is not None and cliente.tipo == "ollama":
        try:
            ent["ollama"] = requests.get(cliente.url + "/api/version", timeout=3).json().get("version")
        except (requests.RequestException, ValueError):
            ent["ollama"] = None
    return ent


def info_modelo(cliente) -> dict:
    """Identifica el modelo con precisión: el nombre puede cambiar de versión, el digest no."""
    info = {"servidor": cliente.tipo, "nombre": cliente.modelo}
    if cliente.tipo != "ollama":
        return info
    try:
        tags = requests.get(cliente.url + "/api/tags", timeout=5).json().get("models", [])
        nombre = cliente.modelo if ":" in cliente.modelo else cliente.modelo + ":latest"
        m = next((t for t in tags if t["name"] == nombre), None)
        if m:
            d = m.get("details", {})
            info.update({"digest": m.get("digest"), "bytes": m.get("size"),
                         "familia": d.get("family"), "parametros": d.get("parameter_size"),
                         "cuantizacion": d.get("quantization_level")})
        show = requests.post(cliente.url + "/api/show", json={"model": cliente.modelo},
                             timeout=10).json()
        mi = show.get("model_info", {})
        info.update({
            "modelo_base": mi.get("general.base_model.0.name") or mi.get("general.basename"),
            "repositorio": mi.get("general.base_model.0.repo_url"),
            "licencia": mi.get("general.license.name") or mi.get("general.license"),
        })
    except (requests.RequestException, ValueError, KeyError):
        pass
    return {k: v for k, v in info.items() if v is not None}


def parametros(cliente) -> dict:
    return {"temperatura": cliente.temperatura, "semilla": cliente.semilla,
            "contexto_tokens": cliente.contexto, "max_tokens_respuesta": cliente.max_tokens,
            "razonamiento": False, "modelo_recien_cargado": True}


def _base(tipo: str, cliente=None) -> dict:
    reg = {"codificai_registro": FORMATO, "tipo": tipo,
           "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
           "entorno": info_entorno(cliente)}
    if cliente is not None:
        reg["modelo"] = info_modelo(cliente)
        reg["parametros"] = parametros(cliente)
    return reg


# ------------------------------------------------------- registros por tarea
def de_codificacion(df_original: pd.DataFrame, resultado: pd.DataFrame, columna: str,
                    libro: list[Codigo], cliente, pregunta: str = "", prefijo: str | None = None,
                    multiple: bool = True, indicaciones: str = "", nombre_datos: str = "",
                    duracion: float | None = None) -> dict:
    from .codificar import construir_esquema, construir_mensajes, frecuencias
    prefijo = prefijo or f"{columna}_llm"
    mensajes = construir_mensajes("{RESPUESTA}", libro, pregunta, multiple, indicaciones)
    col_cod = f"{prefijo}_codigos"
    reg = _base("codificacion", cliente)
    reg["datos"] = {"archivo": nombre_datos, "sha256_tabla": huella_tabla(df_original),
                    "filas": len(df_original), "columna_texto": columna, "pregunta": pregunta}
    reg["libro"] = [vars(c) for c in libro]
    reg["opciones"] = {"multiple": multiple, "prefijo": prefijo, "indicaciones": indicaciones}
    reg["prompt"] = {"sistema": mensajes[0]["content"], "usuario_plantilla": mensajes[1]["content"],
                     "esquema_json": construir_esquema(libro, multiple)}
    codigos = ["" if pd.isna(v) else str(v) for v in resultado[col_cod]]
    reg["resultado"] = {
        "variables_nuevas": [c for c in resultado.columns if c not in df_original.columns],
        "frecuencias": {f["codigo"]: f["n"] for f in frecuencias(resultado, libro, prefijo).to_dict("records")},
        "errores": int((resultado.get(f"{prefijo}_error", pd.Series(dtype=str)) != "").sum()),
        "duracion_seg": round(duracion, 1) if duracion else None,
        "codigos_por_fila": codigos,
        "sha256_codigos": sha256_bytes("\n".join(codigos).encode()),
    }
    return reg


def de_propuesta(textos, libro: list[Codigo], cliente, pregunta: str = "", n_min: int = 4,
                 n_max: int = 8, indicaciones: str = "", max_respuestas: int = 80,
                 nombre_datos: str = "", columna: str = "", df: pd.DataFrame | None = None,
                 duracion: float | None = None) -> dict:
    from .emergente import ESQUEMA, construir_mensajes
    mensajes = construir_mensajes(["{RESPUESTA 1}", "{RESPUESTA 2}", "…"], pregunta, n_min, n_max,
                                  indicaciones)
    reg = _base("propuesta_libro", cliente)
    n_validas = sum(1 for t in textos if isinstance(t, str) and t.strip())
    reg["datos"] = {"archivo": nombre_datos, "columna_texto": columna, "pregunta": pregunta,
                    "respuestas_con_texto": n_validas,
                    "respuestas_leidas": min(n_validas, max_respuestas)}
    if df is not None:
        reg["datos"]["sha256_tabla"] = huella_tabla(df)
        reg["datos"]["filas"] = len(df)
    from .emergente import TOKENS_PROPUESTA
    reg["parametros"]["max_tokens_respuesta"] = TOKENS_PROPUESTA
    reg["opciones"] = {"n_min": n_min, "n_max": n_max, "indicaciones": indicaciones,
                       "max_respuestas": max_respuestas, "semilla_muestra": cliente.semilla}
    reg["prompt"] = {"sistema": mensajes[0]["content"], "usuario_plantilla": mensajes[1]["content"],
                     "esquema_json": ESQUEMA}
    reg["resultado"] = {"libro_propuesto": [vars(c) for c in libro],
                        "duracion_seg": round(duracion, 1) if duracion else None}
    return reg


def de_transcripcion(archivos: list[dict], modelo: str, opciones: dict) -> dict:
    """archivos: [{'nombre','sha256','duracion'}]; opciones: ver audio.OPCIONES."""
    reg = _base("transcripcion")
    reg["entorno"]["faster_whisper"] = _version("faster-whisper")
    reg["entorno"]["ctranslate2"] = _version("ctranslate2")
    reg["modelo"] = {"servidor": "faster-whisper", "nombre": modelo}
    reg["parametros"] = opciones
    reg["datos"] = {"archivos": archivos}
    return reg


# ---------------------------------------------------------- texto de método
def parrafo_metodo(reg: dict) -> str:
    m, p, e, d = reg.get("modelo", {}), reg.get("parametros", {}), reg.get("entorno", {}), reg.get("datos", {})
    nombre = m.get("nombre", "?")
    detalle = ", ".join(x for x in [m.get("modelo_base"), m.get("parametros") and f"{m['parametros']} parámetros",
                                    m.get("cuantizacion") and f"cuantización {m['cuantizacion']}"] if x)
    digest = f"; digest {m['digest'][:12]}" if m.get("digest") else ""
    motor = f"Ollama v{e['ollama']}" if e.get("ollama") else m.get("servidor", "")
    if reg["tipo"] == "codificacion":
        libro = reg["libro"]
        op = reg["opciones"]
        texto = (
            f"Las respuestas a la pregunta abierta «{d.get('pregunta') or d.get('columna_texto')}» "
            f"(n = {d.get('filas')}) se codificaron con el modelo de lenguaje {nombre}"
            f"{f' ({detalle}{digest})' if detalle else ''}, ejecutado localmente mediante {motor} y "
            f"codificai v{e.get('codificai')}. Se utilizó un libro de códigos de {len(libro)} "
            f"categorías ({', '.join(c['codigo'] for c in libro)}; ver anexo). "
            f"Para cada respuesta se pidió al modelo una justificación breve y "
            f"{'todos los códigos aplicables (codificación múltiple)' if op['multiple'] else 'un único código'}; "
            f"la salida se restringió a un esquema JSON que solo admite códigos del libro. "
            f"Se usó temperatura {p.get('temperatura')}, semilla {p.get('semilla')} y una ventana de "
            f"contexto de {p.get('contexto_tokens')} tokens. Las instrucciones completas, el libro de "
            f"códigos y la configuración se encuentran en el registro de la ejecución (registro.json)."
        )
        if reg.get("validacion"):
            v = reg["validacion"]
            texto += (f" Al comparar con la codificación humana de {v['n']} respuestas, la "
                      f"coincidencia exacta fue de {v['coincidencia_exacta_%']}% y el kappa de Cohen "
                      f"promedio entre códigos fue {v['kappa_promedio']} ({v['interpretacion']}).")
        return texto
    if reg["tipo"] == "propuesta_libro":
        op = reg["opciones"]
        return (f"Para explorar las categorías emergentes, el modelo {nombre}"
                f"{f' ({detalle}{digest})' if detalle else ''}, ejecutado localmente con {motor}, leyó "
                f"{d.get('respuestas_leidas')} respuestas y propuso entre {op['n_min']} y {op['n_max']} "
                f"categorías temáticas (temperatura {p.get('temperatura')}, semilla {p.get('semilla')}). "
                f"La propuesta fue revisada y editada por el equipo de investigación antes de usarse "
                f"como libro de códigos.")
    if reg["tipo"] == "transcripcion":
        return (f"Los audios ({len(d.get('archivos', []))} archivos) se transcribieron localmente con "
                f"Whisper ({nombre}) mediante faster-whisper v{e.get('faster_whisper')}, en español, "
                f"con búsqueda de haz {p.get('beam_size')}, temperatura {p.get('temperatura')} y "
                f"{'un prompt inicial con vocabulario chileno' if p.get('prompt') else 'sin prompt inicial'}. "
                f"Las transcripciones fueron revisadas manualmente.")
    return ""


def leeme(reg: dict) -> str:
    m, p, e, d = reg.get("modelo", {}), reg.get("parametros", {}), reg.get("entorno", {}), reg.get("datos", {})
    lineas = [f"# Registro de ejecución: {reg['tipo']}", "",
              f"Fecha: {reg['fecha']}", "",
              "## Para la sección de Método", "", parrafo_metodo(reg), "",
              "## Configuración", "",
              f"- Modelo: `{m.get('nombre')}`" + (f" (digest `{m['digest']}`)" if m.get("digest") else ""),
              *[f"- {k}: `{v}`" for k, v in p.items()],
              *[f"- {k}: `{v}`" for k, v in e.items()],
              ""]
    if d.get("sha256_tabla"):
        lineas += ["## Datos", "", f"- Archivo: `{d.get('archivo')}` ({d.get('filas')} filas)",
                   f"- Huella SHA-256 de la tabla: `{d['sha256_tabla']}`", ""]
    if reg["tipo"] == "codificacion":
        lineas += ["## Cómo replicar", "",
                   "Con los mismos datos y este registro:", "",
                   "```",
                   f"uv run codificai replicar registro.json --datos {d.get('archivo') or 'TUS_DATOS.csv'}",
                   "```", "",
                   "o en la interfaz gráfica, pestaña **🔁 Replicar**. Con el mismo modelo (mismo digest), "
                   "la misma versión de Ollama y el mismo tipo de hardware, el resultado debería ser idéntico; "
                   "en otro hardware puede variar levemente, y la réplica informa cuánto.", ""]
    return "\n".join(lineas)


# -------------------------------------------------------------- guardar/leer
def _json(reg) -> str:
    return json.dumps(reg, ensure_ascii=False, indent=2, default=str)


def guardar_paquete(carpeta, reg: dict, tablas: dict[str, pd.DataFrame] | None = None,
                    libro: list[Codigo] | None = None) -> Path:
    """Escribe registro.json + LEEME.md (+ tablas CSV y libro) en una carpeta."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "registro.json").write_text(_json(reg), encoding="utf-8")
    (carpeta / "LEEME.md").write_text(leeme(reg), encoding="utf-8")
    for nombre, df in (tablas or {}).items():
        df.to_csv(carpeta / nombre, index=False)
    if libro:
        libro_a_tabla(libro).to_csv(carpeta / "libro_de_codigos.csv", index=False)
    return carpeta


def paquete_zip(reg: dict, tablas: dict[str, pd.DataFrame] | None = None,
                libro: list[Codigo] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("registro.json", _json(reg))
        z.writestr("LEEME.md", leeme(reg))
        for nombre, df in (tablas or {}).items():
            z.writestr(nombre, df.to_csv(index=False))
        if libro:
            z.writestr("libro_de_codigos.csv", libro_a_tabla(libro).to_csv(index=False))
    return buf.getvalue()


def carpeta_nueva(base="resultados", etiqueta="") -> Path:
    sello = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return Path(base) / (f"{sello}_{etiqueta}" if etiqueta else sello)


def leer_registro(origen) -> dict:
    """Lee un registro.json (ruta, bytes, archivo subido) o un .zip que lo contenga."""
    if isinstance(origen, (str, Path)):
        datos = Path(origen).read_bytes()
    elif isinstance(origen, bytes):
        datos = origen
    else:
        datos = origen.read()
    if datos[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            datos = z.read("registro.json")
    reg = json.loads(datos.decode("utf-8"))
    if "codificai_registro" not in reg:
        raise ValueError("Este archivo no parece un registro de codificai.")
    return reg


# ----------------------------------------------------------------- replicar
def replicar_codificacion(reg: dict, df: pd.DataFrame, cliente=None, progreso=None) -> dict:
    """Repite una codificación a partir de su registro y la compara con la original.

    Devuelve {'resultado': DataFrame, 'avisos': [...], 'identicas_%', 'tabla', 'desacuerdos',
    'resumen', 'registro': registro de la réplica}.
    """
    import time

    from .codificar import codificar_tabla
    from .llm import Cliente
    from .validar import comparar

    if reg.get("tipo") != "codificacion":
        raise ValueError("Solo se pueden replicar registros de tipo 'codificacion'.")
    avisos = []
    d, m, p, op = reg["datos"], reg["modelo"], reg["parametros"], reg["opciones"]
    if huella_tabla(df) != d.get("sha256_tabla"):
        avisos.append("Los datos NO son idénticos a los originales (la huella SHA-256 difiere). "
                      "La comparación puede no tener sentido.")
    if len(df) != d.get("filas"):
        raise ValueError(f"La tabla tiene {len(df)} filas y la original tenía {d.get('filas')}.")
    if cliente is None:
        cliente = Cliente(modelo=m["nombre"], tipo=m.get("servidor", "ollama"))
    cliente.modelo = m["nombre"]
    cliente.temperatura = p["temperatura"]
    cliente.semilla = p["semilla"]
    cliente.contexto = p["contexto_tokens"]
    cliente.max_tokens = p.get("max_tokens_respuesta", cliente.max_tokens)
    actual = info_modelo(cliente)
    if m.get("digest") and actual.get("digest") and actual["digest"] != m["digest"]:
        avisos.append(f"El modelo '{m['nombre']}' instalado es OTRA versión (digest "
                      f"{actual['digest'][:12]} ≠ {m['digest'][:12]}). Los resultados pueden diferir.")
    ent = info_entorno(cliente)
    if reg["entorno"].get("ollama") and ent.get("ollama") != reg["entorno"]["ollama"]:
        avisos.append(f"Versión de Ollama distinta ({ent.get('ollama')} vs {reg['entorno']['ollama']}).")

    libro = [Codigo(**c) for c in reg["libro"]]
    t0 = time.time()
    res = codificar_tabla(df, d["columna_texto"], libro, cliente, d.get("pregunta", ""),
                          op["prefijo"], op["multiple"], op.get("indicaciones", ""), progreso=progreso)
    col = f"{op['prefijo']}_codigos"
    comp = pd.DataFrame({"original": reg["resultado"]["codigos_por_fila"],
                         "replica": ["" if pd.isna(v) else str(v) for v in res[col]],
                         "texto": df[d["columna_texto"]].tolist()})
    tabla, desac, resumen = comparar(comp, "original", "replica",
                                     [c.codigo for c in libro], col_texto="texto")
    nuevo = de_codificacion(df, res, d["columna_texto"], libro, cliente, d.get("pregunta", ""),
                            op["prefijo"], op["multiple"], op.get("indicaciones", ""),
                            d.get("archivo", ""), time.time() - t0)
    nuevo["replica_de"] = {"fecha": reg["fecha"], "sha256_codigos": reg["resultado"]["sha256_codigos"],
                           "identicas_%": resumen["coincidencia_exacta_%"],
                           "kappa_promedio": resumen["kappa_promedio"]}
    return {"resultado": res, "avisos": avisos, "identicas_%": resumen["coincidencia_exacta_%"],
            "tabla": tabla, "desacuerdos": desac, "resumen": resumen, "registro": nuevo}
