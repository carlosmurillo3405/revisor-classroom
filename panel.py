"""Panel del revisor: resumen de lo calificado y botón para enviar todo. Solo accesible desde esta PC."""
import json
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from motor import almacen, recursos
from motor.comun import leer_config, si
from motor.reglas import C_ENLACE, C_TARDE, SIN

BASE = Path(__file__).resolve().parent
PY = BASE / '.venv' / 'Scripts' / 'python.exe'
PUERTO = 8765
NOTAS = ('0', '50', '80', '100')
_proc = {'p': None, 'tipo': ''}
_lock = threading.Lock()


def pid_vivo(pid) -> bool:
    """Windows: revisa si un proceso sigue vivo sin tocarlo."""
    if not pid:
        return False
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    codigo = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(codigo))
    k.CloseHandle(h)
    return codigo.value == 259  # STILL_ACTIVE


def corriendo() -> bool:
    p = _proc['p']
    if p is not None and p.poll() is None:
        return True
    est = almacen.leer_estado()
    return bool(est.get('corriendo')) and pid_vivo(est.get('pid'))


def lanzar(script: str, *args):
    with _lock:
        if corriendo():
            return False, 'Ya hay un proceso trabajando.'
        salida = open(BASE / 'resultados' / f'consola_{script.replace(".py", "")}.txt', 'w', encoding='utf-8')
        _proc['p'] = subprocess.Popen([str(PY), '-u', '-W', 'ignore', script, *args], cwd=str(BASE),
                                      stdout=salida, stderr=subprocess.STDOUT,
                                      env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8',
                                           'ANONYMIZED_TELEMETRY': 'false'},
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        _proc['tipo'] = script
        return True, 'Iniciado.'


def editar(d: dict):
    k = d.get('clave')
    datos = almacen.cargar()
    e = datos['alumnos'].get(k)
    if not e:
        return False, 'No existe.'
    if e.get('envio') in ('enviado', 'guardado'):
        return False, 'Ya se envió; cámbialo directamente en Classroom.'
    if 'calificacion' in d:
        cal = d['calificacion']
        if cal not in NOTAS + (SIN,):
            return False, 'Calificación no válida.'
        if cal != e['calificacion']:
            e['calificacion'] = cal
            e['editado'] = True
            if cal == '100':
                e['comentario'] = ''
            elif cal == '80':
                e['comentario'] = C_TARDE
            elif cal == '50':
                e['comentario'] = C_ENLACE
            elif cal == '0' and not e.get('comentario'):
                e['comentario'] = e.get('comentario_ia') or 'No se realizó ninguna entrega.'
            e['envio'] = 'no_aplica' if cal == SIN else 'pendiente'
            e['incluir'] = cal != SIN
    if 'comentario' in d:
        e['comentario'] = (d['comentario'] or '').strip()
        e['editado'] = True
    if 'incluir' in d and e['calificacion'] != SIN:
        e['incluir'] = bool(d['incluir'])
    if e.get('envio') == 'error' and 'calificacion' not in d:
        e['envio'] = 'pendiente'
    e['editado'] = (e['calificacion'] != e.get('calificacion_ia')
                    or (e.get('comentario') or '') != (e.get('comentario_ia') or ''))
    datos['alumnos'][k] = e
    almacen.guardar(datos)
    return True, 'Guardado.'


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            cuerpo = (BASE / 'panel.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
        elif self.path == '/api/datos':
            cfg = leer_config()
            est = almacen.leer_estado()
            est['corriendo'] = corriendo()
            est['proceso'] = _proc['tipo'] if corriendo() else ''
            self._json({'alumnos': list(almacen.cargar()['alumnos'].values()), 'estado': est,
                        'config': {'devolver': si(cfg, 'DEVOLVER', 'SI'),
                                   'devolver_rev': si(cfg, 'DEVOLVER_CASOS_EN_REVISION', 'SI'),
                                   'clases': cfg.get('CLASES', ''), 'actividad': cfg.get('ACTIVIDAD', ''),
                                   'max_alumnos': cfg.get('MAX_ALUMNOS', '0')}})
        elif self.path == '/api/recursos':
            self._json(recursos.leer())
        else:
            self.send_error(404)

    def do_POST(self):
        # solo se aceptan peticiones de esta misma página
        origen = self.headers.get('Origin', '')
        if origen and origen not in (f'http://127.0.0.1:{PUERTO}', f'http://localhost:{PUERTO}'):
            return self._json({'ok': False, 'msg': 'Origen no permitido'}, 403)
        n = int(self.headers.get('Content-Length') or 0)
        d = json.loads(self.rfile.read(n) or b'{}')
        if self.path == '/api/revisar':
            ok, msg = lanzar('revisar.py')
        elif self.path == '/api/enviar':
            ok, msg = lanzar('enviar.py', *(['--simular'] if d.get('simular') else []))
        elif self.path == '/api/detener':
            if corriendo():
                if _proc['p'] is not None and _proc['p'].poll() is None:
                    _proc['p'].terminate()
                else:
                    subprocess.run(['taskkill', '/PID', str(almacen.leer_estado().get('pid')), '/T', '/F'],
                                   capture_output=True)
                almacen.estado(corriendo=False, fase='detenido', mensaje='Detenido por el usuario.')
            ok, msg = True, 'Detenido.'
        elif self.path == '/api/editar':
            ok, msg = editar(d)
        else:
            return self.send_error(404)
        self._json({'ok': ok, 'msg': msg})


def main():
    (BASE / 'resultados').mkdir(exist_ok=True)
    est = almacen.leer_estado()
    if est.get('corriendo') and not pid_vivo(est.get('pid')):
        almacen.estado(corriendo=False, fase='detenido', mensaje='El proceso anterior se interrumpió.')
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', PUERTO), Manejador)
    except OSError:
        webbrowser.open(f'http://127.0.0.1:{PUERTO}')
        print('El panel ya estaba abierto.')
        return
    url = f'http://127.0.0.1:{PUERTO}'
    print(f'Panel del revisor en {url}  (cierra esta ventana para apagarlo)')
    if '--sin-navegador' not in sys.argv:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == '__main__':
    main()
