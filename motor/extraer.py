"""Abre lo que entregó el alumno (archivos de Drive, Documentos de Google, enlaces) y saca texto e imágenes.
Usa la sesión del navegador del revisor, así que ve lo mismo que tú ves en Classroom."""
import io
import re
import zipfile
from dataclasses import dataclass, field

import fitz  # PyMuPDF
from PIL import Image

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:  # opcional
    pass

MAX_PAGINAS_IMAGEN = 3
MAX_BYTES = 60 * 1024 * 1024
PATRONES_SIN_ACCESO = [
    'you need access', 'necesitas acceso', 'request access', 'solicitar acceso', 'pedir acceso',
    'accounts.google.com/servicelogin', 'sign in to continue', 'inicia sesión para continuar',
    'no tienes permiso', "you don't have permission", 'access denied', 'acceso denegado',
    'this file is private', 'el archivo es privado', 'sorry, the file you have requested does not exist',
    'lo sentimos, el archivo que has solicitado no existe',
]


@dataclass
class Contenido:
    accesibilidad: str            # Accesible | Inaccesible | Dañado | Vacío
    texto: str = ''
    imagenes: list[bytes] = field(default_factory=list)
    descripcion: str = ''
    no_soportado: str = ''


def id_google(url: str) -> tuple[str, str] | None:
    pats = [
        ('gdoc', r'docs\.google\.com/document/(?:u/\d+/)?d/([\w-]+)'),
        ('gslides', r'docs\.google\.com/presentation/(?:u/\d+/)?d/([\w-]+)'),
        ('gsheet', r'docs\.google\.com/spreadsheets/(?:u/\d+/)?d/([\w-]+)'),
        ('gdrawing', r'docs\.google\.com/drawings/(?:u/\d+/)?d/([\w-]+)'),
        ('gform', r'docs\.google\.com/forms/'),
        ('drive', r'drive\.google\.com/file/(?:u/\d+/)?d/([\w-]+)'),
        ('drive', r'drive\.google\.com/(?:open|uc)\?(?:.*&)?id=([\w-]+)'),
        ('carpeta', r'drive\.google\.com/drive/(?:u/\d+/)?folders/([\w-]+)'),
    ]
    for tipo, p in pats:
        m = re.search(p, url)
        if m:
            return tipo, (m.group(1) if m.groups() else '')
    return None


def _png(img: Image.Image, maximo: int = 1024) -> bytes:
    img = img.convert('RGB')
    img.thumbnail((maximo, maximo))
    b = io.BytesIO()
    img.save(b, 'PNG')
    return b.getvalue()


def _pdf(data: bytes, descripcion='PDF') -> Contenido:
    try:
        doc = fitz.open(stream=data, filetype='pdf')
    except Exception:
        return Contenido('Dañado', descripcion=descripcion)
    if doc.page_count == 0:
        return Contenido('Vacío', descripcion=descripcion)
    paginas = list(doc)
    textos = [p.get_text().strip() for p in paginas]
    texto = '\n'.join(textos).strip()
    # Páginas con poco texto (escaneos, fotos, trabajo a mano): la IA las mira como imagen.
    # Se prefieren las páginas que no son la primera (la primera suele ser portada).
    pocas = [i for i, t in enumerate(textos) if len(t) < 200]
    orden = [i for i in pocas if i != 0] + [i for i in pocas if i == 0]
    imagenes = []
    for i in sorted(orden[:MAX_PAGINAS_IMAGEN]):
        imagenes.append(_png(Image.open(io.BytesIO(paginas[i].get_pixmap(dpi=110).tobytes('png')))))
    if imagenes:
        texto += f'\n\n[El archivo tiene {len(paginas)} páginas; se adjuntan como imagen {len(imagenes)} con poco texto.]'
    return Contenido('Accesible', texto, imagenes, descripcion)


def _media_de_zip(data: bytes, carpeta: str) -> list[bytes]:
    out = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.startswith(carpeta) and n.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')):
                    try:
                        out.append(_png(Image.open(io.BytesIO(z.read(n)))))
                    except Exception:
                        pass
                if len(out) >= MAX_PAGINAS_IMAGEN:
                    break
    except Exception:
        pass
    return out


def procesar_bytes(nombre: str, ctype: str, data: bytes) -> Contenido:
    n = nombre.lower()
    ctype = (ctype or '').lower()
    if not data:
        return Contenido('Vacío', descripcion='Archivo')
    if data[:4] == b'%PDF' or n.endswith('.pdf') or 'pdf' in ctype:
        return _pdf(data)
    if n.endswith('.docx') or 'wordprocessingml' in ctype:
        try:
            import docx
            d = docx.Document(io.BytesIO(data))
            partes = [p.text for p in d.paragraphs]
            for t in d.tables:
                for fila in t.rows:
                    partes.append(' | '.join(c.text for c in fila.cells))
            texto = '\n'.join(partes).strip()
        except Exception:
            return Contenido('Dañado', descripcion='Word')
        imgs = _media_de_zip(data, 'word/media/')
        return Contenido('Accesible' if texto or imgs else 'Vacío', texto, imgs, 'Word')
    if n.endswith('.pptx') or 'presentationml' in ctype:
        try:
            from pptx import Presentation
            pr = Presentation(io.BytesIO(data))
            texto = '\n'.join(sh.text_frame.text for s in pr.slides for sh in s.shapes if sh.has_text_frame).strip()
        except Exception:
            return Contenido('Dañado', descripcion='PowerPoint')
        imgs = _media_de_zip(data, 'ppt/media/')
        return Contenido('Accesible' if texto or imgs else 'Vacío', texto, imgs, 'PowerPoint')
    if n.endswith(('.xlsx', '.xlsm')) or 'spreadsheetml' in ctype:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            filas = []
            for ws in wb.worksheets:
                filas.append(f'[{ws.title}]')
                for r in ws.iter_rows(values_only=True):
                    if any(v is not None for v in r):
                        filas.append(' | '.join('' if v is None else str(v) for v in r))
                    if len(filas) > 400:
                        break
            texto = '\n'.join(filas).strip()
        except Exception:
            return Contenido('Dañado', descripcion='Excel')
        return Contenido('Accesible' if len(texto) > 5 else 'Vacío', texto, [], 'Excel')
    if ctype.startswith('image/') or n.endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.heic', '.heif')):
        try:
            return Contenido('Accesible', '', [_png(Image.open(io.BytesIO(data)))], 'Imagen')
        except Exception:
            return Contenido('Dañado', descripcion='Imagen')
    if ctype.startswith('text/') or n.endswith(('.txt', '.csv', '.md')):
        texto = data.decode('utf-8', 'replace').strip()
        return Contenido('Accesible' if texto else 'Vacío', texto, [], 'Texto')
    if n.endswith(('.doc', '.ppt', '.xls')):
        return Contenido('Accesible', descripcion='Office antiguo', no_soportado=f'Formato antiguo de Office ({nombre})')
    if ctype.startswith(('video/', 'audio/')) or n.endswith(('.mp4', '.mov', '.mp3', '.m4a', '.wav', '.avi')):
        return Contenido('Accesible', descripcion='Video o audio', no_soportado=f'Video o audio ({nombre})')
    return Contenido('Accesible', descripcion='Otro', no_soportado=f'Tipo de archivo no revisable ({nombre})')


def _sin_acceso(status: int, ctype: str, data: bytes, url_final: str = '') -> bool:
    if status in (401, 403, 404, 410):
        return True
    if 'accounts.google.com' in (url_final or ''):
        return True
    if 'text/html' in (ctype or ''):
        t = data[:200000].decode('utf-8', 'ignore').lower()
        return any(p in t for p in PATRONES_SIN_ACCESO)
    return False


@dataclass
class Paquete:
    """Archivo ya descargado, listo para que la IA lo analice después (sin navegador)."""
    nombre: str
    ctype: str
    data: bytes
    desc: str


def descargar(contexto, url: str, nombre: str) -> 'Paquete | Contenido':
    """Fase 1 (con navegador): descarga el archivo o, si es un enlace externo, lo abre y toma texto y captura.
    contexto: BrowserContext de Playwright con la sesión iniciada."""
    g = id_google(url)
    if not g:
        return _pagina_externa(contexto, url)
    tipo, fid = g
    if tipo == 'gform':
        return Contenido('Accesible', descripcion='Formulario', no_soportado='Formulario de Google como entrega')
    if tipo == 'carpeta':
        return Contenido('Accesible', descripcion='Carpeta de Drive', no_soportado='Carpeta de Drive como entrega')
    exportar, desc = {
        'gdoc': (f'https://docs.google.com/document/d/{fid}/export?format=pdf', 'Documento de Google'),
        'gslides': (f'https://docs.google.com/presentation/d/{fid}/export/pdf', 'Presentación de Google'),
        'gsheet': (f'https://docs.google.com/spreadsheets/d/{fid}/export?format=xlsx', 'Hoja de cálculo de Google'),
        'gdrawing': (f'https://docs.google.com/drawings/d/{fid}/export/png', 'Dibujo de Google'),
        'drive': (f'https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t', 'Archivo'),
    }[tipo]
    try:
        r = contexto.request.get(exportar, timeout=90000, max_redirects=10)
        data = r.body()[:MAX_BYTES]
        ctype = r.headers.get('content-type', '')
    except Exception:
        return Contenido('Inaccesible', descripcion=desc)
    if _sin_acceso(r.status, ctype, data, r.url):
        return Contenido('Inaccesible', descripcion=desc)
    if r.status >= 400:
        return Contenido('Dañado', descripcion=desc)
    cd = r.headers.get('content-disposition', '')
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
    return Paquete(m.group(1) if m else nombre, ctype, data, desc)


def abrir(paq: 'Paquete | Contenido') -> Contenido:
    """Fase 2 (sin navegador): convierte lo descargado en texto e imágenes."""
    if isinstance(paq, Contenido):
        return paq
    c = procesar_bytes(paq.nombre, paq.ctype, paq.data)
    if paq.desc != 'Archivo':
        c.descripcion = paq.desc
    return c


def obtener(contexto, url: str, nombre: str) -> Contenido:
    return abrir(descargar(contexto, url, nombre))


def _pagina_externa(contexto, url: str) -> Contenido:
    if re.search(r'(youtube\.com|youtu\.be)/', url):
        desc = 'Video de YouTube'
    else:
        desc = 'Enlace externo'
    pagina = contexto.new_page()
    try:
        resp = pagina.goto(url, timeout=45000, wait_until='domcontentloaded')
        pagina.wait_for_timeout(4000)
        status = resp.status if resp else 0
        titulo = pagina.title()
        texto = pagina.inner_text('body', timeout=10000)[:20000]
        url_final = pagina.url
        bajo = (texto + ' ' + url_final).lower()
        if status in (401, 403, 404, 410) or 'accounts.google.com' in url_final or 'login.microsoftonline' in url_final \
                or any(p in bajo for p in PATRONES_SIN_ACCESO):
            return Contenido('Inaccesible', descripcion=desc)
        if status >= 400 or status == 0:
            return Contenido('Inaccesible', descripcion=desc)
        imgs = []
        if len(texto.strip()) < 300:
            imgs = [_png(Image.open(io.BytesIO(pagina.screenshot(full_page=False))))]
        if desc == 'Video de YouTube':
            return Contenido('Accesible', f'Título de la página: {titulo}\n{texto[:3000]}', imgs, desc,
                             no_soportado='Video de YouTube (no se puede revisar el contenido)')
        return Contenido('Accesible', f'Título de la página: {titulo}\n{texto}', imgs, desc)
    except Exception:
        return Contenido('Inaccesible', descripcion=desc)
    finally:
        try:
            pagina.close()
        except Exception:
            pass


URL_RE = re.compile(r'https?://[^\s<>"\')\]]+')


def enlaces_en_texto(texto: str) -> list[str]:
    return [u.rstrip('.,;:') for u in URL_RE.findall(texto or '')]
