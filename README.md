# Revisor de tareas de Google Classroom (IA local)

Revisa las entregas de tus alumnos en Google Classroom, aplica **reglas de calificación fijas** y, cuando tú lo
decides, **pone la nota, publica el comentario privado y devuelve el trabajo**, todo desde un panel en tu navegador.

La IA corre **en tu propia computadora** con [Ollama](https://ollama.com) y el modelo de visión
`qwen3-vl:8b-instruct`: es gratis, no tiene límite diario y **las tareas de tus alumnos no salen de tu PC**.

> No está afiliado a Google. Úsalo solo en clases donde seas profesor o coprofesor y revisa los resultados:
> la IA puede equivocarse.

---

## Cómo funciona

```
 Panel (navegador)          Fase 1 — Revisar (no cambia nada en Classroom)
 ┌──────────────┐           ┌───────────────────────────────────────────────┐
 │ Revisar      │ ───────▶  │ Edge oculto entra a "Para revisar", abre a     │
 │ tareas       │           │ cada alumno y DESCARGA sus entregas (en RAM).  │
 │              │           │ En paralelo, la IA local las analiza y el      │
 │ Resumen y    │ ◀──────── │ motor de reglas decide 0 / 50 / 80 / 100 o     │
 │ tabla        │           │ SIN CALIFICACIÓN.                              │
 │ editable     │           └───────────────────────────────────────────────┘
 │              │           Fase 2 — Enviar (solo cuando presionas el botón)
 │ Enviar todo  │ ───────▶  EN BLOQUE por actividad: todas las notas seguidas,
 └──────────────┘           comentarios solo a quien lleva, y un solo "Enviar".
```

- **La IA solo contesta Sí/No** (¿está vacío?, ¿solo portada?, ¿corresponde a la actividad?, ¿tiene título?,
  ¿tiene texto relacionado?, ¿el alumno dice que entregó tarde?). **La nota la decide el motor de reglas**
  (`motor/reglas.py`), que sigue el orden de prioridad de [`reglas.md`](reglas.md).
- Si la IA dice que algo **no** cumple, lo revisa una segunda vez (y una tercera si no coinciden), para que un error
  de la IA no le cueste la nota a un alumno.
- Lee PDF (también escaneados y fotos de cuaderno), Word, PowerPoint, Excel, imágenes, Documentos/Presentaciones/Hojas
  de Google y enlaces externos (detecta cuando un enlace pide permiso).
- Los alumnos que **ya tienen calificación se saltan**.

## Requisitos mínimos

| | Mínimo | Recomendado |
|---|---|---|
| Sistema | Windows 10 u 11 de 64 bits | Windows 11 |
| Navegador | Microsoft Edge (viene con Windows) | — |
| Memoria RAM | 16 GB | 32 GB |
| Tarjeta de video | — (sin ella la IA usa el procesador: unos 3 min por alumno) | NVIDIA con 8 GB de VRAM o más (probado en RTX 3060 12 GB) |
| Disco libre | 15 GB | 20 GB |
| Internet | Para instalar y para usar Classroom | — |
| Cuenta | Google con rol de **profesor o coprofesor** en las clases | — |
| Idioma de Classroom | **Español** (el revisor lee los textos de la página) | — |

No necesitas instalar Python: el instalador lo hace con [uv](https://docs.astral.sh/uv/).

## Instalación

1. Descarga el ZIP del [último release](../../releases/latest) y descomprímelo en una carpeta tuya
   (por ejemplo `C:\Users\TU_USUARIO\RevisorClassroom`).
2. Doble clic en **`instalar.bat`** (si Windows pregunta, elige *Más información → Ejecutar de todas formas*).
   El instalador:
   - revisa los requisitos;
   - instala `uv`, Python 3.12 y las librerías (`requirements.txt`);
   - instala Ollama (verifica su firma digital) y descarga el modelo `qwen3-vl:8b-instruct` (~6 GB);
   - crea el acceso **"Revisor de Classroom"** en tu Escritorio;
   - abre Edge para que inicies sesión en Classroom **una sola vez** (la contraseña la escribes tú; la sesión
     queda guardada solo en la carpeta `perfil_navegador` de tu PC).

## Uso

1. Doble clic en **Revisor de Classroom** (Escritorio). Se abre el panel en `http://127.0.0.1:8765`
   (solo accesible desde tu PC). Deja minimizada la ventanita negra.
2. **Revisar tareas** — descarga y analiza todo lo de "Para revisar". No cambia nada en Classroom.
3. Revisa el resumen y la tabla: puedes **cambiar una nota**, **editar el comentario** o **quitar la palomita**
   para no enviar a un alumno. Los casos de *revisión humana* y *sin calificación* aparecen marcados.
4. **Simular envío** (opcional) — recorre Classroom como si enviara, sin escribir nada.
5. **Enviar todo** — envía **en bloque por actividad** (Classroom solo permite devolver dentro de una misma
   actividad):
   1. abre la lista de la actividad una vez y escribe todas las notas seguidas, sin abrir a cada alumno;
   2. abre uno por uno **solo** a quienes llevan comentario privado (80, 50 y 0) para publicarlo;
   3. marca las casillas de todos los listos, comprueba que la selección sea exacta ("Devolver trabajo a N
      alumnos") y presiona *Enviar* una sola vez;
   4. vuelve a leer la lista y confirma que cada alumno quedó con su nota y ya no dice "Borrador".

   Medido: 10 alumnos con 100 en 16 s (antes, ~10 s por alumno). La ventana de confirmación muestra el plan y el
   tiempo estimado. Si algo falla con un alumno, ese alumno no se devuelve y queda *con error*; los demás siguen.
   Para probar con una sola actividad: `.venv\Scripts\python.exe enviar.py "--solo=Precálculo Tarea 9"`.

Cierra los juegos y programas pesados mientras revisa: la IA usa la tarjeta de video. El panel muestra un
**monitor de recursos** (CPU, RAM, GPU, VRAM y si el modelo de IA está cargado en la tarjeta de video) que se
actualiza cada 2 segundos. Si la VRAM está en rojo o la IA aparece "en CPU", la revisión irá lenta.

La barra de progreso avanza **por actividad**: muchas actividades de "Para revisar" ya tienen a todos sus alumnos
calificados y se saltan en unos segundos ("Nada pendiente"); es normal ver varias seguidas al final.

## Configuración (`configuracion.txt`)

| Opción | Qué hace |
|---|---|
| `CLASES` / `ACTIVIDAD` | Limita la revisión a ciertas clases o actividades (parte del nombre). Vacío = todas. |
| `MAX_ACTIVIDADES` / `MAX_ALUMNOS` | Límites para pruebas (0 = sin límite). |
| `OMITIR_CALIFICADOS=SI` | Salta a los alumnos que ya tienen nota. |
| `DEVOLVER=SI` | Al enviar presiona *Enviar* (Devolver). `NO` = solo guarda nota y comentario. |
| `DEVOLVER_CASOS_EN_REVISION=SI` | También envía los casos marcados para revisión humana. |
| `MODELO_LOCAL` | `qwen3-vl:8b-instruct` (rápido) o `qwen3-vl:8b` (razona más, más lento). |
| `IA_SOLO_CPU=NO` | `SI` = la IA usa solo el procesador (no estorba a juegos, pero es muy lenta). |
| `NAVEGADOR_OCULTO=SI` | El revisor entra a Classroom sin abrir ventanas. Si fallara, pon `NO`. |

## Reglas de calificación

Están en [`reglas.md`](reglas.md) y programadas en [`motor/reglas.py`](motor/reglas.py). Resumen:

| Nota | Cuándo |
|---|---|
| **100** | Hay contenido relacionado con la actividad (con o sin título), aunque esté incompleto o mal resuelto. |
| **80** | Hay contenido y el alumno escribió **expresamente** que entregó tarde. |
| **50** | El enlace entregado no abre o pide permisos (marcado para revisión humana). |
| **0** | Sin entrega, archivo dañado o vacío, solo portada o contenido de otra actividad. |
| **Sin calificación** | No se pudieron leer las instrucciones o es un caso no contemplado (revisión humana). |

Si cambias `reglas.md`, también hay que cambiar `motor/reglas.py`: el programa no lee el `.md`.

## Privacidad

- Las entregas se descargan **a la memoria RAM**, se analizan y se descartan; no se guardan en disco.
- La IA corre localmente; nada se envía a servicios de IA en la nube.
- Quedan en tu PC: `revision.json` y `resultados/` (nombres, notas, reglas y comentarios; no el contenido de las
  tareas) y la sesión de Classroom en `perfil_navegador/`. El desinstalador puede borrarlos.

## Qué no revisa

Preguntas de respuesta corta, cuestionarios de Google Forms y actividades que no valen 100 puntos aparecen en
"No procesados" para que las revises tú. Videos, audios, carpetas de Drive y archivos `.doc/.ppt/.xls` antiguos quedan
como *sin calificación*.

## Solución de problemas

- **"La sesión de Classroom se cerró"**: doble clic en `Iniciar sesion en Classroom.bat`, entra con tu cuenta, cierra
  esa ventana y vuelve a intentar.
- **"La IA local no está lista"**: abre la app Ollama o reinicia la PC.
- **Errores al revisar o enviar**: revisa los registros en `resultados/` (`revision_*.txt`, `envio_*.txt`).
- Si Google cambia la página de Classroom, el revisor puede dejar de encontrar botones: abre un *issue*.

## Desinstalar

Doble clic en **`desinstalar.bat`**. Cierra el panel, quita el acceso directo, borra el entorno de Python, la sesión
guardada y los datos de revisión, y te pregunta si también quieres borrar los resultados, el modelo de IA, Ollama
completo y la carpeta del programa.

## Estructura

```
instalar.bat / instalar.ps1          instalador
desinstalar.bat / desinstalar.ps1    desinstalador
Abrir panel del revisor.bat          abre el panel
panel.py, panel.html                 panel local (http://127.0.0.1:8765)
revisar.py                           fase de revisión (descarga + IA + reglas)
enviar.py                            fase de envío (nota, comentario, Enviar)
motor/classroom_ui.py                pasos fijos dentro de Classroom
motor/extraer.py                     lectura de PDF, Office, imágenes y enlaces
motor/ia_local.py                    conexión con Ollama (preguntas Sí/No)
motor/reglas.py                      motor de reglas de calificación
motor/almacen.py, motor/comun.py     almacenamiento y utilidades
motor/recursos.py                    monitor de CPU, RAM, GPU y VRAM del panel
reglas.md                            reglas de calificación (referencia)
configuracion.txt                    opciones
```

## Licencia

[CC BY-NC 4.0](LICENSE): puedes usarlo, copiarlo y modificarlo dando crédito al autor, **sin fines comerciales**.

Hecho por Carlos Murillo ([@carlosmurillo3405](https://github.com/carlosmurillo3405)), con ayuda de Claude (Anthropic).
