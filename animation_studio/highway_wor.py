"""Texturas del highway de Guitar Hero: Warriors of Rock, leidas del juego instalado (nunca se empaquetan con el Studio).

  ZONES/z_in_game.pak  sprites del gameplay en gris cromado que el juego tiñe con el color de cada traste:
                       gema (2349b6cd), boton de la linea de golpe (7761efb4), brillo al tocar (c5576117), barra de bombo / nota abierta
                       (b69dc21e), cola de nota larga (d96d3be3), estrella (45c726d2)
  ZONES/z_in_game.pak  tambien el mastil de WoR (cc8983d6)
  PAK/highway_galleries.pak  los mastiles viejos de GH3 / World Tour que WoR trae como opcion (.img de 256x512, DXT1)
Formato: .tex = varias imagenes con la cabecera FACECAA7 (texturas.entradas); .img = una sola, misma ficha de 40 bytes y los datos al final de la fila.
"""
import pathlib, struct

import numpy as np

GEMA, BOTON, BRILLO, BARRA, COLA, ESTRELLA = 0x2349b6cd, 0x7761efb4, 0xc5576117, 0xb69dc21e, 0xd96d3be3, 0x45c726d2
MASTIL_WOR = 0xcc8983d6                                             # el mastil propio de WoR (512x1024, z_in_game; el alfa no es opacidad)
MASTIL_DEF = MASTIL_WOR
# Piezas del highway como las arma el juego (scripts del qb vanilla: 423bc7d4 = armado del highway y los botones, materiales en 9761638d)
RIEL, CUERDA, TRASTE = 0x388dd606, 0x2ed9ac77, 0x18fc2c43       # sidebar (material 38f78411), cuerda (3e4f70b3), barra de pulso (53bb3754)
# boton de cada traste en reposo: labio (z 4.4), medio = plato + carpa + aro coloreado (4.1), tapa (4.3); verde y naranja comparten texturas, rojo y azul tambien
# tapa = pasada 0 de la cabeza y aro_tapa = pasada 1 con el color del traste (el aro chico alrededor de la tapa)
# gema = material b76802f1 del boton: platillo oscuro (pasada 0) + aro con el color del traste (pasada 1); la pasada 2 es el brillo, apagado
BOTONES = {'go': dict(labio=0x3c08fc67, plato=0xd923a0d3, carpa=0x7a3b6bb3, aro=0x7ba886b7, tapa=0x173d5aff, aro_tapa=0x57960a48, gema=0x9e83da03),
           'rb': dict(labio=0x81c290a9, plato=0x64e9cc1d, carpa=0xc7f1077d, aro=0xc662ea79, tapa=0xaaf73631, aro_tapa=0x46eb6031, gema=0x2349b6cd),
           'y': dict(labio=0x5c54492c, plato=0xb97f1598, carpa=0x1a67def8, aro=0x1bf433fc, tapa=0x7761efb4, aro_tapa=0xff10bbd9, gema=0xfedf6f48)}
# gema que baja por el highway (material molde 1c6e6cf5 del qb): borde (pasada 0, blanco), cono con el color del traste (pasada 1), tapa blanca (pasada 2)
GEMA_JUEGO = dict(borde=0xcfa3d7fa, cuerpo=0x452cb6d1, tapa=0xa8561777)
GRUPO_BOTON = ('go', 'rb', 'y', 'rb', 'go')                      # verde, rojo, amarillo, azul, naranja
PIEZAS = {RIEL, CUERDA, TRASTE} | set(GEMA_JUEGO.values()) | {k for b in BOTONES.values() for k in b.values()}
# medidas del highway de un jugador (global 83b70988 del qb, pantalla de 1280x720)
LAYOUT = dict(abajo=655.0, alto=350.0, ancho_arriba=160.0, ensancha=2.2, fundido=30.0, escala_boton=0.8, cuerda=(0.65, 0.75), riel=0.32 * 2)
_CACHE = {}


def carpeta(raiz):
    import juego
    c = juego.datos(raiz) / 'compressed'
    return c if (c / 'ZONES' / 'z_in_game.pak.xen').is_file() else None


def _leer(p):
    import chnk
    b = p.read_bytes(); return chnk.unpack(b) if b[:4] == b'CHNK' else b


def _texturas(b, quiero):
    import texturas as TX
    out = {}; i = b.find(bytes.fromhex('facecaa7'))
    while i >= 0 and len(out) < len(quiero):
        dt = b[i:]
        for k, (w, h, fm, off, ln) in TX.entradas(dt).items():
            if k in quiero and k not in out:
                try: out[k] = _l8a8(dt, w, h, off) if fm == 16 and k == CUERDA else TX.decodificar(dt, w, h, fm, off)
                except Exception: pass
        i = b.find(bytes.fromhex('facecaa7'), i + 4)
    return out


def _l8a8(dt, w, h, off):
    """La cuerda viene en 16 bits: alfa (byte alto, la silueta lisa) + luminancia (byte bajo, el entorchado), teselada como las demas."""
    import texturas as TX
    n = TX.alinear(w, 32) * TX.alinear(h, 32); ys, xs = np.mgrid[0:h, 0:w]
    v = np.frombuffer(dt, dtype='>u2', count=n, offset=off)[TX._tiled(xs, ys, w, 1)].astype(np.int32)
    L = v & 255; return np.stack([L, L, L, (v >> 8) & 255], -1).astype(np.uint8)


def _imgs(b):
    import rb3_pak, texturas as TX
    out = []
    for e, d in rb3_pak.filas(b):
        if e[0] != 0xdad5e950 or len(d) < 64: continue
        w = struct.unpack_from('>10I', d, 0); W, H = w[2] >> 16, w[2] & 0xffff; fm = (w[5] >> 8) & 0xff
        if (W, H) != (256, 512): continue                               # los mastiles (lo demas son botones del menu)
        try: out.append((e[4] & 0xffffffff, TX.decodificar(d, W, H, fm, len(d) - w[8])))
        except Exception: pass
    return out


def cargar(raiz):
    """{'sprites': {clave: RGBA}, 'mastiles': [(clave, RGBA)]} o None si no esta WoR."""
    c = carpeta(raiz)
    if c is None: return None
    if str(c) not in _CACHE:
        try:
            spr = _texturas(_leer(c / 'ZONES' / 'z_in_game.pak.xen'), {GEMA, BOTON, BRILLO, BARRA, COLA, ESTRELLA, MASTIL_WOR} | PIEZAS)
            mas = _imgs(_leer(c / 'PAK' / 'highway_galleries.pak.xen')) if (c / 'PAK' / 'highway_galleries.pak.xen').is_file() else []
            if MASTIL_WOR in spr:
                m = spr.pop(MASTIL_WOR).copy(); m[..., 3] = 255; mas.insert(0, (MASTIL_WOR, m))
            _CACHE[str(c)] = dict(sprites=spr, mastiles=mas) if GEMA in spr and BOTON in spr else None
        except Exception: _CACHE[str(c)] = None
    return _CACHE[str(c)]


_QT = {}


def qt(raiz):
    """Las mismas texturas como QImage para la linea de tiempo del editor: mastil acostado (el tiempo corre a la derecha) y sprites. None si no esta WoR."""
    if raiz in _QT: return _QT[raiz]
    from PySide6 import QtGui
    import numpy as np_
    d = cargar(raiz); r = None
    if d is not None:
        def qi(a):
            a = np_.ascontiguousarray(a); return QtGui.QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888).copy()
        S = d['sprites']; r = {n: qi(S[k]) for n, k in (('gema', GEMA), ('cola', COLA)) if k in S}
        m = dict(d['mastiles']).get(MASTIL_WOR)
        if m is not None: r['mastil'] = qi(m).transformed(QtGui.QTransform().rotate(-90))
        r['_tinte'] = {}
    _QT[raiz] = r; return r


def tenido(T, nombre, color):
    """Sprite gris cromado teñido del color del traste, como lo colorea el juego."""
    from PySide6 import QtGui
    if not T or nombre not in T: return None
    k = (nombre, color.rgba()); c = T['_tinte']
    if k not in c:
        base = T[nombre]; im = base.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied); q = QtGui.QPainter(im)
        q.setCompositionMode(QtGui.QPainter.CompositionMode_Overlay); q.fillRect(im.rect(), color)
        q.setCompositionMode(QtGui.QPainter.CompositionMode_Multiply); c2 = QtGui.QColor(color); c2.setAlpha(110); q.fillRect(im.rect(), c2)
        q.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn); q.drawImage(0, 0, base); q.end(); c[k] = im
    return c[k]
