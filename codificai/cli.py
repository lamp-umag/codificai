"""Línea de comandos: todo lo que hace la interfaz gráfica, desde una terminal.

Ejemplos (desde la carpeta del proyecto):

    uv run codificai estado                      # diagnóstico: ¿qué falta? ¿qué modelo conviene?
    uv run codificai descargar qwen2.5:3b
    uv run codificai codificar datos/encuesta_bienestar.csv --columna p1_estresor \\
        --libro libros/estresores.csv --pregunta "¿Qué es lo que más te ha estresado?"
    uv run codificai proponer datos/encuesta_bienestar.csv --columna p2_afrontamiento --muestra 30
    uv run codificai historial                   # todo lo que se ha hecho en el proyecto
    uv run codificai retomar reg/general/<fecha>_codificacion_meta.json
    uv run codificai replicar reg/general/<fecha>_codificacion_meta.json --datos datos/encuesta_bienestar.csv
    uv run codificai validar reg/general/<fecha>_codificacion_resultado.csv \\
        --humano codigos_humanos_p1 --llm p1_estresor_llm_codigos
    uv run codificai metodo reg/general/<fecha>_codificacion_meta.json   # párrafo para Método

Cada solicitud queda registrada en reg/<proyecto>/ (ver codificai/bitacora.py).
Opciones comunes: --proyecto, --modelo, --servidor, --temperatura, --semilla, --contexto.

Proveedores en la nube (opcionales; los datos SALEN del computador):
    --servidor claude-code --modelo claude-haiku-5-5     # usa tu sesión de Claude Code
    --servidor anthropic   --modelo claude-haiku-5-5     # clave en ANTHROPIC_API_KEY
    --servidor openai --url https://api.openai.com/v1 --modelo ...   # clave en OPENAI_API_KEY
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import bitacora, diagnostico, libro as libro_mod, registro
from .codificar import codificar_tabla, frecuencias, retomar
from .datos import leer_tabla
from .emergente import muestra_sugerida, proponer_libro
from .llm import MODELO_POR_DEFECTO, MODELOS_SUGERIDOS, TIPOS, Cliente, ErrorLLM
from .validar import comparar


def _cliente(a) -> Cliente:
    c = Cliente(modelo=a.modelo, tipo=a.servidor, temperatura=a.temperatura, semilla=a.semilla,
                contexto=a.contexto)
    if a.url:
        c.url = a.url.rstrip("/")
    elif a.servidor == "openai":
        c.url = "http://localhost:1234/v1"  # LM Studio por defecto
    if a.servidor == "openai":
        c.clave_api = os.environ.get("OPENAI_API_KEY", "")
    if not c.es_local:
        print("⚠️  Proveedor en la nube: el texto de las respuestas se enviará fuera de este "
              "computador.", file=sys.stderr)
    return c


def _barra(i, n, texto=""):
    ancho = 30
    lleno = int(ancho * i / n) if n else ancho
    print(f"\r[{'#' * lleno}{'.' * (ancho - lleno)}] {i}/{n} {texto[:40]:<40}", end="", flush=True)
    if i == n:
        print()


def _archivos(df_o_meta) -> str:
    meta = getattr(df_o_meta, "attrs", {}).get("archivo_meta") or getattr(df_o_meta, "archivo_meta", "")
    if not meta:
        return ""
    return f"\n  registro:  {meta}\n  resultado: {meta.replace('_meta.json', '_resultado.csv')}"


def cmd_estado(a):
    c = _cliente(a)
    res = diagnostico.revisar(a.modelo, c)
    print(diagnostico.como_texto(res))
    if c.tipo == "ollama" and c.activo():
        instalados = c.modelos_instalados()
        print("\nModelos sugeridos (✓ = descargado):")
        for m, d in MODELOS_SUGERIDOS.items():
            estado, _ = diagnostico.evaluar_modelo(m, diagnostico.ram_gb()[0])
            marca = "✓" if any(i.startswith(m) for i in instalados) else " "
            nota = {"falta": "  (no realista en este computador)",
                    "aviso": "  (justo en este computador)"}.get(estado, "")
            print(f"  {marca} {m:<14} {d}{nota}")
    print("\nRequisitos por modo de uso: docs/requisitos.md")
    return 1 if diagnostico.hay_bloqueos(res) else 0


def cmd_descargar(a):
    c = _cliente(a)
    c.modelo = a.nombre or a.modelo
    estado, msg = diagnostico.evaluar_modelo(c.modelo, diagnostico.ram_gb()[0])
    if estado in ("falta", "aviso"):
        print(f"⚠️  {msg}")
    print(f"Descargando {c.modelo} (solo la primera vez)...")
    c.descargar_modelo(lambda e, frac: print(
        f"\r{e[:50]:<50} {'' if frac is None else f'{100 * frac:5.1f}%'}", end="", flush=True))
    print("\n✓ Listo")
    return 0


def cmd_codificar(a):
    df = leer_tabla(a.datos)
    libro = libro_mod.leer(a.libro)
    c = _cliente(a)
    prefijo = a.prefijo or f"{a.columna}_llm"
    print(f"Codificando {len(df)} respuestas de '{a.columna}' con {c.modelo} y {len(libro)} códigos "
          f"(proyecto '{bitacora.nombre_proyecto(a.proyecto)}')...")
    res = codificar_tabla(df, a.columna, libro, c, pregunta=a.pregunta or "", prefijo=prefijo,
                          multiple=not a.unico, indicaciones=a.indicaciones or "", progreso=_barra,
                          proyecto=a.proyecto, nombre_datos=Path(a.datos).name)
    print(frecuencias(res, libro, prefijo).to_string(index=False))
    if a.salida:
        registro.guardar_paquete(a.salida, res.attrs["registro"], {"datos_codificados.csv": res}, libro)
        print(f"✓ Paquete (datos + libro + registro + LEEME) en {a.salida}/")
    print("✓ Listo." + _archivos(res))
    return 0


def cmd_retomar(a):
    print(f"Retomando {a.meta} ...")
    res = retomar(a.meta, progreso=_barra)
    print("✓ Codificación completa." + _archivos(res))
    return 0


def cmd_proponer(a):
    df = leer_tabla(a.datos)
    c = _cliente(a)
    textos = df[a.columna].tolist()
    sugerida = muestra_sugerida(textos, c)
    muestra = a.muestra or sugerida
    if a.muestra and a.muestra > sugerida:
        print(f"⚠️  Pediste {a.muestra} respuestas; para {c.modelo} con contexto {c.contexto} se "
              f"sugieren hasta {sugerida}. Puede que no quepan o que el modelo se pierda.")
    n_validas = sum(1 for t in textos if isinstance(t, str) and t.strip())
    print(f"El modelo {c.modelo} leerá {min(muestra, n_validas)} de {n_validas} respuestas"
          f"{' (muestra aleatoria, semilla ' + str(a.semilla) + ')' if n_validas > muestra else ''}...")
    libro = proponer_libro(textos, c, pregunta=a.pregunta or "", n_min=a.min, n_max=a.max,
                           indicaciones=a.indicaciones or "", muestra=muestra, semilla=a.semilla,
                           proyecto=a.proyecto, nombre_datos=Path(a.datos).name, columna=a.columna,
                           df=df)
    for cod in libro:
        print(f"- {cod.codigo}: {cod.nombre} — {cod.descripcion}")
    print("✓ Borrador listo. Revísalo y edítalo antes de usarlo." + _archivos(libro).replace(
        "_resultado.csv", "_resultado.csv  (el libro propuesto)"))
    return 0


def cmd_replicar(a):
    reg = registro.leer_registro(a.registro)
    df = leer_tabla(a.datos)
    c = _cliente(a)
    print(f"Replicando la codificación del {reg.get('fecha')} con {reg['modelo']['nombre']}...")
    r = registro.replicar_codificacion(reg, df, c, progreso=_barra, proyecto=a.proyecto)
    for aviso in r["avisos"]:
        print("⚠", aviso)
    print(r["tabla"].to_string(index=False))
    print(f"\nRespuestas con códigos idénticos a la ejecución original: {r['identicas_%']}%  |  "
          f"kappa promedio original-réplica: {r['resumen']['kappa_promedio']}")
    if len(r["desacuerdos"]):
        print(r["desacuerdos"].to_string(index=False))
    print("✓ Réplica registrada." + _archivos(r["resultado"]))
    return 0


def cmd_validar(a):
    df = leer_tabla(a.datos)
    tabla, desac, resumen = comparar(df, a.humano, a.modelo_col, col_texto=a.texto,
                                     registrar=True, proyecto=a.proyecto, origen=Path(a.datos).name)
    print(tabla.to_string(index=False))
    print(f"\nCoincidencia exacta: {resumen['coincidencia_exacta_%']}%  |  "
          f"kappa promedio: {resumen['kappa_promedio']} ({resumen['interpretacion']})")
    if len(desac):
        print(f"\n{len(desac)} desacuerdos:")
        print(desac.to_string(index=False))
    return 0


def cmd_historial(a):
    h = bitacora.historial(a.proyecto)
    if h.empty:
        print(f"El proyecto '{bitacora.nombre_proyecto(a.proyecto)}' no tiene solicitudes todavía.")
    else:
        print(f"Proyecto '{bitacora.nombre_proyecto(a.proyecto)}' "
              f"({bitacora.carpeta_proyecto(a.proyecto)}):")
        print(h.to_string(index=False))
        if (h["estado"] == "interrumpida").any():
            print("\nPara continuar una interrumpida: uv run codificai retomar "
                  f"{bitacora.carpeta_proyecto(a.proyecto)}/<archivo _meta.json>")
    otros = [x for x in bitacora.proyectos() if x != bitacora.nombre_proyecto(a.proyecto)]
    if otros:
        print("\nOtros proyectos:", ", ".join(otros), " (usa --proyecto NOMBRE)")
    return 0


def cmd_metodo(a):
    print(registro.parrafo_metodo(registro.leer_registro(a.meta)))
    return 0


def main(argv=None):
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--proyecto", default=None,
                       help="nombre del proyecto: la bitácora va a reg/<proyecto>/ (por defecto 'general')")
    comun.add_argument("--modelo", default=MODELO_POR_DEFECTO,
                       help=f"modelo de lenguaje (por defecto {MODELO_POR_DEFECTO})")
    comun.add_argument("--servidor", choices=list(TIPOS), default="ollama",
                       help="ollama (local, por defecto), openai (LM Studio u OpenAI), "
                            "claude-code o anthropic (nube)")
    comun.add_argument("--url", help="dirección del servidor (por defecto http://localhost:11434)")
    comun.add_argument("--temperatura", type=float, default=0.0, help="0 = determinista (por defecto)")
    comun.add_argument("--semilla", type=int, default=42, help="semilla aleatoria (por defecto 42)")
    comun.add_argument("--contexto", type=int, default=8192, help="tokens de contexto (por defecto 8192)")

    p = argparse.ArgumentParser(prog="codificai",
                                description="Codificar respuestas abiertas con modelos de lenguaje.",
                                epilog="Ayuda de cada comando: uv run codificai COMANDO --help")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMANDO")

    def comando(nombre, ayuda, funcion):
        s = sub.add_parser(nombre, help=ayuda, parents=[comun])
        s.set_defaults(f=funcion)
        return s

    comando("estado", "Diagnóstico: ¿qué falta? ¿qué modelo es realista aquí?", cmd_estado)

    s = comando("descargar", "Descargar un modelo con Ollama", cmd_descargar)
    s.add_argument("nombre", nargs="?")

    s = comando("codificar", "Aplicar un libro de códigos a una columna", cmd_codificar)
    s.add_argument("datos")
    s.add_argument("--columna", required=True)
    s.add_argument("--libro", required=True)
    s.add_argument("--pregunta")
    s.add_argument("--prefijo")
    s.add_argument("--unico", action="store_true", help="un solo código por respuesta")
    s.add_argument("--indicaciones")
    s.add_argument("--salida", help="además, guardar un paquete (datos+libro+registro+LEEME) en esta carpeta")

    s = comando("retomar", "Continuar una codificación interrumpida", cmd_retomar)
    s.add_argument("meta", help="el archivo ..._codificacion_meta.json de reg/<proyecto>/")

    s = comando("proponer", "Proponer un libro de códigos desde los datos", cmd_proponer)
    s.add_argument("datos")
    s.add_argument("--columna", required=True)
    s.add_argument("--pregunta")
    s.add_argument("--min", type=int, default=4)
    s.add_argument("--max", type=int, default=8)
    s.add_argument("--muestra", type=int, help="cuántas respuestas lee el modelo (por defecto: "
                                               "lo que cabe en su memoria)")
    s.add_argument("--indicaciones")

    s = comando("replicar", "Repetir una codificación desde su registro", cmd_replicar)
    s.add_argument("registro", help="_meta.json de reg/, registro.json o el .zip de la interfaz")
    s.add_argument("--datos", required=True, help="la misma tabla original")

    s = comando("validar", "Comparar codificación humana vs. modelo (kappa)", cmd_validar)
    s.add_argument("datos")
    s.add_argument("--humano", required=True)
    s.add_argument("--llm", dest="modelo_col", required=True, help="columna con los códigos del modelo")
    s.add_argument("--texto")

    comando("historial", "Ver todo lo que se ha hecho en un proyecto", cmd_historial)

    s = comando("metodo", "Párrafo para la sección de Método a partir de un registro", cmd_metodo)
    s.add_argument("meta")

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
    except KeyboardInterrupt:
        print("\n⏸  Detenido. Lo avanzado quedó en reg/; continúa con: "
              "uv run codificai historial  y luego  uv run codificai retomar <meta>", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
