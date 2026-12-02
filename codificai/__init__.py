"""codificai: codificar respuestas abiertas con un modelo de lenguaje que corre en tu computador.

Uso rápido desde Python:

    import codificai as cai

    datos = cai.leer_tabla("datos/encuesta_bienestar.csv")
    libro = cai.leer_libro("libros/estresores.csv")
    modelo = cai.Cliente("qwen2.5:3b")
    codificado = cai.codificar_tabla(datos, "p1_estresor", libro, modelo,
                                     pregunta="¿Qué es lo que más te ha estresado este semestre?")
    codificado.to_csv("resultados.csv", index=False)
"""
from .codificar import codificar_respuesta, codificar_tabla, frecuencias
from .datos import a_csv, guardar_tabla, leer_tabla
from .emergente import proponer_libro
from .libro import Codigo, a_tabla as libro_a_tabla, desde_tabla as libro_desde_tabla
from .libro import guardar as guardar_libro, leer as leer_libro
from .llm import MODELO_POR_DEFECTO, MODELOS_SUGERIDOS, Cliente, ErrorLLM
from .validar import comparar, kappa_cohen

__version__ = "0.1.0"

__all__ = [
    "Cliente", "Codigo", "ErrorLLM", "MODELO_POR_DEFECTO", "MODELOS_SUGERIDOS",
    "a_csv", "codificar_respuesta", "codificar_tabla", "comparar", "frecuencias",
    "guardar_libro", "guardar_tabla", "kappa_cohen", "leer_libro", "leer_tabla",
    "libro_a_tabla", "libro_desde_tabla", "proponer_libro",
]
