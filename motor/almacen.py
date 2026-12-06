"""Guarda lo revisado (sin tocar Classroom) y el estado de cada envío. Lo usan revisar.py, enviar.py y el panel."""
import json
import os
import threading
import time
import datetime as dt
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ARCHIVO = BASE / 'revision.json'
ESTADO = BASE / 'estado.json'
_lock = threading.Lock()


def _escribir(ruta: Path, datos):
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    # En Windows no se puede reemplazar un archivo mientras otro proceso lo lee
    # (el panel lo lee cada 3 s): se reintenta hasta 5 s antes de rendirse.
    for intento in range(50):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == 49:
                raise
            time.sleep(0.1)


def cargar() -> dict:
    with _lock:
        if ARCHIVO.exists():
            try:
                return json.loads(ARCHIVO.read_text(encoding='utf-8'))
            except Exception:
                pass
        return {'alumnos': {}}


def guardar(datos: dict):
    with _lock:
        _escribir(ARCHIVO, datos)


def clave(cid, aid, sid) -> str:
    return f'{cid}/{aid}/{sid}'


def registrar(entrada: dict):
    """Agrega o reemplaza la revisión de un alumno (sin perder lo que el usuario editó ni lo ya enviado)."""
    with _lock:
        datos = json.loads(ARCHIVO.read_text(encoding='utf-8')) if ARCHIVO.exists() else {'alumnos': {}}
        k = entrada['clave']
        previo = datos['alumnos'].get(k)
        if previo and previo.get('envio') == 'enviado':
            return
        datos['alumnos'][k] = entrada
        _escribir(ARCHIVO, datos)


def actualizar(k: str, **cambios):
    with _lock:
        datos = json.loads(ARCHIVO.read_text(encoding='utf-8')) if ARCHIVO.exists() else {'alumnos': {}}
        if k in datos['alumnos']:
            datos['alumnos'][k].update(cambios)
            _escribir(ARCHIVO, datos)


def estado(**campos):
    """Progreso para el panel (fase, mensaje, contadores)."""
    with _lock:
        actual = {}
        if ESTADO.exists():
            try:
                actual = json.loads(ESTADO.read_text(encoding='utf-8'))
            except Exception:
                actual = {}
        actual.update(campos)
        actual['hora'] = dt.datetime.now().strftime('%H:%M:%S')
        _escribir(ESTADO, actual)


def leer_estado() -> dict:
    if ESTADO.exists():
        try:
            return json.loads(ESTADO.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}
