# Cambios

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
