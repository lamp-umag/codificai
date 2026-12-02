# 🧩 codificai

**Codificar respuestas abiertas con un modelo de lenguaje que corre en tu propio computador.**

Tienes una tabla (CSV o Excel) con una pregunta abierta: *"¿Qué es lo que más te ha estresado este semestre?"*. codificai le pide a un modelo de lenguaje local que lea cada respuesta y la clasifique, y te devuelve **la misma tabla con variables nuevas** (0/1) que indican a qué categorías pertenece cada caso. Esas variables las analizas después en jamovi, SPSS, R o Excel, como cualquier otra.

```
id  p1_estresor                                   →  p1_estresor_llm_ACAD  _ECON  _FAM  ...  _codigos
2   "La plata. Tuve que tomar un segundo trabajo…"        0                1      0          ECON;TIEMPO
3   "Mi mamá se enfermó y me toca cuidarla…"              0                0      1          FAM;TIEMPO
```

- **Deductivo**: ya tienes un libro de códigos y quieres aplicarlo.
- **Inductivo**: no tienes categorías; el modelo **propone** un borrador a partir de los datos, tú lo revisas y editas, y luego se aplica.
- **Validar**: comparas con tu propia codificación humana (kappa de Cohen, desacuerdos para discutir).
- **Reproducible**: cada ejecución deja un **registro** (modelo exacto, semilla, temperatura, prompt, libro, huella de los datos) que permite **replicarla** y un párrafo listo para la sección de Método.
- **Audio**: transcribe entrevistas o respuestas de voz con **Whisper**, ajustado al castellano de Chile, y codifícalas igual.
- **Dos formas de uso**: una **interfaz gráfica** (no necesitas programar) y una **librería de Python / línea de comandos** (y un ejemplo en R).

![Pestaña de validación: kappa por código contra la codificación humana](docs/captura_validar.png)

> 🔒 **Tus datos no salen de tu computador.** Nada se envía a internet: ni a OpenAI, ni a Google, ni a nadie. Esto importa para comités de ética, consentimientos informados y datos sensibles.

---

## Instalación (3 pasos, ~15 minutos la primera vez)

> 💡 **Hazlo antes del taller** y con buena conexión: se descargan ~3 GB en total (programas + modelo). Después funciona sin internet.

**Requisitos:** Windows 10/11, macOS 12 o superior, o Linux. Al menos **8 GB de RAM** (con 4 GB funciona el modelo pequeño). No necesitas tarjeta gráfica.

### Paso 1 — Descarga este proyecto

Arriba en esta página: botón verde **`<> Code`** → **Download ZIP**. Descomprime la carpeta donde quieras (por ejemplo, en Documentos).

*(Si usas git: `git clone` de este repositorio.)*

### Paso 2 — Instala Ollama (el "motor" que corre los modelos)

| Sistema | Qué hacer |
|---|---|
| **Windows** | Descarga el instalador desde [ollama.com/download](https://ollama.com/download) y ejecútalo. Quedará una llamita 🦙 junto al reloj. |
| **Mac** | Descarga desde [ollama.com/download](https://ollama.com/download), abre el archivo descargado y arrastra **Ollama** a Aplicaciones. Ábrelo una vez (aparece una llamita 🦙 arriba). |
| **Linux** | En una terminal: `curl -fsSL https://ollama.com/install.sh \| sh` |

### Paso 3 — Abre codificai

| Sistema | Qué hacer |
|---|---|
| **Windows** | Doble clic en **`Iniciar-Windows.bat`**. Si aparece "Windows protegió su PC": *Más información* → *Ejecutar de todas formas*. |
| **Mac** | Doble clic en **`Iniciar-Mac.command`**. Si dice que no se puede abrir: **clic derecho → Abrir → Abrir**. |
| **Linux** | En una terminal, dentro de la carpeta: `./iniciar-linux.sh` |

La **primera vez** el lanzador instala [uv](https://docs.astral.sh/uv/) (un administrador de Python), descarga Python y las librerías necesarias (unos minutos). Después se abre el navegador con la aplicación.

En la aplicación, barra lateral izquierda: si el modelo dice **⬇ qwen2.5:3b**, presiona **Descargar** (~2 GB, una sola vez). Cuando diga **✅ Listo**, ya puedes trabajar.

<details>
<summary><b>¿Algo no funcionó?</b> (problemas frecuentes)</summary>

| Problema | Solución |
|---|---|
| "No encuentro el modelo de lenguaje" | Ollama no está abierto. Ábrelo (Windows/Mac: busca "Ollama" en el menú) y presiona **Reintentar**. |
| La ventana negra se cierra sola (Windows) | Abre la carpeta, escribe `cmd` en la barra de direcciones, Enter, y escribe `Iniciar-Windows.bat` para ver el error. |
| Mac: "no se puede abrir porque es de un desarrollador no identificado" | Clic derecho sobre el archivo → **Abrir**. |
| Mac: "permiso denegado" | En Terminal: `chmod +x ` (con espacio) y arrastra el archivo `Iniciar-Mac.command` a la ventana; Enter. |
| Muy lento (más de 20 s por respuesta) | Elige `qwen2.5:1.5b` en la barra lateral, cierra otros programas pesados (Chrome con muchas pestañas). |
| "uv no se reconoce" (Windows) | Cierra la ventana y vuelve a hacer doble clic (el PATH se actualiza al abrir una nueva). |
| El navegador no se abrió | Copia la dirección que aparece en la ventana negra (ej. `http://localhost:8501`) en tu navegador. |

</details>

---

## Uso con la interfaz gráfica

1. **① Datos** — usa los datos de ejemplo o sube tu CSV/Excel. Elige la columna con las respuestas abiertas y escribe el texto de la pregunta.
2. **② Libro de códigos** —
   - *Deductivo*: carga el libro de ejemplo, sube el tuyo (CSV/Excel con columnas `codigo`, `nombre`, `descripcion`, `ejemplos`) o créalo ahí mismo.
   - *Inductivo*: presiona **🌱 Proponer categorías**; el modelo sugiere un borrador que **tú editas** (renombrar, fusionar, borrar, agregar).
3. **③ Codificar** — primero **🧪 Probar con 3 respuestas**; si se ve bien, **▶️ Codificar todas**. Descarga el **📦 paquete reproducible** (o solo el CSV / Excel).
4. **④ Validar** — si codificaste a mano algunas respuestas, compara (kappa por código y lista de desacuerdos).
5. **🔁 Replicar** — sube el registro de una ejecución anterior (tuya o de un/a colega) y repítela.
6. **🎙️ Audio** — graba con el micrófono o sube audios; Whisper los transcribe; usa el texto como datos.

## Uso con código

Todo lo que hace la interfaz está disponible como librería de Python y como comando. Abre una terminal **en la carpeta del proyecto**:

```bash
uv run codificai estado                       # ¿está todo listo?

# Codificación deductiva (crea resultados/FECHA_p1_estresor/ con datos, libro, registro y LEEME)
uv run codificai codificar datos/encuesta_bienestar.csv --columna p1_estresor \
    --libro libros/estresores.csv --pregunta "¿Qué es lo que más te ha estresado este semestre?"

# Codificación inductiva: proponer un libro de códigos desde los datos
uv run codificai proponer datos/encuesta_bienestar.csv --columna p2_afrontamiento \
    --pregunta "¿Qué haces cuando te sientes sobrepasado/a?"

# Validar contra codificación humana
uv run codificai validar resultados/<carpeta>/datos_codificados.csv \
    --humano codigos_humanos_p1 --llm p1_estresor_llm_codigos --texto p1_estresor

# Replicar una ejecución a partir de su registro
uv run codificai replicar resultados/<carpeta>/registro.json --datos datos/encuesta_bienestar.csv

# Transcribir audios (un archivo o una carpeta completa)
uv run codificai transcribir mis_audios/ --whisper small

# Comparar modelos contra la codificación humana
uv run ejemplos/comparar_modelos.py qwen2.5:3b llama3.2:3b gemma3:4b
```

Opciones comunes: `--modelo`, `--temperatura` (0 por defecto), `--semilla` (42 por defecto), `--contexto`. Ayuda: `uv run codificai codificar --help`.

En Python (ver [`ejemplos/01_codificar.py`](ejemplos/01_codificar.py), paso a paso, y el cuaderno [`ejemplos/tutorial.ipynb`](ejemplos/tutorial.ipynb)):

```python
import codificai as cai
from codificai import registro

datos = cai.leer_tabla("datos/encuesta_bienestar.csv")
libro = cai.leer_libro("libros/estresores.csv")
modelo = cai.Cliente("qwen2.5:3b", temperatura=0, semilla=42)

codificado = cai.codificar_tabla(datos, "p1_estresor", libro, modelo,
                                 pregunta="¿Qué es lo que más te ha estresado este semestre?")
reg = registro.de_codificacion(datos, codificado, "p1_estresor", libro, modelo)
registro.guardar_paquete("resultados/mi_corrida", reg, {"datos_codificados.csv": codificado}, libro)
```

En R: [`ejemplos/02_codificar.R`](ejemplos/02_codificar.R) muestra la misma idea llamando directamente a Ollama (con `httr2`), y cómo analizar los resultados.

Jupyter (opcional): `uv run --extra cuadernos jupyter lab`

---

## Reproducibilidad

Cada ejecución produce una carpeta (o un `.zip` en la interfaz) con:

| Archivo | Contenido |
|---|---|
| `datos_codificados.csv` | tu tabla + las variables nuevas |
| `libro_de_codigos.csv` | el libro usado |
| `registro.json` | **todo para replicar**: modelo y su *digest* (huella exacta de los pesos), versión de Ollama, temperatura, semilla, contexto, prompt del sistema, plantilla del prompt, esquema JSON, libro, huella SHA-256 de los datos, versiones de Python/codificai/sistema, códigos asignados por fila, validación (si la hiciste) y, si el libro lo propuso el modelo, el registro de esa propuesta y si el equipo lo editó |
| `LEEME.md` | resumen legible y **párrafo para la sección de Método** |

Para replicar: `uv run codificai replicar registro.json --datos <la misma tabla>` o pestaña **🔁 Replicar**. La réplica verifica que los datos sean idénticos (huella), avisa si el modelo instalado es otra versión (digest distinto) y reporta el % de respuestas con códigos idénticos y el kappa entre original y réplica.

**¿Qué tan exacto es?** Con temperatura 0 y semilla fija, el mismo modelo en la misma versión de Ollama y el mismo computador da resultados idénticos. (Para lograrlo, codificai recarga el modelo al inicio de cada codificación: sin eso, lo que se corrió antes quedaba en caché y una réplica coincidió solo en el 83%; ver [docs/modelos.md](docs/modelos.md).) En otro hardware (otro procesador, tarjeta gráfica vs. CPU) pueden aparecer diferencias pequeñas por aritmética de punto flotante; por eso la réplica no asume, **mide**. El registro **no** incluye el texto de las respuestas (solo su huella), así que se puede compartir; ojo con los *ejemplos* de un libro propuesto por el modelo, que pueden ser citas textuales.

Las transcripciones de Whisper también dejan registro (modelo, temperatura 0, beam 5, prompt, huella de cada audio).

El software también queda fijo: `uv.lock` registra la versión exacta de cada librería de Python y `.python-version` la de Python, así que quien descargue el mismo repositorio (idealmente la misma versión etiquetada) instala exactamente lo mismo.

---

## Tus propios datos

- **Una fila por caso**, una columna por variable. La primera fila son los nombres de columnas.
- CSV con coma o con punto y coma (el que guarda Excel en español) y Excel `.xlsx`: todos funcionan.
- El **libro de códigos** es otra tabla con columnas `codigo` (corto, sin espacios: será parte del nombre de la variable), `nombre`, `descripcion` y opcionalmente `ejemplos`. **La calidad de la codificación depende mucho de las descripciones**: escríbelas como para un/a ayudante nuevo/a, diciendo qué entra *y qué no*.
- Para validar, agrega una columna con tu codificación a mano: códigos separados por `;` (ej. `ACAD;ECON`), vacío = ningún código.

## ¿Qué modelo usar?

Por defecto **`qwen2.5:3b`** (~2 GB): rápido en computadores sin tarjeta gráfica (~6 s por respuesta) y con kappa 0,78 contra la codificación humana en los datos de ejemplo. Si quieres más precisión: **`qwen3:4b`** (kappa 0,84, ~1,5 veces más lento). Ver [docs/modelos.md](docs/modelos.md) para la comparación con la codificación humana de los datos de ejemplo y alternativas (más pequeños para computadores modestos, más grandes si tienes 16 GB de RAM o GPU).

También funciona con **LM Studio** u otro servidor compatible con OpenAI (barra lateral → Opciones avanzadas → Servidor).

## Buenas prácticas (y límites)

- El modelo es **un/a codificador/a más**, no la verdad. Valida con una muestra codificada a mano y **reporta el acuerdo**.
- Mira los **desacuerdos**: suelen revelar descripciones ambiguas en el libro. Ajusta y vuelve a correr (cada corrida queda registrada).
- Los modelos pequeños se equivocan más con ironía, respuestas muy cortas y modismos. Revisa esos casos.
- Codificación inductiva = **borrador**. La interpretación teórica sigue siendo tuya.
- No lo uses para decisiones sobre personas individuales (diagnóstico, selección).

## Estructura

```
codificai/
├── Iniciar-Windows.bat · Iniciar-Mac.command · iniciar-linux.sh   ← lanzadores (doble clic)
├── app.py                 interfaz gráfica (Streamlit)
├── iniciar.py             revisa Ollama y abre la interfaz
├── codificai/             la librería
│   ├── llm.py             conexión con Ollama / LM Studio (temperatura, semilla, salida JSON)
│   ├── codificar.py       codificación deductiva (prompt + esquema)
│   ├── emergente.py       propuesta inductiva de categorías
│   ├── validar.py         kappa de Cohen, desacuerdos
│   ├── registro.py        registro reproducible, paquete, réplica, párrafo de Método
│   ├── audio.py           Whisper (faster-whisper) con vocabulario chileno
│   ├── datos.py           leer/guardar CSV y Excel sin problemas de formato
│   └── cli.py             comandos `uv run codificai …`
├── datos/encuesta_bienestar.csv   30 casos ficticios (con codificación humana de p1)
├── libros/                        libros de códigos de ejemplo (v1 y v2)
├── ejemplos/              Python paso a paso, cuaderno Jupyter, R, comparación de modelos
├── docs/                  ayuda, modelos
└── TALLER.md              guía para quien dicta el taller
```

## Licencia

MIT. Los modelos de lenguaje tienen sus propias licencias (ver [docs/modelos.md](docs/modelos.md)). Los datos de ejemplo son ficticios.
