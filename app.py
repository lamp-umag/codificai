"""Interfaz gráfica de codificai.

Se abre en el navegador, pero todo corre en tu computador.
Para iniciarla: doble clic en el lanzador de tu sistema, o `uv run iniciar.py`.
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import streamlit as st

from codificai import bitacora, diagnostico, registro
from codificai import libro as libro_mod
from codificai.claude import MODELOS_CLAUDE
from codificai.codificar import (codificar_tabla, construir_mensajes, estimar_tiempo,
                                 formatear_duracion, frecuencias, retomar)
from codificai.datos import a_csv, a_excel, leer_tabla
from codificai.emergente import muestra_sugerida, proponer_libro
from codificai.llm import MODELO_POR_DEFECTO, MODELOS_SUGERIDOS, TIPOS, Cliente, ErrorLLM
from codificai.validar import comparar

AQUI = Path(__file__).parent
EJEMPLO_DATOS = AQUI / "datos" / "encuesta_bienestar.csv"
OPC_EJEMPLO = "Datos de ejemplo (encuesta ficticia de bienestar, 30 casos)"
OPC_SUBIR = "Subir mi archivo (CSV o Excel)"
OPC_CARGADA = "Tabla cargada desde el 🗂️ Historial"
PREGUNTAS_EJEMPLO = {
    "p1_estresor": "¿Qué es lo que más te ha estresado este semestre?",
    "p2_afrontamiento": "¿Qué haces cuando te sientes sobrepasado/a?",
}

st.set_page_config(page_title="codificai · respuestas abiertas con modelos de lenguaje", page_icon="🧩",
                   layout="wide")

ss = st.session_state
ss.setdefault("df", None)
ss.setdefault("nombre_datos", "")
ss.setdefault("libro", None)          # DataFrame editable del libro de códigos
ss.setdefault("libro_version", 0)     # para refrescar el editor cuando cambia el libro
ss.setdefault("resultado", None)
ss.setdefault("prefijo_usado", None)
ss.setdefault("libro_usado", None)
ss.setdefault("registro", None)            # registro reproducible de la última codificación
ss.setdefault("registro_propuesta", None)  # registro de la última propuesta inductiva
ss.setdefault("libro_propuesto", None)
ss.setdefault("validacion", None)
ss.setdefault("tabla_cargada", None)


def poner_libro(tabla: pd.DataFrame):
    # el editor parte siempre de `libro_base`; lo editado queda en `libro`
    ss.libro_base = tabla.reset_index(drop=True)
    ss.libro = ss.libro_base
    ss.libro_version += 1


def cargar_tabla(df: pd.DataFrame, nombre: str):
    """Usar como datos una tabla que no viene de un archivo subido (callback de botones)."""
    ss.tabla_cargada = df.reset_index(drop=True)
    ss.df = ss.tabla_cargada
    ss.nombre_datos = nombre
    ss.origen = OPC_CARGADA
    ss.resultado = None



def libro_actual():
    if ss.libro is None or ss.libro.empty:
        return None
    return libro_mod.desde_tabla(ss.libro)


def codigo_cliente() -> str:
    """La línea de Python que crea el mismo cliente que la barra lateral."""
    args = [f'"{cliente.modelo}"']
    if cliente.tipo != "ollama":
        args.append(f'tipo="{cliente.tipo}"')
    if cliente.tipo == "openai":
        args.append(f'url="{cliente.url}"')
    if cliente.tipo in ("ollama", "openai"):
        args += [f"temperatura={cliente.temperatura}", f"semilla={cliente.semilla}",
                 f"contexto={cliente.contexto}"]
    return f"modelo = cai.Cliente({', '.join(args)})"


def codigo_datos() -> str:
    nombre = ss.nombre_datos or "mis_datos.csv"
    ruta = "datos/encuesta_bienestar.csv" if nombre == EJEMPLO_DATOS.name else nombre
    return f'datos = cai.leer_tabla("{ruta}")'


def ver_codigo(codigo: str, explicacion: str) -> None:
    """Desplegable con el código de Python equivalente a lo que hace el botón."""
    with st.expander("🐍 Así se hace en Python"):
        st.caption(explicacion)
        st.code("import codificai as cai\n\n" + codigo.strip(), language="python")


def adivinar_columna_texto(df: pd.DataFrame) -> str | None:
    """La columna de texto con respuestas más largas (probablemente la pregunta abierta)."""
    mejor, largo = None, 0
    for c in df.columns:
        if pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c]):
            continue
        l = df[c].dropna().astype(str).str.len().mean()
        if pd.notna(l) and l > largo:
            mejor, largo = c, l
    return mejor


# ============================================================== barra lateral
with st.sidebar:
    # ---------------------------------------------------------------- proyecto
    st.header("📁 Proyecto")
    existentes = bitacora.proyectos() or [bitacora.PROYECTO_POR_DEFECTO]
    ss.setdefault("proyecto", existentes[0])
    if ss.proyecto not in existentes:
        existentes.append(ss.proyecto)
    elegido = st.selectbox("Proyecto", existentes + ["➕ Nuevo proyecto…"],
                           index=existentes.index(ss.proyecto), label_visibility="collapsed")
    if elegido == "➕ Nuevo proyecto…":
        nombre_nuevo = st.text_input("Nombre del proyecto nuevo", placeholder="ej. tesis_estres")
        if st.button("Crear") and nombre_nuevo.strip():
            ss.proyecto = bitacora.nombre_proyecto(nombre_nuevo)
            bitacora.carpeta_proyecto(ss.proyecto).mkdir(parents=True, exist_ok=True)
            st.rerun()
    else:
        ss.proyecto = elegido
    st.caption(f"Todo lo que hagas queda registrado en `reg/{ss.proyecto}/` (ver 🗂️ Historial).")

    # ------------------------------------------------------------------ modelo
    st.header("🧠 Modelo de lenguaje")
    tipo = st.selectbox("Proveedor", list(TIPOS), format_func=lambda t: TIPOS[t],
                        help="Ollama corre en tu computador. Los demás pueden enviar los datos "
                             "a internet: úsalos solo si tu protocolo ético lo permite.")
    nube = tipo in ("claude-code", "anthropic")
    clave = ""
    with st.expander("Opciones avanzadas"):
        if tipo in ("ollama", "openai"):
            url_def = Cliente().url if tipo == "ollama" else "http://localhost:1234/v1"
            url = st.text_input("Dirección", url_def,
                                help="LM Studio: http://localhost:1234/v1 · OpenAI: "
                                     "https://api.openai.com/v1")
        else:
            url = ""
        if tipo == "anthropic" or (tipo == "openai" and "localhost" not in url):
            clave = st.text_input("Clave de API", type="password",
                                  help="No se guarda en ningún registro. También puedes definir "
                                       "ANTHROPIC_API_KEY u OPENAI_API_KEY antes de abrir codificai.")
        if nube:
            st.caption("Los modelos de Claude no permiten fijar temperatura ni semilla.")
            temperatura, semilla, contexto = 0.0, 42, 8192
        else:
            temperatura = st.slider("Temperatura", 0.0, 1.0, 0.0, 0.1,
                                    help="0 = siempre la misma respuesta (recomendado para codificar).")
            semilla = st.number_input("Semilla", 0, 2**31 - 1, 42, step=1,
                                      help="Fija el azar del modelo: misma semilla + mismo modelo + "
                                           "misma temperatura = mismo resultado.")
            contexto = st.select_slider("Memoria de trabajo (tokens)", [2048, 4096, 8192, 16384],
                                        value=8192, help="Más memoria permite textos más largos "
                                                         "(y muestras más grandes), pero usa más RAM.")

    cliente = Cliente(tipo=tipo, url=url.rstrip("/") or Cliente().url, temperatura=temperatura,
                      contexto=contexto, semilla=int(semilla), clave_api=clave)
    if tipo == "openai" and not clave:
        import os
        cliente.clave_api = os.environ.get("OPENAI_API_KEY", "")
    activo = cliente.activo()
    instalados = cliente.modelos_instalados() if activo else []
    ram_total = diagnostico.ram_gb()[0]

    if not activo:
        modelo = MODELO_POR_DEFECTO
        if tipo == "ollama":
            st.error("No encuentro Ollama.")
            instalado = diagnostico.ollama_instalado()
            st.markdown(
                (f"Ollama está instalado pero **apagado**. {diagnostico.ABRIR_OLLAMA[diagnostico.SISTEMA]}"
                 if instalado else
                 "**Falta instalar Ollama** (el programa que corre los modelos):\n\n"
                 f"{diagnostico.INSTALAR_OLLAMA[diagnostico.SISTEMA]}") +
                "\n\nLuego presiona **Reintentar**. Detalles en ❓ Ayuda → Diagnóstico.")
        elif tipo == "claude-code":
            st.error("No encuentro Claude Code (`claude`). Instálalo desde "
                     "https://claude.com/claude-code e inicia sesión una vez.")
        elif tipo == "anthropic":
            st.warning("Escribe la clave de API en *Opciones avanzadas*.")
        else:
            st.error(f"No hay un servidor respondiendo en {cliente.url}.")
        st.button("🔄 Reintentar")
    elif tipo == "ollama":
        opciones = list(dict.fromkeys(list(MODELOS_SUGERIDOS) + instalados))
        recomendado = diagnostico.modelo_recomendado(ram_total)
        defecto = MODELO_POR_DEFECTO if diagnostico.evaluar_modelo(
            MODELO_POR_DEFECTO, ram_total)[0] != "falta" else recomendado
        modelo = st.selectbox(
            "Modelo", opciones, index=opciones.index(defecto),
            format_func=lambda m: ("✓ " if (m if ":" in m else m + ":latest") in instalados
                                   else "⬇ ") + m)
        if modelo in MODELOS_SUGERIDOS:
            st.caption(MODELOS_SUGERIDOS[modelo])
        viable, msg = diagnostico.evaluar_modelo(modelo, ram_total)
        if viable == "falta":
            st.error(msg)
        elif viable == "aviso":
            st.warning(msg)
        cliente.modelo = modelo
        if not cliente.modelo_disponible():
            st.warning(f"**{modelo}** aún no está descargado.")
            if st.button(f"⬇ Descargar {modelo}", type="primary"):
                barra = st.progress(0.0, "Conectando…")
                try:
                    cliente.descargar_modelo(
                        lambda estado, frac: barra.progress(min(frac or 0.0, 1.0), estado))
                    st.success("¡Listo!")
                    time.sleep(1)
                    st.rerun()
                except ErrorLLM as e:
                    st.error(str(e))
        else:
            st.success(f"Listo: {modelo}", icon="✅")
    else:
        modelo = st.selectbox("Modelo", instalados or ["(ninguno)"],
                              format_func=lambda m: f"{m} — {MODELOS_CLAUDE[m]}" if m in MODELOS_CLAUDE else m)
        cliente.modelo = modelo
        st.success("Conectado", icon="✅")

    # permiso explícito antes de mandar datos fuera del computador
    if not cliente.es_local:
        st.error("⚠️ **Con este proveedor el texto de las respuestas sale de tu computador** "
                 f"({'Anthropic' if nube else cliente.url}).")
        acepto = st.checkbox("Entiendo, y mis datos/consentimiento lo permiten (o son datos de prueba)")
    else:
        acepto = True
    listo = activo and acepto  # ¿se puede ejecutar algo?

    st.divider()
    if cliente.es_local:
        st.caption("🔒 Todo se procesa en este computador. Ningún dato se envía a internet.")
        st.caption(f"🔁 Reproducible: temperatura {temperatura}, semilla {int(semilla)}.")
    else:
        st.caption("🔁 Cada solicitud queda registrada, incluido el proveedor externo usado.")

# ==================================================================== cabecera
st.title("🧩 codificai")
st.markdown("Codifica **respuestas abiertas** con un modelo de lenguaje que corre **en tu "
            "propio computador**. Subes una tabla, defines (o descubres) las categorías y "
            "recibes la misma tabla con **variables nuevas** que indican a qué categorías "
            "pertenece cada respuesta.")

t_datos, t_libro, t_codificar, t_validar, t_replicar, t_historial, t_ayuda = st.tabs(
    ["① Datos", "② Libro de códigos", "③ Codificar", "④ Validar", "🔁 Replicar", "🗂️ Historial",
     "❓ Ayuda"])

# ===================================================================== DATOS
with t_datos:
    st.subheader("① Tus datos")
    opciones = [OPC_EJEMPLO, OPC_SUBIR] + ([OPC_CARGADA] if ss.tabla_cargada is not None else [])
    if ss.get("origen") not in opciones:
        ss.origen = OPC_EJEMPLO
    origen = st.radio("¿Qué datos quieres usar?", opciones, horizontal=True, key="origen")
    if origen == OPC_EJEMPLO:
        if ss.nombre_datos != EJEMPLO_DATOS.name:
            ss.df = leer_tabla(EJEMPLO_DATOS)
            ss.nombre_datos = EJEMPLO_DATOS.name
            ss.resultado = None
    elif origen == OPC_SUBIR:
        subido = st.file_uploader("Arrastra aquí tu archivo", type=["csv", "tsv", "txt", "xlsx", "xls"],
                                  help="Una fila por persona (o caso), una columna por variable. "
                                       "Los CSV de Excel con ';' también funcionan. ¿Tienes "
                                       "audios? Transcríbelos primero con cachai (repo hermano).")
        if subido is None:
            ss.df, ss.nombre_datos = None, ""
        elif ss.nombre_datos != subido.name:
            try:
                ss.df = leer_tabla(subido, subido.name)
                ss.nombre_datos = subido.name
                ss.resultado = None
            except Exception as e:  # noqa: BLE001
                st.error(f"No pude leer el archivo: {e}")
    else:
        ss.df = ss.tabla_cargada
        st.caption(f"Tabla «{ss.nombre_datos}», cargada desde el 🗂️ Historial.")

    df = ss.df
    if df is not None:
        st.caption(f"**{ss.nombre_datos}** · {len(df)} filas · {len(df.columns)} columnas")
        st.dataframe(df, use_container_width=True, height=300)
        columnas = list(df.columns)
        sugerida = adivinar_columna_texto(df)
        c1, c2 = st.columns(2)
        with c1:
            ss.columna = st.selectbox("Columna con las respuestas abiertas", columnas,
                                      index=columnas.index(sugerida) if sugerida in columnas else 0)
        with c2:
            ss.pregunta = st.text_input(
                "Texto de la pregunta (ayuda al modelo a entender el contexto)",
                PREGUNTAS_EJEMPLO.get(ss.columna, ""), key=f"preg_{ss.columna}")
        ver_codigo(f"""
{codigo_datos()}      # CSV (con , o ;) o Excel: se detecta solo
print(datos.shape)                 # filas, columnas
print(datos["{ss.columna}"].head())   # primeras respuestas
""", "leer_tabla entiende los CSV que guarda Excel en español (punto y coma, tildes) y los .xlsx.")
        vacias = df[ss.columna].isna().sum()
        no_vacias = df[ss.columna].dropna().astype(str)
        if no_vacias.empty:
            st.error("Esa columna está vacía. Elige la columna que tiene las respuestas abiertas.")
        else:
            st.info(f"Ejemplo de respuesta: «{no_vacias.iloc[0]}»"
                    + (f"  ·  {vacias} respuestas vacías" if vacias else ""))

# ====================================================================== LIBRO
with t_libro:
    st.subheader("② Libro de códigos")
    if df is None:
        st.warning("Primero elige tus datos en la pestaña ①.")
    else:
        modo = st.radio("¿De dónde salen las categorías?",
                        ["📘 Ya tengo un libro de códigos (deductivo)",
                         "🌱 Que emerjan de los datos (inductivo)"], horizontal=True)

        if modo.startswith("📘"):
            c1, c2, c3 = st.columns(3)
            with c1:
                incluidos = sorted((AQUI / "libros").glob("*.csv"))
                elegido = st.selectbox("Libros incluidos", incluidos, format_func=lambda x: x.stem,
                                       label_visibility="collapsed")
                if st.button("Cargar libro incluido"):
                    poner_libro(leer_tabla(elegido))
                    ss.libro_propuesto = None
            with c2:
                subido = st.file_uploader("…o sube tu libro (CSV/Excel)", type=["csv", "xlsx"],
                                          key="sube_libro", label_visibility="collapsed")
                if subido is not None and ss.get("libro_subido") != subido.name:
                    try:
                        poner_libro(libro_mod.a_tabla(libro_mod.desde_tabla(leer_tabla(subido, subido.name))))
                        ss.libro_subido = subido.name
                        ss.libro_propuesto = None
                    except Exception as e:  # noqa: BLE001
                        st.error(str(e))
            with c3:
                if st.button("Empezar uno en blanco"):
                    poner_libro(pd.DataFrame([{"codigo": "", "nombre": "", "descripcion": "",
                                               "ejemplos": ""}]))
                    ss.libro_propuesto = None
            st.caption("El libro necesita las columnas **codigo**, **nombre**, **descripcion** "
                       "y (opcional) **ejemplos**. Puedes prepararlo en Excel.")
            ver_codigo("""
libro = cai.leer_libro("libros/estresores.csv")   # columnas: codigo, nombre, descripcion, ejemplos
for c in libro:
    print(c.codigo, "-", c.nombre)
""", "Un libro de códigos es solo una tabla. Mientras más clara la descripción (qué entra y qué no), "
     "mejor codifica el modelo.")
        else:
            st.markdown("El modelo lee las respuestas y **propone** categorías. Es un *borrador*: "
                        "tú decides cuáles quedan, cómo se llaman y qué incluyen.")
            st.caption("💡 Consejo: para proponer categorías conviene un modelo más capaz (ej. "
                       "`qwen3:4b`, en la barra lateral). Es una sola consulta, así que tarda poco más; "
                       "luego puedes volver al modelo rápido para codificar.")
            c1, c2 = st.columns([1, 2])
            with c1:
                rango = st.slider("¿Cuántas categorías?", 2, 15, (4, 8))
            with c2:
                indic = st.text_input("Indicaciones (opcional)",
                                      placeholder="Ej.: distingue estrategias activas de evitativas")
            textos = df[ss.columna].tolist()
            n_resp = int(df[ss.columna].notna().sum())
            sugerida = muestra_sugerida(textos, cliente)
            if n_resp > 10:
                muestra = st.slider(
                    f"¿Cuántas respuestas lee el modelo? (hay {n_resp})", 10, n_resp,
                    min(sugerida, n_resp), step=1,
                    help="En tablas grandes no conviene que el modelo lea todo: se toma una "
                         "muestra aleatoria (reproducible con la semilla). El valor inicial es lo "
                         "que cabe cómodo en la memoria de trabajo del modelo.")
                if muestra > sugerida:
                    st.warning(f"Más de {sugerida} respuestas puede no caber en la memoria de "
                               f"{cliente.modelo} (contexto {cliente.contexto} tokens) o confundirlo. "
                               "Sube la *memoria de trabajo* en Opciones avanzadas o usa una muestra menor.")
                elif muestra < n_resp:
                    st.caption(f"Leerá una muestra aleatoria de {muestra} (semilla {cliente.semilla}); "
                               "las filas elegidas quedan en el registro.")
            else:
                muestra = n_resp
            ver_codigo(f"""
{codigo_datos()}
{codigo_cliente()}
propuesta = cai.proponer_libro(datos["{ss.columna}"], modelo, pregunta={ss.pregunta!r},
                               n_min={rango[0]}, n_max={rango[1]}, muestra={muestra},
                               semilla={cliente.semilla}, proyecto="{ss.proyecto}")
borrador = cai.libro_a_tabla(propuesta)
borrador.to_csv("borrador.csv", index=False)   # edítalo en Excel y luego: cai.leer_libro("borrador.csv")
""", "El modelo lee una muestra aleatoria de respuestas (reproducible con la semilla) y devuelve "
     "categorías con nombre, descripción y ejemplos. Es un borrador para revisar.")
            if st.button("🌱 Proponer categorías", type="primary", disabled=not listo):
                with st.spinner(f"{cliente.modelo} está leyendo las respuestas… (puede tardar 1-3 minutos)"):
                    try:
                        t0 = time.time()
                        prop = proponer_libro(textos, cliente, ss.pregunta, rango[0], rango[1], indic,
                                              muestra=muestra, semilla=cliente.semilla,
                                              proyecto=ss.proyecto, nombre_datos=ss.nombre_datos,
                                              columna=ss.columna, df=df)
                        poner_libro(libro_mod.a_tabla(prop))
                        ss.libro_propuesto = prop
                        ss.registro_propuesta = prop.registro
                        st.success(f"{len(prop)} categorías propuestas en {time.time() - t0:.0f} s. "
                                   "Revísalas abajo. (Registrado en el 🗂️ Historial.)")
                    except (ErrorLLM, ValueError) as e:
                        st.error(str(e))

        if ss.libro is not None:
            st.markdown("**Edita el libro aquí** (doble clic en una celda; agrega filas abajo; "
                        "para borrar, selecciona la fila y presiona Supr):")
            editado = st.data_editor(
                ss.libro_base, num_rows="dynamic", use_container_width=True,
                key=f"editor_{ss.libro_version}",
                column_config={
                    "codigo": st.column_config.TextColumn("codigo", help="Corto, sin espacios. "
                                                          "Será parte del nombre de la variable."),
                    "descripcion": st.column_config.TextColumn("descripcion", width="large"),
                    "ejemplos": st.column_config.TextColumn("ejemplos", width="medium"),
                })
            ss.libro = editado
            try:
                lb = libro_actual()
                st.success(f"Libro con {len(lb)} códigos: " + ", ".join(c.codigo for c in lb))
                st.download_button("💾 Descargar libro (CSV)",
                                   a_csv(libro_mod.a_tabla(lb)), "libro_de_codigos.csv", "text/csv")
                if ss.libro_propuesto is not None and ss.registro_propuesta:
                    st.download_button("📦 Registro de la propuesta (.zip)",
                                       registro.paquete_zip(ss.registro_propuesta,
                                                            libro=ss.libro_propuesto),
                                       "propuesta_reproducible.zip", "application/zip",
                                       help="La propuesta original del modelo, con modelo, "
                                            "semilla y prompt, para documentar el proceso.")
            except ValueError as e:
                st.warning(str(e))

# ================================================================= CODIFICAR
with t_codificar:
    st.subheader("③ Codificar")
    lb = None
    try:
        lb = libro_actual()
    except ValueError as e:
        st.warning(f"Revisa el libro de códigos: {e}")
    if df is None or lb is None:
        st.warning("Necesitas datos (①) y un libro de códigos (②).")
    else:
        c1, c2, c3 = st.columns(3)
        with c1:
            multiple = st.radio("Códigos por respuesta", ["Varios (multi-código)", "Uno solo"],
                                help="'Varios' crea una variable 0/1 por código. 'Uno solo' "
                                     "obliga a elegir la categoría principal.")
            multiple = multiple.startswith("Varios")
        with c2:
            prefijo = st.text_input("Prefijo de las variables nuevas", f"{ss.columna}_llm",
                                    help="Las variables quedarán como PREFIJO_CODIGO")
        with c3:
            indic = st.text_area("Indicaciones extra (opcional)", height=68,
                                 placeholder="Ej.: si menciona la tesis, cuenta como ACAD")
        st.caption("Variables que se agregarán: "
                   + ", ".join(f"`{prefijo}_{c.codigo}`" for c in lb)
                   + f", `{prefijo}_codigos`, `{prefijo}_justificacion`")

        with st.expander("👀 Ver exactamente qué le enviamos al modelo (el *prompt*)"):
            no_vacias = df[ss.columna].dropna().astype(str)
            ejemplo = no_vacias.iloc[0] if len(no_vacias) else "(respuesta de ejemplo)"
            for m in construir_mensajes(ejemplo, lb, ss.pregunta, multiple, indic):
                st.markdown(f"**{m['role']}**")
                st.code(m["content"], language=None, wrap_lines=True)

        b1, b2, b3 = st.columns(3)
        probar = b1.button("🧪 Probar con 3 respuestas", disabled=not listo,
                           help="Para revisar rápido si el libro y las indicaciones funcionan.")
        estimar = b2.button("⏱️ Estimar tiempo", disabled=not listo,
                            help="Codifica unas pocas respuestas y calcula cuánto tardaría la "
                                 "tabla completa con la configuración actual.")
        todo = b3.button(f"▶️ Codificar las {len(df)} respuestas", type="primary",
                         disabled=not listo)
        q = repr(ss.pregunta)
        ver_codigo(f"""
{codigo_datos()}
libro = cai.leer_libro("libro_de_codigos.csv")   # el libro de la pestaña ② (botón 💾 para bajarlo)
{codigo_cliente()}

# probar con 3 respuestas / estimar cuánto tardará todo
print(cai.estimar_tiempo(datos, "{ss.columna}", libro, modelo, pregunta={q}, n=3))

# codificar todo: agrega una columna 0/1 por código, la lista de códigos y la justificación
codificado = cai.codificar_tabla(datos, "{ss.columna}", libro, modelo, pregunta={q},
                                 prefijo="{prefijo}", multiple={multiple},
                                 proyecto="{ss.proyecto}")
codificado.to_csv("codificado.csv", index=False)
print(codificado.attrs["archivo_meta"])   # el registro en reg/{ss.proyecto}/
""", "Lee la tabla y el libro, prepara el modelo con los mismos parámetros de la barra lateral "
     "y codifica fila por fila. Igual que aquí, todo queda registrado en reg/.")

        if estimar:
            with st.status("⏱️ Estimando tiempo…", expanded=True) as estado:
                barra_e = st.progress(0.0)
                lineas = []

                def avisar(msg, frac):
                    lineas.append(msg)
                    st.write(msg)
                    barra_e.progress(min(frac, 1.0))
                try:
                    est = estimar_tiempo(df, ss.columna, lb, cliente, ss.pregunta, prefijo, multiple,
                                         indic, n=3, avisar=avisar, proyecto=ss.proyecto,
                                         nombre_datos=ss.nombre_datos)
                    texto = (f"**≈ {formatear_duracion(est['total_estimado_seg'])}** para "
                             f"{est['respuestas_totales']} respuestas con {cliente.modelo} "
                             f"({est['seg_por_respuesta']} s por respuesta"
                             + (f" + {est['carga_modelo_seg']} s de carga del modelo" if est["local"] else "")
                             + ")")
                    if "costo_estimado_usd" in est:
                        texto += f" · costo aproximado **USD {est['costo_estimado_usd']}**"
                    estado.update(label="⏱️ Estimación lista", state="complete", expanded=True)
                    st.success(texto)
                    st.caption("Es aproximado: depende del largo de las respuestas y de qué más esté "
                               "usando el computador. Quedó registrado en el 🗂️ Historial.")
                except (ErrorLLM, ValueError) as e:
                    estado.update(label="No se pudo estimar", state="error")
                    st.error(str(e))

        if probar:
            muestra = df[df[ss.columna].notna()].sample(min(3, len(df)), random_state=int(time.time()))
            with st.spinner("Probando con 3 respuestas al azar…"):
                t0 = time.time()
                prueba = codificar_tabla(muestra, ss.columna, lb, cliente, ss.pregunta, prefijo,
                                         multiple, indic, proyecto=ss.proyecto,
                                         nombre_datos=ss.nombre_datos, tipo_solicitud="prueba")
            for _, fila in prueba.iterrows():
                if fila.get(f"{prefijo}_error"):
                    st.error(fila[f"{prefijo}_error"])
                    continue
                cods = fila[f"{prefijo}_codigos"]
                st.markdown(f"> {fila[ss.columna]}\n\n**→ {cods if isinstance(cods, str) and cods else '(ninguno)'}**"
                            f" · _{fila.get(f'{prefijo}_justificacion', '')}_")
            st.caption(f"{time.time() - t0:.0f} s · registrado como *prueba* en el 🗂️ Historial.")

        if todo:
            barra = st.progress(0.0, "Comenzando…")
            t0 = time.time()

            def avance(i, n, texto):
                resto = (time.time() - t0) / i * (n - i)
                barra.progress(i / n, f"{i}/{n} · quedan ~{resto:.0f} s · «{texto[:50]}»")

            extra = {}
            if ss.libro_propuesto is not None and ss.registro_propuesta:
                # documentar que el libro nació de una propuesta del modelo (y si el equipo lo editó)
                extra["origen_libro"] = {
                    "tipo": "propuesta_del_modelo",
                    "editado_por_el_equipo": [vars(c) for c in ss.libro_propuesto] != [vars(c) for c in lb],
                    "registro_propuesta": ss.registro_propuesta}
            try:
                ss.resultado = codificar_tabla(df, ss.columna, lb, cliente, ss.pregunta,
                                               prefijo, multiple, indic, progreso=avance,
                                               proyecto=ss.proyecto, nombre_datos=ss.nombre_datos,
                                               meta_extra=extra)
                ss.prefijo_usado, ss.libro_usado = prefijo, lb
                ss.registro = ss.resultado.attrs.get("registro")
                ss.validacion = None
                barra.progress(1.0, f"¡Listo! {len(df)} respuestas en {time.time() - t0:.0f} s")
                st.caption("Registrado en `" + Path(ss.resultado.attrs.get("archivo_meta", "")).name
                           + "` (+ su `_resultado.csv`). Si se hubiera cortado, se retoma desde 🗂️ Historial.")
            except ErrorLLM as e:
                st.error(str(e))

        res = ss.resultado
        if res is not None and ss.prefijo_usado:
            p, lbu = ss.prefijo_usado, ss.libro_usado
            if f"{p}_error" in res:
                st.warning(f"{(res[f'{p}_error'] != '').sum()} respuestas fallaron; quedaron vacías.")
            st.markdown("#### Resultados")
            frec = frecuencias(res, lbu, p)
            c1, c2 = st.columns([1, 1])
            with c1:
                st.dataframe(frec, hide_index=True, use_container_width=True)
            with c2:
                st.bar_chart(frec.set_index("codigo")["n"], horizontal=True)
            cols_ver = [c for c in ["id", ss.columna, f"{p}_codigos", f"{p}_justificacion"]
                        if c in res.columns]
            st.dataframe(res[cols_ver], hide_index=True, use_container_width=True)

            base = Path(ss.nombre_datos).stem or "datos"
            st.markdown("#### Descargar")
            if ss.registro:
                reg = dict(ss.registro)
                if ss.validacion:
                    reg["validacion"] = ss.validacion
                st.download_button(
                    "📦 Paquete reproducible (.zip): datos codificados + libro + registro + "
                    "párrafo para Método", registro.paquete_zip(reg, {"datos_codificados.csv": res},
                                                                 lbu),
                    f"{base}_codificai.zip", "application/zip", type="primary",
                    help="Contiene registro.json con modelo (y su huella exacta), semilla, "
                         "temperatura, prompt y libro: todo lo necesario para replicar.")
                with st.expander("📝 Párrafo para la sección de Método"):
                    st.write(registro.parrafo_metodo(reg))
            d1, d2, d3 = st.columns(3)
            d1.download_button("💾 CSV (para R, jamovi, SPSS…)", a_csv(res),
                               f"{base}_codificada.csv", "text/csv")
            d2.download_button("💾 CSV para Excel en español (;)", a_csv(res, para_excel=True),
                               f"{base}_codificada_excel.csv", "text/csv")
            d3.download_button("💾 Excel (.xlsx)", a_excel(res), f"{base}_codificada.xlsx")

            numericas = [c for c in res.columns if pd.api.types.is_numeric_dtype(res[c])
                         and not c.startswith(p) and c != "id"]
            if numericas:
                with st.expander("📊 Exploración rápida: ¿difiere una variable según el código?"):
                    var = st.selectbox("Variable numérica", numericas)
                    filas = []
                    for c in lbu:
                        col = pd.to_numeric(res[f"{p}_{c.codigo}"], errors="coerce")
                        con, sin = res.loc[col == 1, var], res.loc[col == 0, var]
                        filas.append({"codigo": c.codigo, "n con código": len(con),
                                      f"media {var} (con)": round(con.mean(), 2) if len(con) else None,
                                      f"media {var} (sin)": round(sin.mean(), 2) if len(sin) else None})
                    st.dataframe(pd.DataFrame(filas), hide_index=True)
                    st.caption("Solo descriptivo. Para inferencia, lleva el CSV a tu programa "
                               "estadístico de siempre.")

# =================================================================== VALIDAR
with t_validar:
    st.subheader("④ ¿Qué tan bien codificó? Comparación con codificación humana")
    st.markdown(
        "El modelo es **un/a codificador/a más**, no la verdad. Lo recomendable es codificar a "
        "mano una parte de las respuestas (por ejemplo 20-30%), escribir los códigos en una "
        "columna separados por `;` (ej. `ACAD;ECON`) y comparar con el **kappa de Cohen**, "
        "igual que se haría entre dos personas.")
    res = ss.resultado
    if res is None:
        st.warning("Primero codifica en la pestaña ③.")
    else:
        cols = list(res.columns)
        c1, c2 = st.columns(2)
        sug_h = next((c for c in cols if "human" in c.lower()), cols[0])
        sug_m = f"{ss.prefijo_usado}_codigos"
        with c1:
            col_h = st.selectbox("Columna con la codificación humana", cols, index=cols.index(sug_h))
        with c2:
            col_m = st.selectbox("Columna con la codificación del modelo", cols,
                                 index=cols.index(sug_m) if sug_m in cols else 0)
        solo_codificadas = st.checkbox("Usar solo las filas que la persona codificó "
                                       "(ignorar celdas vacías en la columna humana)", value=False,
                                       help="Márcalo si codificaste a mano solo una parte. "
                                            "Si lo dejas sin marcar, una celda vacía significa "
                                            "'ningún código'.")
        sub = res[res[col_h].notna()] if solo_codificadas else res
        tabla, desac, resumen = comparar(sub, col_h, col_m,
                                         [c.codigo for c in ss.libro_usado], col_texto=ss.columna)
        ss.validacion = {**resumen, "columna_humana": col_h, "columna_modelo": col_m,
                         "solo_filas_codificadas": solo_codificadas,
                         "por_codigo": tabla.to_dict("records")}
        m1, m2, m3 = st.columns(3)
        m1.metric("Respuestas comparadas", resumen["n"])
        m2.metric("Coincidencia exacta", f"{resumen['coincidencia_exacta_%']}%")
        m3.metric("Kappa promedio", resumen["kappa_promedio"], resumen["interpretacion"],
                  delta_color="off")
        st.dataframe(tabla, hide_index=True, use_container_width=True)
        st.caption("**kappa**: acuerdo corrigiendo el azar (Landis y Koch: >0,60 sustancial, "
                   ">0,80 casi perfecto). **precision**: de lo que marcó el modelo, cuánto marcó "
                   "también la persona. **sensibilidad**: de lo que marcó la persona, cuánto "
                   "encontró el modelo.")
        ver_codigo(f"""
codificado = cai.leer_tabla("codificado.csv")
tabla, desacuerdos, resumen = cai.comparar(
    codificado, "{col_h}", "{col_m}", col_texto="{ss.columna}",
    registrar=True, proyecto="{ss.proyecto}")
print(tabla)         # kappa, precisión y sensibilidad por código
print(resumen)       # coincidencia exacta y kappa promedio
print(desacuerdos)   # las respuestas donde no coinciden: ¡a discutir!
""", "Compara dos columnas con listas de códigos ('ACAD;ECON') como si fueran dos codificadores "
     "humanos (kappa de Cohen).")
        if st.button("📌 Registrar esta validación", type="primary",
                     help="La guarda en el 🗂️ Historial y la agrega al registro de la codificación "
                          "(así aparece en el párrafo para Método)."):
            meta_cod = res.attrs.get("archivo_meta", "")
            comparar(sub, col_h, col_m, [c.codigo for c in ss.libro_usado], col_texto=ss.columna,
                     registrar=True, proyecto=ss.proyecto, origen=Path(meta_cod).name)
            if meta_cod and Path(meta_cod).exists():
                bitacora.Solicitud.abrir(meta_cod).actualizar_meta(validacion=ss.validacion)
            st.success("Validación registrada.")
        if len(desac):
            st.markdown(f"#### {len(desac)} desacuerdos para discutir")
            st.caption("Aquí está lo interesante: ¿se equivocó el modelo, la persona, o el libro "
                       "de códigos es ambiguo? Ajusta las descripciones y vuelve a codificar.")
            st.dataframe(desac, hide_index=True, use_container_width=True)
        if ss.registro:
            reg_v = {**ss.registro, "validacion": ss.validacion}
            st.download_button("📦 Paquete reproducible con esta validación (.zip)",
                               registro.paquete_zip(reg_v, {"datos_codificados.csv": res},
                                                    ss.libro_usado),
                               f"{Path(ss.nombre_datos).stem or 'datos'}_codificai.zip",
                               "application/zip", type="primary", key="zip_validar")
            with st.expander("📝 Párrafo para Método (incluye la validación)"):
                st.write(registro.parrafo_metodo(reg_v))

# ================================================================== REPLICAR
with t_replicar:
    st.subheader("🔁 Replicar una codificación")
    st.markdown(
        "Elige una codificación anterior de este proyecto, o sube el registro de otra persona "
        "(`_meta.json`, `registro.json` o el **📦 .zip**). codificai repite todo con el mismo "
        "modelo, libro, prompt, temperatura y semilla, y mide cuánto coincide.\n\n"
        "Con el mismo modelo (misma huella), la misma versión de Ollama y el mismo computador el "
        "resultado debería ser **idéntico**. En otro hardware pueden aparecer pequeñas diferencias: "
        "por eso se mide en vez de suponer.")
    hist = bitacora.historial(ss.proyecto)
    completas = (hist[(hist["tipo"] == "codificacion") & hist["estado"].str.startswith("completa")]
                 if not hist.empty else hist)
    fuente = st.radio("¿Qué codificación replicar?",
                      ["Una de este proyecto", "Subir un registro (de otra persona o computador)"],
                      horizontal=True)
    reg_o = None
    if fuente.startswith("Una de este proyecto"):
        if completas.empty:
            st.info("Este proyecto todavía no tiene codificaciones completas.")
        else:
            elegida = st.selectbox(
                "Codificación", completas["meta"].tolist(),
                format_func=lambda m: f"{m[:19]} · " + " · ".join(
                    str(x) for x in completas.loc[completas["meta"] == m, ["modelo", "datos"]].iloc[0]))
            reg_o = registro.leer_registro(bitacora.carpeta_proyecto(ss.proyecto) / elegida)
    else:
        archivo_reg = st.file_uploader("Registro", type=["json", "zip"])
        if archivo_reg is not None:
            try:
                reg_o = registro.leer_registro(archivo_reg)
            except Exception as e:  # noqa: BLE001
                st.error(f"No pude leer el registro: {e}")

    if reg_o is not None and reg_o.get("tipo") != "codificacion":
        st.warning(f"Este registro es de tipo '{reg_o.get('tipo')}'; solo se replican codificaciones.")
    elif reg_o is not None:
        mo, pa, do = reg_o["modelo"], reg_o["parametros"], reg_o["datos"]
        st.markdown(
            f"- **Fecha original:** {reg_o.get('fecha')}\n"
            f"- **Modelo:** `{mo['nombre']}` ({mo.get('ubicacion', 'local')})"
            + (f" · huella `{mo['digest'][:12]}`" if mo.get("digest") else "") + "\n"
            f"- **Parámetros:** temperatura {pa.get('temperatura')}, semilla {pa.get('semilla')}, "
            f"contexto {pa.get('contexto_tokens', '—')}\n"
            f"- **Datos:** `{do.get('archivo')}` ({do.get('filas')} filas), columna "
            f"`{do['columna_texto']}`\n"
            f"- **Libro:** {', '.join(c['codigo'] for c in reg_o['libro'])}")
        # datos: la copia guardada en reg/ (si existe en este computador) o los de la pestaña ①
        copia = bitacora.resolver(do["copia"]) if do.get("copia") else None
        datos_rep = None
        if copia is not None and copia.exists():
            datos_rep = leer_tabla(copia)
            st.success("✓ Se usará la copia de los datos originales guardada en el registro.")
        elif df is None:
            st.warning("Carga los datos originales en la pestaña ①.")
        else:
            datos_rep = df
            if registro.huella_tabla(df) == do.get("sha256_tabla"):
                st.success("✓ Los datos de la pestaña ① son idénticos a los originales (misma huella).")
            else:
                st.warning("Los datos de la pestaña ① NO son idénticos a los originales.")
        if mo.get("ubicacion") == "nube" and cliente.es_local:
            st.info(f"El original usó un modelo en la nube ({mo.get('servidor')}). Elige ese "
                    "proveedor en la barra lateral (y acepta el aviso) para replicarlo.")
        ver_codigo(f"""
from codificai import registro
original = registro.leer_registro("reg/{ss.proyecto}/<fecha>_codificacion_meta.json")
datos = cai.leer_tabla("{do.get('archivo') or 'mis_datos.csv'}")
r = registro.replicar_codificacion(original, datos, proyecto="{ss.proyecto}")
print(r["avisos"])         # ¿mismos datos? ¿mismo modelo (digest)?
print(r["identicas_%"])    # % de respuestas con exactamente los mismos códigos
""", "Toma modelo, parámetros, prompt y libro desde el registro, codifica de nuevo y compara.")
        if datos_rep is not None and st.button("🔁 Replicar ahora", type="primary", disabled=not listo):
            barra = st.progress(0.0, "Comenzando…")
            try:
                cli_r = Cliente(tipo=mo.get("servidor", "ollama"), url=cliente.url,
                                clave_api=cliente.clave_api)
                ss.replica = registro.replicar_codificacion(
                    reg_o, datos_rep, cli_r, proyecto=ss.proyecto,
                    progreso=lambda i, n, t: barra.progress(i / n, f"{i}/{n}"))
            except (ErrorLLM, ValueError, KeyError) as e:
                st.error(str(e))
    rr = ss.get("replica")
    if rr:
        for aviso in rr["avisos"]:
            st.warning(aviso)
        m1, m2 = st.columns(2)
        m1.metric("Respuestas con códigos idénticos", f"{rr['identicas_%']}%")
        m2.metric("Kappa original vs. réplica", rr["resumen"]["kappa_promedio"])
        st.dataframe(rr["tabla"], hide_index=True, use_container_width=True)
        if len(rr["desacuerdos"]):
            st.dataframe(rr["desacuerdos"], hide_index=True, use_container_width=True)
        st.caption("La réplica y la comparación quedaron registradas en el 🗂️ Historial.")
        st.download_button("📦 Paquete de la réplica (.zip)",
                           registro.paquete_zip(rr["registro"],
                                                {"datos_codificados.csv": rr["resultado"]}),
                           "replica_codificai.zip", "application/zip")

# ================================================================= HISTORIAL
with t_historial:
    st.subheader(f"🗂️ Historial del proyecto «{ss.proyecto}»")
    st.markdown(
        f"Cada solicitud deja dos archivos en `reg/{ss.proyecto}/`, con la fecha y hora de inicio: "
        "un **`_meta.json`** (qué se pidió y cómo: modelo, parámetros, prompt, libro, datos) y un "
        "**`_resultado`** (lo que se obtuvo). Las tablas de datos usadas se guardan una vez en "
        "`entradas/`. Esto es independiente de las descargas.")
    hist = bitacora.historial(ss.proyecto)
    if hist.empty:
        st.info("Todavía no hay solicitudes en este proyecto.")
    else:
        st.dataframe(hist, hide_index=True, use_container_width=True)
        ver_codigo(f"""
from codificai import bitacora
print(bitacora.historial("{ss.proyecto}"))   # lo mismo que esta tabla

# continuar una codificación que quedó a medias (mismo modelo y configuración):
completo = cai.retomar("reg/{ss.proyecto}/<fecha>_codificacion_meta.json")
""", "La bitácora son archivos comunes (JSON y CSV): se pueden abrir con cualquier programa.")
        elegida = st.selectbox("Ver detalle de", hist["meta"].tolist())
        ruta_meta = bitacora.carpeta_proyecto(ss.proyecto) / elegida
        sol = bitacora.Solicitud.abrir(ruta_meta)
        fila_h = hist[hist["meta"] == elegida].iloc[0]
        c1, c2, c3 = st.columns(3)
        c1.download_button("⬇ meta (.json)", ruta_meta.read_bytes(), ruta_meta.name,
                           "application/json")
        if sol.ruta_resultado.exists():
            c2.download_button("⬇ resultado", sol.ruta_resultado.read_bytes(), sol.ruta_resultado.name)
            if sol.ruta_resultado.suffix == ".csv":
                c3.button("Usar resultado como datos (①)", on_click=cargar_tabla,
                          args=(leer_tabla(sol.ruta_resultado), sol.ruta_resultado.name))
        if fila_h["tipo"] == "codificacion" and fila_h["estado"] in ("interrumpida", "en curso"):
            st.warning(f"Esta codificación quedó a medias ({fila_h['avance']}). Puedes continuarla "
                       "desde donde quedó, con el mismo modelo y configuración.")
            if st.button("▶️ Retomar", type="primary", disabled=not listo):
                barra = st.progress(0.0, "Retomando…")
                try:
                    ss.resultado = retomar(ruta_meta, progreso=lambda i, n, t: barra.progress(
                        i / n, f"{i}/{n} · «{t[:40]}»"), clave_api=cliente.clave_api)
                    reg_r = ss.resultado.attrs.get("registro", {})
                    ss.prefijo_usado = reg_r.get("opciones", {}).get("prefijo")
                    ss.libro_usado = [libro_mod.Codigo(**c) for c in reg_r.get("libro", [])]
                    ss.registro = reg_r
                    st.success("¡Completa! El resultado está en la pestaña ③ y en el historial.")
                except (ErrorLLM, ValueError, FileNotFoundError) as e:
                    st.error(str(e))
        if sol.meta.get("codificai_registro"):
            with st.expander("📝 Párrafo para Método"):
                st.write(registro.parrafo_metodo(sol.meta))
        with st.expander("Ver el meta completo"):
            st.json(sol.meta, expanded=False)

# ===================================================================== AYUDA
with t_ayuda:
    with st.expander("🩺 Diagnóstico de este computador (¿qué falta? ¿qué modo es realista?)",
                     expanded=not activo):
        filas = diagnostico.revisar(cliente.modelo, cliente)
        icono = {"ok": "✅", "aviso": "⚠️", "falta": "❌", "info": "ℹ️"}
        st.dataframe(pd.DataFrame([{"": icono[x["estado"]], "Qué": x["area"], "Detalle": x["detalle"],
                                    "Cómo resolverlo": x["como"]} for x in filas]),
                     hide_index=True, use_container_width=True)
        st.caption("Requisitos por modo de uso: `docs/requisitos.md`. "
                   "Lo mismo desde una terminal: `uv run codificai estado`.")
    st.markdown((AQUI / "docs" / "ayuda.md").read_text(encoding="utf-8"))
