# Guía del taller: modelos de lenguaje locales para investigar en psicología

Guía para quien dicta. Duración sugerida: **2 horas** (se puede comprimir a 90 min saltando el bloque 5).

## Antes del taller (importante)

1. **Enviar con anticipación** el enlace al repositorio y pedir que hagan la [instalación](README.md#instalación-3-pasos-15-minutos-la-primera-vez) en casa **incluyendo la descarga del modelo** (botón ⬇ en la barra lateral). Son ~3 GB: si 25 personas descargan a la vez en el wifi de la sala, nadie termina.
2. **Plan B sin internet**: llevar un pendrive con
   - los instaladores de Ollama (Windows `.exe`, Mac) y este repositorio en `.zip`;
   - la carpeta de modelos ya descargados: `~/.ollama/models` (Mac/Linux) o `C:\Users\<usuario>\.ollama\models` (Windows). Copiarla a la misma ruta en el otro computador = modelo instalado sin descargar.
3. Probar en el proyector: `uv run ejemplos/comparar_modelos.py` deja resultados listos para mostrar si algo falla en vivo.
4. Quien tenga un computador de 4-8 GB de RAM: usar `qwen2.5:1.5b`, o trabajar en pareja.

## Agenda

### 1. ¿Por qué local? (15 min)
- Qué es un modelo de lenguaje (predice el siguiente *token*), qué significa "3B" (3 mil millones de parámetros) y "cuantizado" (comprimido para caber en RAM).
- **Local vs. nube**: privacidad (los datos no salen; relevante para comités de ética y consentimientos), costo cero por uso, funciona sin internet y **reproducibilidad** (un modelo en la nube puede cambiar sin aviso; uno local tiene una huella fija).
- Costo: los modelos locales pequeños son menos capaces. Para clasificar temas simples bastan; para interpretación fina, no.

### 2. Demo guiada con la interfaz (25 min)
Con los datos de ejemplo (encuesta ficticia de bienestar, 30 estudiantes):
1. ① Datos → mirar la columna `p1_estresor`: notar el castellano chileno ("la pega", "el CAE", "estoy chato", "pa' pagar").
2. ② Cargar el libro `estresores` → leer las descripciones en voz alta.
3. ③ **Ver el prompt**: desmitificar, "es solo un texto con instrucciones".
4. ③ Probar con 3 → Codificar todo. Mientras corre (~3-5 min): hablar de temperatura y semilla.
5. ④ Validar contra `codigos_humanos_p1`.

**Para discutir** (así salió con `qwen2.5:3b` en un notebook sin GPU: ~7 s por respuesta, kappa promedio 0,80, 70% de coincidencia exacta):
- ACAD, ECON, FAM, REL y SALUD quedan con kappa > 0,8. Los problemas están en dos códigos:
  - **TIEMPO**, sensibilidad 0,33: la persona lo infiere ("cuido a mi mamá en las tardes, entonces estudio de noche"); el modelo solo lo ve cuando se dice explícito.
  - **SOLE**, precisión 0,44: el modelo lo marca cuando la persona no lo hizo (#15 "nadie hace nada y al final todo lo hago yo", #14 "no duermo bien"). ¿Quién tiene razón?
- Casos difíciles a propósito: `#7` (nada en particular), `#23` ("jaja la vida"), `#13` (todo a la vez, "estoy chato"), `#11` (¿ansiedad o exigencia académica?).
- **Iterar el libro**: cargar `libros/estresores_v2.csv` (TIEMPO y SOLE redefinidos, con qué *no* entra), volver a codificar y comparar el kappa. Cada iteración queda en su propio registro, y eso es parte del método.

### 3. Reproducibilidad (15 min)
- Descargar el 📦 paquete → abrir `registro.json` y `LEEME.md` (párrafo para Método).
- Intercambiar paquetes con la persona de al lado → 🔁 Replicar. ¿Coincide 100%? Si no (otro hardware), ¿cuánto?
- Qué reportar en un artículo: modelo **y versión exacta** (digest), parámetros, prompt completo (anexo), libro de códigos, validación con humanos.

### 4. Codificación inductiva (20 min)
- Columna `p2_afrontamiento` → ② *Que emerjan de los datos* → Proponer.
- Comparar las propuestas entre computadores/modelos distintos: **no son idénticas**. ¿Qué significa eso para el análisis temático?
- Editar el borrador (fusionar, renombrar, mejorar descripciones) → codificar → explorar.
- Mensaje: el modelo **sugiere**; la interpretación y la decisión teórica son del equipo. Documentar que el libro fue propuesto y editado (el registro lo hace solo).

### 5. Audio con Whisper (15 min)
- 🎙️ Grabar en vivo una respuesta con modismos ("la pega me tiene chato, cachai, y la micro se demora caleta").
- Comparar modelos (modo *cachai*): tiny vs. base vs. small, con y sin el vocabulario chileno.
- Usar como datos → codificar.

### 6. Con código (20 min)
- Terminal: `uv run codificai codificar …` (ver README). Mismo resultado que la interfaz → mismo registro.
- `ejemplos/01_codificar.py` celda por celda; `ejemplos/02_codificar.R` para quienes usan R.
- `ejemplos/comparar_modelos.py`: ¿vale la pena un modelo más grande? (tiempo vs. kappa).

### 7. Cierre (10 min)
- Buenas prácticas: validar con muestra humana, reportar acuerdo, revisar desacuerdos, no usar para decisiones sobre individuos, cuidado con sesgos (los modelos aprendieron de internet: ¿entienden igual a todos los grupos?).
- Llevarlo a sus tesis: ¿qué pregunta abierta tienen sin analizar?

## Ejercicios para la casa
1. Escribir un libro de códigos para una pregunta abierta de su propia investigación (o de una base pública) y validarlo contra 30 respuestas codificadas a mano.
2. Comparar 2 modelos y 2 versiones del libro; reportar kappa y tiempo en una tabla.
3. Replicar el paquete de otra persona del curso.
