"""Diagnóstico: ¿qué tiene este computador, qué falta y qué modo de uso es realista?

Lo usan el lanzador (`iniciar.py`), el comando `uv run codificai estado` y la
pestaña de Ayuda de la interfaz. Cada revisión devuelve:

    {"area": ..., "estado": "ok" | "aviso" | "falta" | "info",
     "detalle": lo que se encontró, "como": qué hacer (si hace falta)}

Los requisitos por modo están explicados en docs/requisitos.md.
"""
from __future__ import annotations

import ctypes
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

SISTEMA = platform.system()  # 'Windows', 'Darwin' (Mac) o 'Linux'

# RAM total (GB) recomendada para usar cada modelo con comodidad (modelo + contexto +
# sistema operativo + navegador). Por debajo de "minimo" no es realista.
REQUISITOS_MODELOS = {
    "qwen2.5:1.5b": {"minimo": 4, "comodo": 6},
    "qwen2.5:3b": {"minimo": 6, "comodo": 8},
    "llama3.2:3b": {"minimo": 6, "comodo": 8},
    "qwen3:4b": {"minimo": 8, "comodo": 12},
    "gemma3:4b": {"minimo": 8, "comodo": 12},
    "qwen3.5:4b": {"minimo": 8, "comodo": 12},
    "qwen2.5:7b": {"minimo": 12, "comodo": 16},
    "qwen3:8b": {"minimo": 12, "comodo": 16},
}
DISCO_MINIMO_GB = 5

INSTALAR_OLLAMA = {
    "Windows": "Descarga el instalador desde https://ollama.com/download y ejecútalo.",
    "Darwin": "Descarga Ollama desde https://ollama.com/download, arrástralo a Aplicaciones y ábrelo.",
    "Linux": "En una terminal: curl -fsSL https://ollama.com/install.sh | sh",
}
ABRIR_OLLAMA = {
    "Windows": "Abre 'Ollama' desde el menú Inicio (queda una llamita junto al reloj).",
    "Darwin": "Abre 'Ollama' desde Aplicaciones (queda una llamita en la barra superior).",
    "Linux": "En una terminal: ollama serve   (o: sudo systemctl start ollama)",
}


# ------------------------------------------------------------- hardware
def ram_gb() -> tuple[float | None, float | None]:
    """(RAM total, RAM disponible) en GB. None si no se pudo averiguar."""
    try:
        if SISTEMA == "Linux":
            info = {}
            for linea in Path("/proc/meminfo").read_text().splitlines():
                clave, valor = linea.split(":", 1)
                info[clave] = int(valor.split()[0]) / 1024 / 1024
            return round(info["MemTotal"], 1), round(info.get("MemAvailable", 0), 1)
        if SISTEMA == "Darwin":
            total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                       text=True, timeout=5).stdout) / 1024 ** 3
            return round(total, 1), None
        if SISTEMA == "Windows":
            class Estado(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            e = Estado()
            e.dwLength = ctypes.sizeof(Estado)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return round(e.ullTotalPhys / 1024 ** 3, 1), round(e.ullAvailPhys / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001 — un diagnóstico nunca debe caerse
        pass
    return None, None


def aceleracion() -> str | None:
    """Tarjeta gráfica que Ollama puede aprovechar (si se detecta)."""
    if SISTEMA == "Darwin" and platform.machine() == "arm64":
        return "Apple Silicon (Ollama la usa automáticamente)"
    if shutil.which("nvidia-smi"):
        try:
            nombre = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total",
                                     "--format=csv,noheader"], capture_output=True, text=True,
                                    timeout=5).stdout.strip().splitlines()
            if nombre:
                return f"NVIDIA {nombre[0]}"
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def evaluar_modelo(modelo: str, ram_total: float | None, local: bool = True) -> tuple[str, str]:
    """¿Es realista usar este modelo en este computador? -> (estado, mensaje)."""
    if not local:
        return "ok", "Modelo en la nube: no depende de tu computador (sí de internet)."
    req = REQUISITOS_MODELOS.get(modelo)
    if ram_total is None or req is None:
        return "info", "No tengo una referencia de memoria para este modelo; pruébalo con 3 respuestas."
    if ram_total < req["minimo"]:
        return "falta", (f"Con {ram_total} GB de RAM, {modelo} probablemente no funcione o será muy "
                         f"lento (necesita ≥ {req['minimo']} GB). Usa qwen2.5:1.5b o un modelo en la nube.")
    if ram_total < req["comodo"]:
        return "aviso", (f"{modelo} funcionará justo con {ram_total} GB de RAM: cierra otros programas "
                         f"(navegador con muchas pestañas). Cómodo desde {req['comodo']} GB.")
    return "ok", f"{modelo}: memoria suficiente ({ram_total} GB; recomendado ≥ {req['comodo']} GB)."


def modelo_recomendado(ram_total: float | None) -> str:
    if ram_total is None or ram_total >= 12:
        return "qwen2.5:3b" if ram_total is None else "qwen3:4b"
    if ram_total >= 6:
        return "qwen2.5:3b"
    return "qwen2.5:1.5b"


# --------------------------------------------------------------- Ollama
def ollama_instalado() -> str | None:
    """Ruta al programa Ollama, si está instalado."""
    ruta = shutil.which("ollama")
    if ruta:
        return ruta
    candidatos = {
        "Windows": [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"],
        "Darwin": [Path("/Applications/Ollama.app"), Path("/usr/local/bin/ollama")],
        "Linux": [Path("/usr/local/bin/ollama"), Path.home() / ".local" / "bin" / "ollama"],
    }.get(SISTEMA, [])
    return next((str(p) for p in candidatos if p.exists()), None)


# ------------------------------------------------------------ revisión
def revisar(modelo: str | None = None, cliente=None) -> list[dict]:
    """Revisa todo y devuelve la lista de resultados."""
    from .llm import MODELO_POR_DEFECTO, Cliente

    modelo = modelo or MODELO_POR_DEFECTO
    cliente = cliente or Cliente(modelo=modelo)
    r = []

    def add(area, estado, detalle, como=""):
        r.append({"area": area, "estado": estado, "detalle": detalle, "como": como})

    # sistema y Python
    add("Sistema", "info", f"{SISTEMA} {platform.release()} ({platform.machine()}), "
                           f"Python {sys.version.split()[0]}")
    if sys.version_info < (3, 10):
        add("Python", "falta", "Se necesita Python 3.10 o superior.",
            "Usa los lanzadores (Iniciar-…): instalan la versión correcta automáticamente.")

    # hardware
    total, libre = ram_gb()
    if total is None:
        add("Memoria (RAM)", "info", "No pude medir la memoria.")
    else:
        estado = "ok" if total >= 8 else ("aviso" if total >= 6 else "falta")
        add("Memoria (RAM)", estado,
            f"{total} GB en total" + (f", {libre} GB libres ahora" if libre is not None else ""),
            "" if estado == "ok" else
            "Con menos de 8 GB usa qwen2.5:1.5b, o un modelo en la nube (ver docs/requisitos.md).")
    add("Procesador", "ok" if (os.cpu_count() or 0) >= 4 else "aviso",
        f"{os.cpu_count()} núcleos lógicos",
        "" if (os.cpu_count() or 0) >= 4 else "Con pocos núcleos todo será lento; usa modelos pequeños.")
    acel = aceleracion()
    add("Tarjeta gráfica", "ok" if acel else "info",
        acel or "No detectada: se usará el procesador (funciona, pero más lento).")
    try:
        libre_disco = shutil.disk_usage(Path.cwd()).free / 1024 ** 3
        add("Disco libre", "ok" if libre_disco >= DISCO_MINIMO_GB else "falta",
            f"{libre_disco:.0f} GB libres",
            "" if libre_disco >= DISCO_MINIMO_GB else
            f"Libera espacio: se necesitan ~{DISCO_MINIMO_GB} GB (programas + un modelo).")
    except OSError:
        pass

    # paquetes de Python
    faltan = [m for m in ("streamlit", "pandas", "requests", "openpyxl")
              if importlib.util.find_spec(m) is None]
    if faltan:
        add("Librerías de Python", "falta", "Faltan: " + ", ".join(faltan),
            "En la carpeta del proyecto: uv sync   (o usa el lanzador Iniciar-…)")
    else:
        add("Librerías de Python", "ok", "Instaladas")

    # Ollama y modelo
    if cliente.tipo == "ollama":
        ruta = ollama_instalado()
        if cliente.activo():
            add("Ollama", "ok", f"Funcionando en {cliente.url}")
            try:
                instalados = cliente.modelos_instalados()
            except Exception:  # noqa: BLE001
                instalados = []
            if cliente.modelo_disponible():
                add("Modelo", "ok", f"{modelo} descargado")
            else:
                add("Modelo", "falta", f"{modelo} no está descargado"
                    + (f" (hay: {', '.join(instalados)})" if instalados else ""),
                    f"Botón ⬇ en la barra lateral, o en una terminal: ollama pull {modelo}")
        elif ruta:
            add("Ollama", "falta", "Instalado pero apagado", ABRIR_OLLAMA[SISTEMA])
        else:
            add("Ollama", "falta", "No está instalado (necesario para usar modelos locales)",
                INSTALAR_OLLAMA[SISTEMA])
        estado, msg = evaluar_modelo(modelo, total, local=True)
        add("¿Es realista este modelo aquí?", estado, msg,
            "" if estado in ("ok", "info") else f"Sugerido para este computador: {modelo_recomendado(total)}")
    else:
        estado, msg = evaluar_modelo(modelo, total, local=cliente.es_local)
        add("Proveedor", "ok" if cliente.activo() else "falta",
            f"{cliente.tipo} · {modelo}" + ("" if cliente.es_local else " · ⚠️ los datos salen del computador"),
            "" if cliente.activo() else "Revisa la clave de API o la instalación del programa.")

    # opcionales en la nube
    from .claude import claude_code_disponible, clave_anthropic
    add("Opcional: Claude Code", "ok" if claude_code_disponible() else "info",
        "Disponible (se puede usar Claude Haiku con tu sesión; los datos salen del computador)"
        if claude_code_disponible() else "No instalado (no es necesario).")
    add("Opcional: API de Anthropic", "ok" if clave_anthropic() else "info",
        "Clave encontrada (ANTHROPIC_API_KEY)" if clave_anthropic()
        else "Sin clave (no es necesaria; solo para usar Claude por API).")
    return r


SIMBOLO = {"ok": "✓", "aviso": "!", "falta": "✗", "info": "·"}


def como_texto(resultados: list[dict]) -> str:
    lineas = []
    for x in resultados:
        lineas.append(f" {SIMBOLO[x['estado']]} {x['area']}: {x['detalle']}")
        if x["como"]:
            lineas.append(f"     → {x['como']}")
    return "\n".join(lineas)


def hay_bloqueos(resultados: list[dict]) -> bool:
    return any(x["estado"] == "falta" for x in resultados)
