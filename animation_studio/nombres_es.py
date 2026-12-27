"""Nombres legibles (en español) de camaras y animaciones: a quien apuntan/animan, toma y nombre original.
Solo para mostrar: los nombres originales (los que se guardan y exportan) no cambian."""
import re

ROLES = {'s': 'Cantante', 'g': 'Guitarrista', 'b': 'Bajista', 'd': 'Baterista', 'v': 'Cantante'}
PALABRAS = (('sing', 'Cantante'), ('vocal', 'Cantante'), ('guit', 'Guitarrista'), ('bass', 'Bajista'), ('drum', 'Baterista'), ('crowd', 'Público'),
            ('audience', 'Público'), ('everybody', 'Toda la banda'), ('band', 'Toda la banda'), ('venue', 'Escenario'), ('stage', 'Escenario'))
COMBOS = {'gsb': 'Banda (guitarrista + cantante + bajista)', 'gs': 'Guitarrista + cantante', 'gb': 'Guitarrista + bajista', 'sb': 'Cantante + bajista'}


def objetivo(raw):
    """A quien apunta (camara) o a quien anima (animacion), deducido del nombre original; None si no se puede saber."""
    if not raw: return None
    t = [x for x in re.split(r'[_\W]+', raw.lower()) if x]
    if not t: return None
    for x in t:
        if x in COMBOS: return COMBOS[x]
        if x in ('everybody', 'band'): return 'Toda la banda'
    if t[0] == 'ven': return 'Escenario (cámara del lugar)'
    for x in t:
        for p, n in PALABRAS:
            if x.startswith(p): return n
    for x in t:
        if len(x) == 1 and x in ROLES: return ROLES[x]
    return None


def toma(raw):
    m = re.search(r'(?:^|_)c0?(\d)(?:_|$)', (raw or '').lower()) or re.search(r'cam(?:era)?0?(\d)', (raw or '').lower())
    return 'toma %s' % m.group(1) if m else ''


def camara(raw, k, pack=''):
    """Etiqueta de una camara de animacion: 'Cantante · toma 1 · nombre_original'."""
    obj = objetivo(raw); via = ''
    if obj is None and pack:
        obj = objetivo(pack)
        if obj: via = ' (por el paquete)'
    obj = (obj + via) if obj else 'Objetivo sin identificar'
    return ' · '.join(x for x in (obj, toma(raw), raw or '%08x' % k) if x)


def animacion(raw, k):
    """Etiqueta de una animacion de musico: 'Cantante · nombre_original' (cuando se sabe de quien es)."""
    obj = objetivo(raw)
    if not raw: return 'Animación sin nombre (%08x)' % k
    return '%s · %s' % (obj, raw) if obj else raw


# ---------- uso desde la interfaz (solo para mostrar) ----------
_D = {}


def _datos():
    if not _D:
        import pickle, pathlib
        d = pathlib.Path(__file__).resolve().parent / 'data'
        def cargar(f):
            try: return pickle.load(open(d / f, 'rb'))
            except Exception: return None
        _D['n'] = cargar('anim_nombres.pkl') or {}; _D['ap'] = cargar('camaras_apunta.pkl') or {}
        for k, m in (__import__('datos_juego').aparte('rb3_meta.pkl') or {}).items(): _D['n'].setdefault(k, 'RB3 %s · %s %s' % (m[3], m[2], m[1]))          # animaciones de Rock Band 3
        _D['pk'] = {k: pk for k, dur, j, pk in (__import__('datos_juego').cargar('camaras.pkl') or [])}
    return _D


def nombre_vis(k):
    """Etiqueta para mostrar de la camara o animacion de clave k."""
    import mocap, animaciones_estudio
    propio = mocap.lista().get(k) or animaciones_estudio.lista().get(k)
    if propio: return propio[0]
    D = _datos(); raw = D['n'].get(k); pk = D['pk'].get(k)
    if pk is None: return animacion(raw, k)
    obj = objetivo(raw) or objetivo(pk); ap = D['ap'].get(k)
    if obj is None:
        obj = 'Apunta a un músico (el que le asignes)' if ap == 'musico' else ('Plano general (no apunta a un músico)' if ap == 'general' else 'Objetivo sin identificar')
    else:
        if objetivo(raw) is None: obj += ' (por el paquete)'
        if ap == 'general' and obj.split(' ')[0] in ('Cantante', 'Guitarrista', 'Bajista', 'Baterista'): obj += ' (plano abierto)'
    return ' · '.join(x for x in (obj, toma(raw), raw or '%08x' % k) if x)


def etiqueta_raw(raw):
    """Para una camara propia ya puesta en el plan (solo se guarda su nombre original): 'Cantante · toma 1 · nombre'."""
    o = objetivo(raw)
    return ' · '.join(x for x in (o or 'Objetivo sin identificar', toma(raw), raw) if x)
