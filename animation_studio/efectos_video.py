"""Efectos de la esfera y del cubo de las escenas de video (escenas_video.py): el visualizador del juego, que se mueve con la musica.

Un efecto es '' (el de siempre), el numero de uno de los del juego ('1a2b3c4d') o uno propio: ese numero, una arroba y el color
('1a2b3c4d@ff8800'), que sale con los dibujos y movimientos del efecto elegido pintados de ese color. Los del juego se nombran por su clave;
los propios se arman al exportar con la copia de WoR del usuario."""
import struct

import chnk, qbfile, escenario
from qblib import key

U = lambda v: v & 0xffffffff
NORMAL = 0x35178053          # el que arranca puesto (el de la sala de prueba de la demo)
# los de los bancos del juego (visualizer_data.qb), nombrados por el banco donde aparecen primero
NOMBRES = {
    0x7d3c2de7: 'Clásico 1', 0xe4a9fec7: 'Clásico 2', 0xee028b40: 'Clásico 3', 0x9351749a: 'Clásico 4', 0x0a582520: 'Clásico 5',
    0x7d5f15b6: 'Clásico 6', 0x04a61a38: 'Clásico 7', 0xdb316373: 'Clásico 8', 0x0a3b1d71: 'Clásico 9', 0xc4776c45: 'Dance 1',
    0x4a32de80: 'Dance 2', 0xb3705cd3: 'Dance 3', 0x832b8775: 'Dance 4', 0x2d14c970: 'Dance 5', 0x5a13f9e6: 'Dance 6',
    0x9141b7e3: 'Dance 7', 0x5d7e3dff: 'Dance 8', 0xccb10ae4: 'Dance 9', 0xe571b949: 'Dance 10', 0xe79a3927: 'Disco 1',
    0xecf83726: 'Disco 2', 0x82f9495b: 'Disco 3', 0x6978778e: 'Disco 4', 0x059c57d6: 'Disco 5', 0x4d02de7a: 'Disco 6',
    0xca1e317e: 'Disco 7', 0x16282e22: 'Disco 8', 0x9185107c: 'Metal 1', 0x088c41c6: 'Metal 2', 0x96e8d465: 'Metal 3',
    0x0fe185df: 'Metal 4', 0x7f8b7150: 'Metal 5', 0xe1efe4f3: 'Metal 6', 0x68ae501e: 'Pop 1', 0x17b95bd7: 'Pop 2',
    0xc2a556c5: 'Pop 3', 0x1c9ddcf8: 'Pop 4', 0xed4419c0: 'Pop 5', 0xeb73c519: 'Anillos 1', 0x250196ef: 'Anillos 2',
    0xee9135bb: 'Anillos 3', 0x9996052d: 'Anillos 4', 0xb055b155: 'Anillos 5', 0x70f5a018: 'Anillos 6', 0xe9fcf1a2: 'Anillos 7',
    0x2f4937c8: 'Anillos 8', 0x07f2908e: 'Anillos 9', 0xc4e56adb: 'Intensidad 1', 0x2aeb0bf7: 'Intensidad 2', 0xb48f9e54: 'Intensidad 3',
    0x35178053: 'Intensidad 4', 0xcda32449: 'Intensidad 5', 0xdb00848d: 'Intensidad 6', 0x620706e8: 'Intensidad 7', 0xfe7b4bfb: 'Intensidad 8',
    0xf6e02e94: 'Intensidad 9', 0xdb19e17f: 'Intensidad 10', 0x9393c4c8: 'Intensidad 11',
}
_JUEGO = None


def partir(e):
    """(clave del efecto del juego, color (r, g, b) o None)"""
    if not e: return NORMAL, None
    base, _, c = str(e).partition('@')
    return int(base, 16), tuple(bytes.fromhex(c)) if c else None


def nombre(e):
    if not e: return 'El de siempre'
    base, c = partir(e); n = NOMBRES.get(base, '%08x' % base)
    return '%s, en color #%02x%02x%02x' % ((n,) + c) if c else n


def color(e):
    """El color con que se muestra en la vista del Studio; None si no se sabe (sin la copia del juego)."""
    base, c = partir(e)
    if c: return c
    try: arr = _juego().get(base)
    except ValueError: return None
    vistos = []
    def mirar(v, es=False):
        if not isinstance(v, tuple): return
        if es and v[0] == 'array' and v[2] and len(v[2]) == 4: vistos.append(v[2][:3]); return
        if v[0] == 'struct':
            for t, i, x in v[2]: mirar(x, U(i) == U(key('color')))
        elif v[0] == 'array':
            for x in v[2] or []: mirar(x, es)
    mirar(arr)
    vivos = [x for x in vistos if max(x) - min(x) > 40] or vistos          # los grises y blancos no dicen el color
    return tuple(int(sum(x[i] for x in vivos) / len(vivos)) for i in range(3)) if vivos else None


def clave(sid, e):
    """El nombre que va en el evento del juego."""
    base, c = partir(e)
    return base if c is None else U(key('%s_efecto_%08x_%02x%02x%02x' % ((sid, base) + c)))


def _abrir(p):
    b = p.read_bytes()
    return chnk.unpack(b) if b[:4] == b'CHNK' else b


def _juego():
    """{clave: array qb} de los efectos, leidos de la copia de WoR."""
    global _JUEGO
    if _JUEGO is None:
        d = escenario.ZONAS.parent / 'PAK'
        if not (d / 'qb.pak.xen').is_file(): raise ValueError('Para crear un efecto propio hace falta la copia de Warriors of Rock (no encuentro su qb.pak).')
        pak, pab = _abrir(d / 'qb.pak.xen'), _abrir(d / 'qb.pab.xen'); out = {}
        for i in range(0, len(pak), 32):
            ext, off, size = struct.unpack_from('>3I', pak, i)
            if ext == 0x2cb3ef3b: break
            try: secs = qbfile.read(pab[off:off + size])[1]
            except Exception: continue
            for s in secs:
                if U(s[1]) in NOMBRES and isinstance(s[3], tuple) and s[3][0] == 'array': out[U(s[1])] = s[3]
        _JUEGO = out
    return _JUEGO


def _pintar(v, color):
    """Copia del valor qb con los 'color' de [r, g, b, a] pasados a ese color (conserva el brillo y la transparencia de cada uno)."""
    if not isinstance(v, tuple): return v
    if v[0] == 'struct': return (v[0], v[1], [(t, i, _tinta(x, color) if U(i) == U(key('color')) else _pintar(x, color)) for t, i, x in v[2]]) + tuple(v[3:])
    if v[0] == 'array': return (v[0], v[1], [_pintar(x, color) for x in v[2] or []]) + tuple(v[3:])
    return v


def _tinta(v, color):
    if not (isinstance(v, tuple) and v[0] == 'array' and v[2] and len(v[2]) == 4 and all(isinstance(x, int) for x in v[2])): return _pintar(v, color)
    luz = max(v[2][:3]) / 255
    return (v[0], v[1], [round(c * luz) for c in color] + [v[2][3]]) + tuple(v[3:])


def propio(e):
    """El struct qb {primitives=[...]} de un efecto propio."""
    base, color = partir(e); arr = _juego().get(base)
    if arr is None: raise ValueError('El efecto %s no está en la copia del juego.' % nombre(e))
    return ('struct', 256, [(68608, key('primitives'), _pintar(arr, color))], 0)
