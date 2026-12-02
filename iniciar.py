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

from codificai import diagnostico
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


def preguntar(texto: str, por_defecto: bool = True) -> bool:
    """Pregunta sí/no en la terminal (si no hay terminal interactiva, usa el valor por defecto)."""
    if not sys.stdin or not sys.stdin.isatty():
        return por_defecto
    opciones = "[S/n]" if por_defecto else "[s/N]"
    try:
        r = input(f"  {texto} {opciones} ").strip().lower()
    except EOFError:
        return por_defecto
    return por_defecto if not r else r.startswith("s") or r.startswith("y")


def ofrecer_ollama() -> bool:
    """Ollama no responde: intenta encenderlo o explica/ofrece cómo instalarlo."""
    if diagnostico.ollama_instalado():
        if intentar_abrir_ollama():
            return True
        print("✗ Ollama está instalado pero no pude encenderlo.")
        print(f"  → {diagnostico.ABRIR_OLLAMA[SISTEMA]}")
        return False
    print("✗ Falta Ollama, el programa que corre los modelos de lenguaje en tu computador.")
    if SISTEMA == "Linux" and shutil.which("curl"):
        if preguntar("¿Instalarlo ahora con el instalador oficial? (pedirá tu contraseña)", False):
            subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True)
            return intentar_abrir_ollama() or ollama_responde()
    print(f"  → {diagnostico.INSTALAR_OLLAMA[SISTEMA]}")
    print("    Luego vuelve a abrir este lanzador. (La aplicación abrirá igual, pero sin modelo.)")
    try:
        webbrowser.open("https://ollama.com/download")
    except Exception:  # noqa: BLE001
        pass
    return False


def ofrecer_modelo() -> None:
    """Ollama funciona: revisa que haya un modelo adecuado para este computador."""
    ram = diagnostico.ram_gb()[0]
    modelo = MODELO_POR_DEFECTO
    estado, msg = diagnostico.evaluar_modelo(modelo, ram)
    if estado == "falta":
        print(f"! {msg}")
        modelo = diagnostico.modelo_recomendado(ram)
    c = Cliente(modelo=modelo)
    if c.modelo_disponible():
        print(f"✓ Modelo {modelo} listo")
        return
    print(f"· El modelo {modelo} no está descargado (es una sola vez, necesita internet).")
    if preguntar(f"¿Descargarlo ahora? ({'~1 GB' if '1.5b' in modelo else '~2 GB'})", True):
        ultimo = [""]

        def avance(estado, frac):
            linea = f"\r    {estado[:40]:<40} {'' if frac is None else f'{100 * frac:5.1f}%'}"
            if linea != ultimo[0]:
                print(linea, end="", flush=True)
                ultimo[0] = linea
        try:
            c.descargar_modelo(avance)
            print(f"\n✓ Modelo {modelo} descargado")
        except Exception as e:  # noqa: BLE001
            print(f"\n✗ No se pudo descargar: {e}\n  También puedes hacerlo desde la aplicación (barra lateral).")
    else:
        print("  Puedes descargarlo después desde la barra lateral de la aplicación (botón ⬇).")


def main():
    for flujo in (sys.stdout, sys.stderr):  # consolas de Windows antiguas: no caerse por un emoji
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    print("=" * 64)
    print("  codificai · respuestas abiertas con modelos de lenguaje")
    print("=" * 64)

    # 1) ¿este computador puede? (memoria, disco, librerías)
    ram, _ = diagnostico.ram_gb()
    if ram is not None:
        print(f"· Memoria: {ram} GB · Procesador: {os.cpu_count()} núcleos"
              + (f" · {diagnostico.aceleracion()}" if diagnostico.aceleracion() else ""))
        if ram < 4:
            print("! Con menos de 4 GB de RAM los modelos locales no son realistas. Puedes usar la "
                  "interfaz con un proveedor en la nube (ver docs/requisitos.md).")
    libre = shutil.disk_usage(AQUI).free / 1024 ** 3
    if libre < diagnostico.DISCO_MINIMO_GB:
        print(f"! Solo hay {libre:.1f} GB libres en el disco; un modelo necesita ~2-4 GB.")

    # 2) Ollama y modelo
    if ollama_responde() or ofrecer_ollama():
        print("✓ Ollama está funcionando")
        ofrecer_modelo()
    print("· Requisitos y modos de uso: docs/requisitos.md · Diagnóstico: pestaña ❓ Ayuda")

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
