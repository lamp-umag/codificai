# Requisitos por modo de uso

Revisa tu computador con el lanzador, con `uv run codificai estado` o en **❓ Ayuda → Diagnóstico**. Ahí se aplican estas mismas reglas.

## Siempre

| | Mínimo | Notas |
|---|---|---|
| Sistema | Windows 10/11, macOS 12+, Linux | |
| Disco libre | 5 GB | Python + librerías (~1 GB) + un modelo (1-3 GB) |
| Internet | Solo para instalar y descargar modelos | Después funciona sin conexión (salvo los modos en la nube) |
| Python | Lo instala `uv` automáticamente | No necesitas instalar Python a mano |

## Modos

| Modo | Modelo | RAM total mínima | RAM cómoda | Tiempo por respuesta* | Notas |
|---|---|---|---|---|---|
| Local mínimo | `qwen2.5:1.5b` | 4 GB | 6 GB | ~6 s | Bastante menos preciso (kappa 0,55). Para computadores modestos. |
| **Local rápido** (por defecto) | `qwen2.5:3b` | 6 GB | 8 GB | ~6 s | Buen punto de partida (kappa 0,78). |
| Local preciso | `qwen3:4b` | 8 GB | 12 GB | ~10 s | Kappa 0,84. Mejor para **proponer categorías**. |
| Local preciso+ | `qwen3.5:4b` | 8 GB | 12 GB | ~20 s | Kappa 0,87. |
| Local grande | `qwen2.5:7b`, `qwen3:8b` | 12 GB | 16 GB | 2-3 veces más lento sin GPU | Vale la pena con tarjeta gráfica. |
| Nube: Claude Code | `claude-haiku-5-5` | cualquiera | | ~4 s | Kappa 0,96. Requiere Claude Code instalado y con sesión. **Los datos salen del computador.** |
| Nube: API | Claude, OpenAI, otros | cualquiera | | depende | Requiere clave de API (de pago). **Los datos salen del computador.** |

\* Medido en un notebook con Ryzen 7 5800U sin tarjeta gráfica dedicada. En computadores más modestos puede ser el doble. Usa **⏱️ Estimar tiempo** para saberlo en el tuyo.

**"RAM total"** es la memoria del computador. Con la mínima, cierra otros programas (sobre todo navegadores con muchas pestañas). Bajo la mínima, el modelo puede no cargar o volverse muy lento: codificai te avisa y sugiere una alternativa.

## Tarjeta gráfica

No es necesaria. Si tienes una NVIDIA con 6+ GB, o un Mac con chip Apple (M1/M2/M3/M4), Ollama la usa automáticamente y todo es varias veces más rápido.

## Cuánto tarda una tarea completa

Respuestas × segundos por respuesta, más ~10-20 s de carga del modelo al inicio. Por ejemplo, 500 respuestas con `qwen2.5:3b` ≈ 50 min. Las tareas largas se pueden dejar corriendo: si se cortan, se **retoman** desde donde quedaron (🗂️ Historial).

## Audio

La transcripción de audio está en la herramienta hermana [cachai](https://github.com/lamp-umag/cachai), con sus propios requisitos.
