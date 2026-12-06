"""FASE 3: pone en Classroom lo revisado y marcado para enviar, EN BLOQUE por actividad:
  1) se abre la lista de la actividad una sola vez y se escriben todas las notas seguidas (sin abrir a cada alumno);
  2) solo quienes llevan comentario privado (80, 50, 0) se abren uno por uno para publicarlo;
  3) se marcan las casillas de todos los listos (verificando que la selección sea exacta) y se presiona
     Enviar (Devolver) UNA vez;
  4) se vuelve a leer la lista y se confirma que cada alumno quedó con su nota y ya no dice "Borrador".
Si algo falla con un alumno, ese alumno no se devuelve y queda "con error"; los demás siguen.
Uso: enviar.py [--simular] [--solo="Precálculo Tarea 9"]
  --simular  recorre todo y prueba la selección de casillas, pero no escribe nada
  --solo=    envía solo esa actividad ("Materia Actividad", sin importar acentos ni mayúsculas)
"""
import datetime as dt
import os
import sys
import time
import traceback
from collections import Counter, defaultdict

from playwright.sync_api import sync_playwright

from motor import almacen
from motor import classroom_ui as ui
from motor.comun import abrir_navegador, iniciar_log, leer_config, log, norm, si, verificar_sesion

NOTAS = ('0', '50', '80', '100')


def main(simular: bool, solo: str = ''):
    log_path = iniciar_log('envio')
    cfg = leer_config()
    devolver_on = si(cfg, 'DEVOLVER', 'SI')
    devolver_rev = si(cfg, 'DEVOLVER_CASOS_EN_REVISION', 'SI')
    datos = almacen.cargar()['alumnos']
    pend = [e for e in datos.values() if e.get('envio') == 'pendiente' and e.get('incluir', True)
            and e.get('calificacion') in NOTAS]
    if solo:   # --solo="Precálculo Tarea 9": solo esa actividad (pruebas)
        pend = [e for e in pend if norm(f"{e['materia']} {e['actividad']}") == norm(solo)]
    grupos = defaultdict(list)
    for e in pend:
        grupos[(e['cid'], e['aid'])].append(e)
    almacen.estado(fase='enviando', corriendo=True, pid=os.getpid(), total=len(pend), enviados=0, errores=0,
                   omitidos=0, act_i=0, act_n=len(grupos), actividad='',
                   inicio=dt.datetime.now().strftime('%H:%M'), fin='', no_procesados=[])
    log(f'{"SIMULACIÓN: " if simular else ""}Por enviar: {len(pend)} calificaciones en {len(grupos)} actividades '
        '(en bloque por actividad)')
    cont = Counter()
    problemas_globales = []
    inicio = time.time()

    def marcar(e, envio, detalle=''):
        cont['err' if envio == 'error' else 'omit' if envio == 'omitido' else 'ok'] += 1
        if not simular:
            almacen.actualizar(e['clave'], envio=envio, detalle_envio=detalle,
                               fecha_envio=dt.datetime.now().isoformat(timespec='minutes'))
        if envio not in ('enviado', 'simulado'):
            log(f'  {e["alumno"]}: {e["calificacion"]} — {envio}' + (f' ({detalle})' if detalle else ''))

    with sync_playwright() as p:
        ctx = abrir_navegador(p)
        try:
            pg = ctx.pages[0] if ctx.pages else ctx.new_page()
            verificar_sesion(pg)
            for i, ((cid, aid), lista) in enumerate(grupos.items(), 1):
                t0 = time.time()
                act = ui.Actividad(cid, aid, lista[0]['actividad'], lista[0]['materia'])
                conteo = sorted(Counter(e['calificacion'] for e in lista).items(), key=lambda x: -int(x[0]))
                log(f'[{i}/{len(grupos)}] {act.materia} — {act.titulo}: ' + ', '.join(f'{n} con {c}' for c, n in conteo))
                almacen.estado(act_i=i, actividad=f'{act.materia} — {act.titulo}')
                enviar_actividad(pg, act, lista, simular, devolver_on, devolver_rev, marcar, log_path)
                almacen.estado(enviados=cont['ok'], errores=cont['err'], omitidos=cont['omit'])
                log(f'  Listo en {time.time() - t0:.0f} s')
        except SystemExit as e:
            problemas_globales.append(str(e))
            log(str(e))
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    minutos = (time.time() - inicio) / 60
    log(f'{"Simulación" if simular else "Envío"} terminado en {minutos:.1f} min: {cont["ok"]} correctos, '
        f'{cont["err"]} con error, {cont["omit"]} omitidos.')
    almacen.estado(fase='listo', corriendo=False, fin=dt.datetime.now().strftime('%H:%M'),
                   enviados=cont['ok'], errores=cont['err'], omitidos=cont['omit'], no_procesados=problemas_globales)


def enviar_actividad(pg, act, lista, simular, devolver_on, devolver_rev, marcar, log_path):
    hechos = set()

    def poner(e, envio, detalle=''):
        hechos.add(e['clave'])
        marcar(e, envio, detalle)

    try:
        filas = {f.sid: f for f in ui.listar_alumnos(pg, act)}
    except Exception:
        for e in lista:
            poner(e, 'error', 'no se pudo abrir la actividad')
        return
    listos = []
    for e in lista:
        f = filas.get(e['sid'])
        cal = e['calificacion']
        if not f:
            poner(e, 'error', 'el alumno ya no aparece en la actividad')
        elif f.nota and f.nota != cal and f.nota != (e.get('nota_actual') or ''):
            poner(e, 'omitido', f'ya tenía otra calificación ({f.nota})')   # alguien la cambió: no se toca
        else:
            listos.append((e, f))
    a_devolver = [(e, f) for e, f in listos if devolver_on and (devolver_rev or not e.get('revision'))]
    try:
        if simular:
            if a_devolver:
                etiqueta = ui.probar_seleccion(pg, [f.sid for _, f in a_devolver])
                log(f'  Selección correcta: "{etiqueta}" (no se presionó)')
            for e, f in listos:
                poner(e, 'simulado')
            return
        fallo = {}
        # 1) todas las notas seguidas en la lista
        a_poner = [(f, e['calificacion']) for e, f in listos if f.nota != e['calificacion']]
        if a_poner:
            log(f'  Escribiendo {len(a_poner)} calificaciones en bloque…')
            for sid, ok in ui.poner_notas(pg, a_poner).items():
                if not ok:
                    fallo[sid] = 'la calificación no se guardó'
        # 2) comentarios privados: solo quienes llevan uno
        con_com = [(e, f) for e, f in listos if (e.get('comentario') or '').strip() and f.sid not in fallo]
        if con_com:
            log(f'  Publicando {len(con_com)} comentario(s) privado(s)…')
        for e, f in con_com:
            com = e['comentario'].strip()
            try:
                panel = ui.leer_panel(pg, act, f)
                ya = any(com in t for a, t in panel.comentarios if norm(a) != norm(f.nombre))
                if not ya and not ui.publicar_comentario(pg, com):
                    fallo[f.sid] = 'el comentario no se publicó'
            except Exception as ex:
                fallo[f.sid] = f'comentario: {ex}'[:150]
        # 3) devolver a todos los listos de un solo clic
        sids = [f.sid for e, f in a_devolver if f.sid not in fallo]
        final = {}
        if sids:
            if con_com:
                ui.listar_alumnos(pg, act)        # regresar a la lista
            log(f'  Devolviendo a {len(sids)} alumnos de una vez…')
            ui.devolver_lote(pg, sids)
            # 4) verificar en la lista (hasta 3 lecturas)
            esperado = {f.sid: e['calificacion'] for e, f in a_devolver if f.sid in sids}
            for _ in range(3):
                ui.listar_alumnos(pg, act)
                final = ui.leer_filas(pg)
                if all(final.get(s, {}).get('nota') == v and not final.get(s, {}).get('borrador')
                       for s, v in esperado.items()):
                    break
                pg.wait_for_timeout(3000)
        for e, f in listos:
            if f.sid in fallo:
                poner(e, 'error', fallo[f.sid])
            elif f.sid in sids:
                d = final.get(f.sid, {})
                if d.get('nota') == e['calificacion'] and not d.get('borrador'):
                    poner(e, 'enviado')
                else:
                    poner(e, 'error', 'no quedó devuelto; revísalo en Classroom')
            else:
                poner(e, 'guardado')
    except Exception as ex:
        for e, f in listos:
            if e['clave'] not in hechos:
                poner(e, 'error', str(ex)[:150])
        log(f'  ERROR en la actividad: {ex}')
        with open(log_path, 'a', encoding='utf-8') as fh:
            fh.write(traceback.format_exc() + '\n')


if __name__ == '__main__':
    try:
        main('--simular' in sys.argv, next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--solo=')), ''))
    except Exception as e:
        almacen.estado(fase='error', corriendo=False, mensaje=f'Error: {e}')
        traceback.print_exc()
        sys.exit(1)
