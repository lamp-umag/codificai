# Cómo está hecho codificai (para quien quiera leer o modificar el código)

La idea central es pequeña: **por cada respuesta se arma un texto (prompt) con la pregunta, el libro de códigos y la respuesta, se le pide al modelo un JSON con una forma fija, y se convierte en columnas.** Todo lo demás es registro, interfaz y comodidad.

```
             ┌──────────────┐     prompt + esquema JSON      ┌──────────────────────┐
 datos ────▶ │ codificar.py │ ─────────────────────────────▶ │ llm.py  (Cliente)    │──▶ Ollama (local)
 libro ────▶ │              │ ◀───────────────────────────── │  chat_json()         │──▶ OpenAI/NVIDIA/LM Studio
             └──────┬───────┘   {"justificacion","codigos"}  │                      │──▶ claude.py (Claude)
                    │                                        └──────────────────────┘
                    ▼
             bitacora.py ──▶ reg/<proyecto>/AAAA-MM-DD-HH-MM-SS_<tipo>_{meta.json, resultado.csv}
             registro.py ──▶ qué va en el meta (modelo+digest, parámetros, prompt, huellas), réplica, párrafo de Método
```

## Módulos (`codificai/`)

| Archivo | Qué hace | Para mirar primero |
|---|---|---|
| `llm.py` | `Cliente`: habla con el modelo. `chat_json(mensajes, esquema)` devuelve un dict. Soporta Ollama, servidores compatibles con OpenAI (local o nube) y Claude. | `Cliente.chat_json`, `_chat_ollama` |
| `claude.py` | Claude por API (SDK oficial `anthropic`) o por Claude Code (`claude -p`). | `chat_json_claude_code` |
| `libro.py` | El libro de códigos: leer/escribir tablas, normalizar códigos, formatearlo para el prompt. | `como_texto` |
| `codificar.py` | Codificación deductiva: arma el prompt, el esquema (que solo admite códigos del libro), codifica fila a fila, registra, retoma, estima tiempo. | `construir_mensajes`, `codificar_tabla` |
| `emergente.py` | Codificación inductiva: muestra aleatoria de respuestas → el modelo propone categorías. | `proponer_libro`, `muestra_sugerida` |
| `validar.py` | Kappa de Cohen por código, precisión/sensibilidad, desacuerdos. | `comparar` |
| `bitacora.py` | La carpeta `reg/`: una `Solicitud` = un `_meta.json` + un `_resultado`; historial; copias de datos. | `Solicitud` |
| `registro.py` | Contenido del meta (entorno, modelo y digest, parámetros), réplica, paquetes .zip, párrafo para Método. | `meta_codificacion`, `replicar_codificacion` |
| `diagnostico.py` | Revisa RAM, disco, Ollama, modelos; dice qué modo es realista y cómo arreglar lo que falta. | `revisar`, `evaluar_modelo` |
| `datos.py` | Leer CSV (`,` o `;`, UTF-8 o Windows-1252) y Excel; exportar para Excel en español. | `leer_tabla` |
| `cli.py` | Los comandos `uv run codificai …` (cada uno es una función `cmd_…` corta). | `main` |

Fuera del paquete: `app.py` (interfaz Streamlit; cada pestaña llama a las mismas funciones), `iniciar.py` (lanzador con diagnóstico) y `tests/` (pruebas con un "modelo falso" que responde por palabras clave: no necesitan Ollama).

## Decisiones que importan para la investigación

1. **Salida restringida por esquema.** El modelo no puede inventar códigos: el JSON Schema enumera solo los del libro (`construir_esquema`). Primero se pide la justificación y después los códigos, para que "piense" antes de elegir.
2. **Temperatura 0, semilla fija, recarga del modelo** al inicio de cada codificación (`cliente.liberar_memoria()`): sin la recarga, la caché de Ollama hacía variar resultados entre corridas.
3. **Tope de tokens** (`max_tokens`): un modelo pequeño que "da vueltas" se corta y la fila queda marcada como error, en vez de colgar todo.
4. **Registro fila a fila**: `_resultado.csv` se escribe apenas termina cada respuesta; por eso se puede retomar.
5. **Huellas SHA-256** de los datos (y digest del modelo): permiten verificar que una réplica usa exactamente lo mismo.
6. **Nada de texto de participantes en el meta**: solo huellas y la plantilla del prompt (con `{RESPUESTA}`). Los datos viven en `_resultado.csv` y `entradas/`, que son locales.

## Cómo extender

- **Otro proveedor de modelos**: agrega un `tipo` en `llm.py` (`TIPOS`) y una rama en `chat_json` que devuelva un dict. Nada más cambia.
- **Otro tipo de tarea** (por ejemplo, puntuar intensidad 1-5): copia `codificar.py`, cambia `construir_mensajes` y `construir_esquema` (p. ej. `{"type": "integer", "minimum": 1, "maximum": 5}`) y registra con `bitacora.Solicitud("mi_tarea")`.
- **Correr las pruebas**: `uv run pytest`.
