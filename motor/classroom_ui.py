"""Pasos fijos dentro de Classroom (sin IA): listar actividades, leer alumnos, poner nota, comentar y devolver."""
import re
import time
from dataclasses import dataclass, field

CR = 'https://classroom.google.com'
ESTADOS = re.compile(r'^(Entregad[oa](?: con retraso)?|Sin entregar|Asignad[oa]s?|Calificad[oa]|Devuelt[oa]|Falta|Reclamad[oa]|Entregado tarde)\b', re.I)


@dataclass
class Actividad:
    cid: str
    aid: str
    titulo: str
    materia: str
    icono: str = ''

    @property
    def clave(self):
        return f'{self.cid}/{self.aid}'

    @property
    def url_lista(self):
        return f'{CR}/c/{self.cid}/a/{self.aid}/submissions/by-status/and-sort-first-name/all'

    def url_alumno(self, sid):
        return f'{CR}/c/{self.cid}/a/{self.aid}/submissions/by-status/and-sort-first-name/student/{sid}'


@dataclass
class Fila:
    nombre: str
    sid: str
    nota: str = ''          # nota actual ('' si no tiene)


@dataclass
class Panel:
    estado: str = ''
    devuelto: bool = False
    adjuntos: list = field(default_factory=list)      # [(aria, href)]
    comentarios: list = field(default_factory=list)   # [(autor, texto)]


# ---------------- inventario ----------------

def listar_para_revisar(pg) -> list[Actividad]:
    pg.goto(f'{CR}/ta/not-reviewed/all', wait_until='domcontentloaded', timeout=60000)
    pg.wait_for_timeout(5000)
    # desplegar secciones colapsadas ("Mostrar")
    for b in pg.get_by_role('button', name=re.compile(r'^Mostrar$')).all():
        try:
            b.click(timeout=3000)
            pg.wait_for_timeout(1500)
        except Exception:
            pass
    previo = -1
    for _ in range(40):  # cargar todo con scroll
        n = pg.locator('a[href$="/submissions/by-status/and-sort-name/list"]').count()
        if n == previo:
            break
        previo = n
        pg.mouse.wheel(0, 20000)
        pg.evaluate("() => document.querySelectorAll('*').forEach(e => { if (e.scrollHeight > e.clientHeight + 50) e.scrollTop = e.scrollHeight; })")
        pg.wait_for_timeout(1800)
    datos = pg.eval_on_selector_all(
        'a[href$="/submissions/by-status/and-sort-name/list"]',
        'as => as.map(a => [a.getAttribute("href"), a.innerText])')
    vistos, out = set(), []
    for href, texto in datos:
        m = re.search(r'/c/([\w-]+)/a/([\w-]+)/', href)
        if not m or m.group(0) in vistos:
            continue
        vistos.add(m.group(0))
        lineas = [l.strip() for l in texto.split('\n') if l.strip()]
        icono = lineas[0] if lineas else ''
        titulo = lineas[1] if len(lineas) > 1 else '(sin título)'
        materia = re.split(r'\s*[•·]\s*', lineas[2])[0].strip() if len(lineas) > 2 else ''
        out.append(Actividad(m.group(1), m.group(2), titulo, materia, icono))
    return out


# ---------------- instrucciones ----------------

def leer_instrucciones(pg, a: Actividad) -> dict:
    """Devuelve {'ok', 'texto', 'adjuntos': [(nombre, url)], 'puntos', 'formulario'}."""
    try:
        pg.goto(f'{CR}/c/{a.cid}/a/{a.aid}/details', wait_until='domcontentloaded', timeout=60000)
        pg.get_by_role('heading', name=a.titulo).first.wait_for(timeout=20000)
        pg.wait_for_timeout(1500)
        main = pg.locator('[role=main]').first
        texto = main.inner_text(timeout=10000)
        adj = main.evaluate("m => [...m.querySelectorAll('a[aria-label^=\"Archivo adjunto\"]')].map(a => [a.getAttribute('aria-label'), a.getAttribute('href')])")
    except Exception:
        return {'ok': False, 'texto': '', 'adjuntos': [], 'puntos': None, 'formulario': False}
    lineas = [l.strip() for l in texto.split('\n') if l.strip()]
    nombres_adj = {re.sub(r'^Archivo adjunto: [^:]+: ', '', x[0] or '').strip() for x in adj}
    cuerpo, dentro = [], False
    for l in lineas:
        if l.startswith('Comentarios de la clase'):
            break
        if dentro and l not in nombres_adj and l not in ('PDF', 'Imagen', 'Documentos de Google', 'Word', 'Enlace'):
            cuerpo.append(l)
        if l.startswith('Fecha de entrega') or l.startswith('Sin fecha de entrega'):
            dentro = True
    m = re.search(r'(\d+)\s+puntos', texto)
    puntos = int(m.group(1)) if m else None
    formulario = any('forms' in (h or '') or 'Formularios' in (n or '') for n, h in adj)
    return {'ok': True, 'texto': '\n'.join(cuerpo) or a.titulo, 'adjuntos': adj, 'puntos': puntos,
            'formulario': formulario, 'sin_puntos': 'Sin calificación' in texto[:600]}


# ---------------- alumnos ----------------

def listar_alumnos(pg, a: Actividad) -> list[Fila]:
    pg.goto(a.url_lista, wait_until='domcontentloaded', timeout=60000)
    pg.locator('a[href*="/student/"]').first.wait_for(timeout=30000)
    pg.wait_for_timeout(2500)
    datos = pg.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll('tr').forEach(tr => {
        const a = tr.querySelector('a[href*="/student/"]');
        if (!a) return;
        const m = a.getAttribute('href').match(/\/student\/([\w-]+)$/);
        if (!m) return;
        const b = [...tr.querySelectorAll('[role=button],button')].map(x => x.getAttribute('aria-label') || '').find(l => /calificación de/.test(l)) || '';
        const nombre = (a.innerText || '').split('\n').map(s => s.trim()).filter(Boolean)[0] || '';
        out.push([nombre, m[1], b]);
      });
      return out;
    }""")
    filas, vistos = [], set()
    for nombre, sid, aria in datos:
        if sid in vistos:
            continue
        vistos.add(sid)
        m = re.match(r'^([\d.,]+) Editar calificación', aria)
        filas.append(Fila(nombre, sid, m.group(1) if m else ''))
    return filas


PANEL_JS = r"""() => {
  const volver = document.querySelector('a[aria-label="Volver al resumen"]');
  let p = volver; for (let i = 0; i < 20 && p && p.parentElement; i++) { p = p.parentElement; const r = p.getBoundingClientRect(); if (r.width > 500 && r.height > 500) break; }
  if (!p) return null;
  const adj = [...p.querySelectorAll('a[aria-label^="Archivo adjunto"]')].map(a => [a.getAttribute('aria-label'), a.getAttribute('href')]);
  const coms = [];
  p.querySelectorAll('a[aria-label^="Comentario publicado por"]').forEach(au => {
    let c = au; while (c.parentElement && c.parentElement.querySelectorAll('a[aria-label^="Comentario publicado por"]').length === 1) c = c.parentElement;
    const autor = au.getAttribute('aria-label').replace('Comentario publicado por ', '').trim();
    const lineas = c.innerText.split('\n').map(s => s.trim()).filter(s => s && s !== 'more_vert' && s !== 'Más opciones' && !s.startsWith(autor));
    const enlaces = [...c.querySelectorAll('a[href]')].map(x => x.getAttribute('href')).filter(h => /^https?:/.test(h));
    coms.push([autor, lineas.join('\n') + (enlaces.length ? '\n' + enlaces.join('\n') : '')]);
  });
  return {texto: p.innerText, adj, coms};
}"""


def leer_panel(pg, a: Actividad, f: Fila) -> Panel:
    pg.goto(a.url_alumno(f.sid), wait_until='domcontentloaded', timeout=60000)
    pg.locator('a[aria-label="Volver al resumen"]').first.wait_for(timeout=30000)
    # esperar a que el panel muestre a ESTE alumno (en vez de una espera fija)
    try:
        pg.wait_for_function(
            """n => { const v = document.querySelector('a[aria-label="Volver al resumen"]');
                     let p = v; for (let i = 0; i < 20 && p && p.parentElement; i++) { p = p.parentElement;
                       const r = p.getBoundingClientRect(); if (r.width > 500 && r.height > 500) break; }
                     return p && p.innerText.includes(n); }""", arg=f.nombre, timeout=15000)
    except Exception:
        pass
    pg.wait_for_timeout(900)
    d = pg.evaluate(PANEL_JS)
    if not d:
        raise RuntimeError('No se encontró el panel del alumno')
    lineas = [l.strip() for l in d['texto'].split('\n') if l.strip()]
    estado = next((ESTADOS.match(l).group(0) for l in lineas if ESTADOS.match(l)), '')
    p = Panel(estado=estado, adjuntos=d['adj'], comentarios=[tuple(x) for x in d['coms']])
    p.devuelto = bool(re.search(r'Calificad|Devuelt', d['texto'], re.I)) and 'No devuelto' not in d['texto']
    return p


def resolver_adjunto(pg, href: str) -> str:
    """Abre el adjunto en la herramienta de calificación y devuelve su URL real (Drive o enlace)."""
    url = href if href.startswith('http') else CR + href
    pg.goto(url, wait_until='domcontentloaded', timeout=60000)
    loc = pg.locator('a[aria-label^="Abrir en una pestaña nueva"]').first
    loc.wait_for(timeout=30000)
    return loc.get_attribute('href') or ''


# ---------------- acciones (escriben en Classroom) ----------------

def _fila_tr(pg, sid):
    return pg.locator(f'tr:has(a[href$="/student/{sid}"])').first


def poner_nota(pg, f: Fila, valor: str) -> bool:
    tr = _fila_tr(pg, f.sid)
    btn = tr.locator('[aria-label*="calificación de"]').first
    btn.click(force=True, timeout=10000)
    pg.wait_for_timeout(600)
    campo = pg.locator('input[aria-label="Modificar nota"]:focus')
    if campo.count() == 0:
        campo = tr.locator('input[aria-label="Modificar nota"]').first
    campo.fill(valor)
    campo.press('Enter')
    for _ in range(20):
        pg.wait_for_timeout(500)
        aria = tr.locator('[aria-label*="calificación de"]').first.get_attribute('aria-label') or ''
        if aria.startswith(f'{valor} Editar calificación'):
            return True
    return False


def publicar_comentario(pg, texto: str) -> bool:
    antes = pg.locator('a[aria-label^="Comentario publicado por"]').count()
    caja = pg.locator('div[contenteditable="true"]:visible').last
    caja.click(timeout=10000)
    pg.wait_for_timeout(300)
    pg.keyboard.type(texto, delay=10)
    pg.wait_for_timeout(500)
    boton = pg.locator('button[aria-label="Publicar"]:visible').last
    boton.click(timeout=10000)
    for _ in range(30):
        pg.wait_for_timeout(500)
        if pg.locator('a[aria-label^="Comentario publicado por"]').count() > antes:
            return True
    return False


FILAS_JS = r"""() => [...document.querySelectorAll('tr')].filter(r => r.querySelector('a[href*="/student/"]')).map(r => {
  const m = r.querySelector('a[href*="/student/"]').getAttribute('href').match(/\/student\/([\w-]+)$/);
  const b = [...r.querySelectorAll('[aria-label]')].map(x => x.getAttribute('aria-label') || '').find(l => /calificación de/.test(l)) || '';
  const cb = r.querySelector('input[type=checkbox]');
  const lineas = r.innerText.split('\n').map(s => s.trim());
  return [m ? m[1] : '', b, lineas.some(l => /^Borrador\b/.test(l)), !!(cb && cb.checked)];
})"""


def leer_filas(pg) -> dict:
    """Estado de cada alumno en la lista ya abierta: {sid: {'nota', 'borrador', 'marcada'}}.
    Una nota en borrador dice "Borrador"; una devuelta ya no."""
    out = {}
    for sid, aria, borrador, marcada in pg.evaluate(FILAS_JS):
        if sid and sid not in out:
            m = re.match(r'^([\d.,]+) Editar calificación', aria)
            out[sid] = {'nota': m.group(1) if m else '', 'borrador': borrador, 'marcada': marcada}
    return out


def poner_notas(pg, pares: list) -> dict:
    """Escribe varias notas seguidas en la lista abierta (sin abrir a cada alumno) y luego las verifica todas.
    pares = [(Fila, '100'), ...]. Devuelve {sid: True/False}.
    Si cambia la nota de alguien que NO estaba en la lista, se detiene con error (no se devuelve nada)."""
    if not pares:
        return {}
    antes = leer_filas(pg)
    objetivo = {f.sid: v for f, v in pares}
    for f, valor in pares:
        tr = _fila_tr(pg, f.sid)
        tr.locator('[aria-label*="calificación de"]').first.click(force=True, timeout=10000)
        campo = pg.locator('input[aria-label="Modificar nota"]:focus').first
        try:
            campo.wait_for(timeout=2000)
        except Exception:
            campo = tr.locator('input[aria-label="Modificar nota"]').first
        campo.fill(valor)
        campo.press('Enter')
        pg.wait_for_timeout(200)
    resultado, ahora = {}, antes
    for _ in range(40):
        ahora = leer_filas(pg)
        resultado = {sid: ahora.get(sid, {}).get('nota') == v for sid, v in objetivo.items()}
        if all(resultado.values()):
            break
        pg.wait_for_timeout(500)
    ajenos = [sid for sid, d in ahora.items() if sid not in objetivo and d['nota'] != antes.get(sid, {}).get('nota')]
    if ajenos:
        raise RuntimeError(f'cambió la nota de {len(ajenos)} alumno(s) fuera del envío ({", ".join(ajenos)}); '
                           'no se devolvió nada en esta actividad, revísala en Classroom')
    for f, v in pares:   # segundo intento, uno por uno, de las que no quedaron
        if not resultado.get(f.sid):
            try:
                resultado[f.sid] = poner_nota(pg, f, v)
            except Exception:
                resultado[f.sid] = False
    return resultado


def _desmarcar_todo(pg):
    for _ in range(200):
        marcadas = pg.locator('tr input[type=checkbox]:checked')
        if marcadas.count() == 0:
            return
        marcadas.first.click(force=True)
        pg.wait_for_timeout(80)


def _seleccionar(pg, sids: list) -> str:
    """Marca SOLO estas casillas y comprueba que la selección sea exacta. Devuelve la etiqueta del botón."""
    _desmarcar_todo(pg)
    for sid in sids:
        _fila_tr(pg, sid).locator('input[type=checkbox]').first.click(force=True)
    pg.wait_for_timeout(600)
    marcadas = {sid for sid, d in leer_filas(pg).items() if d['marcada']}
    etiqueta = (pg.locator('button[aria-label^="Devolver trabajo a"]').first.get_attribute('aria-label') or '').strip()
    n = len(set(sids))
    if marcadas != set(sids) or not re.match(rf'^Devolver trabajo a {n} alumnos?( seleccionados?)?$', etiqueta):
        _desmarcar_todo(pg)
        raise RuntimeError(f'Selección inesperada: {len(marcadas)} casillas marcadas de {n}, botón "{etiqueta}"')
    return etiqueta


def probar_seleccion(pg, sids: list) -> str:
    """Simulación: marca las casillas, lee el botón y las desmarca. No escribe nada."""
    etiqueta = _seleccionar(pg, sids)
    _desmarcar_todo(pg)
    return etiqueta


def devolver(pg, f: Fila) -> bool:
    return devolver_lote(pg, [f.sid])


def devolver_lote(pg, sids: list) -> bool:
    """Marca SOLO las casillas de estos alumnos (verificando la selección) y presiona Enviar (Devolver) una vez."""
    _seleccionar(pg, sids)
    boton = pg.locator('button[aria-label^="Devolver trabajo a"]').first
    boton.click(timeout=10000)
    dialogo = pg.locator('[role=dialog],[role=alertdialog]').last
    try:
        dialogo.wait_for(timeout=6000)
        confirmar = dialogo.get_by_role('button', name=re.compile(r'^(Enviar|Devolver)$'))
        confirmar.first.click(timeout=10000)
    except Exception:
        pass  # algunas versiones no muestran confirmación
    for _ in range(24):
        pg.wait_for_timeout(500)
        if pg.locator('tr input[type=checkbox]:checked').count() == 0:
            break
    pg.wait_for_timeout(1500)
    return True


def esperar(seg: float):
    time.sleep(seg)
