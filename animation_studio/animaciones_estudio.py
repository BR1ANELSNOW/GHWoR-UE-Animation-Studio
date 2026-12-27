"""«Animaciones del Estudio»: las que hicimos nosotros (meditacion, cumbia santafesina, gestos para cantar). No salen de ningun juego.

Estan en data/estudio: un .ska por animacion y indice.json (los hace tools/herramientas/mk_animaciones_estudio.py). Son momentos de banda: al ponerlas,
el musico deja su instrumento, hace el clip y despues lo vuelve a agarrar. Viajan adentro de la cancion.

El catalogo cuenta 60 cuadros por segundo, como los demas momentos; la clase del clip, 30, que es como los cuenta el juego."""
import hashlib, json, os, pathlib, threading, time

from qblib import key

CARPETA = pathlib.Path(__file__).resolve().parent / 'data' / 'estudio'
ROL = {'g': key('guitarist'), 'b': key('bassist'), 'v': key('vocalist'), 'd': key('drummer')}
MARCA = {'g': b'guitarist_start', 'b': b'bassist_start', 'v': b'vocalist_start', 'd': b'drummer_start'}
SLAVE, NADA = 0xfbf730f6, 0xd43297cf
MANOS_FUERA, MANOS, PIE_FUERA, PIE = 0x3b948900, 0xbf51bd3c, 0x44ddb52d, 0x679800b9          # soltar / agarrar el instrumento; sacar / traer el pie de microfono
_I = _F = _L = None
_HECHAS = {}


def indice():
    global _I
    if _I is None:
        try: _I = json.loads((CARPETA / 'indice.json').read_text(encoding='utf8'))
        except (OSError, ValueError): _I = []
    return _I


def lista():
    """{clave de la .ska: (nombre, segundos)}"""
    return {key(k): (x['nombre'], x['seg']) for x in indice() for k in list(x['roles'].values()) + x['camaras']}


def leer(k):
    """.ska nuestra, o None."""
    if (k & 0xffffffff) not in lista(): return None
    k &= 0xffffffff; p = CARPETA / ('%08x.ska' % k)
    return p.read_bytes() if p.is_file() else _gesto(k)


_CERROJO = threading.Lock()


def _gesto(k):
    """Los gestos se arman al usarlos, sobre una actuacion de la copia del juego de cada uno (gestos_wor.py): en data/estudio no va nada del juego.
    Armar uno tarda mas de un segundo: queda guardado en la PC del usuario."""
    global _L
    with _CERROJO:
        if k in _HECHAS: return _HECHAS[k]
        c = next((x['gesto'] for x in indice() if x.get('gesto') and key(x['roles']['v']) == k), None)
        if c is None: return None
        import core, gestos_wor
        _L = _L or core.Library(); base = (CARPETA / ('%08x.ska' % key('estudio_medita_v'))).read_bytes(); orig = _L.del_juego(gestos_wor.CUERPO[c][0])
        if orig is None: return None
        f = pathlib.Path(os.environ.get('LOCALAPPDATA', str(pathlib.Path.home()))) / 'GHWoR UE Animation Studio' / 'cache_estudio' / ('%08x_%s.ska' % (k, hashlib.md5(b'%d' % gestos_wor.VERSION + base + orig).hexdigest()[:12]))
        try: d = f.read_bytes()
        except OSError: d = None
        if not d:
            d = gestos_wor.hacer(c, base, _L)
            if d is None: return None
            try: f.parent.mkdir(parents=True, exist_ok=True); t = f.with_suffix('.tmp'); t.write_bytes(d); t.replace(f)
            except OSError: pass
        _HECHAS[k] = d
        return d


def preparar():
    """Deja armados todos los gestos (en un hilo aparte, al abrir una cancion): despues salen del disco al instante."""
    for x in indice():
        if x.get('gesto'):
            try: _gesto(key(x['roles']['v']))
            except Exception: pass
            time.sleep(.2)


def _st(*c): return ('struct', 256, list(c), 0)
def _arr(campo, items): return (68608, campo, ('array', 68096, items, None, 0) if items else ('array', 65536, [], None, 0))


def clase(x):
    """La clase del clip, como la del final de Radio Song (probada en el juego)."""
    fin = int(round(x['seg'] * 30)); ms = fin * 1000 // 30; musicos, ordenes = [], []; suelta = not x.get('microfono')
    def orden(t, guion, l, *mas): ordenes.append(_st((65792, 0x906b67ba, t + int(t % 100 in (34, 66))), (68864, 0xa6d2d890, guion), (68096, 0x7031f10c, _st((68864, 0xa1dc81f9, ROL[l]), *mas))))
    for l, n in x['roles'].items():
        c = [(68864, 0xa1dc81f9, ROL[l]), (66304, 0x3b8011e6, MARCA['v'] if len(x['roles']) > 1 else MARCA[l]), (68864, 0x98549ba4, key(n)), (65792, 0x289bdeeb, 0), (65792, 0x39e03f6d, fin), (65792, 0xdd8d1e1f, 1),
             (68864, 0xdc908ab8, SLAVE), (68864, 0x269fb7db, SLAVE)]
        musicos.append(_st(*(c + [(68864, i, NADA) for i in (0x55cc895e, 0xd8611ec5, 0x0d80e8bb)] * (l != 'd'))))
        if suelta:
            orden(120, MANOS_FUERA, l); orden(ms - 120, MANOS, l)
            if l != 'd': orden(120, PIE_FUERA, l)
            if l == 'v': orden(ms - 120, PIE, l)
        if l == 'd':
            for t in (104, 404): orden(t, 0xcfecb22c, l, (68864, 0x4efde735, 0x57e199f1))          # los brazos sin la guia de la bateria
    cams = [_st((65792, 0x53f1df98, i), (66304, 0xa1dc81f9, b'TRG_Geo_Camera_Performance_SING01'), (68864, 0x98549ba4, key(n))) for i, n in enumerate(x['camaras'])]
    ordenes.sort(key=lambda o: o[2][0][2])          # el juego las recorre en fila esperando la hora de cada una: desordenadas, el bajo se escondia recien al final y flotaba en el baile
    return ('struct', 256, [_arr(0xc5d6bef1, musicos), _arr(0x94a0d895, cams), _arr(0x65c1ecd3, ordenes)], 0)


def fichas():
    """Las entradas para el catalogo de momentos (rb3_pak.momentos)."""
    global _F
    if _F is None:
        _F = []
        for x in indice():
            roles = {l: key(n) for l, n in x['roles'].items()}; cams = [key(n) for n in x['camaras']]; ms = int(round(x['seg'] * 1000))
            _F.append(dict(id=key('estudio_' + x['id']), juego='Animaciones del Estudio', cancion='', roles=roles, clase=clase(x), ini=0, fin=int(round(x['seg'] * 30)) * 2, camaras=cams, skas=sorted(set(roles.values()) | set(cams)),
                           nombre=x['nombre'], miembros=''.join(roles), dura_roles={l: ms for l in roles}, principal=ms, estudio=x['grupo'], que_hace=x['que_hace'], manos_libres=not x.get('microfono')))
    return _F
