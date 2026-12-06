"""FASE 3: pone en Classroom todo lo revisado y marcado para enviar: calificación, comentario privado y Enviar
(Devolver), alumno por alumno. Se lanza desde el botón "Enviar todo" del panel.
Uso: enviar.py [--simular]   (--simular recorre todo pero no escribe nada)
"""
import datetime as dt
import os
import sys
import traceback
from collections import defaultdict

from playwright.sync_api import sync_playwright

from motor import almacen
from motor import classroom_ui as ui
from motor.comun import abrir_navegador, iniciar_log, leer_config, log, norm, si, verificar_sesion

NOTAS = ('0', '50', '80', '100')


def main(simular: bool):
    log_path = iniciar_log('envio')
    cfg = leer_config()
    devolver_on = si(cfg, 'DEVOLVER', 'SI')
    devolver_rev = si(cfg, 'DEVOLVER_CASOS_EN_REVISION', 'SI')
    datos = almacen.cargar()['alumnos']
    pend = [e for e in datos.values() if e.get('envio') == 'pendiente' and e.get('incluir', True)
            and e.get('calificacion') in NOTAS]
    grupos = defaultdict(list)
    for e in pend:
        grupos[(e['cid'], e['aid'])].append(e)
    almacen.estado(fase='enviando', corriendo=True, pid=os.getpid(), total=len(pend), enviados=0, errores=0,
                   inicio=dt.datetime.now().strftime('%H:%M'), fin='', no_procesados=[])
    log(f'{"SIMULACIÓN: " if simular else ""}Por enviar: {len(pend)} calificaciones en {len(grupos)} actividades')
    hechos = errores = 0
    problemas_globales = []

    with sync_playwright() as p:
        ctx = abrir_navegador(p)
        try:
            pg = ctx.pages[0] if ctx.pages else ctx.new_page()
            verificar_sesion(pg)
            for (cid, aid), lista in grupos.items():
                act = ui.Actividad(cid, aid, lista[0]['actividad'], lista[0]['materia'])
                log(f'{act.materia} — {act.titulo}: {len(lista)} alumnos')
                try:
                    filas = {f.sid: f for f in ui.listar_alumnos(pg, act)}
                except Exception:
                    for e in lista:
                        almacen.actualizar(e['clave'], envio='error', detalle_envio='no se pudo abrir la actividad')
                        errores += 1
                    continue
                for e in lista:
                    detalle = []
                    try:
                        f = filas.get(e['sid'])
                        if not f:
                            raise RuntimeError('el alumno ya no aparece en la actividad')
                        cal = e['calificacion']
                        # si alguien le puso otra nota mientras tanto, no se toca
                        if f.nota and f.nota != cal and f.nota != (e.get('nota_actual') or ''):
                            almacen.actualizar(e['clave'], envio='omitido',
                                               detalle_envio=f'ya tenía otra calificación ({f.nota})')
                            log(f'  {e["alumno"]}: se omite, ya tenía {f.nota}')
                            continue
                        panel = ui.leer_panel(pg, act, f)
                        if simular:
                            detalle.append(f'simulación: pondría {cal}' + (', comentario' if e.get('comentario') else ''))
                        else:
                            if f.nota != cal:
                                if not ui.poner_nota(pg, f, cal):
                                    raise RuntimeError('la calificación no se guardó')
                                f.nota = cal
                            com = (e.get('comentario') or '').strip()
                            ya_publicado = any(com and com in t for a, t in panel.comentarios if norm(a) != norm(f.nombre))
                            if com and not ya_publicado:
                                if not ui.publicar_comentario(pg, com):
                                    detalle.append('el comentario no se publicó')
                            if devolver_on and (devolver_rev or not e.get('revision')):
                                ui.devolver(pg, f)
                                if not ui.leer_panel(pg, act, f).devuelto:
                                    detalle.append('no se devolvió')
                        estado_final = ('simulado' if simular else
                                        ('enviado' if devolver_on and (devolver_rev or not e.get('revision')) else 'guardado'))
                        if detalle and not simular:
                            estado_final = 'error'
                            errores += 1
                        else:
                            hechos += 1
                        if not simular:
                            almacen.actualizar(e['clave'], envio=estado_final, detalle_envio='; '.join(detalle),
                                               fecha_envio=dt.datetime.now().isoformat(timespec='minutes'))
                        log(f'  {e["alumno"]}: {cal} — {estado_final}' + (f' ({"; ".join(detalle)})' if detalle else ''))
                    except Exception as ex:
                        errores += 1
                        if not simular:
                            almacen.actualizar(e['clave'], envio='error', detalle_envio=str(ex)[:150])
                        log(f'  {e["alumno"]}: ERROR {ex}')
                        with open(log_path, 'a', encoding='utf-8') as fh:
                            fh.write(traceback.format_exc() + '\n')
                    almacen.estado(enviados=hechos, errores=errores)
        except SystemExit as e:
            problemas_globales.append(str(e))
            log(str(e))
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    log(f'{"Simulación" if simular else "Envío"} terminado: {hechos} correctos, {errores} con error.')
    almacen.estado(fase='listo', corriendo=False, fin=dt.datetime.now().strftime('%H:%M'),
                   no_procesados=problemas_globales)


if __name__ == '__main__':
    try:
        main('--simular' in sys.argv)
    except Exception as e:
        almacen.estado(fase='error', corriendo=False, mensaje=f'Error: {e}')
        traceback.print_exc()
        sys.exit(1)
