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


# ------------------------------------------------------------- bitácora reg/
def _datos_y_libro():
    df = pd.DataFrame({"id": [1, 2, 3, 4],
                       "r": ["la tesis no avanza", "no tengo plata", "mi mamá y la plata", None]})
    libro = [cai.Codigo("ACAD", "Académico"), cai.Codigo("ECON", "Económico"),
             cai.Codigo("FAM", "Familia")]
    return df, libro


def test_bitacora_deja_meta_y_resultado(tmp_path):
    from codificai import bitacora
    df, libro = _datos_y_libro()
    res = cai.codificar_tabla(df, "r", libro, ClienteFalso("falso"), proyecto="tesis",
                              nombre_datos="x.csv")
    carpeta = bitacora.carpeta_proyecto("tesis")
    metas = list(carpeta.glob("*_codificacion_meta.json"))
    resultados = list(carpeta.glob("*_codificacion_resultado.csv"))
    assert len(metas) == 1 and len(resultados) == 1
    assert metas[0].name[:19].count("-") == 5          # AAAA-MM-DD-HH-MM-SS al inicio
    meta = json.loads(metas[0].read_text())
    assert meta["solicitud"]["estado"] == "completa"
    assert meta["avance"] == {"hechas": 4, "total": 4}
    assert (bitacora.carpeta_base() / meta["datos"]["copia"]).exists()   # copia de los datos
    assert len(pd.read_csv(resultados[0])) == 4
    assert res.attrs["registro"]["resultado"]["codigos_por_fila"] == ["ACAD", "ECON", "ECON;FAM", ""]
    h = bitacora.historial("tesis")
    assert list(h["tipo"]) == ["codificacion"]


def test_retomar_despues_de_un_corte():
    from codificai import bitacora

    class ClienteQueSeCae(ClienteFalso):
        llamadas = 0

        def chat_json(self, mensajes, esquema, max_tokens=None):
            ClienteQueSeCae.llamadas += 1
            if ClienteQueSeCae.llamadas == 2:
                raise KeyboardInterrupt  # simula Ctrl+C / corte en la 2ª respuesta
            return super().chat_json(mensajes, esquema, max_tokens)

    df, libro = _datos_y_libro()
    with pytest.raises(KeyboardInterrupt):
        cai.codificar_tabla(df, "r", libro, ClienteQueSeCae("falso"), proyecto="corte")
    meta = next(bitacora.carpeta_proyecto("corte").glob("*_meta.json"))
    assert json.loads(meta.read_text())["solicitud"]["estado"] == "interrumpida"
    res = cai.retomar(meta, cliente=ClienteFalso("falso"))
    assert list(res["r_llm_codigos"].fillna("")) == ["ACAD", "ECON", "ECON;FAM", ""]
    final = json.loads(meta.read_text())
    assert final["solicitud"]["estado"] == "completa"
    assert final["solicitud"]["retomada"][0]["desde_fila"] == 1
    assert len(pd.read_csv(meta.with_name(meta.name.replace("_meta.json", "_resultado.csv")))) == 4


def test_propuesta_con_muestra_registrada():
    from codificai import bitacora

    class Proponedor(ClienteFalso):
        def chat_json(self, mensajes, esquema, max_tokens=None):
            return {"categorias": [{"nombre": "Deporte", "descripcion": "x", "ejemplos": "y",
                                    "codigo": "deporte"}]}

    textos = [f"respuesta {i}" for i in range(50)] + [None]
    libro = cai.proponer_libro(textos, Proponedor("falso"), muestra=10, semilla=1, proyecto="ind")
    assert [c.codigo for c in libro] == ["DEPORTE"]
    filas = libro.registro["datos"]["filas_muestra"]
    assert len(filas) == 10 and filas == sorted(filas) and max(filas) < 50
    assert any(bitacora.carpeta_proyecto("ind").glob("*_propuesta_resultado.csv"))


def test_diagnostico_no_se_cae():
    from codificai import diagnostico
    res = diagnostico.revisar(cliente=ClienteFalso("falso", tipo="openai", url="http://localhost:9"))
    assert all({"area", "estado", "detalle", "como"} <= set(r) for r in res)
    assert diagnostico.evaluar_modelo("qwen3:4b", 6)[0] == "falta"
    assert diagnostico.evaluar_modelo("qwen2.5:3b", 16)[0] == "ok"
