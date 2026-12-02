### ¿Cómo funciona?

1. Por cada respuesta, codificai le envía al modelo **la pregunta, el libro de códigos y la respuesta** (puedes ver el texto exacto en ③ → *Ver qué le enviamos al modelo*).
2. El modelo devuelve una **justificación breve** y **los códigos**. Su salida está *restringida*: solo puede elegir códigos que existan en tu libro.
3. Los códigos se convierten en variables 0/1 (`PREFIJO_CODIGO`), más una columna con la lista (`PREFIJO_codigos`) y otra con la justificación.

### Reproducibilidad

- **Temperatura 0** y **semilla fija** (barra lateral → Opciones avanzadas): el mismo modelo con los mismos datos da el mismo resultado.
- Cada codificación genera un **📦 paquete** con `registro.json`: modelo y su huella exacta (*digest*), versión de Ollama, parámetros, prompt, libro de códigos, huella de los datos y resultados. Con él, cualquiera puede **🔁 Replicar**.
- El `LEEME.md` del paquete trae un **párrafo para la sección de Método**.
- El registro no contiene el texto de las respuestas, solo una huella; los *ejemplos* de un libro propuesto por el modelo sí pueden ser citas textuales.

### Consejos para un buen libro de códigos

- Descripciones concretas: qué **entra** y qué **no entra** (ej. *"ECON: dinero, deudas, arriendo. No incluye la falta de tiempo por trabajar."*).
- Pocos códigos y bien distintos funcionan mejor que muchos parecidos.
- Usa **🧪 Probar con 3 respuestas** después de cada cambio.
- Mira los **desacuerdos** en ④: suelen mostrar dónde el libro es ambiguo.

### Velocidad

En un notebook sin tarjeta gráfica, un modelo de 3B tarda ~4-10 s por respuesta: 30 respuestas ≈ 2-5 min, 500 respuestas ≈ 40-80 min (déjalo corriendo). Con `qwen2.5:1.5b` es aproximadamente el doble de rápido, pero menos preciso.

### ¿Y si cierro la ventana?

La codificación se detiene. Lo ya descargado queda guardado; las variables nuevas solo existen cuando descargas el resultado.

### Privacidad

Todo corre en `localhost` (tu computador). Puedes desconectar el wifi y sigue funcionando (salvo para descargar un modelo nuevo).

### Más información

`README.md` (instalación, uso con código), `docs/modelos.md` (qué modelo usar), `TALLER.md` (guía del taller).
