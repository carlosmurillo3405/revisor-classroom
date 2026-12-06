"""Utilidades compartidas: configuración, registro, IA local y navegador."""
import datetime as dt
import re
import subprocess
import unicodedata
from pathlib import Path

from . import almacen
from . import ia_local as ia

BASE = Path(__file__).resolve().parent.parent
PERFIL = BASE / 'perfil_navegador'
CONFIG = BASE / 'configuracion.txt'
RESULTADOS = BASE / 'resultados'
COLUMNAS = ['Alumno', 'Materia', 'Actividad', 'EstadoClassroom', 'Evidencia', 'ArchivoOEnlace', 'OrigenEvidencia',
            'Accesibilidad', 'Correspondencia', 'TituloRelacionado', 'TextoRelacionado', 'RetrasoDeclarado',
            'CalificacionAnterior', 'CalificacionAsignada', 'ReglaAplicada', 'ComentarioAlumno',
            'ComentarioRegistrado', 'RevisionHumana', 'MotivoRevision']
_log_path = None


def iniciar_log(nombre: str):
    global _log_path
    RESULTADOS.mkdir(exist_ok=True)
    _log_path = RESULTADOS / f'{nombre}_{dt.datetime.now():%Y-%m-%d_%H%M}.txt'
    return _log_path


def log(msg: str, al_panel: bool = True):
    linea = f'{dt.datetime.now():%H:%M:%S} {msg}'
    print(linea, flush=True)
    if _log_path:
        with open(_log_path, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    if al_panel:
        almacen.estado(mensaje=msg)


def norm(s: str) -> str:
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', s).strip()


def leer_config() -> dict:
    cfg = {}
    if CONFIG.exists():
        for l in CONFIG.read_text(encoding='utf-8-sig').splitlines():
            l = l.strip()
            if l and not l.startswith('#') and '=' in l:
                k, v = l.split('=', 1)
                cfg[k.strip().upper()] = v.strip()
    return cfg


def si(cfg, k, defecto):
    return (cfg.get(k) or defecto).strip().lower()[:1] in ('s', 'y', '1', 't')


def asegurar_ollama(modelo: str):
    ok, msg = ia.disponible(modelo)
    if ok:
        return
    app = Path.home() / 'AppData/Local/Programs/Ollama/ollama app.exe'
    if app.exists():
        subprocess.Popen([str(app)])
        import time
        for _ in range(30):
            time.sleep(2)
            ok, msg = ia.disponible(modelo)
            if ok:
                return
    raise SystemExit('La IA local no está lista: ' + msg)


def abrir_navegador(p):
    import os
    oculto = os.environ.get('REVISOR_OCULTO') == '1' or si(leer_config(), 'NAVEGADOR_OCULTO', 'NO')
    try:
        return p.chromium.launch_persistent_context(str(PERFIL), channel='msedge', headless=oculto,
                                                    viewport={'width': 1400, 'height': 900}, accept_downloads=True)
    except Exception as e:
        raise SystemExit('No pude abrir el navegador del revisor. Cierra cualquier ventana de Edge que haya abierto '
                         f'el revisor y vuelve a intentar. ({str(e)[:200]})')


def verificar_sesion(pg):
    from . import classroom_ui as ui
    pg.goto(ui.CR, wait_until='domcontentloaded', timeout=60000)
    pg.wait_for_timeout(2500)
    if 'accounts.google.com' in pg.url:
        raise SystemExit('La sesión de Classroom se cerró. Abre "Iniciar sesion en Classroom" y vuelve a entrar.')
