"""Vista previa de una camara como la define el juego: se dibuja la banda en perspectiva desde la posicion, el giro y el campo visual reales
de la toma (data/camaras_juego.pkl, sacado del escenario de referencia por mk_camaras_juego.py).

Mundo del juego: Y arriba, la banda mira hacia +Z y el publico esta en +Z. Una camara sin giro mira hacia +Z; su derecha en pantalla es -X local.
Las tomas atadas a un musico dan la posicion respecto de el. Las que 'mueve una animacion' (lejos / detras) siguen la animacion de camara
'_c01' / '_c02' del loop que esta tocando ese musico.
"""
import math, pathlib, pickle

import numpy as np
from PySide6 import QtCore, QtGui

import core

AQUI = pathlib.Path(__file__).resolve().parent
_DATOS = None
ALTO_HUESO = np.array([0.0, 1.05, 0.25])            # camaras atadas a la guitarra: cerca del cuerpo del instrumento
# notas cuya toma sigue la animacion de camara del loop: (rol, sufijo)
POR_ANIMACION = {10: ('g', '_c01'), 11: ('g', '_c02'), 15: ('v', '_c01'), 16: ('v', '_c02'), 20: ('b', '_c01'), 21: ('b', '_c02'), 25: ('d', '_C01'), 26: ('d', '_C02')}
LOOP_BATERIA = 'DrumDroid_StandardLP'          # loop de baterista con camaras _C01/_C02 (el juego mueve las notas 25/26 con la camara del loop del baterista)
DE_MOMENTO = {3, 4, 5, 6} | set(range(90, 100))     # solo existen mientras corre un momento de banda o un clip con camara


_TABLA = None
_ZONAS = {}


def olvidar():
    global _DATOS, _TABLA
    _DATOS = _TABLA = None; _ZONAS.clear()


def tabla_notas():
    """Notas de camara del juego (qb ce6492e4 / 78e0a256)."""
    global _TABLA
    if _TABLA is None:
        import juego, qbfile
        from qblib import files
        d = juego.datos() / 'pak'; doc = next(q for fn, q in files(str(d / 'qb.pak.xen'), str(d / 'qb.pab.xen')) if fn == 0xce6492e4)
        _TABLA = next(s for s in qbfile.read(doc)[1] if s[1] == 0x78e0a256)[3][2]
    return _TABLA


def datos_de(zona):
    """Camaras y marcas de los musicos de un escenario, leidas de su paquete (el primero instalado que las traiga)."""
    z = zona.lower()
    if z not in _ZONAS:
        import escenario, mk_camaras_juego as MK
        _ZONAS[z] = {}
        for p in escenario.paks_zona(z):
            try: r = MK.datos_zona(z, tabla_notas(), p.parent)
            except Exception: continue
            if r['notas'] and len(r['actores']) == 4: _ZONAS[z] = r; break
    return _ZONAS[z]


def datos():
    global _DATOS
    if _DATOS is None: _DATOS = datos_de('z_riothouse')
    return _DATOS


NOMBRES_ZONA = {'z_barbarian': 'Barbarian', 'z_egypt': 'Egypt', 'z_epicstage': 'Epic Stage', 'z_festival': 'Festival', 'z_finalbattle': 'Final Battle', 'z_cube': 'The Cube', 'z_credits': 'Credits',
                'z_houseband': 'House Band', 'z_mansionstudio': 'Mansion Studio', 'z_modular': 'Modular', 'z_punkstage': 'Punk Stage', 'z_riothouse': 'Riot House'}
NO_SALA = {'z_in_game', 'z_studio', 'z_viewer', 'z_visualizer', 'z_screenshot', 'z_gh6intro'}          # zonas del juego que no son un escenario para tocar
ETIQUETA = {'gh5': 'GH5', 'bh': 'BH', 'ghm': 'GHM', 'ghwt': 'GHWT', 'ghvh': 'GHVH', 'ghsh': 'GHSH'}


def _nombre_de_mod(p):
    """Como se llama la sala de un mod: su mod.ini ('Escenario Cairo - GH5') o la lista que deja Ultimate Edition al importar."""
    import re
    z = p.name[:-len('.pak.xen')].lower()
    for t in p.parent.glob('imported_venues_*.txt'):
        for b in t.read_text(encoding='utf-8-sig', errors='replace').split('[venue]'):
            d = dict(x.split('=', 1) for x in b.splitlines() if '=' in x)
            if d.get('zone', '').strip().lower() == z: return '%s - %s' % (d.get('name', z[2:]).strip(), ETIQUETA.get(d.get('game', '').strip(), d.get('game', '').strip().upper()))
    ini = next((c / 'mod.ini' for c in (p.parents[2], p.parents[1]) if (c / 'mod.ini').is_file()), None)
    if ini is not None:
        m = re.search(r'^\s*name\s*=\s*(.+)$', ini.read_text(encoding='utf-8-sig', errors='replace'), re.I | re.M)
        if m: return re.sub(r'^Escenario\s+', '', m.group(1).strip())
    return z[2:].replace('_', ' ').title()


def zonas():
    """[(clave, nombre)] de los escenarios instalados: los del juego y, abajo, los de los mods."""
    import escenario
    de = lambda p: p.name[:-len('.pak.xen')].lower(); out = {}; mods = {}
    for p in escenario.ZONAS.glob('*.pak.xen'):
        z = de(p)
        if z.startswith('z_') and z not in NO_SALA: out[z] = NOMBRES_ZONA.get(z) or z[2:].replace('_', ' ').title()
    for c in escenario._carpetas_mods():
        for p in c.glob('*.pak.xen'):
            z = de(p)
            if z.startswith('z_') and z not in out and z not in mods and z not in NO_SALA: mods[z] = _nombre_de_mod(p)
    return sorted(out.items(), key=lambda x: x[1].lower()) + sorted(mods.items(), key=lambda x: (x[1].rsplit(' - ', 1)[-1], x[1].lower()))


def usar_zona(zona):
    """Cambia el escenario de referencia: camaras y marcas de los musicos de esa zona."""
    global _DATOS
    _DATOS = datos_de(zona)
    return _DATOS


def mat_q(q3):
    x, y, z = q3; w = math.sqrt(max(0.0, 1 - x * x - y * y - z * z)); return core.quat_to_mat((x, y, z, w))


def rot_y(a):
    c, s = math.cos(a), math.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def variantes(nota):
    return len(datos().get('notas', {}).get(nota, []))


ALTO = {'pecho': 1.30, 'cuello': 1.50, 'cabeza': 1.62}


def camara(nota, frac, variante=0, objetivo=None, seg=None, marcas=None):
    """(posicion, matriz de giro, campo visual en grados) de la toma en el punto frac (0..1) de su recorrido; None si no hay datos.
    objetivo(rol, hueso) -> posicion en el mundo del hueso al que la toma apunta (si no se da, la marca del musico a la altura del hueso).
    marcas {musico: marca donde esta parado}: una toma atada va con el musico, y en un momento de banda el juego lo muda de marca."""
    D = datos(); tomas = D.get('notas', {}).get(nota)
    if not tomas: return None
    t = tomas[variante % len(tomas)]
    if t['movida_por_animacion']: return None
    A = D['actores']; a = t['a']; b = t['b'] or a; f = min(1.0, max(0.0, frac))
    quien = a['atada']; donde = (marcas or {}).get(quien, quien); mudado = donde != quien and donde in A and quien in A
    gira = None
    if mudado:                                                                    # el objeto toma tambien el giro de la marca nueva
        g0, g1 = giro_de(quien), giro_de(donde)
        if g0 is not None or g1 is not None: gira = (np.eye(3) if g1 is None else g1) @ (np.eye(3) if g0 is None else g0).T
    def base(p):
        if p['atada'] not in A: return np.zeros(3) + (ALTO_HUESO if p['hueso'] else 0)
        o = np.array(A[donde if mudado and p['atada'] == quien else p['atada']], dtype=float)
        return o + (ALTO_HUESO if p['hueso'] else 0)
    onda = t.get('onda') if seg is not None else None
    if onda: f = min(1.0, max(0.0, frac * seg / max(0.05, onda['dura'])))          # el vaiven dura lo suyo, no lo que dure el corte
    if t.get('medio'):                                                            # curva que pasa por los tres puntos
        m = t['medio']; ka, km, kb = 2 * (f - 0.5) * (f - 1), -4 * f * (f - 1), 2 * f * (f - 0.5)
    else:
        m = a; ka, km, kb = 1 - f, 0.0, f
    C = (base(a) + np.array(a['pos'])) * ka + (base(m) + np.array(m['pos'])) * km + (base(b) + np.array(b['pos'])) * kb
    if onda and f < 1: C = C + np.array(onda['amp']) * math.sin(math.radians(f * onda['vueltas'] * 360))
    qa = np.array(a['giro']); qb = np.array(b['giro'])
    R = mat_q(tuple(qa * ka + np.array(m['giro']) * km + qb * kb)); fov = a['fov'] * ka + m['fov'] * km + b['fov'] * kb
    if gira is not None:
        o = np.array(A[donde], dtype=float); C = o + gira @ (C - o); R = gira @ R
    if t['giro_orbita']:
        piv = base(a); ang = math.radians(t['giro_orbita']) * f; Ry = rot_y(ang); C = piv + Ry @ (C - piv); R = Ry @ R
    if a.get('mira') in A and a.get('desp'):
        # La toma sigue a un musico: el juego gira la camara hasta dejar ese hueso en un punto fijo de la pantalla
        # (desp: x en medios anchos, y en medias alturas hacia abajo).
        da = np.array(a['desp']); db = np.array(b['desp'] if b.get('desp') else a['desp']); ox, oy = da * (1 - f) + db * f
        T = np.array(objetivo(a['mira'], a.get('mira_hueso', 'pecho')) if objetivo else np.array(A[a['mira']]) + np.array([0, ALTO[a.get('mira_hueso', 'pecho')], 0]), dtype=float)
        k = 1.0 / math.tan(math.radians(max(4.0, min(140.0, fov))) / 2.0)
        for _ in range(2):
            fw, up = R[:, 2], R[:, 1]; r = np.cross(fw, up); v = T - C; z = float(v @ fw)
            if z < 0.05: break
            d_yaw = math.atan2(float(v @ r), z) - math.atan(ox / k); d_pit = math.atan2(float(v @ up), z) - math.atan(-oy * 9 / 16.0 / k)
            R = eje(up, -d_yaw) @ eje(r, d_pit) @ R
    return C, R, fov


def eje(n, a):
    """Giro de angulo a alrededor del eje n (Rodrigues)."""
    n = np.array(n, dtype=float); n /= (np.linalg.norm(n) + 1e-12); c, s = math.cos(a), math.sin(a)
    K = np.array([[0, -n[2], n[1]], [n[2], 0, -n[0]], [-n[1], n[0], 0]])
    return np.eye(3) + s * K + (1 - c) * (K @ K)


def camara_de_loop(lib, clave_loop, sufijo, cuadro, pos_actor, nombres, giro=None):
    """Toma que sigue la animacion de camara del loop (<loop>_c01...): hueso 0 = cambio de ejes, hueso 1 = la camara, hueso 2 = media vuelta."""
    from qblib import key
    n = nombres.get(clave_loop)
    if not n: return None
    try: c = lib.clip(key(n + sufijo))
    except Exception: return None
    if c is None or not c.trans.get(1): return None
    d = getattr(c.extra, 'duration', 0) or 0
    vuelta = (d - 2 / 30.0 if d > 1.0 else d) * core.FPS          # va en ciclo con su loop (misma vuelta que el musico: 2 cuadros menos)
    return camara_de_clip(c, cuadro % vuelta if vuelta >= 1 else cuadro, pos_actor, giro)


def camara_de_clip(c, cuadro, pos_actor, giro=None):
    """Camara de un clip '<anim>_c0N' anclada al musico: hueso 0 = ejes, hueso 1 = camara (posicion relativa a la marca del musico)."""
    if c is None or not c.trans.get(1): return None
    t = min(max(0.0, cuadro), max(1, c.frames) - 1)
    M = lambda b: core.quat_to_mat(c.sample_rot(b, t, np.array([0, 0, 0, 1.0]))).T
    M0 = M(0) if giro is None else giro @ M(0)
    R = M0 @ M(1); C = np.array(pos_actor, dtype=float) + M0 @ np.array(c.sample_trans(1, t, np.zeros(3)), dtype=float)
    fov = 72.0
    try:
        import struct
        raw = c.extra.ckey_raw; v = struct.unpack('>f', raw[12:16])[0]
        if 0.05 < v < 3.0: fov = math.degrees(v)
    except Exception: pass
    return C, R, fov


class Vista:
    """Proyeccion en perspectiva dentro de un cuadro 16:9 del widget."""
    def __init__(self, cam, rect):
        self.C, R, fov = cam; self.f = R[:, 2]; self.u = R[:, 1]; self.r = np.cross(self.f, self.u)
        self.rect = rect; self.k = (rect.width() / 2.0) / math.tan(math.radians(max(4.0, min(140.0, fov))) / 2.0)

    def proyectar(self, P):
        v = np.atleast_2d(P) - self.C; z = v @ self.f; zz = np.where(z > 0.05, z, np.nan)
        return self.rect.center().x() + (v @ self.r) / zz * self.k, self.rect.center().y() - (v @ self.u) / zz * self.k, z

    def linea(self, p, a, b, n=10):
        """Segmento 3D con recorte contra el plano cercano (se parte en tramos)."""
        t = np.linspace(0, 1, n + 1)[:, None]; P = np.array(a, dtype=float) * (1 - t) + np.array(b, dtype=float) * t; X, Y, Z = self.proyectar(P)
        for i in range(n):
            if Z[i] > 0.05 and Z[i + 1] > 0.05: p.drawLine(QtCore.QPointF(X[i], Y[i]), QtCore.QPointF(X[i + 1], Y[i + 1]))


def giro_de(letra):
    """Giro del musico en la sala activa (Mansion Studio y Punk Stage los tienen rotados); None si mira al publico."""
    q = datos().get('giros', {}).get(letra)
    return mat_q(q) if q and max(abs(x) for x in q) > 1e-3 else None


def a_mundo(V, base_xy, pos_actor, giro=None):
    """Vertices del munieco (cuadro de dibujo del editor: Z arriba, mira a -X) -> mundo del juego (Y arriba, mira a +Z), parado en su marca."""
    x = V[:, 0] - base_xy[0]; y = V[:, 1] - base_xy[1]; z = V[:, 2]
    W = np.stack([-y, z, -x], 1)
    if giro is not None: W = W @ giro.T
    return W + np.array(pos_actor, dtype=float)


def lienzo(vista, P_centro):
    """Buffer del cuadro para una figura: si esta muy cerca se dibuja a menor resolucion (puntos de hasta 7 px) y se estira, asi no quedan huecos."""
    z = float(max(0.3, (np.array(P_centro, dtype=float) - vista.C) @ vista.f)); sz = vista.k * 0.03 / z
    esc = max(1.0, sz / 6.0); w = max(8, int(vista.rect.width() / esc)); h = max(8, int(vista.rect.height() / esc))
    return np.zeros((h, w), dtype=np.uint32), esc, int(min(7, max(2, math.ceil(sz / esc) + 1)))


def salpicar(buf, esc, sz, vista, P, col):
    """Puntos 3D de color en el buffer (ARGB), del mas lejano al mas cercano."""
    h, w = buf.shape; X, Y, Z = vista.proyectar(P)
    ok = np.isfinite(X) & (Z > 0.1); X = (X[ok] - vista.rect.left()) / esc; Y = (Y[ok] - vista.rect.top()) / esc; Z = Z[ok]; col = np.clip(col[ok], 0, 255).astype(np.uint32)
    if not len(Z): return
    lim = 1e6; X = np.clip(X, -lim, lim); Y = np.clip(Y, -lim, lim)
    orden = np.argsort(-Z); px = X[orden].astype(np.int32) - sz // 2; py = Y[orden].astype(np.int32) - sz // 2; c = col[orden]
    v = np.uint32(0xFF000000) | (c[:, 0] << 16) | (c[:, 1] << 8) | c[:, 2]
    for dy in range(sz):
        for dx in range(sz):
            ix = px + dx; iy = py + dy; m = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h); buf[iy[m], ix[m]] = v[m]


def imagen(buf):
    h, w = buf.shape
    return QtGui.QImage(buf.data, w, h, w * 4, QtGui.QImage.Format_ARGB32).copy()


def colores(mq, Nn, col_malla, tinte, vista):
    nn = Nn / (np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-9)
    Ln = np.stack([-nn[:, 1], nn[:, 2], -nn[:, 0]], 1); L = -vista.f * 0.6 + np.array([0.2, 0.75, 0.0]); L /= np.linalg.norm(L)
    luz = 0.36 + 0.64 * np.clip(Ln @ L, 0, 1)
    return col_malla[mq.mesh] * luz[:, None] * 0.85 + np.array(tinte) * 0.15
