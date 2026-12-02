"""Conexión con el modelo de lenguaje local.

Por defecto se usa Ollama (https://ollama.com), que corre en tu propio
computador y escucha en http://localhost:11434. También funciona con
cualquier servidor "compatible con OpenAI" (LM Studio, llama.cpp, vLLM...).

Ningún texto sale de tu computador: todas las peticiones van a "localhost".
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable

import requests

# Modelo recomendado para empezar: pequeño (~2 GB), rápido en CPU y bueno
# siguiendo instrucciones en español. Ver docs/modelos.md para alternativas.
MODELO_POR_DEFECTO = "qwen2.5:3b"

# Kappa = acuerdo con codificación humana en los datos de ejemplo (ver docs/modelos.md)
MODELOS_SUGERIDOS = {
    "qwen2.5:3b": "Recomendado para empezar. 1,9 GB, rápido. Kappa 0,78 en el ejemplo.",
    "qwen3:4b": "Más preciso (kappa 0,84), ~1,5× más lento. 2,5 GB. Licencia Apache.",
    "qwen3.5:4b": "El más preciso de la prueba (kappa 0,87), ~3× más lento. 3,3 GB.",
    "gemma3:4b": "Alternativa de Google (kappa 0,79). 3,4 GB, ~2× más lento.",
    "llama3.2:3b": "Alternativa de Meta (kappa 0,71). 2 GB.",
    "qwen2.5:1.5b": "Para computadores de 4-8 GB de RAM. 1 GB. Bastante menos preciso (kappa 0,55).",
}


class ErrorLLM(RuntimeError):
    """Error al conversar con el modelo (servidor apagado, modelo faltante, etc.)."""


class RespuestaTruncada(ErrorLLM):
    """El modelo alcanzó el máximo de tokens sin terminar (suele ser un modelo dando vueltas)."""


def _url_ollama() -> str:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").strip()
    if not host.startswith("http"):
        host = "http://" + host
    host = host.replace("0.0.0.0", "localhost")
    if host.count(":") == 1:  # sin puerto
        host += ":11434"
    return host.rstrip("/")


@dataclass
class Cliente:
    """Cliente mínimo para un modelo local.

    tipo: "ollama" (recomendado) u "openai" (LM Studio, llama.cpp server, etc.)
    """

    modelo: str = MODELO_POR_DEFECTO
    tipo: str = "ollama"
    url: str = field(default_factory=_url_ollama)
    temperatura: float = 0.0
    semilla: int = 42
    contexto: int = 8192
    max_tokens: int = 512  # tope de la respuesta: evita que un modelo pequeño "dé vueltas"
    tiempo_max: int = 600  # segundos por respuesta

    # ------------------------------------------------------------------ estado
    def activo(self) -> bool:
        """¿Está corriendo el servidor del modelo?"""
        try:
            ruta = "/api/tags" if self.tipo == "ollama" else "/models"
            r = requests.get(self.url + ruta, timeout=3)
            return r.ok
        except requests.RequestException:
            return False

    def modelos_instalados(self) -> list[str]:
        try:
            if self.tipo == "ollama":
                r = requests.get(self.url + "/api/tags", timeout=5)
                r.raise_for_status()
                return sorted(m["name"] for m in r.json().get("models", []))
            r = requests.get(self.url + "/models", timeout=5)
            r.raise_for_status()
            return sorted(m["id"] for m in r.json().get("data", []))
        except requests.RequestException as e:
            raise ErrorLLM(f"No pude conectarme a {self.url}: {e}") from e

    def modelo_disponible(self) -> bool:
        try:
            instalados = self.modelos_instalados()
        except ErrorLLM:
            return False
        if self.tipo != "ollama":
            return True  # LM Studio y similares ya tienen el modelo cargado
        nombre = self.modelo if ":" in self.modelo else self.modelo + ":latest"
        return nombre in instalados

    def descargar_modelo(self, progreso: Callable[[str, float | None], None] | None = None) -> None:
        """Descarga el modelo con Ollama (solo la primera vez; puede tardar)."""
        if self.tipo != "ollama":
            raise ErrorLLM("La descarga automática solo funciona con Ollama.")
        try:
            with requests.post(self.url + "/api/pull", json={"model": self.modelo},
                               stream=True, timeout=None) as r:
                r.raise_for_status()
                for linea in r.iter_lines():
                    if not linea:
                        continue
                    d = json.loads(linea)
                    if "error" in d:
                        raise ErrorLLM(d["error"])
                    frac = None
                    if d.get("total"):
                        frac = d.get("completed", 0) / d["total"]
                    if progreso:
                        progreso(d.get("status", ""), frac)
        except requests.RequestException as e:
            raise ErrorLLM(f"No pude descargar {self.modelo}: {e}") from e

    def liberar_memoria(self) -> None:
        """Saca el modelo de la RAM (útil al comparar varios modelos en un computador modesto)."""
        if self.tipo == "ollama":
            try:
                requests.post(self.url + "/api/generate",
                              json={"model": self.modelo, "keep_alive": 0}, timeout=30)
            except requests.RequestException:
                pass

    # ------------------------------------------------------------------- chat
    def chat_json(self, mensajes: list[dict], esquema: dict, max_tokens: int | None = None) -> dict:
        """Envía la conversación y obliga al modelo a responder un JSON con `esquema`."""
        tope = max_tokens or self.max_tokens
        if self.tipo == "ollama":
            texto = self._chat_ollama(mensajes, esquema, tope)
        else:
            texto = self._chat_openai(mensajes, esquema, tope)
        try:
            return json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErrorLLM(f"El modelo no devolvió un JSON válido: {texto[:200]!r}") from e

    def _chat_ollama(self, mensajes, esquema, tope) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "format": esquema,
            "stream": False,
            "think": False,  # los modelos "que razonan" responden directo
            "keep_alive": "10m",
            "options": {
                "temperature": self.temperatura,
                "seed": self.semilla,
                "num_ctx": self.contexto,
                "num_predict": tope,
            },
        }
        r = self._post("/api/chat", cuerpo)
        if r.status_code == 400 and "think" in r.text:
            cuerpo.pop("think")  # modelo sin modo de razonamiento
            r = self._post("/api/chat", cuerpo)
        if r.status_code == 404:
            raise ErrorLLM(f"El modelo '{self.modelo}' no está instalado. "
                           f"Descárgalo con: ollama pull {self.modelo}")
        if not r.ok:
            raise ErrorLLM(f"Ollama respondió {r.status_code}: {r.text[:300]}")
        d = r.json()
        if d.get("done_reason") == "length":
            raise RespuestaTruncada(f"El modelo superó {tope} tokens sin terminar su respuesta.")
        return d["message"]["content"]

    def _chat_openai(self, mensajes, esquema, tope) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "temperature": self.temperatura,
            "seed": self.semilla,
            "max_tokens": tope,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "respuesta", "schema": esquema, "strict": True},
            },
        }
        r = self._post("/chat/completions", cuerpo)
        if not r.ok:
            raise ErrorLLM(f"El servidor respondió {r.status_code}: {r.text[:300]}")
        eleccion = r.json()["choices"][0]
        if eleccion.get("finish_reason") == "length":
            raise RespuestaTruncada(f"El modelo superó {tope} tokens sin terminar su respuesta.")
        return eleccion["message"]["content"]

    def _post(self, ruta, cuerpo):
        try:
            return requests.post(self.url + ruta, json=cuerpo, timeout=self.tiempo_max)
        except requests.ConnectionError as e:
            raise ErrorLLM(
                f"No hay un modelo escuchando en {self.url}. "
                "¿Abriste Ollama? (en Windows/Mac: abre la aplicación Ollama; "
                "en Linux: `ollama serve`)") from e
        except requests.Timeout as e:
            raise ErrorLLM("El modelo tardó demasiado en responder.") from e
