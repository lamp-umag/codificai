"""Transcripción de audio con Whisper, también local.

Sirve para entrevistas, grupos focales o respuestas de voz: se transcriben y
el texto resultante se codifica igual que cualquier respuesta abierta.

Usa `faster-whisper`, que corre bien en CPU. La primera vez que se usa un
modelo se descarga automáticamente (tiny ~75 MB, base ~140 MB, small ~460 MB).

Español de Chile: Whisper entiende bien el español "neutro" pero tropieza con
modismos. Un truco simple y muy efectivo es darle un "prompt inicial" con
vocabulario local: el modelo lo toma como contexto previo y transcribe esos
términos con más acierto. Puedes editarlo (`PROMPT_CHILENO`) para tu tema.
"""
from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

import pandas as pd

MODELOS_WHISPER = {
    "tiny": "~75 MB. Muy rápido, se equivoca harto.",
    "base": "~140 MB. Rápido. Sirve para probar.",
    "small": "~460 MB. Recomendado en CPU: buen equilibrio.",
    "medium": "~1.5 GB. Mejor, pero lento sin tarjeta gráfica.",
    "large-v3-turbo": "~1.6 GB. El mejor; lento en CPU.",
}
MODELO_WHISPER_POR_DEFECTO = "small"

PROMPT_CHILENO = (
    "Entrevista en español de Chile. Ya po, cachai, al tiro, la pega, la plata, "
    "fome, bacán, harto, el pololo, la polola, la micro, el carrete, una luca, cuático."
)

EXTENSIONES_AUDIO = (".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".webm", ".mp4", ".aac")


def disponible() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


# Parámetros fijos para que la transcripción sea reproducible: temperatura 0
# (sin muestreo aleatorio de respaldo), búsqueda de haz 5 y filtro de silencios.
OPCIONES = {"temperatura": 0.0, "beam_size": 5, "vad_filter": True, "compute_type": "int8",
            "device": "cpu"}


@lru_cache(maxsize=3)
def _cargar(modelo: str):
    from faster_whisper import WhisperModel
    return WhisperModel(modelo, device=OPCIONES["device"], compute_type=OPCIONES["compute_type"])


def opciones_registro(idioma: str | None, prompt: str | None) -> dict:
    return {**OPCIONES, "idioma": idioma, "prompt": prompt}


def huella(audio) -> str:
    """SHA-256 del archivo de audio (para el registro)."""
    import hashlib
    if isinstance(audio, (str, Path)):
        return hashlib.sha256(Path(audio).read_bytes()).hexdigest()
    pos = audio.tell()
    audio.seek(0)
    h = hashlib.sha256(audio.read()).hexdigest()
    audio.seek(pos)
    return h


def transcribir(audio, modelo: str = MODELO_WHISPER_POR_DEFECTO, idioma: str | None = "es",
                prompt: str | None = PROMPT_CHILENO) -> dict:
    """Transcribe un archivo (ruta o archivo abierto).

    Devuelve {'texto', 'segmentos': [{'inicio','fin','texto'}], 'duracion', 'segundos', 'idioma'}.
    """
    t0 = time.monotonic()
    segs, info = _cargar(modelo).transcribe(
        audio, language=idioma or None, initial_prompt=prompt or None,
        vad_filter=OPCIONES["vad_filter"], beam_size=OPCIONES["beam_size"],
        temperature=OPCIONES["temperatura"],
    )
    segmentos = [{"inicio": round(s.start, 1), "fin": round(s.end, 1), "texto": s.text.strip()}
                 for s in segs]
    return {
        "texto": " ".join(s["texto"] for s in segmentos).strip(),
        "segmentos": segmentos,
        "duracion": round(info.duration, 1),
        "segundos": round(time.monotonic() - t0, 1),
        "idioma": info.language,
    }


def a_tabla(nombre: str, resultado: dict, por_segmento: bool = False) -> pd.DataFrame:
    """Convierte una transcripción en filas listas para codificar."""
    if por_segmento:
        return pd.DataFrame([{"archivo": nombre, "inicio": s["inicio"], "fin": s["fin"],
                              "texto": s["texto"]} for s in resultado["segmentos"]])
    return pd.DataFrame([{"archivo": nombre, "duracion_seg": resultado["duracion"],
                          "texto": resultado["texto"]}])


def transcribir_carpeta(carpeta, modelo: str = MODELO_WHISPER_POR_DEFECTO,
                        por_segmento: bool = False, prompt: str | None = PROMPT_CHILENO,
                        progreso=None) -> pd.DataFrame:
    """Transcribe todos los audios de una carpeta y devuelve una tabla (una fila por audio)."""
    df, _ = transcribir_archivos(
        sorted(p for p in Path(carpeta).iterdir() if p.suffix.lower() in EXTENSIONES_AUDIO),
        modelo, por_segmento, prompt, progreso=progreso)
    return df


def transcribir_archivos(archivos, modelo: str = MODELO_WHISPER_POR_DEFECTO,
                         por_segmento: bool = False, prompt: str | None = PROMPT_CHILENO,
                         idioma: str | None = "es", progreso=None):
    """Transcribe una lista de rutas (o pares (nombre, archivo)).

    Devuelve (tabla, registro) — el registro documenta modelo, parámetros y huellas.
    """
    from .registro import de_transcripcion
    tablas, info = [], []
    for i, a in enumerate(archivos):
        nombre, fuente = (a if isinstance(a, tuple) else (Path(a).name, str(a)))
        if hasattr(fuente, "seek"):
            fuente.seek(0)
        r = transcribir(fuente, modelo, idioma, prompt)
        tablas.append(a_tabla(nombre, r, por_segmento))
        info.append({"nombre": nombre, "sha256": huella(fuente), "duracion_seg": r["duracion"],
                     "proceso_seg": r["segundos"]})
        if progreso:
            progreso(i + 1, len(archivos), nombre)
    df = pd.concat(tablas, ignore_index=True) if tablas else pd.DataFrame(columns=["archivo", "texto"])
    return df, de_transcripcion(info, modelo, opciones_registro(idioma, prompt))
