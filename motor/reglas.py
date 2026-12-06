"""Motor de reglas: aplica el ORDEN DE PRIORIDAD de reglas.md de forma fija (sin IA).
La IA solo aporta las respuestas Sí/No de cada archivo o enlace y de los comentarios."""
from dataclasses import dataclass, field

C_NO_ENTREGA = 'No se realizó ninguna entrega.'
C_DANADO = 'No fue posible abrir o evaluar el archivo entregado.'
C_ENLACE = 'No fue posible acceder al contenido mediante el enlace proporcionado.'
C_VACIO = 'El archivo entregado está vacío y no contiene elementos que puedan evaluarse.'
C_NO_CORRESPONDE = 'El archivo entregado no corresponde con lo solicitado en esta actividad.'
C_PORTADA_ARCHIVO = 'El archivo entregado no contiene el trabajo solicitado de forma evaluable.'
C_PORTADA_ENLACE = 'El enlace proporcionado no contiene el trabajo solicitado de forma evaluable.'
C_TARDE = 'La actividad fue entregada fuera del plazo establecido.'

SIN = 'SIN CALIFICACIÓN'


@dataclass
class Evidencia:
    nombre: str
    tipo: str                 # 'archivo' | 'enlace'
    origen: str               # 'Entrega' | 'Comentario' | 'Adjunto sin entregar'
    accesibilidad: str        # 'Accesible' | 'Inaccesible' | 'Dañado' | 'Vacío'
    clasif: dict | None = None
    no_soportado: str = ''    # motivo si es un tipo que no se puede revisar (caso no contemplado)
    descripcion: str = ''     # p. ej. 'PDF', 'Documento de Google', 'Imagen', 'Enlace externo'

    def si(self, clave: str) -> bool:
        return bool(self.clasif) and self.clasif.get(clave) == 'Sí'

    def cumple(self) -> bool:
        # Decisión del profesor: contenido relacionado SIN título también recibe 100.
        return (self.accesibilidad == 'Accesible' and not self.no_soportado and not self.si('vacio')
                and not self.si('solo_portada') and self.si('corresponde') and self.si('texto_relacionado'))


@dataclass
class Decision:
    calificacion: str
    regla: str
    comentario: str = ''
    revision: bool = False
    motivo: str = ''
    clave: Evidencia | None = None


@dataclass
class Caso:
    alumno: str
    estado: str
    calificacion_anterior: str
    evidencias: list[Evidencia] = field(default_factory=list)
    comentarios_alumno: list[str] = field(default_factory=list)
    clasif_comentarios: dict = field(default_factory=dict)
    instrucciones_ok: bool = True


def _c(caso: Caso, clave: str) -> bool:
    return caso.clasif_comentarios.get(clave) == 'Sí'


def decidir(caso: Caso) -> Decision:
    # 1. Instrucciones no consultables
    if not caso.instrucciones_ok:
        return Decision(SIN, '1. Instrucciones no consultables', revision=True,
                        motivo='No se pudieron consultar las instrucciones de la actividad')

    # Múltiples elementos: basta uno que cumpla (reglas 9 y 10)
    for ev in caso.evidencias:
        if ev.cumple():
            if _c(caso, 'retraso_declarado'):
                return Decision('80', '9. Contenido evaluable con retraso declarado', C_TARDE, clave=ev)
            if ev.si('titulo_relacionado'):
                return Decision('100', '10. Título y texto relacionados', clave=ev)
            return Decision('100', '10. Texto relacionado sin título (criterio del profesor)', clave=ev)

    # 2. Caso no contemplado: elementos que no se pueden revisar
    for ev in caso.evidencias:
        if ev.no_soportado:
            return Decision(SIN, '2. Caso no contemplado', revision=True, motivo=ev.no_soportado, clave=ev)

    # 3. Sin archivo, enlace ni contenido (un comentario no es entrega)
    if not caso.evidencias:
        revision = _c(caso, 'problema_tecnico') or _c(caso, 'situacion_excepcional') or _c(caso, 'promesa_entrega')
        motivos = [m for k, m in (('problema_tecnico', 'reporta problema técnico'),
                                  ('situacion_excepcional', 'reporta situación excepcional'),
                                  ('promesa_entrega', 'promete entregar después')) if _c(caso, k)]
        return Decision('0', '3. Sin entrega', C_NO_ENTREGA, revision, '; '.join(motivos))

    def primera(cond):
        return next((e for e in caso.evidencias if cond(e)), None)

    # 4. Archivo dañado o imposible de abrir
    if ev := primera(lambda e: e.tipo == 'archivo' and e.accesibilidad in ('Dañado', 'Inaccesible')):
        return Decision('0', '4. Archivo dañado o imposible de abrir', C_DANADO, clave=ev)
    # 5. Enlace externo inaccesible o con permisos
    if ev := primera(lambda e: e.tipo == 'enlace' and e.accesibilidad in ('Inaccesible', 'Dañado')):
        return Decision('50', '5. Enlace inaccesible o con permisos', C_ENLACE, True,
                        'Enlace inaccesible o pide permisos', clave=ev)
    # 6. Archivo completamente vacío
    if ev := primera(lambda e: e.accesibilidad == 'Vacío' or e.si('vacio')):
        return Decision('0', '6. Archivo vacío', C_VACIO, clave=ev)
    # 7. Otra actividad o ajeno
    if ev := primera(lambda e: e.clasif is not None and not e.si('corresponde') and not e.si('solo_portada')):
        return Decision('0', '7. No corresponde', C_NO_CORRESPONDE, clave=ev)
    # 8. Solo portada
    if ev := primera(lambda e: e.si('solo_portada')):
        return Decision('0', '8. Solo portada', C_PORTADA_ENLACE if ev.tipo == 'enlace' else C_PORTADA_ARCHIVO, clave=ev)

    # Cualquier otra combinación (p. ej. contenido relacionado sin título): caso no contemplado
    ev = caso.evidencias[0]
    falta = []
    if ev.clasif:
        if not ev.si('titulo_relacionado'):
            falta.append('sin título relacionado')
        if not ev.si('texto_relacionado'):
            falta.append('sin texto relacionado')
    return Decision(SIN, '2. Caso no contemplado', revision=True,
                    motivo='Contenido que no encaja en las reglas: ' + (', '.join(falta) or 'revisar'), clave=ev)


def fila_csv(caso: Caso, d: Decision, materia: str, actividad: str) -> dict:
    """Fila con las columnas de reglas.md."""
    evs = caso.evidencias
    origenes = {e.origen for e in evs}
    k = d.clave
    sn = lambda clave: ('Sí' if k.si(clave) else 'No') if (k and k.clasif) else 'No verificable'
    anterior = caso.calificacion_anterior.strip()
    modificada = anterior and d.calificacion != SIN and anterior != d.calificacion
    return {
        'Alumno': caso.alumno,
        'Materia': materia,
        'Actividad': actividad,
        'EstadoClassroom': caso.estado,
        'Evidencia': ', '.join(sorted({e.descripcion or e.tipo for e in evs})) or 'Ninguna',
        'ArchivoOEnlace': ' | '.join(e.nombre for e in evs),
        'OrigenEvidencia': (next(iter(origenes)) if len(origenes) == 1 else 'Varios') if evs else 'No existe',
        'Accesibilidad': k.accesibilidad if k else 'No existe',
        'Correspondencia': sn('corresponde'),
        'TituloRelacionado': sn('titulo_relacionado'),
        'TextoRelacionado': sn('texto_relacionado'),
        'RetrasoDeclarado': 'Sí' if _c(caso, 'retraso_declarado') else ('No' if caso.comentarios_alumno else 'No'),
        'CalificacionAnterior': anterior if modificada else '',
        'CalificacionAsignada': d.calificacion,
        'ReglaAplicada': d.regla,
        'ComentarioAlumno': ' / '.join(caso.comentarios_alumno)[:500],
        'ComentarioRegistrado': d.comentario,
        'RevisionHumana': 'Sí' if d.revision else 'No',
        'MotivoRevision': d.motivo,
    }
