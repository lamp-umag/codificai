"""Interfaz gráfica de codificai.

Se abre en el navegador, pero todo corre en tu computador.
Para iniciarla: doble clic en el lanzador de tu sistema, o `uv run iniciar.py`.
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import streamlit as st

from codificai import audio, registro
from codificai import libro as libro_mod
from codificai.codificar import codificar_respuesta, codificar_tabla, construir_mensajes, frecuencias
from codificai.datos import a_csv, a_excel, leer_tabla
from codificai.emergente import proponer_libro
from codificai.llm import MODELO_POR_DEFECTO, MODELOS_SUGERIDOS, Cliente, ErrorLLM
from codificai.validar import comparar

AQUI = Path(__file__).parent
EJEMPLO_DATOS = AQUI / "datos" / "encuesta_bienestar.csv"
OPC_EJEMPLO = "Datos de ejemplo (encuesta ficticia de bienestar, 30 casos)"
OPC_SUBIR = "Subir mi archivo (CSV o Excel)"
OPC_TRANSC = "Transcripciones de audio"
PREGUNTAS_EJEMPLO = {
    "p1_estresor": "¿Qué es lo que más te ha estresado este semestre?",
    "p2_afrontamiento": "¿Qué haces cuando te sientes sobrepasado/a?",
}

st.set_page_config(page_title="codificai · respuestas abiertas con IA local", page_icon="🧩",
                   layout="wide")

ss = st.session_state
ss.setdefault("df", None)
ss.setdefault("nombre_datos", "")
ss.setdefault("libro", None)          # DataFrame editable del libro de códigos
ss.setdefault("libro_version", 0)     # para refrescar el editor cuando cambia el libro
ss.setdefault("resultado", None)
ss.setdefault("prefijo_usado", None)
ss.setdefault("libro_usado", None)
ss.setdefault("transcripciones", None)
ss.setdefault("registro", None)            # registro reproducible de la última codificación
ss.setdefault("registro_propuesta", None)  # registro de la última propuesta inductiva
ss.setdefault("libro_propuesto", None)
ss.setdefault("validacion", None)
ss.setdefault("registro_audio", None)


def poner_libro(tabla: pd.DataFrame):
    # el editor parte siempre de `libro_base`; lo editado queda en `libro`
    ss.libro_base = tabla.reset_index(drop=True)
    ss.libro = ss.libro_base
    ss.libro_version += 1


def usar_transcripciones():
    ss.df = ss.transcripciones_ed.reset_index(drop=True)
    ss.nombre_datos = "transcripciones.csv"
    ss.origen = OPC_TRANSC
    ss.resultado = None


def libro_actual():
    if ss.libro is None or ss.libro.empty:
        return None
    return libro_mod.desde_tabla(ss.libro)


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
    st.header("🧠 Modelo de lenguaje")
    with st.expander("Opciones avanzadas"):
        tipo = st.radio("Servidor", ["ollama", "openai"], horizontal=True,
                        format_func=lambda x: {"ollama": "Ollama",
                                               "openai": "LM Studio / otro"}[x],
                        help="LM Studio, llama.cpp y otros programas usan el formato de OpenAI.")
        url_def = Cliente().url if tipo == "ollama" else "http://localhost:1234/v1"
        url = st.text_input("Dirección", url_def)
        temperatura = st.slider("Temperatura", 0.0, 1.0, 0.0, 0.1,
                                help="0 = siempre la misma respuesta (recomendado para codificar).")
        semilla = st.number_input("Semilla", 0, 2**31 - 1, 42, step=1,
                                  help="Fija el azar del modelo: misma semilla + mismo modelo + "
                                       "misma temperatura = mismo resultado.")
        contexto = st.select_slider("Memoria de trabajo (tokens)", [2048, 4096, 8192, 16384],
                                    value=8192, help="Más memoria permite textos más largos, "
                                                     "pero usa más RAM.")

    cliente = Cliente(tipo=tipo, url=url.rstrip("/"), temperatura=temperatura, contexto=contexto,
                      semilla=int(semilla))
    activo = cliente.activo()
    instalados = cliente.modelos_instalados() if activo else []

    if not activo:
        st.error("No encuentro el modelo de lenguaje.")
        st.markdown(
            "**¿Instalaste y abriste Ollama?**\n\n"
            "1. Descárgalo de [ollama.com/download](https://ollama.com/download) e instálalo.\n"
            "2. Ábrelo (en Windows y Mac queda un ícono 🦙 junto al reloj).\n"
            "3. Vuelve aquí y presiona **Reintentar**.")
        st.button("🔄 Reintentar")
        modelo = MODELO_POR_DEFECTO
    else:
        if tipo == "ollama":
            opciones = list(dict.fromkeys(list(MODELOS_SUGERIDOS) + instalados))
            modelo = st.selectbox(
                "Modelo", opciones, index=opciones.index(MODELO_POR_DEFECTO),
                format_func=lambda m: ("✓ " if (m if ":" in m else m + ":latest") in instalados
                                       else "⬇ ") + m)
            if modelo in MODELOS_SUGERIDOS:
                st.caption(MODELOS_SUGERIDOS[modelo])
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
            modelo = st.selectbox("Modelo cargado", instalados or ["(ninguno)"])
            cliente.modelo = modelo
            st.success("Conectado", icon="✅")

    st.divider()
    st.caption("🔒 Todo se procesa en este computador. Ningún dato se envía a internet.")
    st.caption(f"🔁 Reproducible: temperatura {temperatura}, semilla {int(semilla)}. Cada "
               "ejecución genera un registro para replicarla.")

# ==================================================================== cabecera
st.title("🧩 codificai")
st.markdown("Codifica **respuestas abiertas** con un modelo de lenguaje que corre **en tu "
            "propio computador**. Subes una tabla, defines (o descubres) las categorías y "
            "recibes la misma tabla con **variables nuevas** que indican a qué categorías "
            "pertenece cada respuesta.")

t_datos, t_libro, t_codificar, t_validar, t_replicar, t_audio, t_ayuda = st.tabs(
    ["① Datos", "② Libro de códigos", "③ Codificar", "④ Validar", "🔁 Replicar",
     "🎙️ Audio (Whisper)", "❓ Ayuda"])

# ===================================================================== DATOS
with t_datos:
    st.subheader("① Tus datos")
    opciones = [OPC_EJEMPLO, OPC_SUBIR] + ([OPC_TRANSC] if ss.transcripciones is not None else [])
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
                                       "Los CSV de Excel con ';' también funcionan.")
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
        st.caption("Transcripciones hechas en la pestaña 🎙️ Audio.")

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
            n_resp = int(df[ss.columna].notna().sum())
            if n_resp > 80:
                st.caption(f"Hay {n_resp} respuestas; el modelo leerá una muestra aleatoria de 80.")
            if st.button("🌱 Proponer categorías", type="primary", disabled=not activo):
                with st.spinner(f"{cliente.modelo} está leyendo las respuestas… (puede tardar 1-3 minutos)"):
                    try:
                        t0 = time.time()
                        textos = df[ss.columna].tolist()
                        prop = proponer_libro(textos, cliente, ss.pregunta, rango[0], rango[1], indic)
                        poner_libro(libro_mod.a_tabla(prop))
                        ss.libro_propuesto = prop
                        ss.registro_propuesta = registro.de_propuesta(
                            textos, prop, cliente, ss.pregunta, rango[0], rango[1], indic,
                            nombre_datos=ss.nombre_datos, columna=ss.columna, df=df,
                            duracion=time.time() - t0)
                        st.success(f"{len(prop)} categorías propuestas en {time.time() - t0:.0f} s. "
                                   "Revísalas abajo.")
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

        b1, b2 = st.columns(2)
        probar = b1.button("🧪 Probar con 3 respuestas", disabled=not activo,
                           help="Para revisar rápido si el libro y las indicaciones funcionan.")
        todo = b2.button(f"▶️ Codificar las {len(df)} respuestas", type="primary",
                         disabled=not activo)

        if probar:
            muestra = df[df[ss.columna].notna()].sample(min(3, len(df)), random_state=int(time.time()))
            for texto in muestra[ss.columna]:
                with st.spinner("Pensando…"):
                    try:
                        t0 = time.time()
                        r = codificar_respuesta(texto, lb, cliente, ss.pregunta, multiple, indic)
                        st.markdown(f"> {texto}\n\n**→ {', '.join(r['codigos']) or '(ninguno)'}**"
                                    f" · _{r['justificacion']}_ · {time.time() - t0:.1f} s")
                    except ErrorLLM as e:
                        st.error(str(e))
                        break

        if todo:
            barra = st.progress(0.0, "Comenzando…")
            t0 = time.time()

            def avance(i, n, texto):
                resto = (time.time() - t0) / i * (n - i)
                barra.progress(i / n, f"{i}/{n} · quedan ~{resto:.0f} s · «{texto[:50]}»")

            try:
                ss.resultado = codificar_tabla(df, ss.columna, lb, cliente, ss.pregunta,
                                               prefijo, multiple, indic, progreso=avance)
                ss.prefijo_usado, ss.libro_usado = prefijo, lb
                reg = registro.de_codificacion(df, ss.resultado, ss.columna, lb, cliente,
                                               ss.pregunta, prefijo, multiple, indic,
                                               ss.nombre_datos, time.time() - t0)
                if ss.libro_propuesto is not None and ss.registro_propuesta:
                    # documentar que el libro nació de una propuesta del modelo (y si se editó)
                    reg["origen_libro"] = {
                        "tipo": "propuesta_del_modelo",
                        "editado_por_el_equipo": [vars(c) for c in ss.libro_propuesto] != reg["libro"],
                        "registro_propuesta": ss.registro_propuesta}
                ss.registro = reg
                ss.validacion = None
                barra.progress(1.0, f"¡Listo! {len(df)} respuestas en {time.time() - t0:.0f} s")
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
        "Sube el `registro.json` (o el **📦 .zip**) de una codificación anterior —tuya o de otra "
        "persona— y usa los **mismos datos** en la pestaña ①. codificai repetirá todo con el "
        "mismo modelo, libro, prompt, temperatura y semilla, y te dirá cuánto coincide.\n\n"
        "Con el mismo modelo (misma huella/digest), la misma versión de Ollama y hardware "
        "similar, el resultado debería ser **idéntico**. En otro computador pueden aparecer "
        "pequeñas diferencias numéricas: por eso se mide.")
    archivo_reg = st.file_uploader("Registro (registro.json o .zip)", type=["json", "zip"])
    if archivo_reg is not None:
        try:
            reg_o = registro.leer_registro(archivo_reg)
        except Exception as e:  # noqa: BLE001
            st.error(f"No pude leer el registro: {e}")
            reg_o = None
        if reg_o and reg_o.get("tipo") != "codificacion":
            st.warning(f"Este registro es de tipo '{reg_o.get('tipo')}'; solo se replican "
                       "codificaciones.")
        elif reg_o:
            mo, pa, do = reg_o["modelo"], reg_o["parametros"], reg_o["datos"]
            st.markdown(
                f"- **Fecha original:** {reg_o['fecha']}\n"
                f"- **Modelo:** `{mo['nombre']}` · huella `{mo.get('digest', '?')[:12]}`\n"
                f"- **Parámetros:** temperatura {pa['temperatura']}, semilla {pa['semilla']}, "
                f"contexto {pa['contexto_tokens']}\n"
                f"- **Datos:** `{do.get('archivo')}` ({do.get('filas')} filas), columna "
                f"`{do['columna_texto']}`\n"
                f"- **Libro:** {', '.join(c['codigo'] for c in reg_o['libro'])}")
            if df is None:
                st.warning("Carga los datos originales en la pestaña ①.")
            else:
                iguales = registro.huella_tabla(df) == do.get("sha256_tabla")
                if iguales:
                    st.success("✓ Los datos cargados son idénticos a los originales (misma huella).")
                else:
                    st.warning("Los datos cargados NO son idénticos a los originales.")
                if st.button("🔁 Replicar ahora", type="primary", disabled=not activo):
                    barra = st.progress(0.0, "Comenzando…")
                    try:
                        cli_r = Cliente(tipo=mo.get("servidor", "ollama"), url=cliente.url)
                        rr = registro.replicar_codificacion(
                            reg_o, df, cli_r,
                            progreso=lambda i, n, t: barra.progress(i / n, f"{i}/{n}"))
                        ss.replica = rr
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
        st.download_button("📦 Paquete de la réplica (.zip)",
                           registro.paquete_zip(rr["registro"],
                                                {"datos_codificados.csv": rr["resultado"]}),
                           "replica_codificai.zip", "application/zip")

# ===================================================================== AUDIO
with t_audio:
    st.subheader("🎙️ De audio a texto con Whisper (también local)")
    if not audio.disponible():
        st.error("Whisper no está instalado. Ejecuta `uv sync` en la carpeta del proyecto.")
    else:
        st.markdown(
            "Graba o sube audios (entrevistas, respuestas de voz, notas de campo). Whisper los "
            "transcribe y luego puedes codificarlos como cualquier respuesta abierta. "
            "La primera vez que uses un modelo se descargará (una sola vez).")
        c1, c2 = st.columns(2)
        with c1:
            mw = st.selectbox("Modelo de Whisper", list(audio.MODELOS_WHISPER),
                              index=list(audio.MODELOS_WHISPER).index(audio.MODELO_WHISPER_POR_DEFECTO),
                              format_func=lambda m: f"{m} — {audio.MODELOS_WHISPER[m]}")
            por_segmento = st.radio("Una fila por…", ["audio", "segmento (frase)"],
                                    horizontal=True,
                                    help="Para entrevistas largas, 'segmento' permite codificar "
                                         "cada fragmento por separado.").startswith("segmento")
        with c2:
            usar_prompt = st.checkbox("🇨🇱 Ayudar con vocabulario chileno", value=True,
                                      help="Se le da a Whisper un texto previo con modismos; "
                                           "así los reconoce mejor. Edítalo según tu tema.")
            prompt = st.text_area("Vocabulario / contexto", audio.PROMPT_CHILENO, height=90,
                                  disabled=not usar_prompt)

        grabado = st.audio_input("Graba una respuesta con tu micrófono")
        subidos = st.file_uploader("…o sube archivos de audio", accept_multiple_files=True,
                                   type=[e.strip(".") for e in audio.EXTENSIONES_AUDIO])
        entradas = ([("grabacion.wav", grabado)] if grabado else []) + \
                   [(f.name, f) for f in (subidos or [])]

        b1, b2 = st.columns(2)
        transcribir_btn = b1.button(f"📝 Transcribir {len(entradas)} audio(s)", type="primary",
                                    disabled=not entradas)
        with b2.popover("🔬 Comparar modelos de Whisper (modo *cachai*)", disabled=not entradas):
            st.markdown("Transcribe **el primer audio** con varios modelos y los pone lado a "
                        "lado: ¿cuál entiende mejor el castellano chileno? ¿cuánto más lento es?")
            comparar_mods = st.multiselect("Modelos", list(audio.MODELOS_WHISPER),
                                           ["tiny", "base", "small"])
            comparar_btn = st.button("Comparar")

        if transcribir_btn:
            barra = st.progress(0.0, "Cargando Whisper (la primera vez se descarga)…")
            ss.transcripciones, ss.registro_audio = audio.transcribir_archivos(
                entradas, mw, por_segmento, prompt if usar_prompt else None,
                progreso=lambda i, n, nombre: barra.progress(i / n, f"{i}/{n}: {nombre}"))
            barra.progress(1.0, "Listo")

        if entradas and comparar_btn:
            nombre, archivo = entradas[0]
            cols = st.columns(len(comparar_mods) or 1)
            for col, m in zip(cols, comparar_mods):
                with col, st.spinner(m):
                    archivo.seek(0)
                    r = audio.transcribir(archivo, m, prompt=prompt if usar_prompt else None)
                    st.markdown(f"**{m}** · {r['segundos']} s")
                    st.write(r["texto"])

        if ss.transcripciones is not None:
            tr = ss.transcripciones
            st.markdown("#### Transcripciones")
            st.caption("Puedes corregir el texto directamente en la tabla antes de usarlo.")
            tr = st.data_editor(tr, use_container_width=True, key="editor_transc",
                                column_config={"texto": st.column_config.TextColumn(width="large")})
            c1, c2 = st.columns(2)
            c1.download_button("💾 Descargar transcripciones (CSV)", a_csv(tr),
                               "transcripciones.csv", "text/csv")
            ss.transcripciones_ed = tr
            if ss.registro_audio:
                reg_a = dict(ss.registro_audio)
                reg_a["editado_a_mano"] = not tr.equals(ss.transcripciones)
                c1.download_button("📦 Paquete reproducible (.zip)",
                                   registro.paquete_zip(reg_a, {"transcripciones.csv": tr}),
                                   "transcripciones_codificai.zip", "application/zip")
            c2.button("➡️ Usar como datos para codificar", type="primary", on_click=usar_transcripciones)
            if ss.nombre_datos == "transcripciones.csv":
                st.success("Listo: las transcripciones son ahora tus datos (pestaña ①), "
                           "con la columna 'texto' seleccionada.")

# ===================================================================== AYUDA
with t_ayuda:
    st.markdown((AQUI / "docs" / "ayuda.md").read_text(encoding="utf-8"))
