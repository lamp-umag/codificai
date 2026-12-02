### ¿Cómo funciona?

1. Por cada respuesta, codificai le envía al modelo **la pregunta, el libro de códigos y la respuesta** (puedes ver el texto exacto en ③ → *Ver qué le enviamos al modelo*).
2. El modelo devuelve una **justificación breve** y **los códigos**. Su salida está *restringida*: solo puede elegir códigos que existan en tu libro.
3. Los códigos se convierten en variables 0/1 (`PREFIJO_CODIGO`), más una columna con la lista (`PREFIJO_codigos`) y otra con la justificación.

### Todo queda registrado (`reg/`)

Cada cosa que pides (probar, estimar, codificar, proponer, validar, replicar) deja **dos archivos** en `reg/<proyecto>/`, con la fecha y hora de inicio en el nombre: un `_meta.json` (qué se pidió y cómo) y un `_resultado` (lo que salió). Los ves en **🗂️ Historial**. Si una codificación se corta, ahí mismo la **retomas** desde donde quedó.

### ¿Cuánto va a tardar?

**⏱️ Estimar tiempo** (pestaña ③) codifica 3 respuestas al azar, mide la carga del modelo y el tiempo por respuesta, y calcula el total (y el costo, si es en la nube). Solo se ejecuta si lo pides.

### Reproducibilidad

- **Temperatura 0** y **semilla fija** (barra lateral → Opciones avanzadas), y el modelo se recarga al inicio de cada codificación: el mismo modelo con los mismos datos da el mismo resultado en el mismo computador.
- Cada codificación genera un **📦 paquete** con `registro.json`: modelo y su huella exacta (*digest*), versión de Ollama, parámetros, prompt, libro de códigos, huella de los datos y resultados. Con él, cualquiera puede **🔁 Replicar**.
- El `LEEME.md` del paquete trae un **párrafo para la sección de Método**.
- El registro no contiene el texto de las respuestas, solo una huella; los *ejemplos* de un libro propuesto por el modelo sí pueden ser citas textuales.

### Consejos para un buen libro de códigos

- Descripciones concretas: qué **entra** y qué **no entra** (ej. *"ECON: dinero, deudas, arriendo. No incluye la falta de tiempo por trabajar."*).
- Pocos códigos y bien distintos funcionan mejor que muchos parecidos.
- Usa **🧪 Probar con 3 respuestas** después de cada cambio.
- Mira los **desacuerdos** en ④: suelen mostrar dónde el libro es ambiguo.

### Velocidad

En un notebook sin tarjeta gráfica, `qwen2.5:3b` tarda ~6-12 s por respuesta: 30 respuestas ≈ 3-6 min, 500 respuestas ≈ 1-2 horas (déjalo corriendo). Los modelos de 4B son más precisos y 1,5-3 veces más lentos (ver `docs/modelos.md` y `docs/requisitos.md`).

### ¿Y si cierro la ventana?

La codificación se detiene, pero lo avanzado ya está en `reg/`: ve a **🗂️ Historial** y presiona **▶️ Retomar**.

### ¿Proveedores en la nube?

Barra lateral → *Proveedor*: Claude (vía Claude Code o API) o servicios compatibles con OpenAI (NVIDIA, OpenAI…). Son más precisos, pero **los datos salen del computador**: hay que confirmarlo con una casilla, y el registro lo anota.

### ¿Y el audio?

Para transcribir entrevistas o respuestas de voz usa **cachai** (herramienta hermana). Exporta un CSV con una fila por audio que se sube aquí en ①.

### Privacidad

Con Ollama todo corre en `localhost` (tu computador): puedes desconectar el wifi y sigue funcionando, salvo para descargar un modelo nuevo. La carpeta `reg/` contiene tus datos: trátala como tal.

### Más información

`README.md` (instalación, uso con código), `docs/requisitos.md` (qué computador necesitas), `docs/modelos.md` (qué modelo usar), `docs/arquitectura.md` (cómo está hecho), `TALLER.md` (guía del taller). En cada pestaña, **🐍 Así se hace en Python** muestra el código equivalente.
