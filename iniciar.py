"""Inicia codificai: revisa que Ollama esté corriendo y abre la interfaz en el navegador.

Normalmente no se ejecuta a mano: lo llaman los lanzadores
`Iniciar-Windows.bat`, `Iniciar-Mac.command` e `iniciar-linux.sh`.
A mano: `uv run iniciar.py`
"""
from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests

from codificai.llm import MODELO_POR_DEFECTO, Cliente

AQUI = Path(__file__).parent
SISTEMA = platform.system()  # 'Windows', 'Darwin' (Mac) o 'Linux'


def ollama_responde() -> bool:
    return Cliente().activo()


def intentar_abrir_ollama() -> bool:
    """Si Ollama está instalado pero apagado, intenta encenderlo."""
    print("· Ollama no responde; intento iniciarlo…")
    try:
        if SISTEMA == "Darwin" and Path("/Applications/Ollama.app").exists():
            subprocess.Popen(["open", "-a", "Ollama"])
        elif SISTEMA == "Windows":
            app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
            if app.exists():
                subprocess.Popen([str(app)])
            elif shutil.which("ollama"):
                subprocess.Popen(["ollama", "serve"], creationflags=0x08000000)  # sin ventana
            else:
                return False
        elif shutil.which("ollama"):
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            return False
    except OSError:
        return False
    for _ in range(20):
        time.sleep(1)
        if ollama_responde():
            return True
    return False


def puerto_libre(inicio=8501) -> int:
    for p in range(inicio, inicio + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return inicio


def main():
    for flujo in (sys.stdout, sys.stderr):  # consolas de Windows antiguas: no caerse por un emoji
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    print("=" * 60)
    print("  codificai · respuestas abiertas con IA local")
    print("=" * 60)

    if ollama_responde() or intentar_abrir_ollama():
        print("✓ Ollama está funcionando")
        c = Cliente()
        if not c.modelo_disponible():
            print(f"· El modelo {MODELO_POR_DEFECTO} no está descargado todavía.")
            print("  Puedes descargarlo desde la barra lateral de la aplicación (botón ⬇).")
    else:
        print("✗ No encontré Ollama. La aplicación abrirá igual, pero para codificar necesitas:")
        print("  1. Descargar Ollama desde https://ollama.com/download e instalarlo")
        print("  2. Abrirlo y volver a ejecutar este lanzador")
        try:
            webbrowser.open("https://ollama.com/download")
        except Exception:  # noqa: BLE001
            pass

    puerto = puerto_libre()
    url = f"http://localhost:{puerto}"
    print(f"· Abriendo la aplicación en {url} …")
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(AQUI / "app.py"),
         "--server.headless=true", f"--server.port={puerto}",
         "--server.address=localhost", "--browser.gatherUsageStats=false"],
        cwd=AQUI)
    for _ in range(60):
        try:
            if requests.get(url, timeout=1).ok:
                break
        except requests.RequestException:
            time.sleep(0.5)
    webbrowser.open(url)
    print()
    print(f"  ✓ Listo. Si el navegador no se abrió, copia esta dirección: {url}")
    print("  Para cerrar codificai, cierra esta ventana (o presiona Ctrl+C).")
    print()
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


if __name__ == "__main__":
    main()
