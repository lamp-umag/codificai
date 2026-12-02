# %% [markdown]
# # codificai paso a paso (Python)
#
# Este archivo se puede ejecutar completo (`uv run ejemplos/01_codificar.py`) o celda por
# celda en VS Code, Positron, Spyder o PyCharm (cada `# %%` es una celda).
#
# Requisitos: Ollama abierto y el modelo descargado (`ollama pull qwen2.5:3b`).

# %% 1. Cargar la librería y los datos
import codificai as cai
from codificai import bitacora, registro

datos = cai.leer_tabla("datos/encuesta_bienestar.csv")
print(datos.shape)
print(datos[["id", "p1_estresor"]].head())

# %% 2. Conectarse al modelo local, fijando todo lo que afecta el resultado
modelo = cai.Cliente(
    modelo="qwen2.5:3b",  # nombre del modelo en Ollama
    temperatura=0.0,      # 0 = sin azar: siempre la respuesta más probable
    semilla=42,           # fija cualquier azar restante
    contexto=8192,        # "memoria de trabajo" en tokens
)
print("¿Ollama activo?", modelo.activo(), "| ¿modelo descargado?", modelo.modelo_disponible())

# %% 3. Codificación DEDUCTIVA: tenemos un libro de códigos previo
libro = cai.leer_libro("libros/estresores.csv")
for c in libro:
    print(f"{c.codigo:7} {c.nombre}")

pregunta = "¿Qué es lo que más te ha estresado este semestre?"

# Probar con una sola respuesta antes de correr todo
print(cai.codificar_respuesta("Me echaron de la pega y no tengo pa' pagar el arriendo",
                              libro, modelo, pregunta))

# %% 4. Codificar toda la columna (en un computador sin GPU: ~5-10 s por respuesta)
# Queda registrado AUTOMÁTICAMENTE en reg/<proyecto>/: un _meta.json (qué se pidió y cómo)
# y un _resultado.csv que se escribe fila a fila. Si se corta, se retoma (paso 7).
codificado = cai.codificar_tabla(datos, "p1_estresor", libro, modelo, pregunta,
                                 proyecto="tutorial", nombre_datos="encuesta_bienestar.csv",
                                 progreso=lambda i, n, t: print(f"\r{i}/{n}", end=""))
print()
print(cai.frecuencias(codificado, libro, "p1_estresor_llm"))
meta = codificado.attrs["archivo_meta"]
print("Registro:", meta)

# %% 5. Validar contra la codificación humana (también queda registrado)
tabla, desacuerdos, resumen = cai.comparar(codificado, "codigos_humanos_p1",
                                           "p1_estresor_llm_codigos",
                                           [c.codigo for c in libro], col_texto="p1_estresor",
                                           registrar=True, proyecto="tutorial")
print(tabla)
print(resumen)
print(desacuerdos[["id", "texto", "humano", "modelo"]])

# %% 6. Párrafo para la sección de Método (sale del registro)
print(registro.parrafo_metodo({**codificado.attrs["registro"], "validacion": resumen}))
# Si además quieres un paquete para compartir (datos + libro + registro + LEEME):
# registro.guardar_paquete("mi_paquete", codificado.attrs["registro"],
#                          {"datos_codificados.csv": codificado}, libro)

# %% 7. Replicar: ¿obtengo lo mismo si lo corro de nuevo?
replica = registro.replicar_codificacion(registro.leer_registro(meta), datos, proyecto="tutorial")
print("Avisos:", replica["avisos"] or "ninguno")
print("Respuestas con códigos idénticos:", replica["identicas_%"], "%")
# Y si una codificación larga se cortó a la mitad:
#   cai.retomar("reg/tutorial/<fecha>_codificacion_meta.json")
# Para ver todo lo hecho:  bitacora.historial("tutorial")
print(bitacora.historial("tutorial"))

# %% 8. Codificación INDUCTIVA: que las categorías emerjan de los datos
# Con tablas grandes el modelo lee una MUESTRA aleatoria (reproducible con la semilla);
# por defecto, lo que cabe en su memoria de trabajo (ver cai.muestra_sugerida).
propuesta = cai.proponer_libro(datos["p2_afrontamiento"], modelo,
                               pregunta="¿Qué haces cuando te sientes sobrepasado/a?",
                               n_min=4, n_max=8, muestra=30, proyecto="tutorial")
borrador = cai.libro_a_tabla(propuesta)
print(borrador)
# Guárdalo, edítalo en Excel (fusionar, renombrar, mejorar descripciones) y vuelve a leerlo:
borrador.to_csv("afrontamiento_borrador.csv", index=False)
# (el borrador original también quedó en reg/tutorial/..._propuesta_resultado.csv)
# libro2 = cai.leer_libro("afrontamiento_borrador.csv")
# codificado2 = cai.codificar_tabla(datos, "p2_afrontamiento", libro2, modelo)

# %% 9. Analizar: ¿quienes mencionan problemas económicos reportan más estrés?
for c in libro:
    col = f"p1_estresor_llm_{c.codigo}"
    con = codificado.loc[codificado[col] == 1, "estres_pss4"]
    sin = codificado.loc[codificado[col] == 0, "estres_pss4"]
    print(f"{c.codigo:7} n={len(con):2}  PSS-4 con={con.mean():.1f}  sin={sin.mean():.1f}")
