# Cambios

## v1.1.0 — 2026-12-06

- **Nuevo: monitor de recursos en el panel.** CPU, RAM, GPU (uso y temperatura), VRAM y el modelo de IA cargado
  (en GPU o en CPU), actualizado cada 2 segundos. No requiere instalar nada: usa Windows, `nvidia-smi` y Ollama;
  sin tarjeta NVIDIA muestra "sin NVIDIA".
- **Corregido: un alumno podía quedar sin revisar** con el error `WinError 5 Acceso denegado ... revision.json`.
  Pasaba cuando el panel leía el archivo justo en el instante en que la revisión lo guardaba; ahora se reintenta.
  El alumno afectado se vuelve a revisar solo en la siguiente "Revisar tareas".
- **Corregido: la revisión parecía atorada al final.** La barra se quedaba en 100 % mientras recorría actividades
  sin nada pendiente. Ahora avanza por actividad ("actividad 46 de 58") y el registro dice "Nada pendiente ... se
  salta" en lugar de "0 alumnos por revisar".

## v1.0.0 — 2026-12-06

Primera versión.

- Revisión en dos fases: el navegador (Edge, oculto) descarga las entregas de "Para revisar" mientras la IA local
  (Ollama + `qwen3-vl:8b-instruct`) las analiza en paralelo. Nada cambia en Classroom hasta que presionas "Enviar todo".
- Motor de reglas fijo (0 / 50 / 80 / 100 / sin calificación) con el orden de prioridad de `reglas.md`;
  contenido relacionado sin título = 100; los alumnos ya calificados se saltan.
- Segunda (y tercera) opinión de la IA antes de poner 0 por contenido.
- Lectura de PDF (incluidos escaneos y fotos), Word, PowerPoint, Excel, imágenes, archivos de Google y enlaces externos.
- Panel local con resumen, tabla editable (nota, comentario, incluir/excluir), simulación de envío y envío masivo
  (nota + comentario privado + Enviar/Devolver, alumno por alumno).
- CSV con las columnas de las reglas (casos 0, 50, 80 y sin calificación) y registros por ejecución.
- Instalador (requisitos, uv + Python 3.12, Ollama con verificación de firma, modelo, acceso directo, inicio de sesión)
  y desinstalador.
