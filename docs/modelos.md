# ¿Qué modelo usar?

## Comparación con los datos de ejemplo

30 respuestas de `p1_estresor`, libro `estresores` (7 códigos), comparadas con la codificación humana (`codigos_humanos_p1`). Temperatura 0, semilla 42. Notebook con AMD Ryzen 7 5800U (gráficos integrados, **sin GPU dedicada**), 14 GB de RAM, Ollama 0.40.19, diciembre 2026.

| Modelo | Tamaño | Licencia | Kappa promedio | Coincidencia exacta | Segundos por respuesta |
|---|---|---|---|---|---|
| `qwen2.5:1.5b` | 1,0 GB | Apache 2.0 | 0,55 | 33% | ~6 |
| **`qwen2.5:3b`** (por defecto) | 1,9 GB | Qwen Research (uso no comercial) | **0,78** | 67% | **~6** |
| `llama3.2:3b` | 2,0 GB | Llama 3.2 Community | 0,71 | 37% | ~11 |
| `gemma3:4b` | 3,4 GB | Gemma Terms of Use | 0,79 | 57% | ~13 |
| `qwen3:4b` | 2,5 GB | Apache 2.0 | 0,84 | 73% | ~10 |
| `qwen3.5:4b` | 3,3 GB | Apache 2.0 | **0,87** | 70% | ~20 |
| `claude-haiku-5-5` ☁️ (vía Claude Code) | nube | comercial (Anthropic) | **0,96** | 90% | ~4 (USD 0,025 las 30) |

☁️ = en la nube: **los datos salen del computador**. Se incluye como referencia de qué tan lejos están los modelos locales pequeños de uno comercial: bastante más preciso, sobre todo en lo que hay que *inferir* (TIEMPO pasó de kappa 0,24 a 1,00), pero sin las garantías de privacidad ni la reproducibilidad exacta (no admite semilla).

Cómo reproducirlo: `uv run ejemplos/comparar_modelos.py qwen2.5:3b qwen3:4b …` (cada modelo deja su carpeta con registro en `resultados/`).

**Ojo con la lectura:**
- Son 30 respuestas: un par de casos mueven el kappa varias décimas. Sirve para orientarse, no como ranking definitivo.
- Los tiempos se midieron con el computador en uso y prioridad baja; en un computador más modesto pueden ser el doble.
- El kappa es contra **una** persona codificadora, que también puede equivocarse.

## Recomendación

- **Para empezar / computador modesto**: `qwen2.5:3b` (por defecto). Rápido y suficientemente bueno. Su licencia (Qwen Research) permite investigación no comercial; para otros usos, revisa la licencia.
- **Si quieres más precisión y tienes algo de paciencia**: `qwen3:4b` (licencia Apache 2.0, ~1,5 veces más lento).
- **El más preciso de la prueba**: `qwen3.5:4b` (~3 veces más lento).
- **Computador con 4-8 GB de RAM**: `qwen2.5:1.5b`, sabiendo que se equivoca bastante más. Valida con cuidado.
- **Con tarjeta gráfica o 16+ GB de RAM**: prueba modelos de 7-8B (ej. `qwen2.5:7b`, `qwen3:8b`).

Se cambia en la barra lateral de la aplicación (se descarga con un clic) o con `--modelo` en la línea de comandos.

## Lo que aprendimos al armar esto

1. **Reproducibilidad no es automática.** Con temperatura 0 y semilla fija, una réplica en el mismo computador coincidió solo en el 83% de las respuestas. La razón: Ollama reutiliza cálculos en caché de lo que se corrió antes, y eso cambia mínimamente los números. codificai ahora **recarga el modelo al inicio de cada codificación**; con eso, la réplica dio 100% idéntica, incluso con otras consultas entremedio. (Por eso la réplica **mide** la coincidencia en vez de suponerla.)
2. **Más texto en el libro no siempre es mejor.** Al redefinir TIEMPO y SOLE con descripciones largas (qué entra y qué no), `qwen2.5:3b` *empeoró* (kappa 0,78 → 0,63). Con una versión breve (`libros/estresores_v2.csv`) quedó igual (0,77): mejoró TIEMPO pero empeoró ECON. Hay que medir cada cambio.
3. **Los modelos pequeños pueden "dar vueltas"** y generar miles de tokens sin terminar. codificai pone un tope (512 tokens por respuesta); si se alcanza, esa fila queda marcada como error en vez de colgar el proceso.
4. **Inferir vs. leer literal.** El código que más falla (TIEMPO) es el que la persona codificadora *infiere* ("cuido a mi mamá en las tardes, entonces estudio de noche" → falta de tiempo). Los modelos pequeños son buenos con lo explícito y flojos con lo implícito.

## Para proponer categorías (inductivo)

Ahí la diferencia entre modelos se nota más: con las respuestas de `p2_afrontamiento`, `qwen3:4b` propuso categorías claras y distintas (actividad física, autocuidado emocional, apoyo social, gestión, apoyo profesional, relajación, evitación); `qwen2.5:3b` propuso categorías que se solapan. Como es **una sola consulta**, conviene usar el modelo más capaz para proponer y el rápido para codificar.

## Otros proveedores en la nube

Cualquier servicio compatible con OpenAI funciona con `--servidor openai --url … --modelo …` y la clave en `OPENAI_API_KEY`. Lo probamos con **NVIDIA** (`https://integrate.api.nvidia.com/v1`, plan gratuito): `nvidia/nemotron-3.5-lightning-30b-a3b` acertó las 3 respuestas de prueba (pero es lento: razona antes de responder) y `poolside/laguna-xs-2.1` 2 de 3. Ojo: el catálogo de NVIDIA cambia seguido (un modelo que funcionaba en noviembre fue dado de baja el 24 de noviembre de 2026). Si un modelo da error 404/410, elige otro.

## Otros servidores

Además de Ollama, funciona con **LM Studio** (interfaz gráfica para descargar modelos) o `llama.cpp server`: barra lateral → *Opciones avanzadas* → *Servidor: LM Studio / otro* (dirección por defecto `http://localhost:1234/v1`). El registro guarda igual el nombre del modelo y los parámetros, pero sin *digest*, así que la réplica no puede verificar que sea exactamente el mismo modelo.
