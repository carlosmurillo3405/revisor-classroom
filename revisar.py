"""FASE 1 + 2: revisa sin tocar Classroom.
- El navegador recorre las actividades, abre a cada alumno y DESCARGA sus entregas (los enlaces externos los abre y
  toma texto y captura).
- Al mismo tiempo, otro hilo analiza con la IA local lo ya descargado y aplica tus reglas.
- Todo queda guardado en revision.json para verlo en el panel y enviarlo después.
"""
import csv
import datetime as dt
import os
import queue
import re
import sys
import threading
import traceback
from dataclasses import dataclass, field

from playwright.sync_api import sync_playwright

from motor import almacen, extraer
from motor import classroom_ui as ui
from motor import ia_local as ia
from motor.comun import (COLUMNAS, RESULTADOS, abrir_navegador, asegurar_ollama, iniciar_log, leer_config, log,
                         norm, si, verificar_sesion)
from motor.reglas import SIN, Caso, Evidencia, decidir, fila_csv


@dataclass
class Trabajo:
    act: ui.Actividad
    nombre: str
    sid: str
    nota: str
    estado: str
    propios: list
    instr: tuple
    instr_ok: bool
    adjuntos: list = field(default_factory=list)      # [(nombre, tipo, origen, paquete)]
    enlaces_com: list = field(default_factory=list)   # [(url, paquete)]


def tipo_de(aria_tipo: str, url: str) -> str:
    es_google = re.search(r'(drive|docs)\.google\.com', url or '')
    return 'enlace' if (aria_tipo.lower() in ('enlace', 'link', 'youtube', 'vídeo de youtube') or not es_google) else 'archivo'


def analizar(t: Trabajo) -> dict:
    """Fase 2 (sin navegador): IA local + reglas."""
    caso = Caso(t.nombre, t.estado, t.nota, instrucciones_ok=t.instr_ok)
    if t.instr_ok:
        def evaluar(nombre, tipo, origen, paq):
            c = extraer.abrir(paq)
            ev = Evidencia(nombre, tipo, origen, c.accesibilidad, None, c.no_soportado, c.descripcion)
            if c.accesibilidad == 'Accesible' and not c.no_soportado:
                ev.clasif = ia.clasificar_robusto(t.instr[0], t.instr[1], t.act.titulo, nombre, c.texto, c.imagenes)
            return ev
        for nombre, tipo, origen, paq in t.adjuntos:
            ev = evaluar(nombre, tipo, origen, paq)
            caso.evidencias.append(ev)
            if ev.cumple():
                break
        if not any(e.cumple() for e in caso.evidencias):
            for url, paq in t.enlaces_com:
                ev = evaluar(url[:80], 'enlace', 'Comentario', paq)
                caso.evidencias.append(ev)
                if ev.cumple():
                    break
        caso.comentarios_alumno = t.propios
        caso.clasif_comentarios = ia.clasificar_comentarios(t.propios)
    d = decidir(caso)
    fila = fila_csv(caso, d, t.act.materia, t.act.titulo)
    return {
        'clave': almacen.clave(t.act.cid, t.act.aid, t.sid),
        'cid': t.act.cid, 'aid': t.act.aid, 'sid': t.sid,
        'materia': t.act.materia, 'actividad': t.act.titulo, 'alumno': t.nombre,
        'estado_classroom': t.estado, 'nota_actual': t.nota,
        'calificacion': d.calificacion, 'calificacion_ia': d.calificacion,
        'regla': d.regla, 'comentario': d.comentario, 'comentario_ia': d.comentario,
        'revision': d.revision, 'motivo': d.motivo, 'fila': fila,
        'evidencia': fila['Evidencia'], 'archivos': fila['ArchivoOEnlace'],
        'comentario_alumno': fila['ComentarioAlumno'],
        'fecha_revision': dt.datetime.now().isoformat(timespec='minutes'),
        'envio': 'no_aplica' if d.calificacion == SIN else 'pendiente',
        'incluir': d.calificacion != SIN, 'detalle_envio': '',
    }


def main():
    log_path = iniciar_log('revision')
    cfg = leer_config()
    ia.MODELO = cfg.get('MODELO_LOCAL') or ia.MODELO
    ia.SOLO_CPU = si(cfg, 'IA_SOLO_CPU', 'NO')
    clases = [norm(c) for c in (cfg.get('CLASES') or '').split(',') if c.strip()]
    solo = norm(cfg.get('ACTIVIDAD', ''))
    limite = int(cfg.get('MAX_ACTIVIDADES') or 0)
    max_alumnos = int(cfg.get('MAX_ALUMNOS') or 0)
    omitir_calificados = si(cfg, 'OMITIR_CALIFICADOS', 'SI')

    almacen.estado(fase='revisando', corriendo=True, pid=os.getpid(), recolectados=0, analizados=0, total=0,
                   inicio=dt.datetime.now().strftime('%H:%M'), no_procesados=[], fin='', act_i=0, act_n=0)
    asegurar_ollama(ia.MODELO)
    log(f'IA local lista ({ia.MODELO}).')
    ya = {k for k, v in almacen.cargar()['alumnos'].items() if v.get('envio') in ('pendiente', 'enviado', 'no_aplica', 'guardado')}
    cola: queue.Queue = queue.Queue(maxsize=30)
    no_proc, claves_corrida = [], []
    cont = {'recolectados': 0, 'analizados': 0}

    def analista():
        while True:
            t = cola.get()
            if t is None:
                break
            try:
                e = analizar(t)
                almacen.registrar(e)
                claves_corrida.append(e['clave'])
                log(f'    ✔ {t.nombre}: {e["calificacion"]} ({e["regla"]})', al_panel=False)
            except Exception as ex:
                no_proc.append(f'{t.act.materia} — {t.act.titulo} — {t.nombre}: error al analizar ({str(ex)[:120]})')
                with open(log_path, 'a', encoding='utf-8') as fh:
                    fh.write(traceback.format_exc() + '\n')
            cont['analizados'] += 1
            almacen.estado(analizados=cont['analizados'], no_procesados=no_proc)

    hilo = threading.Thread(target=analista, daemon=True)
    hilo.start()

    with sync_playwright() as p:
        ctx = abrir_navegador(p)
        try:
            pg = ctx.pages[0] if ctx.pages else ctx.new_page()
            verificar_sesion(pg)
            actividades = ui.listar_para_revisar(pg)
            log(f'Actividades en "Para revisar": {len(actividades)}')
            if clases:
                actividades = [a for a in actividades if any(c in norm(a.materia) for c in clases)]
            if solo:
                actividades = [a for a in actividades if solo in norm(a.titulo)]
            if limite > 0:
                actividades = actividades[:limite]
            for i, act in enumerate(actividades, 1):
                log(f'[{i}/{len(actividades)}] {act.materia} — {act.titulo}')
                almacen.estado(actividad=f'{i}/{len(actividades)}: {act.materia} — {act.titulo}',
                               act_i=i, act_n=len(actividades))
                if act.icono and act.icono != 'assignment':
                    no_proc.append(f'{act.materia} — {act.titulo}: tipo de actividad no soportado ({act.icono})')
                    continue
                info = ui.leer_instrucciones(pg, act)
                if info['ok'] and info.get('formulario'):
                    no_proc.append(f'{act.materia} — {act.titulo}: es un cuestionario de Google Forms (revisión manual)')
                    continue
                if info['ok'] and info['puntos'] not in (100, None):
                    no_proc.append(f'{act.materia} — {act.titulo}: la puntuación máxima es {info["puntos"]}, no 100')
                    continue
                instr = ('', '')
                if info['ok']:
                    texto = info['texto']
                    for aria, href in info['adjuntos'][:3]:
                        nom = re.sub(r'^Archivo adjunto: [^:]+: ', '', aria or '').strip()
                        try:
                            c = extraer.obtener(ctx, href, nom)
                            if c.texto:
                                texto += f'\n\n[Archivo de la actividad: {nom}]\n{c.texto[:3000]}'
                        except Exception:
                            pass
                    instr = (texto, info['texto'])
                try:
                    filas = ui.listar_alumnos(pg, act)
                except Exception as e:
                    no_proc.append(f'{act.materia} — {act.titulo}: no se pudo abrir la lista de alumnos')
                    continue
                if omitir_calificados:
                    filas = [f for f in filas if not f.nota]
                filas = [f for f in filas if almacen.clave(act.cid, act.aid, f.sid) not in ya]
                if max_alumnos > 0:
                    filas = filas[:max_alumnos]
                cont_total = almacen.leer_estado().get('total', 0) + len(filas)
                almacen.estado(total=cont_total)
                if filas:
                    log(f'  {len(filas)} alumnos por revisar')
                else:
                    log('  Nada pendiente (todos ya tienen calificación o ya se revisaron); se salta.')
                for f in filas:
                    try:
                        panel = ui.leer_panel(pg, act, f)
                        propios = [t for autor, t in panel.comentarios if norm(autor) == norm(f.nombre)]
                        t = Trabajo(act, f.nombre, f.sid, f.nota, panel.estado, propios, instr, info['ok'])
                        if info['ok']:
                            entregado = bool(re.match(r'Entregad|Calificad|Devuelt|Reclamad', panel.estado, re.I))
                            origen = 'Entrega' if entregado else 'Adjunto sin entregar'
                            for aria, href in panel.adjuntos:
                                partes = (aria or '').split(':', 2)
                                aria_tipo = partes[1].strip() if len(partes) > 2 else ''
                                nombre = partes[2].strip() if len(partes) > 2 else aria
                                try:
                                    url = ui.resolver_adjunto(pg, href)
                                    paq = extraer.descargar(ctx, url, nombre)
                                    t.adjuntos.append((nombre, tipo_de(aria_tipo, url), origen, paq))
                                except Exception:
                                    t.adjuntos.append((nombre, 'archivo', origen,
                                                       extraer.Contenido('Dañado', descripcion=aria_tipo or 'Archivo')))
                            for url in dict.fromkeys(u for c in propios for u in extraer.enlaces_en_texto(c)):
                                t.enlaces_com.append((url, extraer.descargar(ctx, url, url[:80])))
                        cola.put(t)
                        cont['recolectados'] += 1
                        almacen.estado(recolectados=cont['recolectados'])
                    except Exception as e:
                        no_proc.append(f'{act.materia} — {act.titulo} — {f.nombre}: no se pudo abrir ({type(e).__name__})')
                        with open(log_path, 'a', encoding='utf-8') as fh:
                            fh.write(traceback.format_exc() + '\n')
        except SystemExit as e:
            no_proc.append(str(e))
            log(str(e))
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    log('Descargas terminadas; la IA termina de analizar lo que falta...')
    cola.put(None)
    hilo.join()

    # CSV de esta corrida (0, 50, 80 y SIN CALIFICACIÓN), con las columnas de tus reglas
    datos = almacen.cargar()['alumnos']
    marca = f'{dt.datetime.now():%Y-%m-%d_%H%M}'
    csv_path = RESULTADOS / f'revision_{marca}.csv'
    conteo = {'0': 0, '50': 0, '80': 0, '100': 0, SIN: 0}
    revision = 0
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNAS)
        for k in claves_corrida:
            e = datos.get(k)
            if not e:
                continue
            conteo[e['calificacion']] = conteo.get(e['calificacion'], 0) + 1
            revision += bool(e['revision'])
            if e['calificacion'] != '100':
                w.writerow([e['fila'].get(c, '') for c in COLUMNAS])
    resumen = (f'Revisión terminada (nada se envió todavía).\nCon 0: {conteo["0"]} | 50: {conteo["50"]} | '
               f'80: {conteo["80"]} | 100: {conteo["100"]} | Sin calificación: {conteo[SIN]} | '
               f'Requieren revisión: {revision}\nCSV: {csv_path}')
    log(resumen)
    almacen.estado(fase='listo', corriendo=False, fin=dt.datetime.now().strftime('%H:%M'), no_procesados=no_proc,
                   ultimo_csv=str(csv_path))


if __name__ == '__main__':
    try:
        main()
    except SystemExit as e:
        almacen.estado(fase='error', corriendo=False, mensaje=str(e))
        print(e)
    except Exception as e:
        almacen.estado(fase='error', corriendo=False, mensaje=f'Error: {e}')
        traceback.print_exc()
        sys.exit(1)
