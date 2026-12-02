# 🧩 codificai

**Codificar respuestas abiertas con modelos de lenguaje, idealmente en tu propio computador.**

Tienes una tabla (CSV o Excel) con una pregunta abierta, por ejemplo *"¿Qué es lo que más te ha estresado este semestre?"*. codificai le pide a un modelo de lenguaje que lea cada respuesta y la clasifique, y te devuelve **la misma tabla con variables nuevas** (0/1) que indican a qué categorías pertenece cada caso. Esas variables las analizas después en jamovi, SPSS, R o Excel, como cualquier otra.

```
id  p1_estresor                                   →  p1_estresor_llm_ACAD  _ECON  _FAM  ...  _codigos
2   "La plata. Tuve que tomar un segundo trabajo…"        0                1      0          ECON;TIEMPO
3   "Mi mamá se enfermó y me toca cuidarla…"              0                0      1          FAM;TIEMPO
```

- **Deductivo**: ya tienes un libro de códigos y quieres aplicarlo.
- **Inductivo**: el modelo **propone** categorías a partir de una muestra de respuestas; tú las revisas y editas, y luego se aplican.
- **Validar**: comparas con tu propia codificación humana (kappa de Cohen, lista de desacuerdos).
- **Todo queda registrado** en `reg/<proyecto>/`: qué se pidió, cómo y qué salió. Si algo se corta, se **retoma** desde donde quedó.
- **Reproducible**: modelo exacto (su huella), semilla, temperatura, prompt, libro y huella de los datos; cualquiera puede **replicar** y medir cuánto coincide. Incluye un párrafo listo para la sección de Método.
- **Estimar tiempo** antes de lanzar una tarea larga.
- **Dos formas de uso**: una **interfaz gráfica** (no necesitas programar, y cada botón muestra el código de Python equivalente) y una **librería de Python / línea de comandos** (más un ejemplo en R).
- ¿Tienes **audios** (entrevistas, respuestas de voz)? Transcríbelos primero con [**cachai**](https://github.com/lamp-umag/cachai), la herramienta hermana. Usa Whisper, con corrección opcional de español chileno.

![Pestaña de validación: kappa por código contra la codificación humana](docs/captura_validar.png)

> 🔒 **Con Ollama (por defecto), tus datos no salen de tu computador.** Importa para comités de ética, consentimientos informados y datos sensibles. Opcionalmente se puede usar Claude (Anthropic) u otros servicios en la nube; la interfaz te pide confirmación explícita y el registro deja constancia de adónde se enviaron los datos.

---

## Requisitos (resumen)

| Modo | Necesitas | Computador |
|---|---|---|
| **Local rápido** (`qwen2.5:3b`, por defecto) | Ollama + 2 GB de modelo | 8 GB de RAM (funciona justo con 6) |
| **Local preciso** (`qwen3:4b`, `qwen3.5:4b`) | Ollama + 3 GB de modelo | 12 GB de RAM |
| **Local mínimo** (`qwen2.5:1.5b`) | Ollama + 1 GB de modelo | 4-6 GB de RAM (menos preciso) |
| **Nube** (Claude Haiku, NVIDIA, OpenAI…) | Claude Code con sesión iniciada, o una clave de API, e internet | Cualquiera |

Más ~1 GB para Python y las librerías, y 5 GB libres en el disco. No hace falta tarjeta gráfica. Detalle y tiempos en **[docs/requisitos.md](docs/requisitos.md)**. El lanzador y `uv run codificai estado` revisan tu computador, te dicen qué falta y qué modo es realista.

## Instalación (3 pasos, ~15 minutos la primera vez)

> 💡 **Hazlo antes del taller** y con buena conexión: se descargan ~3 GB (programas + modelo). Después funciona sin internet.

### Paso 1: descarga este proyecto

Arriba en esta página: botón verde **`<> Code`** → **Download ZIP**. Descomprime la carpeta donde quieras (por ejemplo, en Documentos). *(Con git: `git clone https://github.com/lamp-umag/codificai`.)*

### Paso 2: instala Ollama, el "motor" que corre los modelos

| Sistema | Qué hacer |
|---|---|
| **Windows** | Descarga el instalador desde [ollama.com/download](https://ollama.com/download) y ejecútalo. Quedará una llamita 🦙 junto al reloj. |
| **Mac** | Descarga desde [ollama.com/download](https://ollama.com/download), abre el archivo y arrastra **Ollama** a Aplicaciones. Ábrelo una vez. |
| **Linux** | En una terminal: `curl -fsSL https://ollama.com/install.sh \| sh` (el lanzador también te ofrece hacerlo). |

### Paso 3: abre codificai

| Sistema | Qué hacer |
|---|---|
| **Windows** | Doble clic en **`Iniciar-Windows.bat`**. Si aparece "Windows protegió su PC": *Más información* → *Ejecutar de todas formas*. |
| **Mac** | Doble clic en **`Iniciar-Mac.command`**. Si dice que no se puede abrir: **clic derecho → Abrir → Abrir**. |
| **Linux** | En una terminal, dentro de la carpeta: `./iniciar-linux.sh` |

El lanzador:
1. instala [uv](https://docs.astral.sh/uv/), que se encarga de Python y las librerías (solo la primera vez);
2. **revisa tu computador** (memoria, disco, Ollama) y te dice qué falta y dónde conseguirlo;
3. ofrece **descargar el modelo** adecuado para tu memoria;
4. abre la aplicación en el navegador.

<details>
<summary><b>¿Algo no funcionó?</b> (problemas frecuentes)</summary>

| Problema | Solución |
|---|---|
| "No encuentro Ollama" | Ollama no está abierto. Ábrelo (Windows/Mac: busca "Ollama" en el menú) y presiona **Reintentar**. |
| La ventana negra se cierra sola (Windows) | En la carpeta, escribe `cmd` en la barra de direcciones, Enter, y luego `Iniciar-Windows.bat` para ver el error. |
| Mac: "desarrollador no identificado" | Clic derecho sobre el archivo → **Abrir**. |
| Mac: "permiso denegado" | En Terminal: `chmod +x ` (con espacio), arrastra `Iniciar-Mac.command` a la ventana, Enter. |
| Muy lento (más de 20 s por respuesta) | Usa **⏱️ Estimar tiempo**; prueba `qwen2.5:1.5b`; cierra programas pesados. |
| "uv no se reconoce" (Windows) | Cierra la ventana y vuelve a hacer doble clic. |
| El navegador no se abrió | Copia la dirección que muestra la ventana (ej. `http://localhost:8501`) en tu navegador. |
| ¿Qué me falta? | Pestaña **❓ Ayuda → Diagnóstico**, o `uv run codificai estado`. |

</details>

---

## Uso con la interfaz gráfica

En la barra lateral eliges el **📁 proyecto** (cada uno con su carpeta `reg/<proyecto>/`) y el **🧠 modelo**.

1. **① Datos**: usa los datos de ejemplo o sube tu CSV/Excel. Elige la columna con las respuestas y escribe el texto de la pregunta.
2. **② Libro de códigos**:
   - *Deductivo*: carga un libro incluido, sube el tuyo (columnas `codigo`, `nombre`, `descripcion`, `ejemplos`) o créalo ahí mismo.
   - *Inductivo*: elige cuántas respuestas lee el modelo (muestra aleatoria; el valor sugerido es lo que cabe en su memoria) y presiona **🌱 Proponer categorías**. Luego **edita** el borrador.
3. **③ Codificar**: **🧪 Probar con 3**, **⏱️ Estimar tiempo** (si quieres) y **▶️ Codificar todas**. Descarga el CSV, el Excel o el **📦 paquete reproducible**.
4. **④ Validar**: compara con tu codificación a mano y **📌 regístrala**.
5. **🔁 Replicar**: repite una codificación anterior (de este proyecto o de otra persona) y mide cuánto coincide.
6. **🗂️ Historial**: todo lo hecho en el proyecto; ver o descargar cada registro, usar un resultado como datos, y **▶️ Retomar** lo que quedó a medias.

Cada pestaña tiene un desplegable **🐍 Así se hace en Python** con el código equivalente, usando los valores que elegiste.

## Uso con código

Todo está disponible como librería de Python y como comando. En una terminal, **dentro de la carpeta del proyecto**:

```bash
uv run codificai estado                       # diagnóstico: ¿qué falta? ¿qué modelo conviene aquí?

uv run codificai codificar datos/encuesta_bienestar.csv --columna p1_estresor \
    --libro libros/estresores.csv --pregunta "¿Qué es lo que más te ha estresado este semestre?"

uv run codificai proponer datos/encuesta_bienestar.csv --columna p2_afrontamiento --muestra 30
uv run codificai historial                    # lo que se ha hecho (y lo interrumpido)
uv run codificai retomar reg/general/<fecha>_codificacion_meta.json
uv run codificai validar reg/general/<fecha>_codificacion_resultado.csv \
    --humano codigos_humanos_p1 --llm p1_estresor_llm_codigos
uv run codificai replicar reg/general/<fecha>_codificacion_meta.json --datos datos/encuesta_bienestar.csv
uv run codificai metodo reg/general/<fecha>_codificacion_meta.json    # párrafo para Método
uv run ejemplos/comparar_modelos.py qwen2.5:3b qwen3:4b               # comparar modelos
```

Opciones comunes: `--proyecto`, `--modelo`, `--servidor` (`ollama`, `openai`, `claude-code`, `anthropic`), `--temperatura` (0), `--semilla` (42), `--contexto`. Ayuda: `uv run codificai codificar --help`.

En Python (paso a paso en [`ejemplos/01_codificar.py`](ejemplos/01_codificar.py) y en el cuaderno [`ejemplos/tutorial.ipynb`](ejemplos/tutorial.ipynb)):

```python
import codificai as cai

datos = cai.leer_tabla("datos/encuesta_bienestar.csv")
libro = cai.leer_libro("libros/estresores.csv")
modelo = cai.Cliente("qwen2.5:3b", temperatura=0, semilla=42)

print(cai.estimar_tiempo(datos, "p1_estresor", libro, modelo))       # ¿cuánto tardará?
codificado = cai.codificar_tabla(datos, "p1_estresor", libro, modelo, proyecto="tesis",
                                 pregunta="¿Qué es lo que más te ha estresado este semestre?")
print(codificado.attrs["archivo_meta"])      # queda registrado en reg/tesis/
```

En R: [`ejemplos/02_codificar.R`](ejemplos/02_codificar.R) llama directamente a Ollama con `httr2`, registra en `reg/` con la misma convención y muestra cómo analizar los resultados. Jupyter (opcional): `uv run --extra cuadernos jupyter lab`. Para entender o modificar el código: [docs/arquitectura.md](docs/arquitectura.md).

### Proveedores en la nube (opcional)

Los datos **salen del computador**: úsalos solo si tu protocolo ético lo permite, o con datos de prueba o anonimizados.

| Proveedor | Cómo | Nota |
|---|---|---|
| Claude vía **Claude Code** | `--servidor claude-code --modelo claude-haiku-5-5` | Usa tu sesión de Claude Code; no necesitas clave. |
| Claude vía **API** | `--servidor anthropic --modelo claude-haiku-5-5`, con la clave en `ANTHROPIC_API_KEY` | Pago por uso. |
| **OpenAI / NVIDIA / otros** compatibles | `--servidor openai --url https://integrate.api.nvidia.com/v1 --modelo <modelo>`, con la clave en `OPENAI_API_KEY` | Las claves se leen de variables de entorno; **nunca** quedan en el registro. |

En la interfaz: barra lateral → *Proveedor*. Hay que marcar una casilla de confirmación antes de poder ejecutar.

---

## Registro de todo lo que se hace (`reg/`)

```
reg/
└── <proyecto>/
    ├── 2026-12-03-10-15-02_codificacion_meta.json      ← qué se pidió y cómo
    ├── 2026-12-03-10-15-02_codificacion_resultado.csv  ← lo que se obtuvo (se escribe fila a fila)
    ├── 2026-12-03-10-21-40_propuesta_meta.json
    ├── 2026-12-03-10-21-40_propuesta_resultado.csv     ← libro de códigos propuesto
    ├── ..._estimacion_…  ..._prueba_…  ..._validacion_…  ..._replica_…
    └── entradas/3fa8c1d2e4b5.csv                       ← copia de cada tabla usada (una vez, por huella)
```

- **Cada solicitud = 2 archivos**, con la fecha y hora de *inicio* al principio del nombre (se ordenan solos). Pedir lo mismo dos veces no es problema: queda con otra hora.
- El **`_meta.json`** guarda: tipo y estado (en curso / completa / interrumpida), modelo y su *digest* (huella exacta de los pesos), proveedor y si los datos salieron del computador, versión de Ollama, temperatura, semilla, contexto, prompt del sistema, plantilla del prompt, esquema JSON, libro de códigos, huella SHA-256 de los datos y ruta de su copia, versiones de Python y codificai, avance, duración, costo (en la nube), validación si la hiciste y, si el libro lo propuso el modelo, el registro de esa propuesta y si el equipo lo editó.
- **Si se corta** (cierras la ventana, se apaga el computador, Ctrl+C), lo avanzado no se pierde: **🗂️ Historial → ▶️ Retomar**, o `uv run codificai retomar <meta>`. En nuestra prueba, una codificación cortada en la fila 6 y retomada dio un resultado idéntico al de una corrida sin cortes.
- `reg/` es independiente de las descargas (.zip). **Contiene datos de participantes**: no se sube a git (está en `.gitignore`); trátala como tus datos.
- Se puede mover con la variable de entorno `CODIFICAI_REG`.

## Reproducibilidad

- **Temperatura 0, semilla fija, y el modelo se recarga al inicio de cada codificación.** Sin esto último, lo que se corrió antes quedaba en la caché de Ollama y una réplica coincidió solo en un 83%; con la recarga, 100% (ver [docs/modelos.md](docs/modelos.md)).
- **Replicar** verifica que los datos sean idénticos (huella), avisa si el modelo instalado es otra versión (digest distinto) y mide el % de respuestas con códigos idénticos y el kappa entre la original y la réplica. En otro hardware pueden aparecer diferencias pequeñas: por eso se mide en vez de suponer.
- **El software también queda fijo**: `uv.lock` registra la versión exacta de cada librería y `.python-version` la de Python.
- **Modelos en la nube**: los de Claude no aceptan semilla ni temperatura, y el proveedor puede cambiar su infraestructura. El registro lo anota y la réplica mide la diferencia.

## Tus propios datos

- **Una fila por caso**, una columna por variable. La primera fila trae los nombres de las columnas.
- CSV con coma o con punto y coma (como lo guarda Excel en español) y Excel `.xlsx`: todos funcionan.
- **Libro de códigos**: tabla con `codigo` (corto, sin espacios: será parte del nombre de la variable), `nombre`, `descripcion` y opcionalmente `ejemplos`. **La calidad depende mucho de las descripciones**: escríbelas como para un/a ayudante nuevo/a, diciendo qué entra *y qué no*.
- **Para validar**, agrega una columna con tu codificación a mano: códigos separados por `;` (ej. `ACAD;ECON`); una celda vacía significa ningún código.

## ¿Qué modelo usar?

Por defecto **`qwen2.5:3b`**: ~6 s por respuesta sin tarjeta gráfica, kappa 0,78 contra la codificación humana en los datos de ejemplo. Más precisos: **`qwen3:4b`** (0,84) y **`qwen3.5:4b`** (0,87), más lentos. En la nube, **Claude Haiku** llegó a 0,96 (~0,001 USD por respuesta), pero los datos salen del computador. Tabla completa en [docs/modelos.md](docs/modelos.md).

## Buenas prácticas (y límites)

- El modelo es **un/a codificador/a más**, no la verdad. Valida con una muestra codificada a mano y **reporta el acuerdo**.
- Mira los **desacuerdos**: suelen revelar descripciones ambiguas. Ajusta y vuelve a correr; cada corrida queda registrada.
- Los modelos pequeños se equivocan más con ironía, respuestas muy cortas, modismos y todo lo que hay que *inferir*.
- La codificación inductiva es un **borrador**: la interpretación teórica sigue siendo tuya.
- No lo uses para decisiones sobre personas individuales (diagnóstico, selección).

## Estructura

```
codificai/
├── Iniciar-Windows.bat · Iniciar-Mac.command · iniciar-linux.sh   ← lanzadores (doble clic)
├── iniciar.py             revisa el computador, ofrece instalar lo que falta, abre la interfaz
├── app.py                 interfaz gráfica (Streamlit)
├── codificai/             la librería (ver docs/arquitectura.md)
├── datos/encuesta_bienestar.csv   30 casos ficticios (con codificación humana de p1)
├── libros/                libros de códigos de ejemplo (v1 y v2)
├── ejemplos/              Python paso a paso, cuaderno Jupyter, R, comparación de modelos
├── tests/                 pruebas automáticas (uv run pytest)
├── docs/                  requisitos, modelos, arquitectura, ayuda
├── TALLER.md              guía para quien dicta el taller
└── reg/                   (se crea al usar) bitácora local; no se sube a git
```

## Licencia

MIT. Los modelos de lenguaje tienen sus propias licencias (ver [docs/modelos.md](docs/modelos.md)). Los datos de ejemplo son ficticios.
