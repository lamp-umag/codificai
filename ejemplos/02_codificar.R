# codificai desde R --------------------------------------------------------
#
# La librería codificai está escrita en Python, pero "hablar" con el modelo
# local es solo enviar un mensaje HTTP a Ollama. Este script muestra:
#   A) cómo codificar directamente desde R (para entender qué pasa por dentro)
#   B) cómo analizar en R los resultados de codificai (lo más común)
#
# Requisitos: Ollama abierto y el modelo descargado (ollama pull qwen2.5:3b)
# install.packages(c("httr2", "jsonlite"))
# Ejecuta este script con el directorio de trabajo en la carpeta del proyecto.

library(httr2)
library(jsonlite)

datos <- read.csv("datos/encuesta_bienestar.csv", encoding = "UTF-8")
libro <- read.csv("libros/estresores.csv", encoding = "UTF-8")

# --- Configuración: TODO lo que afecta el resultado queda explícito --------
config <- list(
  modelo      = "qwen2.5:3b",
  temperatura = 0,      # sin azar
  semilla     = 42,     # azar fijo
  contexto    = 8192,
  pregunta    = "¿Qué es lo que más te ha estresado este semestre?"
)

# --- A) Codificar desde R ----------------------------------------------------
texto_libro <- paste0("- ", libro$codigo, " (", libro$nombre, "): ", libro$descripcion,
                      collapse = "\n")

sistema <- paste(
  "Eres un/a asistente de investigación en psicología. Codificas respuestas abiertas",
  "de una encuesta usando un libro de códigos. Entiendes el español de Chile y nunca",
  "inventas códigos. Respondes siempre en JSON.")

# El esquema obliga al modelo a elegir SOLO códigos del libro
esquema <- list(
  type = "object",
  properties = list(
    justificacion = list(type = "string"),
    codigos = list(type = "array", items = list(type = "string", enum = libro$codigo))
  ),
  required = list("justificacion", "codigos")
)

codificar <- function(respuesta) {
  if (is.na(respuesta) || trimws(respuesta) == "") return(character(0))
  usuario <- paste0(
    "Pregunta de la encuesta: «", config$pregunta, "»\n\n",
    "Libro de códigos:\n", texto_libro, "\n\n",
    "Instrucciones: asigna TODOS los códigos que apliquen claramente (puede ser más de uno) ",
    "o una lista vacía si ninguno aplica. Primero una justificación breve, luego los códigos.\n\n",
    'Respuesta a codificar:\n"""', respuesta, '"""')
  r <- request("http://localhost:11434/api/chat") |>
    req_body_json(list(
      model = config$modelo,
      messages = list(list(role = "system", content = sistema),
                      list(role = "user", content = usuario)),
      format = esquema, stream = FALSE, think = FALSE,
      options = list(temperature = config$temperatura, seed = config$semilla,
                     num_ctx = config$contexto)
    ), auto_unbox = TRUE) |>
    req_timeout(600) |>
    req_perform() |>
    resp_body_json()
  salida <- fromJSON(r$message$content)
  as.character(unlist(salida$codigos))
}

# Probar con una respuesta
codificar("Me echaron de la pega y no tengo pa' pagar el arriendo")

# Codificar todas (en CPU: ~5-10 s por respuesta)
codigos <- lapply(datos$p1_estresor, function(t) { cat("."); codificar(t) })
for (c in libro$codigo) {
  datos[[paste0("p1_llm_", c)]] <- as.integer(sapply(codigos, function(x) c %in% x))
}
datos$p1_llm_codigos <- sapply(codigos, paste, collapse = ";")

# Registrar igual que codificai: reg/<proyecto>/AAAA-MM-DD-HH-MM-SS_<tipo>_{meta,resultado}
inicio <- format(Sys.time(), "%Y-%m-%d-%H-%M-%S")
carpeta <- file.path("reg", "desde_R")
dir.create(carpeta, recursive = TRUE, showWarnings = FALSE)
modelo_info <- request("http://localhost:11434/api/tags") |> req_perform() |> resp_body_json()
digest <- Filter(function(m) m$name == config$modelo, modelo_info$models)[[1]]$digest
write_json(c(config, list(tipo = "codificacion", digest_modelo = digest, inicio = inicio,
                          R = R.version.string, sistema_prompt = sistema,
                          libro = libro, esquema = esquema)),
           file.path(carpeta, paste0(inicio, "_codificacion_meta.json")),
           auto_unbox = TRUE, pretty = TRUE)
write.csv(datos, file.path(carpeta, paste0(inicio, "_codificacion_resultado.csv")),
          row.names = FALSE)

# --- B) Analizar resultados (de R, de la interfaz o de la línea de comandos) --
# Kappa de Cohen por código contra la codificación humana
humano <- strsplit(ifelse(is.na(datos$codigos_humanos_p1), "", datos$codigos_humanos_p1), ";")
kappa <- function(a, b) {
  po <- mean(a == b)
  pe <- mean(a) * mean(b) + (1 - mean(a)) * (1 - mean(b))
  (po - pe) / (1 - pe)
}
sapply(libro$codigo, function(c) {
  round(kappa(sapply(humano, function(x) c %in% x), datos[[paste0("p1_llm_", c)]] == 1), 2)
})

# ¿Difiere el estrés percibido (PSS-4) según el tipo de estresor mencionado?
t.test(estres_pss4 ~ p1_llm_ECON, data = datos)
summary(lm(estres_pss4 ~ p1_llm_ACAD + p1_llm_ECON + p1_llm_FAM + p1_llm_SALUD, data = datos))
