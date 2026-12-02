"""Pruebas que no necesitan un modelo real: `uv run --group dev pytest`."""
import json
from pathlib import Path

import pandas as pd
import pytest

import codificai as cai
from codificai import registro
from codificai.libro import normalizar_codigo
from codificai.validar import comparar, kappa_cohen

RAIZ = Path(__file__).parent.parent


class ClienteFalso(cai.Cliente):
    """Responde con reglas fijas (palabras clave) en vez de un modelo de verdad."""

    def activo(self):
        return True

    def chat_json(self, mensajes, esquema, max_tokens=None):
        texto = mensajes[-1]["content"].rsplit('"""', 2)[-2].lower()
        cods = [c for c, p in [("ACAD", "tesis"), ("ECON", "plata"), ("FAM", "mamá")] if p in texto]
        return {"justificacion": "regla", "codigos": cods}


def test_lee_csv_de_excel_en_espanol(tmp_path):
    f = tmp_path / "excel.csv"
    f.write_bytes("id;texto\n1;Tengo mucha tensión\n".encode("cp1252"))
    df = cai.leer_tabla(f)
    assert list(df.columns) == ["id", "texto"]
    assert df.loc[0, "texto"] == "Tengo mucha tensión"


def test_datos_y_libro_de_ejemplo():
    df = cai.leer_tabla(RAIZ / "datos" / "encuesta_bienestar.csv")
    assert len(df) == 30
    libro = cai.leer_libro(RAIZ / "libros" / "estresores.csv")
    assert [c.codigo for c in libro] == ["ACAD", "ECON", "FAM", "REL", "SALUD", "TIEMPO", "SOLE"]
    validos = {c.codigo for c in libro}
    usados = {c for v in df["codigos_humanos_p1"].dropna() for c in v.split(";")}
    assert usados <= validos


def test_normalizar_codigo():
    assert normalizar_codigo("Apoyo social!") == "APOYO_SOCIAL"
    assert normalizar_codigo("Religión") == "RELIGION"


def test_kappa():
    assert kappa_cohen([1, 0, 1, 0], [1, 0, 1, 0]) == 1
    assert kappa_cohen([1, 1, 0, 0], [1, 0, 1, 0]) == 0
    assert pd.isna(kappa_cohen([0, 0, 0], [0, 0, 0]))  # sin variación: indefinido


def test_comparar_detecta_desacuerdos():
    df = pd.DataFrame({"h": ["A;B", "A", None], "m": ["A", "A", ""]})
    tabla, desac, resumen = comparar(df, "h", "m", ["A", "B"])
    assert resumen["coincidencia_exacta_%"] == pytest.approx(66.7)
    assert list(desac["solo_humano"]) == ["B"]


def test_codificar_registro_y_replicar(tmp_path):
    df = pd.DataFrame({"id": [1, 2, 3, 4],
                       "r": ["la tesis no avanza", "no tengo plata", "mi mamá y la plata", None]})
    libro = [cai.Codigo("ACAD", "Académico"), cai.Codigo("ECON", "Económico"),
             cai.Codigo("FAM", "Familia")]
    cli = ClienteFalso("falso", temperatura=0, semilla=7)
    res = cai.codificar_tabla(df, "r", libro, cli, pregunta="¿Qué te estresa?")
    assert list(res["r_llm_codigos"]) == ["ACAD", "ECON", "ECON;FAM", ""]
    assert list(res["r_llm_FAM"]) == [0, 0, 1, 0]

    reg = registro.de_codificacion(df, res, "r", libro, cli, "¿Qué te estresa?", nombre_datos="x.csv")
    assert reg["parametros"]["semilla"] == 7
    assert reg["datos"]["sha256_tabla"] == registro.huella_tabla(df)
    assert "{RESPUESTA}" in reg["prompt"]["usuario_plantilla"]
    assert "la tesis no avanza" not in json.dumps(reg, ensure_ascii=False)  # sin texto de participantes
    carpeta = registro.guardar_paquete(tmp_path / "corrida", reg, {"datos_codificados.csv": res}, libro)
    assert {p.name for p in carpeta.iterdir()} >= {"registro.json", "LEEME.md", "libro_de_codigos.csv"}

    rep = registro.replicar_codificacion(registro.leer_registro(carpeta / "registro.json"), df,
                                         ClienteFalso("falso"))
    assert rep["identicas_%"] == 100
    assert rep["avisos"] == []
    assert rep["registro"]["parametros"]["semilla"] == 7  # la réplica usa la semilla original

    otro = df.assign(r=df["r"].str.replace("tesis", "pega"))
    rep2 = registro.replicar_codificacion(reg, otro, ClienteFalso("falso"))
    assert any("NO son idénticos" in a for a in rep2["avisos"])


def test_zip_se_puede_releer():
    reg = {"codificai_registro": 1, "tipo": "transcripcion", "fecha": "hoy", "entorno": {},
           "modelo": {"nombre": "small"}, "parametros": {}, "datos": {"archivos": []}}
    z = registro.paquete_zip(reg)
    assert registro.leer_registro(z)["tipo"] == "transcripcion"
