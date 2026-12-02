"""¿Qué tan bien codifica el modelo? Comparación con codificación humana.

El modelo es, en el mejor caso, un/a codificador/a más. Igual que con dos
personas, se reporta el acuerdo (kappa de Cohen) código por código y se
revisan los desacuerdos antes de confiar en los resultados.
"""
from __future__ import annotations

import pandas as pd


def _a_conjunto(valor, sep=";") -> set[str]:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)) or valor is pd.NA:
        return set()
    return {v.strip().upper() for v in str(valor).split(sep) if v.strip()}


def kappa_cohen(a, b) -> float:
    """Kappa de Cohen para dos vectores de 0/1 (u otras categorías)."""
    a, b = list(a), list(b)
    n = len(a)
    if n == 0:
        return float("nan")
    categorias = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in categorias)
    if pe == 1:  # nadie usó (o todos usaron) el código: kappa no está definido
        return float("nan")
    return (po - pe) / (1 - pe)


def interpretar_kappa(k: float) -> str:
    """Etiquetas de Landis y Koch (1977), las más citadas en psicología."""
    if pd.isna(k):
        return "— (sin variación)"
    if k < 0:
        return "pobre"
    for limite, etiqueta in [(0.20, "leve"), (0.40, "aceptable"), (0.60, "moderado"),
                             (0.80, "sustancial")]:
        if k <= limite:
            return etiqueta
    return "casi perfecto"


def comparar(df: pd.DataFrame, col_humana: str, col_modelo: str,
             codigos: list[str] | None = None, sep: str = ";",
             col_texto: str | None = None, registrar: bool = False,
             proyecto: str | None = None, origen: str = "") -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Compara dos columnas con listas de códigos ("ACAD;ECON").

    Devuelve (tabla por código, tabla de desacuerdos, resumen global).
    Con `registrar=True` queda en reg/<proyecto>/ como solicitud "validacion"
    (meta con el resumen + tabla por código en CSV). `origen` = de dónde salió
    la codificación del modelo (p. ej. el nombre de su _meta.json).
    """
    h = [_a_conjunto(v, sep) for v in df[col_humana]]
    m = [_a_conjunto(v, sep) for v in df[col_modelo]]
    if codigos is None:
        codigos = sorted(set().union(*h, *m))
    filas = []
    for c in codigos:
        vh = [int(c in s) for s in h]
        vm = [int(c in s) for s in m]
        tp = sum(x and y for x, y in zip(vh, vm))
        k = kappa_cohen(vh, vm)
        filas.append({
            "codigo": c,
            "n_humano": sum(vh),
            "n_modelo": sum(vm),
            "ambos": tp,
            "acuerdo_%": round(100 * sum(x == y for x, y in zip(vh, vm)) / len(vh), 1),
            "kappa": round(k, 2) if not pd.isna(k) else None,
            "interpretacion": interpretar_kappa(k),
            # precisión: de lo que marcó el modelo, cuánto marcó también la persona
            "precision": round(tp / sum(vm), 2) if sum(vm) else None,
            # sensibilidad: de lo que marcó la persona, cuánto encontró el modelo
            "sensibilidad": round(tp / sum(vh), 2) if sum(vh) else None,
        })
    tabla = pd.DataFrame(filas)

    desacuerdos = []
    for i, (sh, sm) in enumerate(zip(h, m)):
        if sh != sm:
            fila = {"fila": df.index[i]}
            if "id" in df.columns:
                fila["id"] = df["id"].iloc[i]
            if col_texto:
                fila["texto"] = df[col_texto].iloc[i]
            fila.update({"humano": ";".join(sorted(sh)), "modelo": ";".join(sorted(sm)),
                         "solo_humano": ";".join(sorted(sh - sm)),
                         "solo_modelo": ";".join(sorted(sm - sh))})
            desacuerdos.append(fila)

    kappas = [f["kappa"] for f in filas if f["kappa"] is not None]
    resumen = {
        "n": len(h),
        "coincidencia_exacta_%": round(100 * sum(a == b for a, b in zip(h, m)) / len(h), 1) if h else None,
        "kappa_promedio": round(sum(kappas) / len(kappas), 2) if kappas else None,
    }
    resumen["interpretacion"] = interpretar_kappa(resumen["kappa_promedio"]) if kappas else "—"
    desacuerdos = pd.DataFrame(desacuerdos)
    if registrar:
        from . import bitacora
        s = bitacora.Solicitud("validacion", proyecto)
        s.guardar_meta({"tipo": "validacion", "columna_humana": col_humana,
                        "columna_modelo": col_modelo, "codigos": codigos, "origen": origen,
                        "resumen": resumen, "n_desacuerdos": len(desacuerdos),
                        "filas_con_desacuerdo": desacuerdos["fila"].tolist() if len(desacuerdos) else []})
        s.guardar_resultado(tabla)
        s.terminar()
    return tabla, desacuerdos, resumen
