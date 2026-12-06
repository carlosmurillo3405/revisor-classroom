"""Monitor de recursos para el panel (Windows): CPU, RAM, GPU NVIDIA, VRAM y el modelo de IA cargado.
No instala nada: usa funciones de Windows, nvidia-smi (viene con el driver de NVIDIA) y Ollama."""
import ctypes
import json
import subprocess
import threading
import time
import urllib.request
from ctypes import wintypes

_lock = threading.Lock()
_cpu_prev = None
_gpu = {'t': 0.0, 'v': None, 'hay': None}   # hay: None = sin probar, False = no hay NVIDIA
SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class _FT(ctypes.Structure):
    _fields_ = [('lo', wintypes.DWORD), ('hi', wintypes.DWORD)]


class _MEM(ctypes.Structure):
    _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD),
                ('total', ctypes.c_ulonglong), ('libre', ctypes.c_ulonglong),
                ('a', ctypes.c_ulonglong), ('b', ctypes.c_ulonglong), ('c', ctypes.c_ulonglong),
                ('d', ctypes.c_ulonglong), ('e', ctypes.c_ulonglong)]


def _tiempos():
    i, k, u = _FT(), _FT(), _FT()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return None
    return tuple((f.hi << 32) | f.lo for f in (i, k, u))


def cpu():
    """% de uso de CPU desde la consulta anterior (la primera vez mide 0.3 s)."""
    global _cpu_prev
    ahora = _tiempos()
    if ahora is None:
        return None
    if _cpu_prev is None:
        _cpu_prev = ahora
        time.sleep(0.3)
        ahora = _tiempos()
    inactivo, kernel, usuario = (a - b for a, b in zip(ahora, _cpu_prev))
    _cpu_prev = ahora
    total = kernel + usuario          # el tiempo de kernel ya incluye el inactivo
    return round(100 * (total - inactivo) / total) if total > 0 else None


def ram():
    m = _MEM()
    m.dwLength = ctypes.sizeof(_MEM)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    gb = 1024 ** 3
    return {'usada': round((m.total - m.libre) / gb, 1), 'total': round(m.total / gb, 1)}


def gpu():
    """Datos de la tarjeta NVIDIA (se guardan 1.5 s para no llamar a nvidia-smi a cada rato)."""
    if _gpu['hay'] is False:
        return None
    if time.time() - _gpu['t'] < 1.5:
        return _gpu['v']
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu',
                            '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=4,
                           creationflags=SIN_VENTANA)
        nombre, *nums = [x.strip() for x in r.stdout.strip().splitlines()[0].split(',')]
        uso, usada, total, temp = [float(x) if x.replace('.', '', 1).isdigit() else None for x in nums]
        v = {'nombre': nombre, 'uso': round(uso) if uso is not None else None,
             'vram_usada': round(usada / 1024, 1) if usada is not None else None,
             'vram_total': round(total / 1024, 1) if total is not None else None,
             'temp': round(temp) if temp is not None else None}
        _gpu['hay'] = True
    except FileNotFoundError:
        _gpu['hay'] = False
        v = None
    except Exception:
        v = None
    _gpu['t'], _gpu['v'] = time.time(), v
    return v


def ia():
    """Qué modelo tiene cargado Ollama y qué parte está en la GPU."""
    try:
        with urllib.request.urlopen('http://127.0.0.1:11434/api/ps', timeout=1) as r:
            modelos = json.loads(r.read()).get('models', [])
    except Exception:
        return {'encendida': False, 'modelos': []}
    return {'encendida': True, 'modelos': [
        {'nombre': m.get('name', ''), 'gb': round((m.get('size') or 0) / 1024 ** 3, 1),
         'en_gpu': round(100 * (m.get('size_vram') or 0) / m['size']) if m.get('size') else 0}
        for m in modelos]}


def leer() -> dict:
    with _lock:
        return {'cpu': cpu(), 'ram': ram(), 'gpu': gpu(), 'ia': ia()}
