"""Línea de comandos.

Ejemplos (desde la carpeta del proyecto):

    uv run codificai estado
    uv run codificai descargar qwen2.5:3b
    uv run codificai codificar datos/encuesta_bienestar.csv --columna p1_estresor \
        --libro libros/estresores.csv --pregunta "¿Qué es lo que más te ha estresado?"
    uv run codificai proponer datos/encuesta_bienestar.csv --columna p2_afrontamiento
    uv run codificai replicar resultados/<carpeta>/registro.json --datos datos/encuesta_bienestar.csv
    uv run codificai validar resultados/<carpeta>/datos_codificados.csv \
        --humano codigos_humanos_p1 --llm p1_estresor_llm_codigos
    uv run codificai transcribir carpeta_con_audios/

Cada comando crea una carpeta en resultados/ con los datos, el libro de códigos,
un registro.json (todo lo necesario para replicar) y un LEEME.md con un párrafo
para la sección de Método.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import time

from . import audio, libro as libro_mod, registro
from .codificar import codificar_tabla, frecuencias
from .datos import leer_tabla
from .emergente import proponer_libro
from .llm import MODELO_POR_DEFECTO, MODELOS_SUGERIDOS, Cliente, ErrorLLM
from .validar import comparar


def _cliente(a) -> Cliente:
    c = Cliente(modelo=a.modelo, tipo=a.servidor, temperatura=a.temperatura, semilla=a.semilla,
                contexto=a.contexto)
    if a.url:
        c.url = a.url.rstrip("/")
    return c


def _barra(i, n, texto=""):
    ancho = 30
    lleno = int(ancho * i / n) if n else ancho
    print(f"\r[{'#' * lleno}{'.' * (ancho - lleno)}] {i}/{n} {texto[:40]:<40}", end="", flush=True)
    if i == n:
        print()


def cmd_estado(a):
    c = _cliente(a)
    if not c.activo():
        print(f"✗ No hay servidor en {c.url}. Abre Ollama (o ejecuta `ollama serve`).")
        return 1
    print(f"✓ Servidor activo en {c.url}")
    instalados = c.modelos_instalados()
    print("Modelos instalados:", ", ".join(instalados) or "(ninguno)")
    print("Sugeridos:")
    for m, d in MODELOS_SUGERIDOS.items():
        print(f"  {'✓' if any(i.startswith(m) for i in instalados) else ' '} {m:<14} {d}")
    print("Whisper (audio):", "disponible" if audio.disponible() else "no instalado")
    return 0


def cmd_descargar(a):
    c = _cliente(a)
    c.modelo = a.nombre or a.modelo
    print(f"Descargando {c.modelo} (solo la primera vez)...")
    c.descargar_modelo(lambda estado, frac: print(
        f"\r{estado[:50]:<50} {'' if frac is None else f'{100 * frac:5.1f}%'}", end="", flush=True))
    print("\n✓ Listo")
    return 0


def cmd_codificar(a):
    df = leer_tabla(a.datos)
    libro = libro_mod.leer(a.libro)
    c = _cliente(a)
    prefijo = a.prefijo or f"{a.columna}_llm"
    print(f"Codificando {len(df)} respuestas de '{a.columna}' con {c.modelo} "
          f"y {len(libro)} códigos (temperatura {c.temperatura}, semilla {c.semilla})...")
    t0 = time.time()
    res = codificar_tabla(df, a.columna, libro, c, pregunta=a.pregunta or "", prefijo=prefijo,
                          multiple=not a.unico, indicaciones=a.indicaciones or "", progreso=_barra)
    reg = registro.de_codificacion(df, res, a.columna, libro, c, a.pregunta or "", prefijo,
                                   not a.unico, a.indicaciones or "", Path(a.datos).name,
                                   time.time() - t0)
    carpeta = Path(a.salida) if a.salida else registro.carpeta_nueva(etiqueta=a.columna)
    registro.guardar_paquete(carpeta, reg, {"datos_codificados.csv": res}, libro)
    print(frecuencias(res, libro, prefijo).to_string(index=False))
    print(f"✓ Resultados, libro y registro reproducible en {carpeta}/")
    return 0


def cmd_proponer(a):
    df = leer_tabla(a.datos)
    c = _cliente(a)
    print(f"Leyendo {len(df)} respuestas de '{a.columna}' con {c.modelo}...")
    t0 = time.time()
    textos = df[a.columna].tolist()
    libro = proponer_libro(textos, c, pregunta=a.pregunta or "", n_min=a.min, n_max=a.max,
                           indicaciones=a.indicaciones or "")
    for cod in libro:
        print(f"- {cod.codigo}: {cod.nombre} — {cod.descripcion}")
    reg = registro.de_propuesta(textos, libro, c, a.pregunta or "", a.min, a.max,
                                a.indicaciones or "", nombre_datos=Path(a.datos).name,
                                columna=a.columna, df=df, duracion=time.time() - t0)
    carpeta = Path(a.salida) if a.salida else registro.carpeta_nueva(etiqueta=f"propuesta_{a.columna}")
    registro.guardar_paquete(carpeta, reg, libro=libro)
    print(f"✓ Borrador en {carpeta}/libro_de_codigos.csv (con su registro). "
          "Revísalo y edítalo antes de usarlo.")
    return 0


def cmd_replicar(a):
    reg = registro.leer_registro(a.registro)
    df = leer_tabla(a.datos)
    c = _cliente(a)
    print(f"Replicando la codificación del {reg['fecha']} con {reg['modelo']['nombre']}...")
    r = registro.replicar_codificacion(reg, df, c, progreso=_barra)
    for aviso in r["avisos"]:
        print("⚠", aviso)
    print(r["tabla"].to_string(index=False))
    print(f"\nRespuestas con códigos idénticos a la ejecución original: {r['identicas_%']}%  |  "
          f"kappa promedio original-réplica: {r['resumen']['kappa_promedio']}")
    if len(r["desacuerdos"]):
        print(r["desacuerdos"].to_string(index=False))
    carpeta = Path(a.salida) if a.salida else registro.carpeta_nueva(etiqueta="replica")
    registro.guardar_paquete(carpeta, r["registro"], {"datos_codificados.csv": r["resultado"]},
                             [libro_mod.Codigo(**x) for x in reg["libro"]])
    print(f"✓ Réplica guardada en {carpeta}/")
    return 0


def cmd_validar(a):
    df = leer_tabla(a.datos)
    tabla, desac, resumen = comparar(df, a.humano, a.modelo_col, col_texto=a.texto)
    print(tabla.to_string(index=False))
    print(f"\nCoincidencia exacta: {resumen['coincidencia_exacta_%']}%  |  "
          f"kappa promedio: {resumen['kappa_promedio']} ({resumen['interpretacion']})")
    if len(desac):
        print(f"\n{len(desac)} desacuerdos:")
        print(desac.to_string(index=False))
    return 0


def cmd_transcribir(a):
    if not audio.disponible():
        print("Whisper no está instalado (falta el paquete faster-whisper).")
        return 1
    ruta = Path(a.entrada)
    prompt = None if a.sin_prompt else audio.PROMPT_CHILENO
    archivos = (sorted(p for p in ruta.iterdir() if p.suffix.lower() in audio.EXTENSIONES_AUDIO)
                if ruta.is_dir() else [ruta])
    print(f"Transcribiendo {len(archivos)} audio(s) con Whisper {a.whisper}...")
    df, reg = audio.transcribir_archivos(archivos, a.whisper, a.segmentos, prompt, progreso=_barra)
    carpeta = Path(a.salida) if a.salida else registro.carpeta_nueva(etiqueta="transcripcion")
    registro.guardar_paquete(carpeta, reg, {"transcripciones.csv": df})
    if len(df) <= 5:
        for t in df["texto"]:
            print("·", t)
    print(f"✓ {len(df)} filas en {carpeta}/transcripciones.csv (con su registro)")
    return 0


def main(argv=None):
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--modelo", default=MODELO_POR_DEFECTO,
                       help=f"modelo de lenguaje (por defecto {MODELO_POR_DEFECTO})")
    comun.add_argument("--servidor", choices=["ollama", "openai"], default="ollama",
                       help="ollama (por defecto) u openai = LM Studio/llama.cpp")
    comun.add_argument("--url", help="dirección del servidor (por defecto http://localhost:11434)")
    comun.add_argument("--temperatura", type=float, default=0.0, help="0 = determinista (por defecto)")
    comun.add_argument("--semilla", type=int, default=42, help="semilla aleatoria (por defecto 42)")
    comun.add_argument("--contexto", type=int, default=8192, help="tokens de contexto (por defecto 8192)")

    p = argparse.ArgumentParser(prog="codificai",
                                description="Codificar respuestas abiertas con un modelo local.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMANDO")
    _sub = sub.add_parser
    sub.add_parser = lambda *x, **k: _sub(*x, parents=[comun], **k)

    sub.add_parser("estado", help="¿Está todo listo?").set_defaults(f=cmd_estado)

    s = sub.add_parser("descargar", help="Descargar un modelo con Ollama")
    s.add_argument("nombre", nargs="?")
    s.set_defaults(f=cmd_descargar)

    s = sub.add_parser("codificar", help="Aplicar un libro de códigos a una columna")
    s.add_argument("datos")
    s.add_argument("--columna", required=True)
    s.add_argument("--libro", required=True)
    s.add_argument("--pregunta")
    s.add_argument("--prefijo")
    s.add_argument("--unico", action="store_true", help="un solo código por respuesta")
    s.add_argument("--indicaciones")
    s.add_argument("--salida", help="carpeta de salida (por defecto resultados/FECHA_columna/)")
    s.set_defaults(f=cmd_codificar)

    s = sub.add_parser("proponer", help="Proponer un libro de códigos desde los datos")
    s.add_argument("datos")
    s.add_argument("--columna", required=True)
    s.add_argument("--pregunta")
    s.add_argument("--min", type=int, default=4)
    s.add_argument("--max", type=int, default=8)
    s.add_argument("--indicaciones")
    s.add_argument("--salida")
    s.set_defaults(f=cmd_proponer)

    s = sub.add_parser("replicar", help="Repetir una codificación desde su registro.json")
    s.add_argument("registro", help="registro.json (o el .zip descargado de la interfaz)")
    s.add_argument("--datos", required=True, help="la misma tabla original")
    s.add_argument("--salida")
    s.set_defaults(f=cmd_replicar)

    s = sub.add_parser("validar", help="Comparar codificación humana vs. modelo (kappa)")
    s.add_argument("datos")
    s.add_argument("--humano", required=True)
    s.add_argument("--llm", dest="modelo_col", required=True, help="columna con los códigos del modelo")
    s.add_argument("--texto")
    s.set_defaults(f=cmd_validar)

    s = sub.add_parser("transcribir", help="Transcribir audio con Whisper")
    s.add_argument("entrada", help="archivo de audio o carpeta")
    s.add_argument("--whisper", default=audio.MODELO_WHISPER_POR_DEFECTO,
                   choices=list(audio.MODELOS_WHISPER))
    s.add_argument("--segmentos", action="store_true", help="una fila por segmento")
    s.add_argument("--sin-prompt", action="store_true", help="no usar el vocabulario chileno")
    s.add_argument("--salida")
    s.set_defaults(f=cmd_transcribir)

    for flujo in (sys.stdout, sys.stderr):  # consolas de Windows antiguas: no caerse por un "✓"
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    a = p.parse_args(argv)
    try:
        return a.f(a)
    except (ErrorLLM, ValueError, KeyError, FileNotFoundError) as e:
        print(f"\n✗ {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
