import os
"""Paneles del editor de cancion (estilo estudio): navegador del proyecto, vista de escena, panel de cancion, estilo oscuro."""
import bisect, math, pathlib, pickle, subprocess, sys, time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

import core
import judy

ESTILO = """
QDialog, QWidget { background:#15171c; color:#d7dae3; font-size:12px; }
QPushButton { background:#23262e; border:1px solid #343845; border-radius:7px; padding:7px 9px; color:#e6e8ee; }
QPushButton:hover { background:#2b2f39; } QPushButton:checked { border:2px solid #e8892b; color:#ffb35c; }
QPushButton#play { background:#1f3b2c; border-color:#2f6b49; color:#7be0a4; } QPushButton#export { background:#3a2a14; border-color:#e8892b; color:#ffc27a; }
QLineEdit, QComboBox { background:#1d2027; border:1px solid #343845; border-radius:7px; padding:6px; }
QTreeWidget { background:#1a1c22; border:1px solid #262a33; border-radius:8px; outline:0; }
QTreeWidget::item { padding:4px 2px; } QTreeWidget::item:selected { background:#2d3340; color:#fff; }
QFrame#panel, QWidget#panel { background:#1a1c22; border:1px solid #262a33; border-radius:8px; }
QLabel#titulo { font-weight:bold; font-size:13px; color:#eef0f5; }
QSlider::groove:horizontal { height:6px; background:#2a2e38; border-radius:3px; } QSlider::sub-page:horizontal { background:#27d3c3; border-radius:3px; }
QSlider::handle:horizontal { background:#e6e8ee; width:14px; margin:-5px 0; border-radius:7px; }
QScrollBar:horizontal { background:#15171c; height:12px; } QScrollBar::handle:horizontal { background:#3a3f4d; border-radius:5px; min-width:30px; }
QScrollBar:vertical { background:#15171c; width:12px; } QScrollBar::handle:vertical { background:#3a3f4d; border-radius:5px; min-height:30px; }
QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; } QScrollArea { border:0; }
QSplitter::handle { background:#15171c; }
QCheckBox { spacing:6px; } QCheckBox::indicator { width:16px; height:16px; border:1px solid #4a4f60; border-radius:4px; background:#1d2027; } QCheckBox::indicator:checked { background:#e8892b; }
"""

CAM_DE_ROL = {range(8, 12): 'g', range(13, 17): 'v', range(18, 22): 'b', range(23, 27): 'd', range(28, 32): 'e', range(33, 35): 'g', range(40, 41): 'g', range(41, 42): 'b', range(35, 36): 'd', range(36, 37): 'b', range(60, 61): 'g', range(61, 63): 'v', range(63, 64): 'g', range(64, 65): 'd',
              range(65, 66): 'b', range(66, 69): 'd', range(69, 70): 'g'}
ZOOM_CAM = {0: 2.3, 1: 1.9, 2: 1.2, 3: 1.6}                     # cerca, 2, lejos, detras


_NOMBRES = None


def nombres():
    """{clave: nombre} de las animaciones y camaras de todos los juegos (sacados de los archivos del juego por coincidencia de hash)."""
    global _NOMBRES
    if _NOMBRES is None:
        try: _NOMBRES = pickle.load(open(core.AQUI / 'data' / 'anim_nombres.pkl', 'rb'))
        except Exception: _NOMBRES = {}
    return _NOMBRES


def nombre_anim(k):
    import mocap, animaciones_estudio
    return nombres().get(k) or mocap.lista().get(k, (None,))[0] or animaciones_estudio.lista().get(k, (None,))[0] or '%08x' % k


HUESOS = list(range(0, 21)) + [25, 26]          # pelvis, columna, cabeza, brazos, piernas y pies del esqueleto de WoR
OBJETIVOS = [93, 94, 112, 113]                  # blancos de pies (93, 94) y guitarra (112 cuerpo, 113 mastil); el resto del brazo/pierna lo resuelve el juego por IK
EXTRA = OBJETIVOS + [114]


def _largo(v): return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])          # con tres numeros, np.linalg.norm y np.cross tardan diez veces mas
def _cruz(a, b):
    a0, a1, a2 = a; b0, b1, b2 = b
    return np.array((a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0))


def _ik(R, l1, l2, T, pole):
    """IK de dos huesos: (codo/rodilla, extremo) para llegar a T desde R; el codo se dobla hacia 'pole'."""
    d = T - R; dist = _largo(d)
    if dist < 1e-6: return R + pole * l1, R + pole * l1
    u = d / dist; dc = min(max(dist, abs(l1 - l2) + 1e-3), l1 + l2 - 1e-3)
    a = (l1 * l1 - l2 * l2 + dc * dc) / (2 * dc); h = math.sqrt(max(0.0, l1 * l1 - a * a))
    pv = pole - u * float(pole @ u); n = _largo(pv); pv = pv / n if n > 1e-6 else np.array([0.0, 0.0, 1.0])
    return R + u * a + pv * h, R + u * dc


_I3 = np.eye(3)
def _rodrigues(k, s, v):
    """I + K*s + K@K*v del eje k."""
    x, y, z = float(k[0]), float(k[1]), float(k[2]); xx, yy, zz = x * x, y * y, z * z
    return np.array(((1 - (yy + zz) * v, x * y * v - z * s, x * z * v + y * s), (x * y * v + z * s, 1 - (xx + zz) * v, y * z * v - x * s), (x * z * v - y * s, y * z * v + x * s, 1 - (xx + yy) * v)))


def _rot_de_a(u, v):
    """Rotacion (3x3) mas corta que lleva el vector u sobre v."""
    u = u / (_largo(u) + 1e-12); v = v / (_largo(v) + 1e-12); c = float(u @ v)
    if c > 0.999999: return _I3
    if c < -0.999999:
        ax = _cruz(u, (1.0, 0.0, 0.0)); ax = ax if _largo(ax) > 1e-6 else _cruz(u, (0.0, 1.0, 0.0)); return _rodrigues(ax / _largo(ax), 0.0, 2.0)
    ax = _cruz(u, v); s = _largo(ax); return _rodrigues(ax / s, s, 1 - c)


TILT = 20.0
MANO_GIRO = __import__('os').environ.get('STUDIO_MANO_GIRO', '1') == '1'


SLAVE = 0xfbf730f6                              # cadena de IK con objetivos propios de la animacion
IK_DE_CLIP = (0xdc908ab8, 0x269fb7db)           # ik_targetl, ik_targetr


def sin_traste(momento, anim):
    """El momento de banda apaga la mano del traste de ese musico (fret = false)."""
    cl = momento.get('clase') if momento else None
    from qblib import key
    if not cl:
        import rb3_pak
        c = rb3_pak.campos_de_clip(anim); return bool(c) and c[3] == key('false')
    for t, i, x in cl[2]:
        if i != 0xc5d6bef1: continue
        for ev in x[2]:
            d = {j: v for _, j, v in ev[2]}
            if d.get(0x98549ba4, -1) & 0xffffffff == anim & 0xffffffff: return d.get(key('fret'), 0) & 0xffffffff == key('false')
    return False


def manos_esclavas(momento, anim):
    """(izquierda, derecha): que manos van a 126/127. Solo las que lo piden en el evento de ese musico dentro del momento de banda;
    los clips de camara salen con las manos del clip original de esa animacion; los loops van siempre a la guitarra."""
    cl = momento.get('clase') if momento else None
    if not cl:
        import rb3_pak
        return rb3_pak.manos_de_clip(anim)
    for t, i, x in cl[2]:
        if i != 0xc5d6bef1: continue
        for ev in x[2]:
            d = {j: v for _, j, v in ev[2]}
            if d.get(0x98549ba4, -1) & 0xffffffff == anim & 0xffffffff:
                return tuple(d.get(j, 0) & 0xffffffff == SLAVE for j in IK_DE_CLIP)
    return (False, False)


VUELTA_MENOS = 2 / 30.0          # segundos: el juego da la vuelta 2 cuadros (a 30) antes de la duracion del archivo (g_solo05 en el video 23:45: 6,267 s, no 6,333)


def periodo_de(clip):
    """Cuadros que tarda una vuelta de la animacion en el juego: su duracion menos 2 cuadros a 30 (medido en el juego)."""
    d = getattr(getattr(clip, 'extra', None), 'duration', 0) or 0
    d = d - VUELTA_MENOS if d > 1.0 else d
    return d * core.FPS if d * core.FPS >= 1 else max(1, clip.frames)


class Marioneta:
    """Animacion reducida al cuerpo; calcula la pose 3D (metros, Z arriba) de un cuadro. Las animaciones de WoR no traen antebrazos ni piernas
    completas: los pies van a los blancos 93/94 y, con guitarra, las manos al mastil y al cuerpo de la guitarra (IK de dos huesos)."""
    esclavas = (False, False)
    traste = None             # traste.Traste.en(): diferencia de la mano del traste + pose de sus dedos
    fuerza_ik = None          # (izquierdo, derecho): cuanto va cada brazo a su objetivo; None = del todo

    def __init__(self, sk, clip, guitarra=False):
        self.sk = sk; self.frames = max(1, clip.frames); self.rot = {}; self.tr = {}; self.guitarra = guitarra
        self.periodo = periodo_de(clip)
        for b in range(128):
            ks = clip.rot.get(b)
            if ks: ts = sorted(ks); self.rot[b] = (ts, [ks[t] for t in ts])
            ks = clip.trans.get(b)
            if ks: ts = sorted(ks); self.tr[b] = (ts, [ks[t] for t in ts])
        L = lambda b: float(np.linalg.norm(sk.rest_t[b]))
        self.largos = {'brazo': (L(9), L(10)), 'pierna': (L(16), L(17))}
        self.sgn = 1.0; self.pose_reposo()
        self.base = np.zeros(2)                                          # la animacion va absoluta respecto de la marca, como en el juego (no recentrar)

    def pose_reposo(self):
        """Signo del eje 'adelante' de la pelvis, calculado una vez con el esqueleto en reposo (el pie apunta hacia delante)."""
        g = self._fk(0, {}, rest=True); lat = g[15][:3, 3] - g[18][:3, 3]; fw = np.cross(lat, [0, 0, 1.0]); self.sgn = 1.0 if float(np.dot(fw, [-1.0, 0, 0])) >= 0 else -1.0

    @staticmethod
    def _idx(ts, f): return bisect.bisect_right(ts, f) - 1

    def _q(self, b, f):
        d = self.rot.get(b)
        if not d: return self.sk.rest_q[b]
        ts, v = d; j = self._idx(ts, f)
        if j < 0: return v[0]
        if j >= len(ts) - 1: return v[-1]
        return core.slerp(v[j], v[j + 1], (f - ts[j]) / float(ts[j + 1] - ts[j]))

    def _t(self, b, f):
        d = self.tr.get(b)
        if not d: return self.sk.rest_t[b]
        ts, v = d; j = self._idx(ts, f)
        if j < 0: x = v[0]
        elif j >= len(ts) - 1: x = v[-1]
        else: x = v[j] + (v[j + 1] - v[j]) * ((f - ts[j]) / float(ts[j + 1] - ts[j]))
        return self.sk.rest_t[b] + x

    def _fk(self, f, memo, rest=False):
        sk = self.sk
        def g(b):
            if b in memo: return memo[b]
            m = judy.local(sk, b) if rest else judy.local(sk, b, self._q(b, f), self._t(b, f))
            p = sk.parent[b]; memo[b] = m if p < 0 else g(p) @ m; return memo[b]
        for b in HUESOS + EXTRA: g(b)
        return memo


    @staticmethod
    def _inclinar(v, eje, grados):
        """Gira v alrededor del eje (adelante) para que el mastil apunte mas hacia arriba, como se sostiene la guitarra en el juego."""
        eje = eje / (np.linalg.norm(eje) + 1e-12); th = math.radians(grados)
        for sg in (1, -1):
            c, s_ = math.cos(sg * th), math.sin(sg * th); r = v * c + np.cross(eje, v) * s_ + eje * float(np.dot(eje, v)) * (1 - c)
            if r[2] >= v[2]: return r / np.linalg.norm(r)
        return v

    def _locales(self, f):
        """Matrices locales de los 128 huesos en el cuadro f, calculadas juntas (lo mismo que judy.local hueso por hueso)."""
        sk = self.sk; n = sk.n
        r = getattr(sk, '_reposo', None)
        if r is None: r = sk._reposo = (np.array(sk.rest_q, dtype=np.float64), np.array(sk.rest_t, dtype=np.float64))
        Q0 = r[0].copy(); T = r[1].copy()
        Q1 = Q0.copy(); u = np.zeros(n)
        for b, d in self.rot.items():
            if not d or b >= n: continue
            ts, v = d; j = bisect.bisect_right(ts, f) - 1
            if j < 0: Q0[b] = Q1[b] = v[0]
            elif j >= len(ts) - 1: Q0[b] = Q1[b] = v[-1]
            else: Q0[b] = v[j]; Q1[b] = v[j + 1]; u[b] = (f - ts[j]) / float(ts[j + 1] - ts[j])
        for b, d in self.tr.items():
            if not d or b >= n: continue
            ts, v = d; j = bisect.bisect_right(ts, f) - 1
            if j < 0: T[b] += v[0]
            elif j >= len(ts) - 1: T[b] += v[-1]
            else: T[b] += v[j] + (v[j + 1] - v[j]) * ((f - ts[j]) / float(ts[j + 1] - ts[j]))
        m = u != 0
        if m.any():                                                      # core.slerp, en bloque
            a, b, t = Q0[m], Q1[m], u[m]
            d = (a * b).sum(1); b = np.where((d < 0)[:, None], -b, b); d = np.abs(d)
            r = a + (b - a) * t[:, None]; r /= np.linalg.norm(r, axis=1, keepdims=True)
            c = d <= 0.9995; th = np.arccos(np.minimum(1.0, d[c])); tc = t[c]
            r[c] = (a[c] * np.sin((1 - tc) * th)[:, None] + b[c] * np.sin(tc * th)[:, None]) / np.sin(th)[:, None]
            Q0[m] = r
        x, y, z, w = Q0.T
        L = np.zeros((n, 4, 4)); L[:, 3, 3] = 1.0; L[:, :3, 3] = T
        # transpuesta de core.quat_to_mat
        L[:, 0, 0] = 1 - 2 * (y * y + z * z); L[:, 1, 0] = 2 * (x * y - z * w); L[:, 2, 0] = 2 * (x * z + y * w)
        L[:, 0, 1] = 2 * (x * y + z * w); L[:, 1, 1] = 1 - 2 * (x * x + z * z); L[:, 2, 1] = 2 * (y * z - x * w)
        L[:, 0, 2] = 2 * (x * z - y * w); L[:, 1, 2] = 2 * (y * z + x * w); L[:, 2, 2] = 1 - 2 * (x * x + y * y)
        raices = self._niveles()[0][0]
        L[raices, :3] = judy.D @ L[raices, :3]
        if self.traste is not None:                                      # diferencia: giro = base x dif, traslacion = base + dif
            hs, dq, dt, mano = self.traste
            for b, mq, mt in mano:                                       # dedos y muneca: pose absoluta
                L[b, :3, :3] = judy.mat_q(mq)
                if not DEDOS_SOLO_GIRO: L[b, :3, 3] = self.sk.rest_t[b] + mt          # el corrimiento sale de otro esqueleto: estiraba los dedos
            L[hs, :3, 3] += dt
            for i in np.flatnonzero(dq[:, 3] < 0.999999): L[hs[i], :3, :3] = judy.mat_q(dq[i]) @ L[hs[i], :3, :3]
        return L

    def _niveles(self):
        """[(huesos, padres)] por profundidad en el arbol, para encadenar por tandas."""
        sk = self.sk; niv = getattr(sk, '_niveles', None)
        if niv is None:
            padres = [int(p) for p in sk.parent]
            def prof(b): return 0 if padres[b] < 0 else 1 + prof(padres[b])
            por = {}
            for b in range(sk.n): por.setdefault(prof(b), []).append(b)
            niv = sk._niveles = [(np.array(bs), np.array([padres[b] for b in bs])) for _, bs in sorted(por.items())]
        return niv

    def _fk_all(self, f, ov=None, L=None):
        """Matrices globales de los 128 huesos del cuadro f; ov = {hueso: (rotacion 3x3, posicion)} fija huesos resueltos por IK."""
        if L is None: L = self._locales(f)
        G = L.copy()
        for n, (bs, ps) in enumerate(self._niveles()):
            if n: G[bs] = G[ps] @ L[bs]
            if ov:
                for b, (R, t) in ov.items():
                    if b in bs: G[b, :3, :3] = R; G[b, :3, 3] = t
        return G

    def matrices(self, f, extra=None):
        """Matrices globales de todos los huesos con piernas y brazos resueltos por IK y los huesos girados para seguir la cadena."""
        f = f % self.periodo; L = self._locales(f); G0 = self._fk_all(f, None, L); pos = G0[:, :3, 3]
        fwd = self.sgn * _cruz(pos[15] - pos[18], (0.0, 0.0, 1.0)); fwd[2] = 0.0; n = _largo(fwd); fwd = fwd / n if n > 1e-6 else np.array([-1.0, 0, 0])
        cadenas = []
        if extra is not None: cadenas = extra(G0, fwd)
        else:
            for a, b, c, blanco in ((15, 16, 17, 93), (18, 19, 20, 94)): cadenas.append((a, b, c, pos[blanco], fwd, 'pierna'))
            if self.guitarra and not os.environ.get('STUDIO_IK_VIEJO'):
                # como el juego (cfecb22c, cadena Guitar): traste al 114 (mastil) y rasgueo al 115 (cuerpo), pegados a la guitarra.
                # 126/127 (cadena slave) solo si el evento del clip lo pide para esa mano: en muchas animaciones quedan a metros del musico.
                self.cuerpo = pos[112]; c_ = pos[113] - pos[112]; self.cuello = c_ / (_largo(c_) + 1e-9)
                for (a, b, c), propio, de_guitarra, esclava in zip(((8, 9, 10), (12, 13, 14)), (126, 127), (114, 115), self.esclavas):
                    t = propio if esclava and propio in self.tr else de_guitarra
                    pole = (pos[b] - pos[a]) - fwd * 0.3 + np.array([0, 0, -0.5]); cadenas.append((a, b, c, pos[t], pole, 'brazo', t))
            elif 126 in self.tr and 127 in self.tr:
                # cantante: las manos van a los objetivos de IK que trae la animacion (126 izquierda, 127 derecha) y toman su giro
                for a, b, c, t in ((8, 9, 10, 126), (12, 13, 14, 127)):
                    pole = (pos[b] - pos[a]) - fwd * 0.3 + np.array([0, 0, -0.5]); cadenas.append((a, b, c, pos[t], pole, 'brazo', t))
            elif self.guitarra:
                cuerpo = pos[112]; cuello = pos[113] - pos[112]; n = float(np.linalg.norm(cuello)); cuello = cuello / n if n > 1e-6 else np.array([0, -1.0, 0])
                izq = 8 if np.linalg.norm(pos[8] - (cuerpo + cuello * 0.4)) <= np.linalg.norm(pos[12] - (cuerpo + cuello * 0.4)) else 12
                cuello = self._inclinar(cuello, fwd, TILT); self.cuello = cuello; self.cuerpo = cuerpo
                dere = 20 - izq
                cadenas.append((izq, izq + 1, izq + 2, cuerpo + cuello * 0.42, pos[izq + 1] - pos[izq], 'brazo'))
                cadenas.append((dere, dere + 1, dere + 2, cuerpo + (pos[dere] - cuerpo) * 0.3, pos[dere + 1] - pos[dere], 'brazo'))
        ov = {}
        for cad in cadenas:
            a, b, c, T, pole, tipo = cad[:6]
            fuerza = 1.0
            if self.fuerza_ik is not None and tipo == 'brazo':
                fuerza = self.fuerza_ik[0 if a == 8 else 1]
                T = pos[c] + (T - pos[c]) * fuerza
                pole = pos[b] - (pos[a] + pos[c]) * 0.5          # el codo se dobla para donde lo dobla la animacion
            l1, l2 = self.largos[tipo]; k, e = _ik(pos[a], l1, l2, T, pole)
            Da = _rot_de_a(pos[b] - pos[a], k - pos[a]); Db = _rot_de_a(pos[c] - pos[b], e - k)
            ov[a] = (Da @ G0[a][:3, :3], pos[a].copy()); ov[b] = (Db @ G0[b][:3, :3], k)
            R = (_mezclar(Db @ G0[c][:3, :3], G0[cad[6]][:3, :3], MANO_MEZCLA) if MANO_MEZCLA < 1.0 else G0[cad[6]][:3, :3]) if len(cad) > 6 and MANO_GIRO else Db @ G0[c][:3, :3]
            if fuerza < 1.0:                                     # giro de la mano entre el de la animacion y el del objetivo
                u, _, v = np.linalg.svd((Db @ G0[c][:3, :3]) * (1 - fuerza) + R * fuerza)
                if np.linalg.det(u @ v) < 0: u[:, 2] = -u[:, 2]
                R = u @ v
            ov[c] = (R, e)
        return ayudantes(self._fk_all(f, ov, L), L, self.sk)

    def pose(self, f):
        """(matrices FK, pelvis, {hueso: posicion}) del cuadro f, con piernas y manos resueltas por IK."""
        f = f % self.periodo; g = self._fk(f, {}); pos = {b: g[b][:3, 3].copy() for b in g}; sk = self.sk
        fwd = self.sgn * np.cross(pos[15] - pos[18], [0, 0, 1.0]); fwd[2] = 0.0; n = float(np.linalg.norm(fwd)); fwd = fwd / n if n > 1e-6 else np.array([-1.0, 0, 0])
        for hip, rodilla, tobillo, dedo, blanco in ((15, 16, 17, 25, 93), (18, 19, 20, 26, 94)):
            off = pos[dedo] - pos[tobillo]; l1, l2 = self.largos['pierna']
            k, e = _ik(pos[hip], l1, l2, pos[blanco], fwd)
            pos[rodilla], pos[tobillo] = k, e; pos[dedo] = e + off
        if self.guitarra:
            sh = {8: pos[8], 12: pos[12]}; cerca = 8 if np.linalg.norm(sh[8] - pos[113]) <= np.linalg.norm(sh[12] - pos[113]) else 12
            l1, l2 = self.largos['brazo']
            for hom, codo, mano, blanco in ((cerca, cerca + 1, cerca + 2, 113), (20 - cerca, 21 - cerca, 22 - cerca, 112)):
                hom = 8 if hom == 8 else 12; codo = hom + 1; mano = hom + 2
                k, e = _ik(pos[hom], l1, l2, pos[blanco], pos[codo] - pos[hom])
                pos[codo], pos[mano] = k, e
        return g, pos[1], pos


# huesos auxiliares que el juego gira por su cuenta (no vienen en las animaciones): sin ellos la piel se pellizca al doblar
# (hueso auxiliar, hueso de referencia, hijo que marca el eje, fraccion, modo): 'giro' = parte del giro sobre el eje del hueso, 'todo' = parte de la rotacion
AYUDANTES = ((27, 10, 10, 0.5, 'muneca'), (28, 14, 14, 0.5, 'muneca'),
             (21, 8, 9, -0.5, 'giro'), (23, 8, 9, -0.25, 'giro'), (22, 12, 13, -0.5, 'giro'), (24, 12, 13, -0.25, 'giro'),
             (31, 15, 16, -0.5, 'giro'), (32, 18, 19, -0.5, 'giro'), (29, 15, 16, 0.5, 'todo'), (30, 18, 19, 0.5, 'todo'))
USAR_AYUDANTES = __import__('os').environ.get('STUDIO_AYUDANTES', '1') == '1'
DEDOS_SOLO_GIRO = __import__('os').environ.get('STUDIO_DEDOS_GIRO', '1') == '1'
MANO_MEZCLA = float(__import__('os').environ.get('STUDIO_MANO_MEZCLA', '0.6'))          # cuanto del giro del objetivo toma la mano (1 = todo)


def _mezclar(Ra, Rb, t):
    """Giro entre Ra (t=0) y Rb (t=1), por el camino mas corto."""
    qa, qb = _q_de(Ra), _q_de(Rb)
    if np.dot(qa, qb) < 0: qb = -qb
    d = float(np.clip(np.dot(qa, qb), -1, 1))
    if d > 0.9995: q = qa + (qb - qa) * t
    else:
        th = math.acos(d); q = (qa * math.sin((1 - t) * th) + qb * math.sin(t * th)) / math.sin(th)
    q /= np.linalg.norm(q); return judy.mat_q(q).T


def _q_de(R):
    R = R.tolist(); t = R[0][0] + R[1][1] + R[2][2]
    if t > 0: s = math.sqrt(t + 1.0) * 2; return np.array([(R[2][1] - R[1][2]) / s, (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s, 0.25 * s])
    i = max(range(3), key=lambda n: R[n][n]); j, k = (i + 1) % 3, (i + 2) % 3
    s = math.sqrt(1.0 + R[i][i] - R[j][j] - R[k][k]) * 2; q = np.zeros(4)
    q[i] = 0.25 * s; q[j] = (R[j][i] + R[i][j]) / s; q[k] = (R[k][i] + R[i][k]) / s; q[3] = (R[k][j] - R[j][k]) / s
    return q


def _rot_eje(eje, ang): return _rodrigues(eje / (_largo(eje) + 1e-12), math.sin(ang), 1 - math.cos(ang))


def _fichas_ayudantes(sk):
    """Lo que no cambia de un cuadro a otro: [(hueso, padre, referencia, padre de la referencia, giro de reposo, eje, eje unitario en la referencia, fraccion, modo)]."""
    out = []
    for h, ref, hijo, f, modo in AYUDANTES:
        p, pr = int(sk.parent[h]), int(sk.parent[ref])
        if p < 0 or pr < 0: continue
        Rr = np.array(judy.mat_q(sk.rest_q[ref])); eje = u = None
        if modo != 'todo':
            eje = np.array(sk.rest_t[hijo if modo == 'giro' else ref], dtype=float)
            if _largo(eje) < 1e-6 or (modo == 'giro' and p != ref): continue
            u = eje if modo == 'giro' else Rr.T @ eje; u = u / _largo(u)
        out.append((h, p, ref, pr, Rr, eje, u, f, modo))
    return out


def ayudantes(G, L, sk):
    """Gira los huesos auxiliares (munecas, brazos, muslos, gluteos) con una parte del giro de su vecino, como el juego."""
    if not USAR_AYUDANTES or len(G) < 33: return G
    fichas = getattr(sk, '_ayudantes', None)
    if fichas is None: fichas = sk._ayudantes = _fichas_ayudantes(sk)
    for h, p, ref, pr, Rr, eje, u, f, modo in fichas:
        Rf = G[pr, :3, :3].T @ G[ref, :3, :3]                                            # la rotacion local de ahora
        if modo == 'todo':
            q = _q_de(Rf @ Rr.T); ang = 2 * math.acos(max(-1.0, min(1.0, q[3]))); v = q[:3]
            if _largo(v) < 1e-9: continue
            D = _rot_eje(v, ang * f)
        else:
            q = _q_de(Rr.T @ Rf); s = float(q[:3] @ u)                                    # cuanto giro sobre su eje, en el marco del hueso
            if math.hypot(s, q[3]) < 1e-9: continue
            D = _rot_eje(eje, 2 * math.atan2(s, q[3]) * f)                                # muneca: hijo del antebrazo, eje hacia la palma
        Lh = L[h].copy(); Lh[:3, :3] = D @ Lh[:3, :3]; G[h] = G[p] @ Lh
    return G


def pose_bind(sk, J):
    """Pose en la que esta modelada la malla: esqueleto en reposo con los pies y las manos llevados adonde estan en el modelo (IK)."""
    m = Marioneta(sk, core.Clip()); m.frames = 1; Q = J['pos'].astype(float); B = J['bones'].astype(int); unico = (B[:, 0] == B[:, 1]) & (B[:, 1] == B[:, 2])
    def cen(b):
        k = unico & (B[:, 0] == b); return Q[k].mean(0) if k.any() else None
    def cadenas(G0, fwd):
        pos = G0[:, :3, 3]; out = []
        for a, b, c, hueso in ((15, 16, 17, 17), (18, 19, 20, 20)):
            q = cen(hueso); T = np.array([pos[c][0], q[1], pos[c][2]]) if q is not None else pos[c]; out.append((a, b, c, T, fwd, 'pierna'))
        for a, b, c, hueso in ((8, 9, 10, 10), (12, 13, 14, 14)):
            q = cen(hueso)
            if q is not None: out.append((a, b, c, np.array([q[0], q[1] + (0.07 if q[1] < 0 else -0.07), q[2]]), pos[b] - pos[a], 'brazo'))
        return out
    return m.matrices(0, extra=cadenas)


class RelojMudo(QtCore.QObject):
    """Reproductor sin sonido, con la misma cara que QMediaPlayer: corre el cabezal de una cancion oficial sin audio para escuchar."""
    positionChanged = QtCore.Signal(int); playbackStateChanged = QtCore.Signal(object)

    def __init__(self, padre):
        super().__init__(padre); self._pos = 0.0; self._desde = None; self._vel = 1.0

    def position(self): return int(self._pos + ((time.perf_counter() - self._desde) * 1000 * self._vel if self._desde else 0))
    def setPosition(self, v):
        self._pos = float(v)
        if self._desde: self._desde = time.perf_counter()
    def setPlaybackRate(self, v): self.setPosition(self.position()); self._vel = float(v or 1)
    def playbackState(self):
        from PySide6.QtMultimedia import QMediaPlayer
        return QMediaPlayer.PlayingState if self._desde else QMediaPlayer.PausedState
    def play(self): self._desde = time.perf_counter(); self.playbackStateChanged.emit(self.playbackState())
    def pause(self): self._pos = float(self.position()); self._desde = None; self.playbackStateChanged.emit(self.playbackState())


def picos(mp3, ffmpeg, por_s=10):
    """Picos normalizados (0..1) de un audio: por_s valores por segundo."""
    fl = 0x08000000 if sys.platform == 'win32' else 0
    r = subprocess.run([ffmpeg, '-v', 'error', '-i', str(mp3), '-ac', '1', '-ar', '4000', '-f', 's16le', '-'], capture_output=True, creationflags=fl)
    a = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    if not len(a): return np.zeros(1)
    n = 4000 // por_s; m = (len(a) // n) * n; p = np.abs(a[:m]).reshape(-1, n).max(1)
    return p / max(1.0, float(p.max()))


JUEGOS = [('warriors', 'Warriors of Rock'), ('guitar hero 5', 'GH5'), ('band hero', 'Band Hero (BH)'), ('metallica', 'GH Metallica (GHM)'),
          ('van halen', 'GH Van Halen (GHVH)'), ('smash hits', 'GH Smash Hits (GHSH)'), ('world tour', 'GH World Tour (GHWT)'), ('rock band 3', 'Rock Band 3')]
GUIT_Y_BAJO = 'Guitarrista y bajista'
ELIGE_FILA = 'Sirve para los dos: soltala en la fila del guitarrista o en la del bajista.'
MUSICO = {'g': ('Guitarrista', '#e8a33d'), 'b': ('Bajista', '#5bc0de'), 'v': ('Cantante', '#d9534f'), 'd': ('Baterista', '#9b6bd1')}


def juego_corto(nombre):
    n = (nombre or '').lower()
    return next((corto for clave, corto in JUEGOS if clave in n), 'Otros')


class Navegador(QtWidgets.QTreeWidget):
    """Biblioteca: categoria -> juego -> musico -> elemento. Un clic lo muestra en la escena, doble clic o arrastrar lo pone en la linea de tiempo."""
    MIME = 'application/x-ghwor-bloque'
    CATEGORIAS = (('cam', '🎥  Cámaras', '#ffb35c'), ('anim', '🔁  Loops (se repiten)', '#2bb6a3'), ('solo', '🎸  Momentos por músico', '#ffd166'),
                  ('mom', '👥  Momentos de banda', '#ef476f'), ('esc', '🌌  Escenas de video', '#a78bfa'), ('luz', '💡  Luces y efectos', '#27d3c3'))

    def __init__(self):
        super().__init__(); self.setHeaderHidden(True); self.setDragEnabled(True); self.setIndentation(14); self.setUniformRowHeights(True)
        self.grupos = {}; self.ramas = {}
        for clave, titulo, col in self.CATEGORIAS:
            g = QtWidgets.QTreeWidgetItem([titulo]); g.setForeground(0, QtGui.QColor(col)); f = g.font(0); f.setBold(True); g.setFont(0, f)
            self.addTopLevelItem(g); self.grupos[clave] = g

    def rama(self, cat, *camino):
        nodo = self.grupos[cat]
        for i, nombre in enumerate(camino):
            k = (cat,) + camino[:i + 1]
            if k not in self.ramas:
                it = QtWidgets.QTreeWidgetItem([nombre])
                col = next((c for n, c in MUSICO.values() if n == nombre), None)
                if col: it.setForeground(0, QtGui.QColor(col))
                nodo.addChild(it); self.ramas[k] = it
            nodo = self.ramas[k]
        return nodo

    def poner(self, cat, camino, texto, dato, que_hace, col=None):
        it = QtWidgets.QTreeWidgetItem([texto])
        it.setData(0, QtCore.Qt.UserRole, dato); it.setData(0, QtCore.Qt.UserRole + 1, que_hace); it.setToolTip(0, que_hace)
        if col: it.setForeground(0, QtGui.QColor(col))
        self.rama(cat, *camino).addChild(it)

    def vaciar(self):
        for g in self.grupos.values(): g.takeChildren()
        self.ramas = {}
        for (_, titulo, _), g in zip(self.CATEGORIAS, self.grupos.values()): g.setText(0, titulo)

    def terminar(self):
        """Ordena (juegos en orden fijo, musicos y el resto alfabetico) y escribe cuantos hay en cada rama."""
        orden = [c for _, c in JUEGOS]; musicos = ['Cantante o banda', GUIT_Y_BAJO] + [n for n, _ in MUSICO.values()]
        def clave(it):
            t = it.text(0)
            if t in orden: return (0, orden.index(t), '')
            if t in musicos: return (1, musicos.index(t), '')
            return (2, 0, t.lower())
        def recorrer(n):
            if not n.childCount(): return 1
            hijos = sorted(n.takeChildren(), key=clave); n.addChildren(hijos)
            total = sum(recorrer(h) for h in hijos)
            n.setText(0, '%s  (%d)' % (n.text(0), total))
            return total
        for g in self.grupos.values():
            if g.childCount(): recorrer(g)

    def hojas(self):
        out = []
        def recorrer(n):
            if self.datos(n): out.append(n)
            for i in range(n.childCount()): recorrer(n.child(i))
        for g in self.grupos.values(): recorrer(g)
        return out

    def datos(self, it): return (it.data(0, QtCore.Qt.UserRole) or '') if it else ''
    def que_hace(self, it): return (it.data(0, QtCore.Qt.UserRole + 1) or '') if it else ''

    def mimeData(self, items):
        m = QtCore.QMimeData(); d = items[0].data(0, QtCore.Qt.UserRole) if items else None
        if d: m.setData(self.MIME, d.encode())
        return m

    def mostrar(self, clave):
        for k, g in self.grupos.items(): g.setExpanded(k == clave)
        self.scrollToItem(self.grupos[clave], QtWidgets.QAbstractItemView.PositionAtTop)

    def filtrar(self, q):
        """Cada palabra se busca en la ruta entera: 'bh cantante dance' vale."""
        ps = q.lower().split()
        def recorrer(n, ruta):
            ruta = ruta + ' ' + n.text(0).lower()
            if not n.childCount():
                ok = all(p in ruta for p in ps)
            else:
                ok = False
                for i in range(n.childCount()): ok |= recorrer(n.child(i), ruta)
                n.setExpanded(bool(ps) and ok)
            n.setHidden(bool(ps) and not ok)
            return ok
        self.setUpdatesEnabled(False)
        for g in self.grupos.values(): recorrer(g, '')
        self.setUpdatesEnabled(True)


class MarionetaBateria(Marioneta):
    """El baterista: su pose no sale de un clip sino de bateria.Coreografia, instante por instante."""
    def __init__(self, sk, coreo):
        super().__init__(sk, core.Clip(), False)
        self.coreo = coreo; self.firma = None
        self.frames = self.periodo = 1

    def poner(self, ms, encima=None, cuadro=0.0):
        q, t, self.fuerza_ik = self.coreo.pose(ms)
        if encima is not None:                                           # momento de banda: pisa los huesos que trae
            self.fuerza_ik = None                                        # la animacion del momento trae sus objetivos: IK completo
            for b in encima.rot:
                if encima.rot[b]: q[b] = encima.sample_rot(b, cuadro, q[b])
            for b in encima.trans:
                if encima.trans[b]: t[b] = encima.sample_trans(b, cuadro, t[b])
        uno = [0]
        for b in range(128):
            self.rot[b] = (uno, [q[b]]); self.tr[b] = (uno, [t[b]])


class Escena:
    """Que pasa en el cabezal: la camara activa y la animacion de cada musico. No dibuja nada: lo dibuja la vista 3D (vista3d.py)."""
    def __init__(self, ed):
        self.ed = ed; self.cache = {}; self.sk = None
        try: self.sk = core.Skeleton()
        except Exception: pass

    def marioneta(self, k, guitarra=False):
        k0 = k; sk = getattr(self, 'sk_char', None) or self.sk          # esqueleto propio del personaje que se dibuja (proporciones, manos, pelo)
        k = (k, guitarra, id(sk))
        if k in self.cache: return self.cache[k]
        m = None
        if sk is not None and getattr(self.ed, 'lib', None) is not None:
            try:
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                try:
                    clips = self.__dict__.setdefault('_clips', {})      # decodificar es lo caro: uno por animacion, sirve para todos los esqueletos
                    if k0 not in clips: clips[k0] = self.ed.lib.clip(k0)
                    m = Marioneta(sk, clips[k0], guitarra)
                finally: QtWidgets.QApplication.restoreOverrideCursor()
            except Exception: m = None
        self.cache[k] = m; return m

    def personaje(self, letra):
        c = getattr(self.ed, 'cmod_pers', {}).get(letra)
        return (c.currentData() if c is not None else None) or 'Izzy_1'

    def baterista(self):
        """Marioneta que arma la pose con las reglas del juego (bateria.py), con el esqueleto de baterista del personaje elegido."""
        quien = self.personaje('d')
        cache = self.__dict__.setdefault('_bateristas', {})
        if quien not in cache:
            cache[quien] = None
            try:
                import anims_juego, bateria, personajes
                a = self.__dict__.get('_archivo_anims') or anims_juego.abrir(getattr(self.ed.lib, 'root', None))
                self._archivo_anims = a
                d = personajes.esqueleto_bateria(quien)
                if d: sk = core.Skeleton(d); cache[quien] = MarionetaBateria(sk, bateria.Coreografia(a, sk))
            except Exception as ex: self.error_real = repr(ex)
        return cache[quien]

    def escena_video(self):
        """(bloque de escenas_video, ms desde su inicio) que se ve ahora: la que se esta mirando en la biblioteca o la del cabezal; None si es la sala."""
        import escenas_video as EVD
        ed = self.ed; pe = getattr(ed, 'prev_esc', None)
        if pe: return pe[0], ((time.time() - pe[1]) * 1000) % max(1, pe[0][1])
        if getattr(ed, 'prev_cam', None) is not None or any(getattr(ed, x, None) for x in ('prev_lib', 'prev', 'prev_mom')): return None
        v = EVD.en(ed.plan, ed.linea.play) if ed.plan.get('escenas') else None
        return (v[2], ed.linea.play - v[0]) if v else None

    def en_escena(self, letra):
        """(animacion, cuadro, marca, clase) de ese musico si lo mueve una escena de video."""
        import escenas_video as EVD
        e = self.escena_video()
        return EVD.musico(e[0], e[1], letra) if e and e[0][2] in EVD.CON_CLIPS else None

    def animacion_bateria(self):
        """(marioneta, cuadro, nombre) del baterista: sentado, con los golpes de las drums_notes; un momento de banda que lo incluya lo pisa."""
        ed = self.ed; m = self.baterista()
        if m is None: return None
        import bateria
        notas = ed.plan.get('est', {}).get('drums_notes') or (); chart = getattr(ed, 'bat', ())
        firma = (id(notas), len(notas), id(chart))
        if m.firma != firma:
            m.coreo.fijar_golpes(bateria.golpes_de(notas, chart)); m.firma = firma
        t = ed.linea.play; encima = None
        self.__dict__.setdefault('_momento_de', {})['d'] = None
        pm = getattr(ed, 'prev_mom', None); ev = self.en_escena('d')
        if ev: encima = ({'roles': {'d': ev[0]}, 'clase': ev[3]}, ev[1])
        elif pm:
            mo = ed.momento(pm[0])
            if mo and 'd' in mo['roles']: encima = (mo, mo['ini'] + ((time.time() - pm[1]) * core.FPS * mo.get('tf', 1)) % max(1, mo['fin'] - mo['ini']))
        else:
            for x in ed.plan.get('momentos', []):
                if x[0] <= t < x[0] + x[1]:
                    mo = ed.momento(x[2])
                    if mo and 'd' in mo['roles']:
                        f = mo['ini'] + (t - x[0]) / 1000.0 * core.FPS * mo.get('tf', 1)
                        if f <= mo['fin']: encima = (mo, f)
        clip = None
        if encima:
            k = encima[0]['roles']['d']; cl = self.__dict__.setdefault('_clips_d', {})
            if k not in cl:
                try: cl[k] = ed.lib.clip(k)
                except Exception: cl[k] = None
            clip = cl[k]
            if clip is not None: self._momento_de['d'] = encima[0]
        m.poner(t, clip, encima[1] if encima else 0)
        return m, 0, 'baterista'

    def momento_activo(self, rol):
        """(clave del .ska del rol, cuadro) si hay un momento de banda en vista previa o bajo el cabezal que incluya a ese rol."""
        ed = self.ed; letra = {ed.ROL_G: 'g', ed.ROL_B: 'b', ed.ROL_V: 'v'}.get(rol)
        pm = getattr(ed, 'prev_mom', None)
        if pm:
            m = ed.momento(pm[0])
            if m and letra in m['roles']: return m['roles'][letra], m['ini'] + ((time.time() - pm[1]) * core.FPS * m.get('tf', 1)) % max(1, m['fin'] - m['ini']), m
        else:
            t = ed.linea.play
            for x in ed.plan.get('momentos', []):
                if x[0] <= t < x[0] + x[1]:
                    m = ed.momento(x[2])
                    if m and letra in m['roles']: return m['roles'][letra], m['ini'] + (t - x[0]) / 1000.0 * core.FPS * m.get('tf', 1), m
        return None

    def capas(self, k, rol, guitarra):
        """Como el juego: una animacion parcial (momentos, clips) se pone encima del loop del musico; los huesos que no trae
        (objetivos de las manos 126/127, piernas, instrumento) siguen al loop, repetido a lo largo de la parcial."""
        m = self.marioneta(k, guitarra)
        if m is None or (126 in m.tr and 127 in m.tr): return m
        x = self.loop_de(rol); kb = self.version(rol, x[2], x[3]) if x else None
        if kb is None or kb == k: return m
        sk = getattr(self, 'sk_char', None) or self.sk; ck = ('capas', k, kb, guitarra, id(sk))
        if ck in self.cache: return self.cache[ck]
        b = self.marioneta(kb, guitarra)
        if b is None: return m
        import copy
        c = copy.copy(m); c.rot = dict(m.rot); c.tr = dict(m.tr); fb = max(1, b.periodo)
        for dst, src in ((c.rot, b.rot), (c.tr, b.tr)):
            for hueso, (ts, vs) in src.items():
                if hueso in dst: continue
                T, V = [], []; off = 0
                while off <= m.frames + fb:
                    T += [t + off for t in ts]; V += list(vs); off += fb
                dst[hueso] = (T, V)
        self.cache[ck] = c; return c

    def traste_de(self, rol):
        """Diferencia de la mano del traste de ese musico bajo el cabezal (traste.py, con las anim_notes que se exportan)."""
        ed = self.ed
        if '_traste' not in self.__dict__:
            self._traste = None
            try:
                import traste
                self._traste = traste.Traste(getattr(getattr(ed, 'lib', None), 'root', None))
            except Exception as ex: self.error_real = repr(ex)
        if self._traste is None: return None
        self._traste.poner_notas(ed.plan.get('est', {}).get('anim_notes') or ())
        return self._traste.en('g' if rol == ed.ROL_G else 'b', ed.linea.play)

    def animacion(self, rol):
        """(marioneta, cuadro, nombre) del rol en este momento: el momento de banda, la animacion en vista previa o el loop del cabezal."""
        ed = self.ed; guit = rol in (ed.ROL_G, ed.ROL_B)
        c = self.cuerpo_activo(rol)                                      # momento, clip de camara o lo elegido en la biblioteca: pisa al loop
        if c:
            k, fr, loop = c
            m = self.marioneta(k, guit) if loop else self.capas(k, rol, guit)
            if m and guit:
                mo = self._momento_de.get('g' if rol == ed.ROL_G else 'b')
                m.esclavas = manos_esclavas(mo, k); m.traste = None if sin_traste(mo, k) else self.traste_de(rol)
            return (m, fr, nombre_anim(k)) if m else (None, 0, nombre_anim(k))
        x = self.loop_de(rol)
        if not x: return None, 0, ''
        k = self.version(rol, x[2], x[3])
        m = self.marioneta(k, guit)
        if m and guit: m.esclavas = (False, False); m.traste = self.traste_de(rol)
        of = ed.plan.get('oficial'); d0 = 0
        if of: import oficiales; d0 = oficiales.desde_de(of, x)
        return (m, (ed.linea.play - x[0] + d0) / 1000.0 * core.FPS, nombre_anim(k))

    def corte_bajo_cabezal(self, nota=None):
        t = self.ed.linea.play
        return max((c for c in self.ed.plan['cortes']
                    if c[0] <= t < c[0] + c[1] and (nota is None or c[2] == nota)),
                   key=lambda c: c[0], default=None)

    en_cuadro = None          # dict mientras se dibuja un cuadro: lo que no puede cambiar hasta terminarlo

    def linea_camaras(self):
        """Los tramos de camara que va a poner el juego con lo que se exporta de este plan (linea_juego)."""
        c = self.en_cuadro
        if c is not None and 'linea' in c: return c['linea']          # una vez por cuadro alcanza
        import rb3_pak, linea_juego
        pl = self.ed.plan
        firma = hash(repr((pl['cortes'], pl.get('momentos'), pl.get('luces'), pl.get('forzar_camaras', False),
                           [(c[0], c[1], id(c[3]), rb3_pak.desde_de(c), len(rb3_pak.camaras_de_cp(c))) for c in pl.get('cam_propias', [])],
                           [x[:4] for x in pl['loops']] if pl.get('cam_propias') else None, pl.get('escenas'))))
        if getattr(self, '_firma_linea', None) != firma:
            cortes, mom = rb3_pak.camaras_del_plan(pl)
            self._linea = linea_juego.tramos(cortes, mom, pl.get('luces', ()), int(pl.get('est', {}).get('duracion_ms', 0)))
            self._firma_linea = firma; self._tomas = rb3_pak.tomas_de_clips(pl)
        if c is not None: c['linea'] = self._linea
        return self._linea

    def tramo_actual(self):
        import linea_juego
        return linea_juego.en_visible(self.linea_camaras(), self.ed.linea.play)

    def cuerpo_de(self, cp):
        """(cuerpo, ska, cuadros, motivo) de una camara con animacion: lo mismo que arma el exportador."""
        import rb3_pak
        return rb3_pak.toma_de(self.ed.plan, cp)

    def duenio_toma(self, tr):
        """De quien es la camara de momento de ese tramo: ('mom', momento), ('cp', clip) o (None, None)."""
        import rb3_pak
        self.linea_camaras(); q, x = rb3_pak.duenio_toma(self.ed.plan, tr.corte, tr.nota, self._tomas)
        return (q, self.ed.plan['cam_propias'][x]) if q == 'cp' else (q, x)

    def cuerpo_activo(self, rol):
        """(clave de animacion, cuadro, es loop) que pisa al loop del musico en este instante, o None."""
        ed = self.ed; letra = {ed.ROL_G: 'g', ed.ROL_B: 'b', ed.ROL_V: 'v'}.get(rol)
        self.__dict__.setdefault('_momento_de', {})[letra] = None
        ev = self.en_escena(letra)
        if ev: self._momento_de[letra] = {'roles': {letra: ev[0]}, 'clase': ev[3]}; return ev[0], ev[1], False
        import rb3_pak
        pl = getattr(ed, 'prev_lib', None)
        if pl:
            cl, ska, frames, _ = self.cuerpo_de(pl[0])
            if cl and cl['letra'] == letra: return cl['anim'], rb3_pak.desde_de(pl[0]) * core.FPS / 1000.0 + ((time.time() - pl[1]) * core.FPS) % max(1, frames), False
            return None
        pv = getattr(ed, 'prev', None)
        if pv:
            return (self.version(rol, pv[1], pv[3] if len(pv) > 3 else None), (time.time() - pv[2]) * core.FPS, True) if pv[0] == rol else None
        if getattr(ed, 'prev_mom', None):
            ma = self.momento_activo(rol)
            if ma: self._momento_de[letra] = ma[2]
            return (ma[0], ma[1], False) if ma else None
        import rb3_pak
        t = ed.linea.play; cand = []
        for x in ed.plan.get('momentos', []):
            if x[0] <= t < x[0] + x[1]:
                m = ed.momento(x[2])
                if m and letra in m['roles']:
                    desde = rb3_pak.desde_mom(x)
                    f = m['ini'] + (desde + t - x[0]) / 1000.0 * core.FPS * m.get('tf', 1)
                    if f <= m['fin']: cand.append((x[0], m['roles'][letra], f, m))
        for x in ed.plan.get('loops', []):                                  # pedazo elegido de una animacion: pisa al loop mientras dura
            pz = rb3_pak.pedazo(x)
            if pz and x[1] == rol and x[0] <= t < x[0] + pz[1]: cand.append((x[0], self.version(rol, x[2], x[3]), (pz[0] + t - x[0]) / 1000.0 * core.FPS, None))
        for cp in ed.plan.get('cam_propias', []):
            if not cp[0] <= t < cp[0] + cp[1] + 1000: continue
            cl, ska, frames, _ = self.cuerpo_de(cp)
            f = (t - cp[0]) / 1000.0 * core.FPS
            if cl and cl['letra'] == letra and f < frames: cand.append((cp[0], cl['anim'], f + rb3_pak.desde_de(cp) * core.FPS / 1000.0, None))
        if not cand: return None
        _, k, f, m = max(cand, key=lambda c: c[0])
        self._momento_de[letra] = m
        return k, f, False

    def es_mujer(self, rol):
        ed = self.ed; letra = {ed.ROL_G: 'g', ed.ROL_B: 'b', ed.ROL_V: 'v'}.get(rol)
        c = getattr(ed, 'cmod_pers', {}).get(letra)
        import personajes
        return personajes.es_mujer((c.currentData() if c is not None else None) or 'Judy_1')

    def version(self, rol, a, b):
        """Cada loop trae version de hombre (a) y de mujer (b): el juego usa la del personaje que toca ese rol."""
        return b if b and b != a and self.es_mujer(rol) else a

    def marca(self, letra):
        """En que marca esta parado el musico ahora: la suya o, dentro de un momento, la que diga su evento. Se llama despues de animacion(rol)."""
        m = self.__dict__.get('_momento_de', {}).get(letra)
        if not m: return letra
        import rb3_pak
        return rb3_pak.marca_de_rol(m['clase'], letra)

    def estado(self):
        ed = self.ed; cam = None; nom = 'sin cámara'
        pc = getattr(ed, 'prev_cam', None)
        if pc is not None: return pc, ed.nombre_cam(pc) + ' (vista previa)'
        ev = self.escena_video()
        if ev:
            import escenas_video as EVD
            if ev[0][2] in EVD.CON_CLIPS: return None, EVD.NOMBRES[ev[0][2]]
            if getattr(ed, 'prev_esc', None): return 30, EVD.NOMBRES['fondo']
        pl = getattr(ed, 'prev_lib', None)
        if pl: return None, 'cámara con animación (vista previa): ' + pl[0][2]
        pv = getattr(ed, 'prev', None); fo = getattr(ed, 'foco', None)
        if pv: return ('foco', {ed.ROL_G: 'g', ed.ROL_B: 'b', ed.ROL_V: 'v'}.get(pv[0], 'e')), 'animación (vista previa): ' + nombre_anim(pv[1])
        cm = self.cam_momento_activa()
        if getattr(ed, 'prev_mom', None):
            if not cm: return ('foco', 'e'), 'momento (vista previa): no cambia la cámara'
        else:
            tr = self.tramo_actual()
            if tr:
                cam = tr.nota; nom = ed.nombre_cam(cam) + (' (la repite el juego)' if tr.repetida else '')
            if tr and tr.momento and self.camara_propia() is not None:
                return None, 'Cámara con animación'
        if cm:
            m = ed.momento(cm[3])
            return cm[2], 'momento %s · cámara %d de %d' % (m['nombre'] if m else '', cm[4] + 1, cm[5])
        if cam is None:
            return 30, ed.nombre_cam(30) + ' (respaldo)'
        return cam, nom

    def cam_momento_activa(self):
        """(inicio, largo, nota, momento del catalogo, numero de camara, total, cuadro) de la camara de momento que se ve ahora, o None."""
        ed = self.ed
        import rb3_pak, linea_juego
        if getattr(ed, 'prev_cam', None) is not None or getattr(ed, 'prev_lib', None) or getattr(ed, 'prev', None): return None
        pm = getattr(ed, 'prev_mom', None)
        if pm:
            m = ed.momento(pm[0])
            if not m: return None
            if len(pm) > 2 and pm[2]: return None                        # bloque puesto y tapado: su camara no sale en el juego, no se la muestra
            ms = rb3_pak.tramo_momento([0, int((m['fin'] - m['ini']) * 1000 / core.FPS / m.get('tf', 1)), pm[0]]); t = ((time.time() - pm[1]) * 1000) % ms
            ent = rb3_pak.entradas_de([0, ms, pm[0]]) or [(0, ms, None)]
            for j, (a, l, n) in enumerate(ent):
                if n is None: return None
                if a <= t < a + l or j == len(ent) - 1: return (a, l, n, pm[0], j, len(ent), m['ini'] + t / 1000.0 * core.FPS * m.get('tf', 1))
            return None
        tr = self.tramo_actual()
        if not tr or not tr.momento: return None
        q, suyo = self.duenio_toma(tr)
        if q == 'cp': return None                                       # esa camara es de un clip, no de un momento
        for mm in [suyo] if q else sorted(ed.plan.get('momentos', []), key=lambda x: -x[0]):          # si se pisan, el clip que empezo ultimo
            if not mm[0] <= tr.corte < mm[0] + rb3_pak.tramo_momento(mm): continue
            m = ed.momento(mm[2])
            if not m: continue
            notas = rb3_pak.notas_de_clase(m['clase'])
            if tr.nota in notas and any(int(c[0]) == tr.corte and c[2] == tr.nota for c in ed.plan.get('cortes', [])):      # elegida con un corte
                return (tr.ini, tr.largo, tr.nota, mm[2], notas.index(tr.nota), len(notas), m['ini'] + (linea_juego.tiempo_camara(ed.linea.play) - mm[0] + rb3_pak.desde_mom(mm)) / 1000.0 * core.FPS * m.get('tf', 1))
            ent = rb3_pak.entradas_de(mm)
            for j, (a, l, n) in enumerate(ent):
                if a <= tr.corte < a + l and n == tr.nota: return (a, l, n, mm[2], j, len(ent), m['ini'] + (linea_juego.tiempo_camara(ed.linea.play) - mm[0] + rb3_pak.desde_mom(mm)) / 1000.0 * core.FPS * m.get('tf', 1))
        return None

    def camara_propia(self):
        """((posicion, giro, fov), aviso) de la camara con animacion que se ve ahora; None si no hay. Anclada a la marca de su musico, con el giro de la sala."""
        import camara_real as CR, linea_juego, rb3_pak
        ed = self.ed; D = CR.datos()
        if not D: return None
        if getattr(ed, 'prev_cam', None) is not None or getattr(ed, 'prev', None) or getattr(ed, 'prev_mom', None): return None
        ev = self.escena_video()
        if ev:
            import escenas_video as EVD
            cv = EVD.camara(ev[0], ev[1])
            if cv is not None:
                cache = self.__dict__.setdefault('_cache_ska', {})
                if id(cv[0]) not in cache: cache[id(cv[0])] = (cv[0], core.Clip.from_ska(cv[0]))
                cam = CR.camara_de_clip(cache[id(cv[0])][1], cv[1], D['actores'].get('v'), CR.giro_de('v')); return (cam, '') if cam else None
        pl = getattr(ed, 'prev_lib', None)
        if pl: cps = [pl[0]]
        else:
            tr = self.tramo_actual()
            if not tr or not tr.momento: return None
            q, c = self.duenio_toma(tr); cps = [c] if q == 'cp' else []
        for c in cps:
            try:
                cl, ska, frames, motivo = self.cuerpo_de(c)
                if ska is None: continue
                f = ((time.time() - pl[1]) * core.FPS) % max(1, frames) if pl else (linea_juego.tiempo_camara(ed.linea.play) - c[0]) / 1000.0 * core.FPS
                f = min(f, frames - 1); todas = rb3_pak.skas_de(ed.plan, c)
                ska = todas[min(len(todas) - 1, int(f * len(todas) / max(1, frames)))][1] if pl else rb3_pak.ska_de_nota(ed.plan, c, tr.nota) or ska          # en la vista previa se ven todas, en orden
                cache = self.__dict__.setdefault('_cache_ska', {})
                if id(ska) not in cache: cache[id(ska)] = (ska, core.Clip.from_ska(ska))
                pos = D['actores'].get(cl['letra']) or D['actores'].get('v')
                cam = CR.camara_de_clip(cache[id(ska)][1], f, pos, CR.giro_de(cl['letra']))
                if cam is None: return None
                return cam, ''
            except Exception as ex: self.error_real = repr(ex); return None
        return None

    def loop_de(self, rol):
        """Regla 24-11 (la misma que exporta rb3_pak.una_pasada): cada animacion se ve una vez, lo que dura; despues el musico
        vuelve a su animacion de fondo (la primera suya), que es la unica que se repite."""
        import rb3_pak
        t = self.ed.linea.play; act = None; base = None
        for x in sorted(self.ed.plan['loops'], key=lambda q: q[0]):
            if x[1] != rol or rb3_pak.pedazo(x): continue
            if base is None: base = x
            if x[0] <= t: act = x
        if act is None: act = ((self.ed.plan.get('oficial') or {}).get('fondo') or {}).get(rol)          # importada sin loops: los que le pone el juego
        if act is None or act is base or self.ed.plan.get('oficial'): return act          # en las oficiales el loop se repite hasta el siguiente
        dura = self.ed.dura_animacion(act) if hasattr(self.ed, 'dura_animacion') else 0
        return act if not dura or t - act[0] < dura else base

    def nota_activa(self):
        """Nota de camara del juego activa (vista previa o corte bajo el cabezal); None si no hay."""
        cam, _ = self.estado(); return cam if isinstance(cam, int) else None

    def marca_actual(self, letra):
        """marca(), calculada para el instante del cabezal sin depender de que ya se haya dibujado ese musico."""
        ed = self.ed
        if letra == 'd':
            self.animacion_bateria()
        else:
            rol = {'g': ed.ROL_G, 'b': ed.ROL_B, 'v': ed.ROL_V}.get(letra)
            if rol is None: return letra
            self.cuerpo_activo(rol)
        return self.marca(letra)

    def resolver_camara(self, nota):
        """((posicion, giro, fov), texto extra, tomas posibles) de la nota de camara en este instante, o None si no se puede calcular (sin datos del escenario)."""
        import camara_real as CR, linea_juego
        D = CR.datos(); ed = self.ed
        if not D: return None
        previa = getattr(ed, 'prev_cam', None) is not None
        seg = 4.0
        if previa: frac = ((time.time() - getattr(ed, 'prev_t', 0.0)) % 4.0) / 4.0; var = int(ed.linea.play // 1000)      # la toma que sale si se la pone en el cabezal
        else:
            tr = self.tramo_actual()
            if tr and tr.nota == nota: frac = (linea_juego.tiempo_camara(ed.linea.play) - tr.ini) / max(1.0, tr.largo); var = int(tr.corte // 1000); seg = tr.largo / 1000.0
            else: frac = 0.0; var = 0
        def objetivo(rl, hueso):
            """Donde esta ahora el hueso (pecho, cuello o cabeza) del musico: sale de la pose de su animacion."""
            pos_a = np.array(D['actores'][rl], dtype=float); rol = {'g': ed.ROL_G, 'b': ed.ROL_B, 'v': ed.ROL_V}.get(rl)
            m, fr, _ = (self.animacion(rol) if rol else self.animacion_bateria() if rl == 'd' else None) or (None, 0, '')
            mk = self.marca(rl)
            if mk in D['actores']: pos_a = np.array(D['actores'][mk], dtype=float)
            if m is not None:
                try: return CR.a_mundo(np.atleast_2d(m.pose(fr)[2][{'pecho': 4, 'cuello': 5, 'cabeza': 6}[hueso]]), m.base, pos_a, CR.giro_de(mk))[0]
                except Exception: pass
            return pos_a + np.array([0, CR.ALTO[hueso], 0])
        marcas = {}; tomas = D.get('notas', {}).get(nota)
        atados = {tomas[var % len(tomas)]['a']['atada']} if tomas else set()
        if nota in CR.POR_ANIMACION: atados.add(CR.POR_ANIMACION[nota][0])
        for l in atados & set('gbvd'):
            mk = self.marca_actual(l)
            if mk != l and mk in D['actores']: marcas[l] = mk
        cam = CR.camara(nota, frac, var, objetivo, seg, marcas); nota_txt = ''; n_var = CR.variantes(nota)
        if cam is None and nota in CR.POR_ANIMACION:
            rl, suf = CR.POR_ANIMACION[nota]
            if rl == 'd':                                                   # baterista: la camara del loop del baterista, anclada a su marca
                from qblib import key as _k
                if getattr(ed, 'lib', None) is not None and 'd' in D['actores']:
                    kb = _k(CR.LOOP_BATERIA); cuadro = ed.linea.play / 1000.0 * core.FPS
                    try:
                        c0 = ed.lib.clip(_k(CR.LOOP_BATERIA + suf)); cam = CR.camara_de_clip(c0, cuadro % periodo_de(c0), D['actores'][marcas.get('d', 'd')]) if c0 is not None else None
                    except Exception: cam = None
            else:
                rol = {'g': ed.ROL_G, 'b': ed.ROL_B, 'v': ed.ROL_V}[rl]; x = self.loop_de(rol)
                if x and getattr(ed, 'lib', None) is not None:
                    cuadro = (ed.linea.play - x[0]) / 1000.0 * core.FPS
                    for k in dict.fromkeys((self.version(rol, x[2], x[3]), x[2])):
                        cam = CR.camara_de_loop(ed.lib, k, suf, cuadro, D['actores'][marcas.get(rl, rl)], nombres(), CR.giro_de(marcas.get(rl, rl)))
                        if cam is not None: break
            nota_txt = ' · sigue la animación de cámara del loop del músico'; n_var = 0
        cm = None if previa else self.cam_momento_activa()
        if cam is None and cm and cm[2] == nota and getattr(ed, 'lib', None) is not None:     # la toma exacta que exporta el momento en este instante
            m = ed.momento(cm[3])
            try:
                import camaras
                import rb3_pak
                toma = rb3_pak.notas_de_clase(m['clase']).index(cm[2]) if 'entradas' in m else cm[4]
                st = rb3_pak.camaras_de_clase(m['clase'])[toma][1]
                nodo = {i: v for t, i, v in st[2]}.get(camaras.CAM_NOMBRE, b'').rstrip(b'\0')[-6:].upper()
                letra = {b'GUIT01': 'g', b'BASS01': 'b', b'DRUM01': 'd'}.get(nodo, 'v')
                c0 = ed.lib.clip(m['camaras'][toma]) if 'entradas' not in m or ed.lib.read(m['camaras'][toma]) else None          # alguna toma de las oficiales no esta en el disco
                cam = CR.camara_de_clip(c0, cm[6], D['actores'][letra], CR.giro_de(letra)) if c0 is not None else None
            except Exception as ex: self.error_real = repr(ex); cam = None
            if cam is not None: return cam, ' · cámara del momento %s, %d de %d' % (m.get('nombre', ''), cm[4] + 1, cm[5]), 0
        if cam is None and nota in CR.DE_MOMENTO:
            return None, ' · NO SIRVE ACÁ: es cámara de momento de banda; en el juego solo se ve mientras corre un momento o un clip', 0
        if cam is None and nota in CR.POR_ANIMACION:
            return None, ' · NO SIRVE ACÁ: la animación del músico no trae esta cámara; en el juego no se ve', 0
        if cam is None and nota not in D.get('notas', {}):
            return None, ' · NO SIRVE ACÁ: este escenario no tiene esa cámara; en el juego no se ve', 0
        if cam is None: return None
        return cam, nota_txt, n_var

class Picos(QtWidgets.QWidget):
    """Onda del audio completa con el cabezal; clic para moverlo."""
    def __init__(self, ed, altura=60):
        super().__init__(); self.ed = ed; self.setFixedHeight(altura)

    def mousePressEvent(self, e):
        ed = self.ed; ed.linea.play = max(0, int(e.position().x() / max(1, self.width()) * ed.dur)); ed.cabezal(); ed.linea.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self); W, H = self.width(), self.height(); p.fillRect(self.rect(), QtGui.QColor(22, 24, 30)); a = self.ed.picos
        if a is not None and len(a) > 1:
            p.setPen(QtGui.QColor('#f08a2e'))
            for x in range(0, W, 2): v = a[min(len(a) - 1, int(x / W * len(a)))]; p.drawLine(x, int(H / 2 - v * H * 0.45), x, int(H / 2 + v * H * 0.45) + 1)
        x = int(self.ed.linea.play / max(1, self.ed.dur) * W); p.setPen(QtGui.QPen(QtGui.QColor(255, 90, 80), 2)); p.drawLine(x, 0, x, H); p.end()


class Densidad(QtWidgets.QWidget):
    """Intensidad de luces: densidad de eventos de luz WoR a lo largo de la cancion."""
    def __init__(self, ed):
        super().__init__(); self.ed = ed; self.setFixedHeight(80)

    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); W, H = self.width(), self.height(); p.fillRect(self.rect(), QtGui.QColor(22, 24, 30)); ed = self.ed
        n = 60; v = np.zeros(n)
        for t, _ in ed.plan['luces']: v[min(n - 1, int(t / max(1, ed.dur) * n))] += 1
        v = np.convolve(v, np.ones(3) / 3, 'same'); v = v / max(1.0, v.max())
        pts = [QtCore.QPointF(i / (n - 1) * W, H - 6 - v[i] * (H - 14)) for i in range(n)]
        path = QtGui.QPainterPath(QtCore.QPointF(0, H)); [path.lineTo(q) for q in pts]; path.lineTo(W, H); p.fillPath(path, QtGui.QColor(39, 211, 195, 60))
        p.setPen(QtGui.QPen(QtGui.QColor('#27d3c3'), 2)); p.drawPolyline(QtGui.QPolygonF(pts))
        x = int(ed.linea.play / max(1, ed.dur) * W); p.setPen(QtGui.QPen(QtGui.QColor(255, 90, 80), 1)); p.drawLine(x, 0, x, H); p.end()
