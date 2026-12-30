"""Editor de linea de tiempo de una cancion de WoR (estilo secuenciador): chart, camaras, animaciones de banda, lipsync y luces."""
import carpeta_propia
import time
import pickle
import copy, os, pathlib, random, shutil, struct, sys

from PySide6 import QtCore, QtGui, QtWidgets

import numpy as np

import juego
import rb3_pak
import editor_ui as UI
import luces as LUZ

# Notas de la tabla de camaras del juego. Las 40 y 41 ('especial') son posiciones de relleno en WoR: el mod 'World Tour - animaciones y camaras' las apunta a los primeros planos.
import nombres_es as NES
CAM_NOMBRES = {8: 'Guitarrista cerca', 9: 'Guitarrista 2', 10: 'Guitarrista lejos', 11: 'Guitarrista detrás', 13: 'Cantante cerca', 14: 'Cantante 2', 15: 'Cantante lejos',
               16: 'Cantante detrás', 18: 'Bajista cerca', 19: 'Bajista 2', 20: 'Bajista lejos', 21: 'Bajista detrás', 23: 'Baterista cerca', 24: 'Baterista 2', 25: 'Baterista lejos',
               26: 'Baterista detrás', 28: 'Escenario lejos', 29: 'Escenario 2', 30: 'Escenario cerca', 31: 'Escenario detrás', 33: 'Mano guitarra (no usada por WoR)', 35: 'Mano batería (no usada por WoR)',
               34: 'Solo 2 (no usada por WoR)', 36: 'Mano bajo (no usada por WoR)', 38: 'Toma única', 40: 'Especial 1: primer plano guitarrista (mod World Tour)', 41: 'Especial 2: primer plano bajista (mod World Tour)', 43: 'Público', 45: 'Zoom', 46: 'Zoom 2', 48: 'Reflector',
               57: 'Vertical de frente', 58: 'Vertical de atrás', 60: 'Guitarrista a través del escenario', 61: 'Cantante a través del escenario', 62: 'Cantante extra',
               63: 'Guitarrista extra', 64: 'Baterista extra (no usada por WoR)', 65: 'Bajista extra (no usada por WoR)', 66: 'Baterista extra 2 (no usada por WoR)', 67: 'Baterista extra 3 (no usada por WoR)', 68: 'Baterista extra 4',
               69: 'Guitarrista extra 2', 74: 'Órbita 2', 75: 'Órbita'}
# Nombre de cada nota en la tabla de camaras del juego: es el que se muestra, igual que en la documentacion de los modders.
CAM_TABLA = {8: 'Guitarist_CloseUp', 9: 'Guitarist_Stage', 10: 'Guitarist_Mocap01', 11: 'Guitarist_Mocap02', 13: 'Singer_CloseUp', 14: 'Singer_Stage', 15: 'Singer_Mocap01', 16: 'Singer_Mocap02',
             18: 'Bassist_CloseUp', 19: 'Bassist_Stage', 20: 'Bassist_Mocap01', 21: 'Bassist_Mocap02', 23: 'Drummer_CloseUp', 24: 'Drummer_Stage', 25: 'Drummer_Mocap01', 26: 'Drummer_Mocap02',
             28: 'Longshot', 29: 'Midshot', 30: 'Venue_Midshot', 31: 'Generic_Stage_Shot', 33: 'Solo_Guitar', 34: 'Solo_Vocal', 35: 'Solo_Drum', 36: 'Solo_Bass', 38: 'Single', 40: 'Special01', 41: 'Special02',
             43: 'Audience', 45: 'ZOOM_In', 46: 'ZOOM_Out', 48: 'Spotlight', 57: 'Verts_Front', 58: 'Verts_Rear', 60: 'G_across_stage', 61: 'S_across_stage', 62: 'Singer_Vert', 63: 'Guitarist_Vert',
             64: 'Drummer_Vert', 65: 'Bassist_Vert', 66: 'D_across_stage_S', 67: 'D_across_stage_G', 68: 'Drummer_Motion', 69: 'Guitar_Face_Pan', 74: 'Orbit_Low', 75: 'Orbit_High'}
CAM_TABLA.update({3 + i: 'Moment%02d' % (i + 1) for i in range(4)}); CAM_TABLA.update({90 + i: 'Moment%02d' % (i + 1) for i in range(10)})
CAM_COLORES = {8: '#e8a33d', 13: '#d9534f', 18: '#5bc0de', 23: '#9b6bd1', 28: '#6ab04c', 33: '#c0508f', 38: '#7f8c8d', 43: '#c8c84a', 45: '#e67e22', 48: '#7f8c8d', 57: '#4a7fd0',
               60: '#e8a33d', 61: '#d9534f', 62: '#d9534f', 63: '#e8a33d', 64: '#9b6bd1', 65: '#5bc0de', 66: '#9b6bd1', 69: '#e8a33d', 74: '#16a085'}
ROLES = [('guitarrista', 0x3ac1877c, '#e8a33d'), ('bajista', 0x6e965b60, '#5bc0de'), ('cantante', 0xc2a28080, '#d9534f')]
LANE_COL = ['#3cc850', '#e63c3c', '#f0d232', '#3c78f0', '#fa9628']
FILAS = [('Audio (Canción)', 'wav', 54), ('Secciones', 'sec', 22), ('Cámaras (Dirección)', 'cam', 40), ('Guitarrista (Animación)', 'lg', 40), ('Bajista (Animación)', 'lb', 40),
         ('Vocalista (Animación)', 'lv', 40), ('Momentos', 'mom', 72), ('Escenas de video', 'esc', 36), ('Letras y efectos 3D', 'efx', 36), ('Lipsync (cara)', 'face', 24), ('Luces WoR', 'lw', 32), ('Guitarra (chart)', 'g', 58), ('Bajo (chart)', 'b', 58),
         ('Batería (chart)', 'd', 70), ('Voz (chart)', 'v', 58), ('Luces RB3 (referencia)', 'luz', 26)]
COL_FILA = {'wav': '#f08a2e', 'cam': '#3b82f6', 'lg': '#e8a33d', 'lb': '#2bb6a3', 'lv': '#9b6bd1', 'mom': '#ef476f', 'esc': '#a78bfa', 'efx': '#f7b538', 'lw': '#27d3c3', 'face': '#7894c8', 'sec': '#ffbe3c'}
NOTAS_LUZ = [58, 57, 82, 83, 81, 40, 78, 75, 94, 95, 77, 97, 96, 92, 93, 76, 91, 90, 23, 27]


def nombre_toma(n, defecto=None):
    if 128 <= n <= 147:          # escenario redondo de GH Metallica en Ultimate Edition: cinco tomas por lado
        return '%s, lado %s (escenario redondo)' % (('Cantante', 'Guitarrista', 'Bajista', 'Escenario', 'Público')[(n - 128) % 5], 'ABCD'[(n - 128) // 5])
    return CAM_TABLA.get(n) or CAM_NOMBRES.get(n) or (defecto if defecto is not None else 'Cámara %d' % n)


def color_cam(n):
    base = 8 + 5 * ((n - 8) // 5) if n < 28 else n
    for k in sorted(CAM_COLORES, reverse=True):
        if n >= k: return QtGui.QColor(CAM_COLORES[k])
    return QtGui.QColor('#888')


def color_mom(n):
    """El color del musico de esa camara de momento; None si es una toma de la sala."""
    i = n - 3 if 3 <= n <= 6 else n - 90 if 94 <= n <= 99 else None
    return None if i is None else QtGui.QColor(UI.MUSICO['vgbv'[i // 3]][1])


PPS_MIN, PPS_MAX = 2.0, 20000.0          # pixeles por segundo: de toda la cancion a 20 px por milisegundo
PASOS_MS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 15000, 30000, 60000)


def zoom_de_barra(v): return PPS_MIN * (PPS_MAX / PPS_MIN) ** (v / 1000.0)
def barra_de_zoom(pps):
    import math
    return int(round(1000.0 * math.log(max(PPS_MIN, min(PPS_MAX, pps)) / PPS_MIN) / math.log(PPS_MAX / PPS_MIN)))


def texto_tiempo(ms, paso):
    m, s = divmod(ms / 1000.0, 60)
    return '%d:%06.3f' % (m, s) if paso < 10 else '%d:%05.2f' % (m, s) if paso < 1000 else '%d:%02d' % (m, s)


class Linea(QtWidgets.QWidget):
    seleccion = QtCore.Signal(object)

    def __init__(self, ed):
        super().__init__(); self.ed = ed; self.pps = 14.0; self.x0 = 0; self.cab = 170; self.play = 0; self.sel = None; self.drag = None; self.multi = []; self.banda = None
        self.setMinimumHeight(sum(h for _, _, h in FILAS) + 30); self.setMouseTracking(True); self.setFocusPolicy(QtCore.Qt.StrongFocus); self.setAcceptDrops(True)

    # ---- geometria
    def x_de(self, ms): return self.cab + ms / 1000.0 * self.pps - self.x0
    def ms_de(self, x): return (x - self.cab + self.x0) / self.pps * 1000.0
    def fila_y(self, clave):
        if clave == 'cp': clave = 'mom'
        y = 26
        for _, k, h in FILAS:
            if k == clave: return y, h
            y += h
        return 0, 0
    def lugar(self, clave, i):
        """(y, alto) de un bloque: la fila de momentos tiene tres renglones, los mismos grupos que las camaras (cantante o banda, guitarrista, bajista)."""
        y, h = self.fila_y(clave)
        if clave not in ('cp', 'mom'): return y, h
        return y + {'g': 1, 'b': 2}.get(self.ed.musico_de(clave, self.lista_de(clave)[i]), 0) * h / 3.0, h / 3.0
    def fila_en(self, y):
        yy = 26
        for _, k, h in FILAS:
            if yy <= y < yy + h: return k
            yy += h
        return None
    def paso_ms(self, px=4):
        return next((p for p in PASOS_MS if p / 1000.0 * self.pps >= px), PASOS_MS[-1])

    def snap(self, ms):
        if not self.ed.iman.isChecked(): p = self.paso_ms(); return int(round(ms / p) * p)
        b = self.ed.latidos
        if not b: return int(round(ms / 50.0) * 50)
        return min(b, key=lambda t: abs(t - ms)) if abs(min(b, key=lambda t: abs(t - ms)) - ms) < 90 else int(round(ms / 50.0) * 50)

    # ---- seleccion: lista de (fila, objeto del plan). Se guarda el objeto y no su posicion porque las listas se reordenan al mover.
    def lista_de(self, clave):
        pl = self.ed.plan
        return pl['cortes'] if clave == 'cam' else pl.setdefault('cam_propias', []) if clave == 'cp' else pl['luces'] if clave == 'lw' else pl.setdefault('momentos', []) if clave == 'mom' else pl.setdefault('escenas', []) if clave == 'esc' else pl.setdefault('efectos', []) if clave == 'efx' else pl['loops']

    def indice(self, clave, obj):
        return next((i for i, o in enumerate(self.lista_de(clave)) if o is obj), None)

    def en_sel(self, clave, obj): return any(o is obj for k, o in self.multi)

    def sel_indices(self):
        return [(k, self.indice(k, o)) for k, o in self.multi if self.indice(k, o) is not None]

    def fijar(self, items, avisar=True):
        """Deja seleccionados esos (fila, objeto); el primero es el principal (el que muestra la vista previa)."""
        self.multi = [(k, o) for k, o in items if self.indice(k, o) is not None]
        self.sel = (self.multi[0][0], self.indice(*self.multi[0])) if self.multi else None
        if avisar: self.seleccion.emit(self.sel)
        self.update()

    def rango_hasta(self, clave, obj):
        """Lo que hay entre el bloque principal de la seleccion y este: en la misma fila, todos los del medio; en filas distintas, los de todas las filas
        de por medio que empiezan en ese tramo. El principal queda primero, asi otro Shift+clic vuelve a medir desde el mismo."""
        if not self.multi: return [(clave, obj)]
        k0, o0 = self.multi[0]; y0, y1 = sorted((self.fila_y(k0)[0], self.fila_y(clave)[0])); t0, t1 = sorted((o0[0], obj[0]))
        misma = {k0, clave}          # filas que comparten lugar (mom y cp)
        dentro = [(k, self.lista_de(k)[i]) for k, i, a, b in self.bloques() if (k in misma if y0 == y1 else y0 <= self.fila_y(k)[0] <= y1) and t0 <= self.lista_de(k)[i][0] <= t1]
        return [(k0, o0)] + [x for x in dentro if x[1] is not o0]

    def resinc(self):
        """Tras reordenar, borrar o deshacer: conserva lo que siga existiendo."""
        self.multi = [(k, o) for k, o in self.multi if self.indice(k, o) is not None]
        self.sel = (self.multi[0][0], self.indice(*self.multi[0])) if self.multi else None

    # ---- bloques editables
    def bloques(self):
        pl = self.ed.plan; out = []
        for i, c in enumerate(pl['cortes']): out.append(('cam', i, c[0], c[0] + c[1]))
        for i, c in enumerate(pl.get('cam_propias', [])): out.append(('cp', i, c[0], c[0] + self.ed.largo_toma(c)))
        for clave, j, t, pasada, sig, vuelta in self.animaciones(): out.append((clave, j, t, pasada))          # una sola pasada: lo que dura de verdad
        for j, (t, v) in enumerate(pl.get('luces', [])): out.append(('lw', j, t, t + max(250, v & 0xffff)))
        for j, m in enumerate(pl.get('momentos', [])): out.append(('mom', j, m[0], m[0] + rb3_pak.tramo_momento(m)))          # lo que dura en conjunto
        for j, x in enumerate(pl.get('escenas') or []): out.append(('esc', j, x[0], x[0] + x[1]))
        for j, x in enumerate(pl.get('efectos') or []): out.append(('efx', j, x[0], x[0] + x[1]))
        return sorted(out, key=lambda q: q[2])          # la que empieza mas a la derecha se dibuja arriba (y el clic la toma primero)

    def animaciones(self):
        """[(fila, indice, inicio, fin de su pasada, hasta donde la repite el juego, lo que dura una vuelta)] de las animaciones de los musicos."""
        loops = self.ed.plan['loops']; out = []
        for clave, r in zip(('lg', 'lb', 'lv'), ROLES):
            ev = sorted([(x[0], j) for j, x in enumerate(loops) if x[1] == r[1] and not rb3_pak.pedazo(x)])
            for j, x in enumerate(loops):
                pz = rb3_pak.pedazo(x) if x[1] == r[1] else None
                if pz: out.append((clave, j, x[0], x[0] + pz[1], x[0] + pz[1], pz[1]))          # pedazo elegido: solo lo que dura
            for n, (t, j) in enumerate(ev):
                sig = ev[n + 1][0] if n + 1 < len(ev) else max(t, self.ed.dur)
                vuelta = self.ed.dura_animacion(loops[j])
                out.append((clave, j, t, min(sig, t + vuelta) if vuelta else sig, sig, vuelta))
        return out

    def pintar_repeticiones(self, p):
        """Donde el juego vuelve a empezar la animacion por su cuenta: una linea fina con una marca por vuelta, no un bloque."""
        W = self.width(); f = p.font(); chica = QtGui.QFont(f); chica.setPointSizeF(max(6.5, f.pointSizeF() * 0.85))
        for clave, j, t, pasada, sig, vuelta in self.animaciones():
            if not vuelta or sig <= pasada: continue
            x0, x1 = self.x_de(pasada), self.x_de(sig)
            if x1 < self.cab or x0 > W: continue
            y, h = self.fila_y(clave); m = y + h / 2
            col = QtGui.QColor(ROLES[('lg', 'lb', 'lv').index(clave)][2]); col.setAlpha(170)
            a, b = max(x0, self.cab), min(x1, W)
            p.setPen(QtGui.QPen(col, 1, QtCore.Qt.DotLine)); p.drawLine(QtCore.QPointF(a, m), QtCore.QPointF(b, m))
            paso = vuelta / 1000.0 * self.pps
            if paso >= 3:
                p.setPen(QtGui.QPen(col, 1)); k = max(0, int((a - x0) // paso))
                while x0 + k * paso <= b:
                    p.drawLine(QtCore.QPointF(x0 + k * paso, m - 5), QtCore.QPointF(x0 + k * paso, m + 5)); k += 1
            if b - a > 90:
                p.setFont(chica); p.setPen(col)
                p.drawText(QtCore.QRectF(a + 6, y, b - a - 8, h / 2), QtCore.Qt.AlignVCenter, '↻ se repite cada %s' % segundos(vuelta)); p.setFont(f)

    def update(self, *a):
        """Cambio de bloques: se redibujan en vivo encima del fondo en cache (el fondo se rehace solo si cambia el zoom, el scroll o el chart).
        Para mover solo el cabezal esta mover_cabezal."""
        self._bloques = None; super().update(*a)

    def rehacer_fondo(self):
        """Cambio en el chart, el audio o las secciones: tambien se rehace la capa fija."""
        self._fondo = None; self._bloques = None; super().update()

    def firma_fondo(self):
        ed = self.ed
        return (self.width(), self.height(), self.devicePixelRatioF(), self.x0, self.pps, self.ed.iman.isChecked() if hasattr(ed, 'iman') else 0,
                id(getattr(ed, 'guit', None)), len(getattr(ed, 'guit', ()) or ()), id(getattr(ed, 'bajo', None)), len(getattr(ed, 'bajo', ()) or ()),
                id(getattr(ed, 'picos', None)), len(getattr(ed, 'secciones', ()) or ()), len(getattr(ed, 'compases', ()) or ()), len(getattr(ed, 'latidos', ()) or ()),
                id(ed.plan.get('secs')), id(ed.plan.get('face')), len(ed.plan.get('face') or ()), getattr(ed, 'version_chart', 0))

    def mover_cabezal(self):
        x = int(self.x_de(self.play)); antes = getattr(self, '_x_cabezal', None)
        if x == antes: return
        for q in (x, antes):
            if q is not None: super().update(QtCore.QRect(q - 3, 0, 7, self.height()))
        self._x_cabezal = x

    def paintEvent(self, e):
        dpr = self.devicePixelRatioF(); firma = self.firma_fondo()
        f = getattr(self, '_fondo', None); todo = e.rect()
        if f is None or f[0] != firma:
            pm = QtGui.QPixmap(int(self.width() * dpr) + 1, int(self.height() * dpr) + 1); pm.setDevicePixelRatio(dpr)
            q = QtGui.QPainter(pm); q.setFont(self.font()); self.pintar_fondo(q); q.end()
            f = self._fondo = (firma, pm)
            if todo != self.rect(): super().update()          # cambio el fondo con solo una franja pedida
        b = getattr(self, '_bloques', None)
        if b is None or b[0] != firma:                                              # capa de bloques: se rehace al cambiar algo, no en cada cuadro del cabezal
            pb = QtGui.QPixmap(int(self.width() * dpr) + 1, int(self.height() * dpr) + 1); pb.setDevicePixelRatio(dpr); pb.fill(QtCore.Qt.transparent)
            q = QtGui.QPainter(pb); q.setRenderHint(QtGui.QPainter.Antialiasing); q.setFont(self.font())
            q.setClipRect(self.cab, 0, self.width() - self.cab, self.height()); self.pintar_bloques(q); q.end()
            b = self._bloques = (firma, pb)
            if todo != self.rect(): super().update()
        p = QtGui.QPainter(self); p.drawPixmap(0, 0, f[1]); p.drawPixmap(0, 0, b[1]); p.setRenderHint(QtGui.QPainter.Antialiasing)
        x = self.x_de(self.play); self._x_cabezal = int(x)
        if x >= self.cab: p.setPen(QtGui.QPen(QtGui.QColor(255, 80, 80), 2)); p.drawLine(int(x), 0, int(x), self.height())
        p.end()

    def pintar_fondo(self, p):
        p.setRenderHint(QtGui.QPainter.Antialiasing); W = self.width()
        p.fillRect(self.rect(), QtGui.QColor(30, 32, 38)); ed = self.ed
        # regla (compases)
        p.setPen(QtGui.QColor(160, 165, 180)); p.fillRect(0, 0, W, 24, QtGui.QColor(40, 43, 52))
        for n, t in enumerate(ed.compases):
            x = self.x_de(t)
            if x < self.cab - 1 or x > W: continue
            p.setPen(QtGui.QColor(90, 95, 110)); p.drawLine(int(x), 14, int(x), self.height())
            if n % max(1, int(60 / max(self.pps, 1))) == 0: p.setPen(QtGui.QColor(190, 195, 210)); p.drawText(int(x) + 3, 12, str(n + 1))
        if self.pps <= 400:
            for t in ed.latidos:
                x = self.x_de(t)
                if self.cab <= x <= W: p.setPen(QtGui.QColor(52, 55, 66)); p.drawLine(int(x), 24, int(x), self.height())
        if self.pps >= 60:                                                           # con zoom: tiempo exacto, hasta milisegundos
            paso = self.paso_ms(90); lo = int(self.ms_de(self.cab) // paso) * paso; f0 = p.font(); fc = QtGui.QFont(f0); fc.setPointSizeF(max(6.5, f0.pointSizeF() * 0.8)); p.setFont(fc)
            for t in range(max(0, lo), int(self.ms_de(W)) + paso, paso):
                x = self.x_de(t)
                if x < self.cab: continue
                p.setPen(QtGui.QColor(70, 74, 88)); p.drawLine(int(x), 16, int(x), 24)
                p.setPen(QtGui.QColor(150, 200, 255)); p.drawText(int(x) + 3, 23, texto_tiempo(t, paso))
                sub = paso / 5.0
                for k in range(1, 5):
                    xs = self.x_de(t + k * sub)
                    if xs < W: p.setPen(QtGui.QColor(60, 64, 76)); p.drawLine(int(xs), 20, int(xs), 24)
            p.setFont(f0)
        # filas
        y = 26
        for nom, clave, h in FILAS:
            p.fillRect(0, y, self.cab, h, QtGui.QColor(34, 37, 45)); p.fillRect(0, y, 4, h, QtGui.QColor(COL_FILA.get(clave, '#666'))); p.setPen(QtGui.QColor(215, 218, 230)); p.drawText(QtCore.QRectF(12, y, self.cab - 14, h), QtCore.Qt.AlignVCenter | QtCore.Qt.TextWordWrap, nom)
            if clave == 'mom':
                f0 = p.font(); fc = QtGui.QFont(f0); fc.setPointSizeF(max(6.5, f0.pointSizeF() * 0.8)); p.setFont(fc)
                for r, (l, t_) in enumerate((('v', 'Cantante o banda'), ('g', 'Guitarrista'), ('b', 'Bajista'))):
                    p.setPen(QtGui.QColor(UI.MUSICO[l][1])); p.drawText(QtCore.QRectF(74, y + r * h / 3.0, self.cab - 78, h / 3.0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, t_)
                    if r: p.setPen(QtGui.QColor(42, 45, 54)); p.drawLine(74, int(y + r * h / 3.0), W, int(y + r * h / 3.0))
                p.setFont(f0)
            p.setPen(QtGui.QColor(20, 21, 26)); p.drawLine(0, y + h, W, y + h); y += h
        p.setClipRect(self.cab, 0, W - self.cab, self.height())
        self.pintar_chart(p)

    def texturas_wor(self):
        """Mastil y gemas de WoR leidos del juego instalado (highway_wor); None sin WoR."""
        if not hasattr(self, '_tex_wor'):
            try:
                import core as core_, highway_wor
                pa = getattr(self.ed, '_padre', None) or getattr(self.ed, 'est', None)
                self._tex_wor = highway_wor.qt((getattr(pa, 'aj', {}) or {}).get('root') or juego.raiz())
            except Exception: self._tex_wor = None
        return self._tex_wor

    def gema(self, p, T, color, x, yc, lh):
        """Gema de WoR teñida, centrada en el carril; False si no hay textura o el carril es muy chico."""
        if lh < 8: return False
        import highway_wor
        im = highway_wor.tenido(T, 'gema', color)
        if im is None: return False
        al = lh * 0.95; an = al * im.width() / float(im.height()); p.drawImage(QtCore.QRectF(x - an * 0.15, yc - al / 2.0, an, al), im); return True

    def pintar_chart(self, p):
        ed = self.ed; W = self.width(); lo, hi = self.ms_de(self.cab), self.ms_de(W)
        y, h = self.fila_y('wav'); a = ed.picos
        if a is not None and len(a) > 1:
            p.setPen(QtGui.QColor('#27d3c3')); por_s = len(a) / max(1.0, ed.dur / 1000.0)
            for x in range(self.cab, W, 2):
                k = int(self.ms_de(x) / 1000.0 * por_s)
                if 0 <= k < len(a): v = a[k]; p.drawLine(x, int(y + h / 2 - v * h * 0.45), x, int(y + h / 2 + v * h * 0.45) + 1)
        # secciones
        y, h = self.fila_y('sec')
        for t, txt in ed.secciones:
            x = self.x_de(t)
            if x > W: break
            p.fillRect(QtCore.QRectF(x, y + 2, 3, h - 4), QtGui.QColor(255, 190, 60)); p.setPen(QtGui.QColor(255, 210, 120)); p.drawText(int(x) + 6, y + 15, txt)
        T = self.texturas_wor()
        for clave in ('g', 'b', 'd'):                                     # el mastil de WoR de fondo, acostado y repetido con el tiempo
            if not T or 'mastil' not in T: break
            y, h = self.fila_y(clave); im = T['mastil']; largo = im.width() * h / float(im.height()); t0 = 0.0
            x = self.x_de(0) + (int((self.cab - self.x_de(0)) // largo) * largo if self.x_de(0) < self.cab else 0)
            p.save(); p.setClipRect(QtCore.QRectF(self.cab, y, W - self.cab, h)); p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            while x < W: p.drawImage(QtCore.QRectF(x, y, largo, h), im); x += largo
            p.setPen(QtGui.QColor(150, 155, 170, 120))                       # los compases encima del mastil
            for t in ed.compases:
                xc = self.x_de(t)
                if self.cab <= xc <= W: p.drawLine(int(xc), int(y), int(xc), int(y + h))
            p.restore()
        for clave, lista in (('g', ed.guit), ('b', ed.bajo)):
            y, h = self.fila_y(clave); lh = h / 5.0
            for t, d, m in lista:
                if t + max(0, d) < lo - 50 or t > hi: continue          # una nota larga que arranco antes de la pantalla igual se ve
                x = self.x_de(t); ancho = max(3, d / 1000.0 * self.pps)
                for b in range(5):
                    if m & (1 << b):
                        p.setPen(QtCore.Qt.NoPen); c = QtGui.QColor(LANE_COL[b]); p.setBrush(c)
                        if d: p.drawRect(QtCore.QRectF(x, y + b * lh + lh * 0.35, ancho, lh * 0.3))
                        if not self.gema(p, T, c, x, y + b * lh + lh / 2.0, lh): p.drawRoundedRect(QtCore.QRectF(x, y + b * lh + 1, max(4, min(ancho, 8)), lh - 2), 2, 2)
        y, h = self.fila_y('d'); lh = h / 6.0
        orden = [5, 1, 2, 3, 4, 0]                                     # patada, rojo, amarillo, azul, naranja, verde
        for t, m in ed.bat:
            if t < lo - 500 or t > hi: continue
            x = self.x_de(t)
            for r, b in enumerate(orden):
                if m & (1 << b):
                    c = QtGui.QColor('#f08a2a' if b == 5 else LANE_COL[b]); p.setPen(QtCore.Qt.NoPen); p.setBrush(c)
                    if not self.gema(p, T, c, x, y + r * lh + lh / 2.0, lh): p.drawRoundedRect(QtCore.QRectF(x, y + r * lh + 1, 5, lh - 2), 2, 2)
        y, h = self.fila_y('v')
        if ed.voz:
            pit = [v[2] for v in ed.voz]; a, b = min(pit), max(pit) + 1
            for t, d, pi in ed.voz:
                if t + max(0, d) < lo - 50 or t > hi: continue          # una nota larga que arranco antes de la pantalla igual se ve
                x = self.x_de(t); yy = y + h - 4 - (pi - a) / (b - a) * (h - 10)
                p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor('#c77dff')); p.drawRoundedRect(QtCore.QRectF(x, yy, max(3, d / 1000.0 * self.pps), 4), 2, 2)
        y, h = self.fila_y('face')
        for t0, fin in ed.cara:
            if fin < lo or t0 > hi: continue                                       # fuera de pantalla
            x = self.x_de(t0); w = (fin - t0) / 1000.0 * self.pps
            xa, xb = max(x, self.cab - 10), min(x + w, W + 10)                        # solo la parte visible: con mucho zoom un tramo mide cientos de miles de pixeles
            p.setBrush(QtGui.QColor(120, 150, 200, 110)); p.setPen(QtGui.QColor(120, 150, 200)); p.drawRoundedRect(QtCore.QRectF(xa, y + 3, xb - xa, h - 6), 4, 4)
            ap = getattr(ed, 'ap', None)
            if ap and xb - xa > 4:
                pol = QtGui.QPolygonF(); paso = 2
                for xx in range(int(xa), int(xb) + 1, paso):
                    f = min(len(ap) - 1, max(0, int(self.ms_de(xx) * 30 / 1000))); pol.append(QtCore.QPointF(xx, y + h - 5 - ap[f] * (h - 12)))
                p.setBrush(QtCore.Qt.NoBrush); p.setPen(QtGui.QPen(QtGui.QColor(230, 240, 255), 1)); p.drawPolyline(pol)
        y, h = self.fila_y('luz')
        for t, txt in ed.luces:
            x = self.x_de(t)
            if x > self.width(): break
            p.setPen(QtGui.QColor(255, 235, 140)); p.drawLine(int(x), y + 3, int(x), y + h - 3); p.drawText(int(x) + 3, y + 16, txt.replace('[lighting (', '').replace(')]', '').replace('[', '').replace(']', ''))

    def pintar_colas(self, p):
        """El musico de un momento cuya animacion dura mas que la parte en conjunto: sigue solo, una linea fina (no tapa nada)."""
        W = self.width(); f = p.font(); chica = QtGui.QFont(f); chica.setPointSizeF(max(6.5, f.pointSizeF() * 0.85))
        col = QtGui.QColor(COL_FILA['mom']); col.setAlpha(170)
        for i_, mm in enumerate(self.ed.plan.get('momentos', [])):
            y, h = self.lugar('mom', i_); m_ = y + h / 2
            tramo = rb3_pak.tramo_momento(mm)
            if mm[1] <= tramo + 50: continue
            a, b = self.x_de(mm[0] + tramo), self.x_de(mm[0] + mm[1])
            if b < self.cab or a > W: continue
            a, b = max(a, self.cab), min(b, W)
            p.setPen(QtGui.QPen(col, 1, QtCore.Qt.DotLine)); p.drawLine(QtCore.QPointF(a, m_), QtCore.QPointF(b, m_))
            m = self.ed.momento(mm[2]) or {}; dr = m.get('dura_roles', {})
            quien = ' + '.join({'g': 'guitarrista', 'b': 'bajista', 'v': 'cantante', 'd': 'baterista'}[l] for l in 'gbvd' if dr.get(l, 0) > tramo + 50)
            if b - a > 120 and quien:
                p.setFont(chica); p.setPen(col)
                p.drawText(QtCore.QRectF(a + 6, y, b - a - 8, h / 2), QtCore.Qt.AlignVCenter, '%s sigue con su parte %s más (no tapa tus cámaras)' % (quien, segundos(mm[1] - tramo))); p.setFont(f)

    def pintar_bloques(self, p):
        pass          # sin rastros de repeticion: cada bloque ocupa solo lo que dura (el dato sigue en la info al seleccionarlo)
        for clave, i, t0, t1 in self.bloques():
            y, h = self.lugar(clave, i); x = self.x_de(t0); w = max(6, (t1 - t0) / 1000.0 * self.pps)
            if x > self.width() or x + w < self.cab: continue
            if clave == 'cam': n = self.ed.plan['cortes'][i][2]; col = color_mom(n) or color_cam(n); txt = self.ed.MOM_CAM_TXT.get(n) or nombre_toma(n, str(n))
            elif clave == 'cp': c_ = self.ed.plan['cam_propias'][i]; col = QtGui.QColor(UI.MUSICO[self.ed.musico_de('cp', c_)][1]); nc = len(rb3_pak.camaras_de_cp(c_)); txt = '🎥 ' + ('%d × ' % nc if nc > 1 else '') + c_[2]
            elif clave == 'mom': m = self.ed.momento(self.ed.plan['momentos'][i][2]); col = QtGui.QColor(UI.MUSICO[next(iter(m['roles']))][1] if m and len(m['roles']) == 1 else COL_FILA['mom']); txt = '%s · %s' % (m['nombre'], self.ed.quienes(m)) if m else 'momento'          # el de un solo musico, con su color
            elif clave == 'esc': col = QtGui.QColor(COL_FILA['esc']); txt = self.ed.texto_escena(self.ed.plan['escenas'][i])
            elif clave == 'efx':
                import efectos_escena as EE_; col = QtGui.QColor(COL_FILA['efx']); txt = EE_.texto_de(self.ed.plan['efectos'][i]).rsplit('  ·  ', 1)[0]
            elif clave == 'lw': v = self.ed.plan['luces'][i][1]; nota = (v >> 16) & 0xff; col = QtGui.QColor(LUZ.color(nota)); txt = LUZ.nombre(nota)
            else: col = QtGui.QColor([r[2] for r in ROLES][('lg', 'lb', 'lv').index(clave)]); x_ = self.ed.plan['loops'][i]; dura = self.ed.dura_animacion(x_); txt = NES.nombre_vis(x_[2])
            if clave in ('lg', 'lb', 'lv') and dura: txt = ('%s · %s' % (segundos(dura), txt)) if t1 - t0 >= dura - 20 else ('%s de %s · %s' % (segundos(t1 - t0), segundos(dura), txt))
            de = self.ed.inicio_de(clave, self.lista_de(clave)[i])
            if de: txt = '⏩ %s · %s' % (segundos(de), txt)          # no arranca en el primer cuadro
            sel = self.en_sel(clave, self.lista_de(clave)[i])
            p.setBrush(col.lighter(130) if sel else col); p.setPen(QtGui.QPen(QtGui.QColor('#fff') if sel else QtGui.QColor(20, 20, 24), 2 if sel else 1))
            p.drawRoundedRect(QtCore.QRectF(x, y + 3, w - 1, h - 6), 4, 4); p.setPen(QtGui.QColor(15, 15, 18))
            if w > 40: p.drawText(QtCore.QRectF(x + 4, y + 3, w - 8, h - 6), QtCore.Qt.AlignVCenter, txt)
            elif clave == 'lw' and self.pps >= 40: p.setPen(QtGui.QColor(225, 228, 238)); p.drawText(QtCore.QRectF(x + w + 2, y + 3, 150, h - 6), QtCore.Qt.AlignVCenter, txt)
        try: cmom = self.ed.cams_de_momentos()
        except Exception: cmom = []
        yc, hc = self.fila_y('cam')
        for t0, l, n, i, j, tot in cmom:                       # lo que el juego hace con la camara durante el momento (rayado sobre la fila de camaras)
            x = self.x_de(t0); w = max(4, l / 1000.0 * self.pps)
            if x > self.width() or x + w < self.cab: continue
            col = color_mom(n) or QtGui.QColor('#ef476f'); c2 = QtGui.QColor(col); c2.setAlpha(150)
            p.setBrush(QtGui.QBrush(c2, QtCore.Qt.BDiagPattern)); p.setPen(QtGui.QPen(col, 2, QtCore.Qt.DashLine)); p.drawRect(QtCore.QRectF(x, yc + 2, w - 1, hc - 4))
            if w > 60:
                p.setPen(QtGui.QColor(255, 255, 255)); txt = self.ed.MOM_CAM_TXT.get(n, 'nota %d' % n)
                r_ = QtCore.QRectF(x + 4, yc + 3, w - 8, hc - 6); p.fillRect(QtCore.QRectF(x + 3, yc + hc / 2 - 8, min(w - 6, p.fontMetrics().horizontalAdvance(txt) + 4), 16), QtGui.QColor(10, 10, 14, 200)); p.drawText(r_, QtCore.Qt.AlignVCenter, txt)
        try:                                                    # huecos sin camara: el export pone ahi la toma general (corte de respaldo)
            pl = self.ed.plan
            firma = hash(repr((pl['cortes'], pl.get('momentos'), [(c[0], c[1]) for c in pl.get('cam_propias', [])], pl.get('escenas'))))
            if getattr(self, '_firma_huecos', None) != firma:
                self._huecos = rb3_pak.huecos_del_plan(pl); self._firma_huecos = firma
            for t0, l, n in self._huecos:
                x = self.x_de(t0); w = max(4, l / 1000.0 * self.pps)
                if x > self.width() or x + w < self.cab: continue
                p.setBrush(QtGui.QBrush(QtGui.QColor(160, 160, 170, 170), QtCore.Qt.DiagCrossPattern)); p.setPen(QtGui.QPen(QtGui.QColor('#cfcfd6'), 2, QtCore.Qt.DotLine))
                p.drawRect(QtCore.QRectF(x, yc + 2, w - 1, hc - 4))
                if w > 70: p.setPen(QtGui.QColor(255, 255, 255)); p.drawText(QtCore.QRectF(x + 4, yc + 3, w - 8, hc - 6), QtCore.Qt.AlignVCenter, 'HUECO: toma general')
        except Exception: pass
        if self.banda:
            r = QtCore.QRectF(self.banda[0], self.banda[1]).normalized(); p.setBrush(QtGui.QColor(39, 211, 195, 40)); p.setPen(QtGui.QPen(QtGui.QColor('#27d3c3'), 1, QtCore.Qt.DashLine)); p.drawRect(r)

    def bloque_en(self, pos):
        for clave, i, t0, t1 in reversed(self.bloques()):
            y, h = self.lugar(clave, i); x = self.x_de(t0); w = max(6, (t1 - t0) / 1000.0 * self.pps)
            if x <= pos.x() <= x + w and y + 3 <= pos.y() <= y + h - 3:
                borde = None
                if clave in ('cam', 'cp', 'mom', 'lg', 'lb', 'lv', 'efx') or clave == 'esc' and self.ed.plan['escenas'][i][2] == 'fondo':          # bordes: momentos y animaciones se recortan (se elige el pedazo)
                    if pos.x() > x + w - 7: borde = 'der'
                    elif pos.x() < x + 7 and w > 24: borde = 'izq'
                return clave, i, borde
        return None

    # ---- raton / teclado
    def mousePressEvent(self, e):
        self.setFocus(); pos = e.position(); mod = e.modifiers()
        if pos.y() < 24 and pos.x() > self.cab: self.play = max(0, int(self.ms_de(pos.x()))); self.mover_cabezal(); self.ed.cabezal(); return
        b = self.bloque_en(pos)
        if e.button() == QtCore.Qt.LeftButton and b:
            obj = self.lista_de(b[0])[b[1]]
            if mod & QtCore.Qt.ControlModifier:                                   # Ctrl: suma o quita de la seleccion
                self.fijar([x for x in self.multi if x[1] is not obj] if self.en_sel(b[0], obj) else self.multi + [(b[0], obj)]); return
            if mod & QtCore.Qt.ShiftModifier:
                self.fijar(self.rango_hasta(b[0], obj)); return                    # Shift: todo lo que hay desde el principal hasta este
            if not (self.en_sel(b[0], obj) and len(self.multi) > 1): self.fijar([(b[0], obj)])
            else: self.fijar([(b[0], obj)] + [x for x in self.multi if x[1] is not obj])          # pasa a ser el principal, el grupo sigue seleccionado
            lista = self.lista_de(b[0])
            t0 = obj[0]; largo = obj[1] if b[0] in ('cam', 'cp', 'esc', 'efx') else rb3_pak.tramo_momento(obj) if b[0] == 'mom' else (rb3_pak.pedazo(obj) or (0, 0))[1]; ant = 0; sig = self.ed.dur
            desde0 = self.ed.inicio_de(b[0], obj)
            if b[0] in ('lg', 'lb', 'lv'):
                mios = [(q[2], q[3]) for q in self.bloques() if q[0] == b[0] and q[1] != b[1]]; ext = next((q for q in self.bloques() if q[0] == b[0] and q[1] == b[1]), None)
                largo = ext[3] - ext[2]; ant = max([fin for ini, fin in mios if ini < t0] or [0]); sig = min([ini for ini, fin in mios if ini > t0] or [self.ed.dur])
            grupo = [(o, o[0]) for k, o in self.multi] if len(self.multi) > 1 else None; suyos = self.ed.cortes_de(self.multi)
            socio = next((c for c in suyos if b[0] == 'cp' and c[0] == obj[0] and c[1] >= obj[1] - 34), None) if not grupo and b[2] else None          # al estirar el clip, su camara va con el
            if suyos and (grupo or not b[2]): grupo = [(o, o[0]) for k, o in self.multi] + [(c, c[0]) for c in suyos]          # mover un clip se lleva los cortes que eligen sus camaras
            self.drag = dict(clave=b[0], obj=obj, x=pos.x(), t=t0, largo=largo, borde=None if grupo else b[2], ant=ant, sig=sig, grupo=grupo, movio=False, desde0=desde0, socio=socio)
        elif e.button() == QtCore.Qt.LeftButton and pos.x() > self.cab:
            previo = list(self.multi) if mod & (QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier) else []
            if not previo: self.fijar([])
            self.banda = [pos, pos]; self.banda_previo = previo
        self.update()

    def mouseMoveEvent(self, e):
        if self.banda:
            self.banda[1] = e.position(); r = QtCore.QRectF(self.banda[0], self.banda[1]).normalized(); dentro = []
            for clave, i, t0, t1 in self.bloques():
                y, h = self.lugar(clave, i); x = self.x_de(t0); w = max(6, (t1 - t0) / 1000.0 * self.pps)
                if r.intersects(QtCore.QRectF(x, y + 3, w, h - 6)): dentro.append((clave, self.lista_de(clave)[i]))
            self.fijar(self.banda_previo + [x for x in dentro if not any(x[1] is o for k, o in self.banda_previo)], False); return
        if not self.drag:
            b = self.bloque_en(e.position()); self.setCursor(QtCore.Qt.SizeHorCursor if b and b[2] and len(self.multi) < 2 else QtCore.Qt.ArrowCursor); return
        d = self.drag; dt = (e.position().x() - d['x']) / self.pps * 1000.0; t0, largo = d['t'], d['largo']
        if not d['movio']:
            if abs(e.position().x() - d['x']) < 3: return
            d['movio'] = True; self.ed.push()                                     # el paso de deshacer se guarda recien cuando de verdad se mueve
        c = d['obj']
        if d['grupo']:                                                            # mover todo lo seleccionado junto, sin cambiar las distancias
            delta = (self.snap(t0 + dt) if d['clave'] != 'lw' else int(round((t0 + dt) / 10.0) * 10)) - t0
            delta = max(delta, -min(t for o, t in d['grupo']))
            for o, t in d['grupo']: o[0] = int(t + delta)
        elif d['clave'] in ('cam', 'cp', 'esc', 'efx', 'lg', 'lb', 'lv'):
            es_loop = d['clave'] in ('lg', 'lb', 'lv')
            if es_loop and d['borde']:                                         # recortar una animacion: se vuelve un pedazo (inicio dentro de la animacion y largo)
                while len(c) < 6: c.append(0)
                if not d.get('pz'): c[4] = int(largo); d['pz'] = True          # al empezar a recortar, el pedazo arranca con lo que se ve
                vuelta = self.ed.dura_animacion(c) or 10 ** 7
                if d['borde'] == 'der': c[4] = int(max(100, min(vuelta - d['desde0'], self.snap(t0 + largo + dt) - t0)))
                else:
                    ini = max(t0 - d['desde0'], min(t0 + largo - 100, self.snap(t0 + dt))); c[0] = int(ini); c[5] = int(d['desde0'] + ini - t0); c[4] = int(largo - (ini - t0))
                self.update(); return
            if d['borde'] == 'der':
                fin = self.snap(t0 + largo + dt)
                nuevo = max(300, min(65535 if not es_loop else 10 ** 9, int(fin - t0)))
                if es_loop: nuevo = max(300, min(int(d['sig'] - t0), nuevo))
                if d['clave'] == 'cp': nuevo = max(300, min(nuevo, self.ed.dura_clip(c) - d['desde0']))
            elif d['borde'] == 'izq' and d['clave'] == 'cp':                # recortar el principio: el clip arranca mas adelante, lo demas queda donde estaba
                ini = max(0, t0 - d['desde0'] + self.ed.inicio_minimo(c), min(t0 + largo - 300, self.snap(t0 + dt))); c[0] = int(ini); nuevo = int(t0 + largo - ini); self.ed.fijar_inicio('cp', c, d['desde0'] + ini - t0)
            elif d['borde'] == 'izq':
                ini = self.snap(t0 + dt); ini = max(d['ant'] if es_loop else 0, min(t0 + largo - 300, ini)); c[0] = int(ini); nuevo = int(t0 + largo - ini)
            else:
                c[0] = max(0, self.snap(t0 + dt)); nuevo = None
            if nuevo is not None:
                if es_loop:
                    while len(c) < 5: c.append(0)
                    c[4] = int(nuevo)
                else: c[1] = int(nuevo)
            if d.get('socio') is not None: d['socio'][:2] = c[:2]
        elif d['clave'] == 'lw': p = min(10, self.paso_ms()); c[0] = max(0, int(round((t0 + dt) / p) * p))
        elif d['clave'] == 'mom' and d['borde']:                                # recortar un momento: el pedazo que se ve
            if len(c) < 4: c.append(0)
            if d['borde'] == 'der': c[1] = int(max(100, self.snap(t0 + largo + dt) - t0))
            else:
                ini = max(t0 - d['desde0'], min(t0 + largo - 100, self.snap(t0 + dt))); c[0] = int(ini); c[3] = int(d['desde0'] + ini - t0); c[1] = int(largo - (ini - t0))
        elif d['clave'] == 'mom': c[0] = max(0, self.snap(t0 + dt))
        self.update()

    def ver_camara_en(self, t):
        """Clic en una camara (tuya, clip o del momento): el cabezal va ahi y la vista muestra como se ve."""
        self.play = max(0, int(t)); self.mover_cabezal(); self.ed.cabezal()

    def mouseReleaseEvent(self, e):
        pos = e.position(); fila = self.fila_en(pos.y()) if e.button() == QtCore.Qt.LeftButton else None
        if self.banda:
            chico = (self.banda[1] - self.banda[0]).manhattanLength() < 4; self.banda = None; self.seleccion.emit(self.sel)
            if chico and fila in ('cam', 'cp') and pos.x() > self.cab: self.ver_camara_en(self.ms_de(pos.x()))          # camara del momento (no es un bloque)
            self.update(); return
        if self.drag:
            movio = self.drag['movio']; d = self.drag; self.drag = None
            if movio: self.ed.ordenar()
            if d['clave'] in ('cam', 'cp') and not d['grupo'] and not (e.modifiers() & (QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier)): self.ver_camara_en(d['obj'][0] + 1)
            self.update()

    def mouseDoubleClickEvent(self, e):
        k = self.fila_en(e.position().y()); t = self.snap(self.ms_de(e.position().x()))
        if k == 'cam' and not self.bloque_en(e.position()): self.ed.push(); self.ed.plan['cortes'].append([t, 4000, 28]); self.ed.ordenar(); self.update()
        elif k in ('lg', 'lb', 'lv') and not self.bloque_en(e.position()): self.ed.nuevo_loop(k, t); self.update()
        elif k == 'lw' and not self.bloque_en(e.position()): self.ed.push(); self.ed.plan['luces'].append([int(self.ms_de(e.position().x())), LUZ.valor(58)]); self.ed.ordenar(); self.update()
        elif k in ('g', 'b', 'd'): self.ed.toggle_nota(k, self.snap(self.ms_de(e.position().x())), e.position().y()); self.update()

    def contextMenuEvent(self, e):
        ed = self.ed; b = self.bloque_en(QtCore.QPointF(e.pos())); fila = self.fila_en(e.pos().y()); t = self.snap(self.ms_de(e.pos().x())); m = QtWidgets.QMenu(self)
        if b:
            obj = self.lista_de(b[0])[b[1]]
            if not self.en_sel(b[0], obj): self.fijar([(b[0], obj)])
        n = len(self.multi); filas = {k for k, o in self.multi}
        if b and n == 1:
            clave, i = b[0], b[1]
            if clave == 'cp':
                nc = len(rb3_pak.camaras_de_cp(ed.plan['cam_propias'][i]))
                for j in range(nc): m.addAction('Editar cámara propia…' if nc == 1 else 'Editar la cámara %d…' % (j + 1), lambda j=j: ed.camara_propia(i, j))
                m.addAction('Que lo filme su cámara' if nc == 1 else 'Que lo filmen sus cámaras', lambda: ed.filmar_clip(i))
            elif clave == 'cam':
                hay = ed.tomas_en(ed.plan['cortes'][i][0])
                if hay:
                    sub = m.addMenu('Usar una cámara del momento')
                    for nn, nom in hay: sub.addAction('%s: %s' % (ed.MOM_CAM_TXT.get(nn, nn), nom), lambda nn=nn: ed.set_cam_sel(nn))
                m.addAction('Dividir en el cabezal', lambda: ed.dividir(i))
            elif clave == 'mom':
                mm = ed.plan['momentos'][i]
                if rb3_pak.momento_tapado(mm, ed.plan): m.addAction('Que lo filmen sus cámaras', lambda: ed.filmar_momento(mm))
            elif clave == 'esc': ed.menu_escena(m, ed.plan['escenas'][i])
            elif clave == 'lw':
                m.addAction('Duración x2', lambda: ed.dur_luz(i, 2.0)); m.addAction('Duración /2', lambda: ed.dur_luz(i, 0.5))
            else:
                m.addAction('Otro loop (aleatorio)', lambda: ed.otro_loop(i, 0)); m.addAction('Loop siguiente', lambda: ed.otro_loop(i, 1)); m.addAction('Loop anterior', lambda: ed.otro_loop(i, -1))
            if clave in ('cp', 'mom', 'lg', 'lb', 'lv') and ed.deja_elegir_inicio(clave, ed.linea.lista_de(clave)[i]): m.addAction('Elegir el cuadro inicial…', lambda: ed.elegir_inicio(clave, i))
        elif b and n > 1:
            a = m.addAction('%d elementos seleccionados' % n); a.setEnabled(False)
        if b and filas == {'cam'}:
            sub = m.addMenu('Cambiar cámara a')
            for nn in CAM_NOMBRES: sub.addAction('%s (%d)' % (nombre_toma(nn), nn), lambda nn=nn: ed.set_cam_sel(nn))
        if b and filas == {'lw'}:
            sub = m.addMenu('Cambiar luz a')
            for titulo, lista in LUZ.por_grupo():
                sg = sub.addMenu(titulo)
                for nn, nom in lista: sg.addAction('%s (%d)' % (nom, nn), lambda nn=nn: ed.set_luz_sel(nn))
        if b:
            m.addSeparator()
            m.addAction('Copiar\tCtrl+C', ed.copiar); m.addAction('Cortar\tCtrl+X', ed.cortar); m.addAction('Duplicar a continuación\tCtrl+D', ed.duplicar); m.addAction('Borrar\tSupr', ed.borrar_sel)
        m.addSeparator()
        a = m.addAction('Pegar aquí\tCtrl+V', lambda: ed.pegar(t)); a.setEnabled(bool(getattr(ed, 'portapapeles', None)))
        if fila in ('cam', 'lg', 'lb', 'lv', 'lw', 'mom', 'esc', 'efx'): m.addAction('Seleccionar toda esta fila', lambda: ed.seleccionar_fila(fila))
        m.addAction('Seleccionar todo\tCtrl+A', lambda: ed.seleccionar_fila(None))
        if n: m.addAction('Quitar la selección\tEsc', lambda: self.fijar([]))
        if not b and fila == 'cam':
            toma = next((q for q in reversed(ed.cams_de_momentos()) if q[0] <= t < q[0] + q[1]), None)
            if toma:                                                            # toma de un momento de banda: se corta lo que no queres ver
                a0, l0 = toma[0], toma[1]; mm = ed.plan['momentos'][toma[3]] if toma[3] >= 0 else None; a1, l1 = (mm[0], rb3_pak.tramo_momento(mm)) if mm else ed.plan['cam_propias'][-1 - toma[3]][:2]
                m.addSeparator(); s_ = m.addMenu('Toma del momento (%d de %d)' % (toma[4] + 1, toma[5]))
                s_.addAction('Ocultar esta toma', lambda: ed.recortar_momento(a0, a0 + l0))
                s_.addAction('Ocultar desde acá hasta el final de la toma', lambda: ed.recortar_momento(t, a0 + l0))
                s_.addAction('Ocultar desde el inicio de la toma hasta acá', lambda: ed.recortar_momento(a0, t))
                s_.addAction('Mostrar de nuevo todas las tomas de este momento', lambda: ed.recortar_momento(a1, a1 + l1, quitar=True))
            elif any(a <= t < b_ for a, b_ in ed.plan.get('mom_recortes', [])):
                m.addSeparator(); m.addAction('Mostrar de nuevo la toma del momento cortada acá', lambda: ed.recortar_momento(t, t + 1, quitar=True))
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        ctrl = bool(e.modifiers() & QtCore.Qt.ControlModifier); k = e.key(); ed = self.ed
        if k in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace) and self.multi: ed.borrar_sel()
        elif k == QtCore.Qt.Key_Escape: self.fijar([])
        elif ctrl and k == QtCore.Qt.Key_Z: ed.deshacer()
        elif ctrl and k == QtCore.Qt.Key_C: ed.copiar()
        elif ctrl and k == QtCore.Qt.Key_X: ed.cortar()
        elif ctrl and k == QtCore.Qt.Key_V: ed.pegar()
        elif ctrl and k == QtCore.Qt.Key_D: ed.duplicar()
        elif ctrl and k == QtCore.Qt.Key_A: ed.seleccionar_fila(None)
        else: super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(UI.Navegador.MIME): e.acceptProposedAction()
    def dragMoveEvent(self, e): e.acceptProposedAction()
    def dropEvent(self, e):
        d = bytes(e.mimeData().data(UI.Navegador.MIME)).decode().split(':'); t = self.snap(self.ms_de(e.position().x())); self.ed.agregar(d, t, self.fila_en(e.position().y())); e.acceptProposedAction()

    def wheelEvent(self, e):
        if e.modifiers() & QtCore.Qt.ShiftModifier: e.ignore(); return
        if e.modifiers() & QtCore.Qt.ControlModifier:
            ms = self.ms_de(e.position().x()); self.pps = max(PPS_MIN, min(PPS_MAX, self.pps * (1.25 if e.angleDelta().y() > 0 else 1 / 1.25)))
            self.x0 = max(0, ms / 1000.0 * self.pps - (e.position().x() - self.cab))          # el punto bajo el mouse queda quieto
            self.ed.zoom_desde_linea(self.pps)
        else: self.x0 = max(0, self.x0 - e.angleDelta().y() * 0.6)
        self.ed.barra.setValue(int(self.x0)); self.update()


def completar_cara(info, plan):
    """Cara con los visemas completos de Rock Band (boca, ojos, cejas, expresiones), tambien en proyectos guardados antes. No toca widgets."""
    try:
        if plan.get('face_ver') != 21:
            import rb3_pak as _RP
            F = _RP.preparar_cara(info)
            r = F.generar(__import__('datos_juego').archivo('face_template.ska'), F.NOTAS or [], [])
            if r: plan['face'] = r; plan['face_ver'] = 21
    except Exception: pass
    try:                                                                 # coros (HARM2/HARM3), tambien en proyectos de antes
        if 'coros' not in plan and info.get('mid') and pathlib.Path(info['mid']).is_file():
            import rb3, rb3_chart, rb3_pak as _RP
            div, pistas = rb3.midi(info['mid']); secs, qs, est = rb3_chart.convertir(div, pistas)
            plan.setdefault('est', {})['coros'] = est.get('coros', {}); plan['coros'] = _RP.plan_coros(est)
    except Exception: plan.setdefault('coros', {})


# momentos cuya animacion deja el instrumento lejos del cuerpo: con la mano del traste el brazo no llega al mastil (medido, igual en el juego)
MANO_NO_LLEGA = {46: 'g', 60: 'b', 71: 'b', 96: 'g', 117: 'b', 157: 'b'}
AVISO_MANO = {'g': 'la mano izquierda del guitarrista no llega al mástil', 'b': 'la mano izquierda del bajista no llega al mástil'}


RETRASO_JUEGO = 0          # ms de retraso de la imagen al reproducir (el video 23-11 02:24 media 635 ms, pero era de la grabacion: en el juego no cambiaba)


def _archivo_retraso():
    return carpeta_propia.DATOS / 'retraso_juego.txt'


def retraso_guardado():
    try:
        v = int(_archivo_retraso().read_text().strip())
        return RETRASO_JUEGO if v == 635 else max(0, min(2000, v))          # el 635 de la version anterior vuelve a 0
    except Exception: return RETRASO_JUEGO


def guardar_retraso(v):
    try: _archivo_retraso().parent.mkdir(parents=True, exist_ok=True); _archivo_retraso().write_text(str(int(v)))
    except Exception: pass


def segundos(ms):
    return ('%.1f s' % (ms / 1000.0)).replace('.', ',')


def _sin_tocar():
    """Segundos desde la ultima vez que se toco el mouse o el teclado."""
    if sys.platform != 'win32': return 0.0
    import ctypes
    d = (ctypes.c_uint * 2)(8, 0)
    return ((ctypes.windll.kernel32.GetTickCount() - d[1]) & 0xffffffff) / 1000.0 if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(d)) else 0.0


def _registrar_error_exportar(ed):
    """Guarda la pila del error y el plan de la cancion para poder reproducir una exportacion que fallo."""
    import traceback, json
    try:
        d = carpeta_propia.DATOS / 'errores'; d.mkdir(parents=True, exist_ok=True)
        f = d / ('exportar_%s.txt' % time.strftime('%Y%m%d_%H%M%S'))
        plan = {k: v for k, v in ed.plan.items() if not k.startswith('_')}
        f.write_text(traceback.format_exc() + '\n\nPLAN\n' + json.dumps(plan, default=repr, ensure_ascii=False), encoding='utf-8')
        return str(f)
    except Exception: return ''


class Editor(QtWidgets.QDialog):
    """Editor de una cancion de RB3 ya leida: la linea de tiempo trabaja sobre el 'plan' de rb3_pak y exporta el custom."""
    def __init__(self, padre, info, plantilla, sid, plan=None):
        super().__init__(padre); self.setWindowTitle('Editor de canción — %s' % info['nombre']); self.resize(1500, 820)
        self._padre = padre
        self.info = info; self.plantilla = plantilla; self.sid = sid; self.hist = []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: self.plan = plan if plan is not None else rb3_pak.plan_inicial(info, plantilla, sid, cara=False)
        finally: QtWidgets.QApplication.restoreOverrideCursor()
        self.plan.setdefault('momentos', []); self.cargar_datos(); self.pool = rb3_pak.pool_loops(); self.rnd = random.Random(7)
        self._rec_ult = None; self._rec_tm = QtCore.QTimer(self); self._rec_tm.timeout.connect(self._autoguardar); self._rec_tm.start(15000); QtCore.QTimer.singleShot(2500, self._recuperar)
        self.sucio_inicial = bool(info.get('notas_reparadas'))        # custom viejo con el chart reparado al abrir: hay que exportarlo para que el arreglo llegue al juego
        self.setStyleSheet(UI.ESTILO); self.ROL_G, self.ROL_B, self.ROL_V = ROLES[0][1], ROLES[1][1], ROLES[2][1]; self.picos = None; self.prev = None; self.prev_cam = None; self.prev_mom = None; self.prev_lib = None; self.prev_luz = None; self.prev_esc = None; self.prev_t = 0.0; self.foco = None; self.ver_modelo = True; self.sucio = False; self.sucio = self.sucio_inicial
        import core; self.lib = core.Library(getattr(padre, 'aj', {}).get('root'))
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(8)
        # barra superior
        top = QtWidgets.QHBoxLayout(); self.lbl = QtWidgets.QLabel(''); self.lbl.setStyleSheet('color:#e8892b')
        def boton(txt, f, nombre=None, check=False):
            b = QtWidgets.QPushButton(txt); b.clicked.connect(f)
            if nombre: b.setObjectName(nombre)
            if check: b.setCheckable(True); b.setAutoExclusive(True)
            top.addWidget(b); return b
        t = QtWidgets.QLabel('<b>%s</b>' % info['nombre']); top.addWidget(t); top.addSpacing(16)
        boton('▶ Reproducir', self.alternar, 'play'); boton('■ Detener', self.detener); top.addSpacing(12)
        top.addStretch(1)
        if hasattr(padre, 'elegir_cancion'): boton('📂  Abrir…', padre.elegir_cancion); boton('📁  Carpeta…', padre.elegir_carpeta)
        boton('📁  Guardar proyecto', self.guardar_proyecto); boton('📂  Abrir proyecto', self.abrir_proyecto); boton('↶  Deshacer', self.deshacer)
        b = boton('🎬  Auto clips', self.auto_clips); b.setToolTip('La IA arma cámaras, clips, momentos y animaciones según el género, el tempo, las secciones y lo que toca cada músico. Cada vez sale distinto.')
        b = boton('💾  Exportar', lambda: self.exportar(), 'export'); b.setToolTip('Te pregunta en qué carpeta guardar la canción. Si elegís la del juego (la que tiene GHWoRRecomp.exe), va como contenido descargable.')
        v.addLayout(top)
        # navegador | escena | panel derecho
        self.pool = rb3_pak.pool_loops()
        sup = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        izq = QtWidgets.QWidget(); izq.setObjectName('panel'); li = QtWidgets.QVBoxLayout(izq); li.setContentsMargins(10, 10, 10, 10)
        tt = QtWidgets.QLabel('Biblioteca'); tt.setObjectName('titulo'); li.addWidget(tt)
        busca = QtWidgets.QLineEdit(); busca.setPlaceholderText('Buscar: "bh cantante dance", "ghm bajista"…'); busca.setClearButtonEnabled(True); li.addWidget(busca)
        self.nav = UI.Navegador(); self.plan['root'] = getattr(padre, 'aj', {}).get('root')
        self.llenar_biblioteca()
        self._busca_tm = QtCore.QTimer(self); self._busca_tm.setSingleShot(True); self._busca_tm.timeout.connect(lambda: self.nav.filtrar(busca.text()))
        busca.textChanged.connect(lambda _=None: self._busca_tm.start(250))
        self.nav.currentItemChanged.connect(self.previsualizar); self.nav.itemClicked.connect(self.previsualizar)
        self.nav.itemDoubleClicked.connect(lambda it, c: self.agregar_item(it)); li.addWidget(self.nav, 1)
        self.que_hace = QtWidgets.QLabel('Hacé clic en cualquier elemento para ver qué hace.'); self.que_hace.setWordWrap(True); self.que_hace.setMinimumHeight(74)
        self.que_hace.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft); self.que_hace.setStyleSheet('color:#d7dae6'); li.addWidget(self.que_hace)
        hint = QtWidgets.QLabel('<span style="color:#8d93a5">Un clic lo muestra · doble clic lo pone en el cabezal · también se arrastra.</span>'); hint.setWordWrap(True); li.addWidget(hint)
        sup.addWidget(izq)
        self.escena = UI.Escena(self); cen = QtWidgets.QWidget(); cen.setObjectName('panel'); lc = QtWidgets.QVBoxLayout(cen); lc.setContentsMargins(10, 10, 10, 10)
        t2 = QtWidgets.QLabel('Vista previa de escena'); t2.setObjectName('titulo'); fila_v = QtWidgets.QHBoxLayout(); fila_v.addWidget(t2); fila_v.addStretch(1)
        if self.plan.get('oficial'):
            for txt, fn in (('Audio para escuchar…', self.elegir_audio), ('Volver a la original', self.volver_original)):
                b_ = QtWidgets.QPushButton(txt); b_.clicked.connect(fn); fila_v.addWidget(b_)
        self.cvista = QtWidgets.QComboBox(); self.cvista.addItems(['3D · simulación de cámara', '3D · libre (orbitar)']); self.cesc = QtWidgets.QComboBox()
        import camara_real as CR_; self.zonas = CR_.zonas()
        for k, n in self.zonas: self.cesc.addItem(n, k)
        self.ctex = QtWidgets.QCheckBox('Texturas'); self.ctex.setChecked(True); self.ctex.toggled.connect(self.cambiar_texturas)
        self.cluz = QtWidgets.QCheckBox('Luces y niebla'); self.cluz.setChecked(True); self.cluz.toggled.connect(self.cambiar_luces)
        fila_v.addWidget(self.cluz); fila_v.addWidget(self.ctex); fila_v.addWidget(QtWidgets.QLabel('Vista:')); fila_v.addWidget(self.cvista); fila_v.addWidget(QtWidgets.QLabel('Escenario:')); fila_v.addWidget(self.cesc); lc.addLayout(fila_v)
        fila_m = QtWidgets.QHBoxLayout(); self.cmod_pers = {}
        try:
            import personajes, core as core_m
            personajes.MODS = juego.mods()
            import escenario as ES_m
            ES_m.fijar_raiz(getattr(padre, 'aj', {}).get('root') or juego.raiz())
            self.pers_ok = personajes.disponibles()
            fallas = personajes.errores_lectura()
        except Exception as ex: self.pers_ok = []; fallas = [repr(ex)]; personajes._log('ERROR ' + repr(ex))
        for letra, nombre in (('g', 'Guitarrista'), ('b', 'Bajista'), ('v', 'Cantante'), ('d', 'Baterista')):
            c = QtWidgets.QComboBox(); c.setMinimumWidth(110); c.setToolTip('Elegí el mismo personaje (o uno del mismo sexo) que usás en el juego: los loops de hombre y de mujer son distintos.')
            for k, n in self.pers_ok: c.addItem(n, k)
            c.setCurrentIndex(max(0, c.findData(personajes.por_defecto(letra)))); c.currentIndexChanged.connect(lambda _=0, l=letra: self.cambiar_modelo(l))
            fila_m.addWidget(QtWidgets.QLabel(nombre + ':')); fila_m.addWidget(c); self.cmod_pers[letra] = c; c.setVisible(bool(self.pers_ok))
        if not self.pers_ok:
            av = QtWidgets.QLabel('No se pudieron leer los personajes del juego:' + chr(10) + (fallas[0] if fallas else str(juego.raiz())) + chr(10) + str(personajes.ruta_log())); av.setWordWrap(True); av.setStyleSheet('color:#ff8a80'); lc.addWidget(av)
        fila_m.addStretch(1); lc.addLayout(fila_m); self.cmod_pers_fila = fila_m
        self.pila = QtWidgets.QStackedWidget(); self.sin_3d = QtWidgets.QLabel('Abriendo la vista 3D…'); self.sin_3d.setAlignment(QtCore.Qt.AlignCenter); self.sin_3d.setWordWrap(True); self.sin_3d.setMinimumSize(380, 250); self.pila.addWidget(self.sin_3d); self.vista3d = None
        from taller_animacion import importar_blender
        self.b_blender = QtWidgets.QPushButton('Importar de Blender')
        self.b_blender.clicked.connect(lambda: importar_blender(self))
        self.b_blender.setToolTip('Abre un archivo .blend o una animación enviada desde Blender.')
        fila_v.addWidget(self.b_blender)
        lc.addWidget(self.pila, 1); sup.addWidget(cen)
        self.cvista.currentIndexChanged.connect(self.cambiar_vista); self.cesc.currentIndexChanged.connect(self.cambiar_escenario)
        pref = getattr(padre, 'aj', {}).get('escenario', 'z_epicstage'); i_ = self.cesc.findData(pref); self.cesc.setCurrentIndex(max(0, i_)); self.cesc.setEnabled(bool(self.zonas))
        if not self.zonas: self.cvista.setEnabled(False)
        self.cambiar_escenario(self.cesc.currentIndex(), arrancar=True)
        if self.zonas: QtCore.QTimer.singleShot(0, lambda: self.cambiar_vista(self.cvista.currentIndex()))      # arranca directo en la vista 3D del juego
        der = QtWidgets.QWidget(); ld = QtWidgets.QVBoxLayout(der); ld.setContentsMargins(0, 0, 0, 0)
        import panel_video; self.pvideo = panel_video.PanelVideo(self); ld.addWidget(self.pvideo, 1); sup.addWidget(der)
        sup.setSizes([430, 640, 300]); sup.setChildrenCollapsible(False)
        # transporte + linea de tiempo
        abajo = QtWidgets.QWidget(); lb = QtWidgets.QVBoxLayout(abajo); lb.setContentsMargins(0, 0, 0, 0)
        tr = QtWidgets.QHBoxLayout()
        for txt, f in (('⏮', lambda: self.ir(0)), ('▶', self.alternar), ('■', self.detener), ('⏭', lambda: self.ir(self.dur))):
            b = QtWidgets.QPushButton(txt); b.setFixedWidth(46); b.clicked.connect(f); tr.addWidget(b)
        self.reloj = QtWidgets.QLabel(); self.reloj.setStyleSheet('font-size:20px; font-weight:bold; color:#ffffff'); tr.addSpacing(14); tr.addWidget(self.reloj)
        tr.addSpacing(16); tr.addWidget(QtWidgets.QLabel('Velocidad')); self.vel = QtWidgets.QComboBox()
        for t_vel, r_vel in (('100 %', 1.0), ('75 %', 0.75), ('50 %', 0.5), ('35 %', 0.35), ('25 %', 0.25)): self.vel.addItem(t_vel, r_vel)
        self.vel.currentIndexChanged.connect(lambda _=0: self.velocidad(self.vel.currentData())); tr.addWidget(self.vel)
        tr.addSpacing(12); tr.addWidget(QtWidgets.QLabel('Retraso del juego'))
        self.sret = QtWidgets.QSpinBox(); self.sret.setRange(0, 2000); self.sret.setSingleStep(5); self.sret.setSuffix(' ms'); self.sret.setValue(retraso_guardado())
        self.sret.setToolTip('Si en tu juego la imagen llega más tarde que la música, poné cuántos ms: al reproducir, el Studio la atrasa igual. Normalmente 0.')
        self.sret.valueChanged.connect(self.cambiar_retraso); tr.addWidget(self.sret)
        bpm = info.get('bpm') or 120; tr.addSpacing(20); tr.addWidget(QtWidgets.QLabel('Tempo: <b>%g BPM</b> &nbsp; Compás: <b>4/4</b>' % bpm))
        tr.addStretch(1); self.cmod = QtWidgets.QCheckBox('Modelo de Judy'); self.cmod.setChecked(True); self.cmod.toggled.connect(lambda v: setattr(self, 'ver_modelo', v)); tr.addWidget(self.cmod); tr.addSpacing(10)
        self.cguit = QtWidgets.QCheckBox('Cantante con guitarra'); self.cguit.setToolTip('Marcala solo si las animaciones del cantante llevan guitarra: se muestra en esta canción y queda oculta en las demás (mod "Cantante con guitarra")')
        try:
            import cantante_guitarra as CG; self.cguit.setChecked(self.sid in CG.lista())
        except Exception: pass
        self.cguit.toggled.connect(self.cantante_guitarra); tr.addWidget(self.cguit); tr.addSpacing(10)
        self.cforz = QtWidgets.QCheckBox('Fijar cámaras cercanas'); self.cforz.setChecked(self.plan.get('forzar_camaras', False))
        self.cforz.setToolTip('Al exportar, los cortes de cámara cercanos (Guitarist_CloseUp, Singer_CloseUp...) van como cámara fija con la toma EXACTA que ves en el Studio, en vez de dejar que el juego elija otra entre varias.' + chr(10) + 'Las tomas lejanas, del escenario, del público o del bajista no se pueden fijar: las sigue eligiendo el juego.' + chr(10) + 'Normalmente va apagado: con el mod Camaras del Studio el juego ya elige la misma toma, y una camara fija no sigue al musico.')
        self.cforz.toggled.connect(lambda v: self.plan.__setitem__('forzar_camaras', bool(v))); tr.addWidget(self.cforz); tr.addSpacing(10)
        self.iman = QtWidgets.QCheckBox('Imán a los beats'); self.iman.setChecked(False); tr.addWidget(self.iman); tr.addSpacing(10); tr.addWidget(self.lbl)
        tr.addWidget(QtWidgets.QLabel('Zoom')); self.zs = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.zs.setRange(0, 1000); self.zs.setValue(barra_de_zoom(14.0)); self.zs.setFixedWidth(220); self.zs.setToolTip('Zoom: de toda la canción a milisegundos (también Ctrl + rueda sobre la línea)'); self.zs.valueChanged.connect(lambda x: self.zoom_a(zoom_de_barra(x))); tr.addWidget(self.zs)
        lb.addLayout(tr)
        self.linea = Linea(self); self.linea.seleccion.connect(self.mostrar_sel)
        sc = QtWidgets.QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); sc.setWidget(self.linea); lb.addWidget(sc, 1)
        self.barra = QtWidgets.QScrollBar(QtCore.Qt.Horizontal); self.barra.setRange(0, int(self.dur / 1000.0 * self.linea.pps)); self.barra.valueChanged.connect(self.desplazar); lb.addWidget(self.barra)
        self.info_sel = QtWidgets.QLabel(''); lb.addWidget(self.info_sel)
        cuerpo = QtWidgets.QSplitter(QtCore.Qt.Vertical); cuerpo.addWidget(sup); cuerpo.addWidget(abajo); cuerpo.setSizes([380, 440]); cuerpo.setChildrenCollapsible(False); v.addWidget(cuerpo, 1)
        self.audio_init()
        self.timer = QtCore.QTimer(self); self.timer.setTimerType(QtCore.Qt.PreciseTimer); self.timer.timeout.connect(self.refrescar); self.timer.start(16); self._tocado = self._dibujado = time.perf_counter(); self._pasos = None
        import animaciones_estudio, threading
        threading.Thread(target=animaciones_estudio.preparar, daemon=True, name='gestos').start(); self.refrescar()

    def musico_de(self, clave, obj):
        """De quien es un momento o un clip de camara: 'g', 'b' o 'v' (el cantante o la banda)."""
        if clave == 'mom':
            m = self.momento(obj[2]); r = list(m['roles']) if m else []
            return r[0] if len(r) == 1 and r[0] in 'gb' else 'v'
        try: cl = rb3_pak.toma_de(self.plan, obj)[0]
        except Exception: cl = None
        return cl['letra'] if cl else 'v'

    def cortes_de(self, items):
        """Los cortes que eligen una camara de esos momentos o clips (y que no estan ya entre ellos)."""
        mios = [o for k, o in items if k in ('mom', 'cp')]
        if not mios: return []
        tomas = rb3_pak.tomas_de_clips(self.plan); out = []
        for c in self.plan['cortes']:
            if c[2] not in self.MOM_CAM_TXT or any(o is c for k, o in items): continue
            q, x = rb3_pak.duenio_toma(self.plan, c[0], c[2], tomas); x = self.plan['cam_propias'][x] if q == 'cp' else x
            if any(o is x for o in mios): out.append(c)
        return out

    def tomas_en(self, t):
        """[(nota, nombre)] de las camaras de momentos y clips que se pueden elegir en t."""
        out = {}
        for mm in self.plan.get('momentos', []):
            m = self.momento(mm[2])
            if m and mm[0] <= t < mm[0] + rb3_pak.tramo_momento(mm): out.update({n: (mm[0], m['nombre']) for n in rb3_pak.notas_de_clase(m['clase']) if n not in out or out[n][0] <= mm[0]})
        for a, l, n, i in rb3_pak.tomas_de_clips(self.plan):
            if a <= t < a + l and (n not in out or out[n][0] <= a): out[n] = (a, self.plan['cam_propias'][i][2])
        return [(n, x[1]) for n, x in sorted(out.items())]

    def filmar_clip(self, i):
        """Pone en la fila de camaras el corte que elige la camara de ese clip, y corre los que tenia encima."""
        suyas = [x for x in rb3_pak.reparto_de_clips(rb3_pak.tomas_de_clips(self.plan)) if x[3] == i]; e = (suyas[0][0], sum(x[1] for x in suyas)) if suyas else None
        if e is None: self.info_sel.setText('Ese clip no tiene una cámara que se pueda usar acá.'); return
        self.push(); a, b = e[0], e[0] + e[1]; out = []
        for c in self.plan['cortes']:
            t0, t1 = c[0], c[0] + c[1]
            if t1 <= a or t0 >= b: out.append(c); continue
            if a - t0 > rb3_pak.HUECO_MINIMO: out.append([t0, a - t0] + list(c[2:]))
            if t1 - b >= 300: out.append([b, t1 - b] + list(c[2:]))
        self.plan['cortes'][:] = out + [list(x[:3]) for x in suyas]; self.ordenar(); self.linea.update(); self.sin_previa()

    # ---- arrancar un clip por la mitad de su animacion
    CUADROS_S = 60          # asi cuenta los cuadros el juego
    def inicio_de(self, clave, obj):
        """Milisegundos de la animacion que se saltea al empezar."""
        if clave == 'cp': return rb3_pak.desde_de(obj)
        if clave == 'mom': return rb3_pak.desde_mom(obj)
        return (rb3_pak.pedazo(obj) or (0, 0))[0] if clave in ('lg', 'lb', 'lv') else 0

    def dura_clip(self, cp):
        """Lo que dura entera la animacion de un clip de camara."""
        try: cl = rb3_pak.toma_de(self.plan, cp)[0]
        except Exception: cl = None
        return cl['frames'] * 1000 // 60 if cl else self.inicio_de('cp', cp) + int(cp[1])

    def dura_entera(self, clave, obj):
        if clave == 'cp': return self.dura_clip(obj)
        if clave == 'mom': m = self.momento(obj[2]); return int((m['fin'] - m['ini']) * 1000 / 60.0) if m else int(obj[1])
        return self.dura_animacion(obj)

    def inicio_minimo(self, cp):
        """Una camara ajustada a mano que vino de una cancion exportada ya no trae lo de antes de su inicio."""
        return max([int((x[4] if len(x) > 4 and isinstance(x[4], dict) else {}).get('cam_desde') or 0) for x in rb3_pak.camaras_de_cp(cp)] + [0])

    def deja_elegir_inicio(self, clave, obj):
        m = self.momento(obj[2]) if clave == 'mom' else None
        return self.dura_entera(clave, obj) > 400 and not (m and m.get('evento'))

    def fijar_inicio(self, clave, obj, ms):
        """El bloque queda donde estaba y arranca `ms` adentro de su animacion; si lo que queda es mas corto que el bloque, el bloque se acorta."""
        total = self.dura_entera(clave, obj); ms = int(max(self.inicio_minimo(obj) if clave == 'cp' else 0, min(total - 300, ms)))
        if clave == 'cp':
            while len(obj) < 5: obj.append({})
            obj[4] = dict(obj[4] or {}, desde=ms); obj[1] = min(int(obj[1]), total - ms)
        elif clave == 'mom':
            previo = rb3_pak.desde_mom(obj); entero = obj[1] >= total - previo - 20; del obj[3:]          # el que llegaba hasta el final sigue llegando
            obj[1] = total - ms if entero else min(int(obj[1]), total - ms)
            if ms: obj.append(ms)
        else:
            pz = rb3_pak.pedazo(obj); largo = pz[1] if pz else total
            while len(obj) < 6: obj.append(0)
            obj[4] = int(min(largo if not pz or pz[0] + largo < total - 20 else total, total - ms)); obj[5] = ms

    def elegir_inicio(self, clave, i):
        """Cuadro de la animacion en el que arranca el bloque; la vista lo muestra mientras se elige."""
        obj = self.linea.lista_de(clave)[i]; total = self.dura_entera(clave, obj); por = self.CUADROS_S; antes = copy.deepcopy(obj); volver = self.linea.play
        self.push(); self.sin_previa()
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle('Cuadro inicial'); dlg.setMinimumWidth(420); v = QtWidgets.QVBoxLayout(dlg)
        t = QtWidgets.QLabel('En qué cuadro de la animación arranca este bloque. La vista muestra ese cuadro.'); t.setWordWrap(True); v.addWidget(t)
        minimo = (self.inicio_minimo(obj) if clave == 'cp' else 0) * por // 1000; maximo = max(minimo, (total - 300) * por // 1000)
        h = QtWidgets.QHBoxLayout(); v.addLayout(h); b = QtWidgets.QSlider(QtCore.Qt.Horizontal); s = QtWidgets.QSpinBox(); eti = QtWidgets.QLabel(); eti.setMinimumWidth(110)
        for w in (b, s): w.setRange(minimo, maximo)
        h.addWidget(b, 1); h.addWidget(s); h.addWidget(eti)
        def cambio(n):
            for w in (b, s): w.blockSignals(True); w.setValue(n); w.blockSignals(False)
            obj[:] = copy.deepcopy(antes); self.fijar_inicio(clave, obj, int(round(n * 1000.0 / por))); eti.setText('%s / %s' % (segundos(n * 1000.0 / por), segundos(total)))
            self.linea.play = int(obj[0]) + 1; self.linea.mover_cabezal(); self.linea.update(); self.cabezal(); self.refrescar()
        b.valueChanged.connect(cambio); s.valueChanged.connect(cambio); cambio(max(minimo, int(round(self.inicio_de(clave, obj) * por / 1000.0))))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if dlg.exec() != QtWidgets.QDialog.Accepted: obj[:] = antes; self.hist.pop(); self.linea.play = volver
        self.ordenar(); self.linea.update(); self.cabezal(); self.refrescar()

    def llenar_biblioteca(self):
        """Por categoria: los loops (se repiten hasta el siguiente) van aparte de los momentos (se hacen una vez), y estos, separados en los de un musico
        y los de banda. Dentro de cada una, por juego y por musico. Las camaras salen del catalogo probado (mk_catalogo.py)."""
        nav = self.nav; nav.vaciar(); poner = nav.poner; J = UI.juego_corto; M = UI.MUSICO; wor = J('Warriors of Rock'); idx = self.lib.idx
        for n, nom in CAM_NOMBRES.items():
            if 'no usada' in nom or n in rb3_pak.CAMARAS_DE_RELLENO: continue
            quien = next((v for v, _ in M.values() if nom.startswith(v)), 'Escenario, público y efectos')
            poner('cam', (wor, quien), '%s (%d)' % (nombre_toma(n), n), 'cam:%d' % n, nom + chr(10) + 'Corte de cámara de la sala. No cambia lo que hacen los músicos. La toma depende de la sala y del segundo donde la pongas: se ve la que saldría en el cabezal.')
        for i in range(9):
            n = rb3_pak.nota_de_ranura(i)
            poner('cam', ('Cámaras de momentos y clips', M['vgb'[i // 3]][0] if i > 2 else 'Cantante o banda'), 'Moment%02d (%d)' % (i + 1, n), 'cam:%d' % n,
                  'La cámara %d del momento o clip que esté corriendo ahí. Poné primero el momento y después elegí con qué cámara se ve.' % (i % 3 + 1))
        try:
            cat = pickle.load(open(pathlib.Path(__file__).resolve().parent / 'data' / 'catalogo_camaras.pkl', 'rb'))['camaras']
        except Exception as ex:
            cat = []
            poner('solo', (), 'No se pudo leer el catálogo de cámaras', '', repr(ex))
        cat = [c for c in cat if c['k'] in idx and (not c['anim'] or c['anim'] in idx)]          # las de un juego que esta copia no tiene, no
        juntas = {}
        for c in cat:
            if c['anim']: juntas.setdefault((c['anim'], c['letra']), {}).setdefault(c['k'], c)
        for c in cat:
            quien = M[c['letra']][0]; nom = c['nombre'] or '%08x' % c['k']
            if c['anim'] and len(juntas[c['anim'], c['letra']]) > 1:          # las camaras de una misma animacion (c01, c02...) van en un solo momento
                l = sorted(juntas[c['anim'], c['letra']].values(), key=lambda x: (x['nombre'] or '').lower())[:3]; a = rb3_pak.RANURA_DE[c['letra']]
                if c is not l[0]: continue
                poner('solo', (quien, J(c['juego']), 'Con cámara animada'), '%s  ·  %.1f s  ·  %d cámaras' % (UI.nombre_anim(c['anim']), c['seg'], len(l)), 'camlib:%s' % ','.join(str(x['k']) for x in l),
                      ('MOMENTO de %s con sus %d cámaras: ' % (quien.lower(), len(l))) + ', '.join('%s = Moment%02d' % (x['nombre'] or 'cámara %d' % (j + 1), a + j + 1) for j, x in enumerate(l)) + '. Se ven en ese orden; en la fila de cámaras elegís cuál y cuándo.')
                continue
            if c['anim']:
                txt = 'CÁMARA + ANIMACIÓN: durante %.1f s el %s deja su animación y hace «%s», filmado por esta cámara.' % (c['seg'], quien.lower(), UI.nombre_anim(c['anim']))
                if c['letra'] == 'v': txt = txt.replace('el cantante deja su animación', 'quien canta deja su animación')
                poner('solo', (quien, J(c['juego']), 'Con cámara animada'), '%s  ·  %.1f s' % (nom, c['seg']), 'camlib:%d' % c['k'], txt)
            else:
                poner('solo', (quien, J(c['juego']), 'Solo la cámara'), '%s  ·  %.1f s' % (nom, c['seg']), 'camlib:%d' % c['k'],
                      'Cámara de otro clip, sin animación propia: sigue a %s y reinicia desde el principio la animación que tenga en ese momento.' % quien.lower())
        nombres_rol = {self.ROL_G: UI.GUIT_Y_BAJO, self.ROL_V: M['v'][0]}          # los de cuerdas, juntos: sirven para los dos
        wt = rb3_pak.pool_wt(); elige = chr(10) + UI.ELIGE_FILA
        for rol, quien in nombres_rol.items():
            vistas = set(); de = [(rol, x) for x in self.pool[rol]] + ([(self.ROL_B, x) for x in self.pool[self.ROL_B]] if rol == self.ROL_G else [])
            for rol_, (a, b, n) in de:
                if (a, b) in vistas or UI.nombre_anim(a).lower().endswith('_male_default'): continue      # pose de reposo, no es una animacion
                vistas.add((a, b)); origen = idx[a][0] if a in idx else 'Warriors of Rock'
                poner('anim', (J(origen), quien), NES.nombre_vis(a), 'loop:%d:%d:%d' % (rol_, a, b),
                      'LOOP de %s: se repite hasta el siguiente de esa fila. No cambia la cámara.' % quien.lower() + (elige if rol == self.ROL_G else ''))
            for rol_, (k, nombre, de_que, seg, tam) in [(rol, x) for x in wt.get(rol, ())] + ([(self.ROL_B, x) for x in wt.get(self.ROL_B, ())] if rol == self.ROL_G else []):
                if (k, k) in vistas or k not in idx: continue
                vistas.add((k, k))
                poner('anim', (J('World Tour'), quien) if de_que == 'loop' else (J('World Tour'), 'Animaciones de canciones', quien), '%s  ·  %.0f s' % (nombre, seg), 'loop:%d:%d:%d' % (rol_, k, k),
                      'LOOP de %s, de World Tour: se repite hasta el siguiente de esa fila y viaja adentro de la canción. No cambia la cámara.' % quien.lower() + (elige if rol == self.ROL_G else ''))
        for letra, lista in rb3_pak.pool_rb3().items():
            rol = rb3_pak.ROL_DE_LETRA[letra]; quien = UI.GUIT_Y_BAJO if letra in 'gb' else M[letra][0]
            for k, nombre, origen, seg, tam in lista:
                poner('anim', (J('Rock Band 3'), quien), '%s  ·  %.0f s' % (nombre, seg), 'loop:%d:%d:%d' % (rol, k, k),
                      'LOOP de %s, de Rock Band 3: se repite hasta el siguiente de esa fila y viaja adentro de la canción. No cambia la cámara.' % quien.lower())
        import mocap
        poner('anim', ('Animaciones personalizadas',), 'Importar un mocap (.bvh)…', 'mocap', 'Convierte una captura de movimiento (de un video o de un traje) en animación de músico. Doble clic para elegir el archivo.')
        for k, (nombre, seg) in mocap.lista().items():
            for rol, quien in nombres_rol.items():
                poner('anim', ('Animaciones personalizadas', quien), '%s  ·  %.1f s' % (nombre, seg), 'loop:%d:%d:%d' % (rol, k, k), 'Arrastra la animación a la línea de tiempo para usarla en la canción.' + (elige if rol == self.ROL_G else ''))
        for n, m in enumerate(rb3_pak.momentos()):
            if m.get('falta'): continue                                     # de un juego que el usuario no tiene
            cams = len(rb3_pak.notas_de_clase(m['clase'])); seg = (m['fin'] - m['ini']) / 60.0; q = self.quienes(m); uno = len(m['roles']) == 1; cat_m = 'solo' if uno else 'mom'
            if m.get('estudio'):
                poner(cat_m, (q, 'Animaciones del Estudio', m['estudio']) if uno else ('Animaciones del Estudio', m['estudio'], q), '%s  ·  %.0f s' % (m['nombre'], seg), 'mom:%d' % n, m['que_hace'] + (' Trae sus cámaras.' if cams else ' No cambia la cámara.') + ' Viaja adentro de la canción.'); continue
            poner(cat_m, (q, J(m['juego'])) if uno else (J(m['juego']), q), '%s  ·  %.0f s' % (m['nombre'], seg), 'mom:%d' % n,
                  ('MOMENTO de %s: hace este clip una sola vez, durante %.1f s, y después sigue con su loop. %s' if uno else 'MOMENTO: %s hacen este clip a la vez durante %.1f s. %s') % (q, seg, ('Trae %d cámara(s) propia(s), que se ven en ese orden.' % cams) if cams else 'No cambia la cámara.')
                  + ((chr(10) + 'OJO: ' + AVISO_MANO[MANO_NO_LLEGA[n]] + ' (en el juego tampoco).') if n in MANO_NO_LLEGA else ''))
        import escenas_video as EVD, app as _a
        if EVD.RAIZ is None: EVD.RAIZ = _a.cargar_ajustes().get('bh2_demo') or None
        aca = ' Se ve en GHWoR: Ultimate Edition.'
        if EVD.carpeta_demo() is None: poner('esc', (), 'Elegir la carpeta de la demo de Band Hero 2…', 'escdemo', 'Las escenas usan la esfera y el cubo de la demo de Band Hero 2. Doble clic para elegir su carpeta.')
        else:
            for tipo in ('flotar', 'flotar_largo'): poner('esc', ('Hypersphere',), '%s  ·  %.0f s' % (EVD.NOMBRES[tipo], EVD.LARGO[tipo] / 1000), 'esc:%s' % tipo, 'ESCENA: la sala desaparece y los cuatro flotan adentro de la esfera de colores. Trae sus cámaras y animaciones.' + aca)
            poner('esc', ('Cubo',), '%s  ·  %.0f s' % (EVD.NOMBRES['cubo'], EVD.LARGO['cubo'] / 1000), 'esc:cubo', 'ESCENA: cada músico en una cara del cubo de colores y la cámara lo recorre. Alrededor, el fondo que elijas con clic derecho.' + aca)
            for l, n in (('v', 'Cantante'), ('g', 'Guitarrista'), ('b', 'Bajista')): poner('esc', ('Solo',), '%s, la cámara le da la vuelta  ·  %.0f s' % (n, EVD.LARGO['solo'] / 1000), 'esc:solo:%s' % l, 'ESCENA: se ve a un solo músico, sentado, y la cámara le da una vuelta entera. Atrás, el fondo que elijas con clic derecho.' + aca)
            for n in EVD.fondos(self.plan): poner('esc', ('Fondo 360°',), n, 'esc:fondo:%s' % n, 'ESCENA: la banda toca con este fondo alrededor en lugar de la sala, con tus cámaras y animaciones. Estirala por los bordes; con clic derecho elegís quiénes se ven.' + aca)
            poner('esc', ('Fondo 360°',), 'Una imagen mía…', 'escimg', 'Doble clic: elegís una imagen y la banda toca adentro. Lo mejor es una de 360 grados (2048 × 1024, los bordes izquierdo y derecho se unen); una foto común también sirve.' + aca)
        grupos_luz = LUZ.por_grupo()
        for titulo, lista in grupos_luz:
            for nota, nom in lista:
                se_dibuja = nota in LUZ.COLOR_FORZADO or nota in (61, 82, 83) or 71 <= nota <= 84
                poner('luz', (wor, titulo), nom, 'luz:%d' % nota,
                      'LUZ: %s. %s' % (nom, 'Se ve aplicada en la escena.' if se_dibuja else 'Este efecto solo se ve en el juego: la vista del Studio no lo dibuja.'), LUZ.color(nota))
        nav.terminar()

    def sin_previa(self):
        self.prev = None; self.prev_cam = None; self.prev_mom = None; self.prev_lib = None; self.prev_luz = None; self.prev_esc = None

    def camara_de_biblioteca(self, k, t, letra_f=None):
        """El bloque que queda en la linea de tiempo al soltar esa camara en t. La vista previa usa este mismo, asi no puede mostrar otra cosa."""
        import camaras, struct
        ks = [int(x) for x in str(k).split(',')]; k = ks[0]; data = self.lib.read(k)
        if data is None: return None
        dur = int(struct.unpack_from('>f', data, 0x28)[0] * 1000); largo = min(max(dur, 300), 8000)
        p = {'dx': 0.0, 'dy': 0.0, 'dz': 0.0, 'rx': 0.0, 'ry': 0.0, 'rz': 0.0, 'fov': 1.0, 'base': k}
        if letra_f:
            p['letra'] = letra_f
            if camaras.necesita_espejo(UI.nombre_anim(k), letra_f): p['espejo'] = True
        cl = rb3_pak.clip_de_camara(self.plan, k, letra_f)
        if cl: largo = min(largo, cl['frames'] * 1000 // 60)                # mas largo que su animacion no se ve: el juego corta ahi
        for otra in ks[1:]:          # las otras camaras de la misma animacion
            d2 = self.lib.read(otra)
            if d2 is None: continue
            q = {**{x: y for x, y in p.items() if x not in ('tomas', 'espejo', 'letra')}, 'base': otra}
            if letra_f and camaras.necesita_espejo(UI.nombre_anim(otra), letra_f): q['espejo'] = True
            p.setdefault('tomas', []).append(dict(q, ska=camaras.ajustar(d2, espejo=q.get('espejo', False))))
        return [int(t), int(largo), UI.nombre_anim(cl['anim'] if cl and len(ks) > 1 else k), camaras.ajustar(data, espejo=p.get('espejo', False)), p]

    def previsualizar(self, it, _=None):
        """Un clic en la biblioteca muestra que hace: el musico se mueve, la camara encuadra, la luz se prende."""
        dato = self.nav.datos(it)
        if not dato: return
        import time
        d = dato.split(':'); self.sin_previa(); self.prev_t = time.time()
        if self.player is not None: self.player.pause()
        txt = self.nav.que_hace(it)
        try:
            if d[0] == 'cam' and int(d[1]) in self.MOM_CAM_TXT:
                de = dict(self.tomas_en(self.linea.play)).get(int(d[1])); txt = ('En el cabezal muestra: %s.' % de if de else 'En el cabezal no corre ningún momento o clip con esa cámara.') + ' ' + txt
            elif d[0] == 'cam': self.prev_cam = int(d[1])
            elif d[0] == 'mom': self.prev_mom = (int(d[1]), self.prev_t)
            elif d[0] == 'esc': self.prev_esc = (self.escena_de(d, 0), self.prev_t)
            elif d[0] == 'loop':
                self.prev = (int(d[1]), int(d[2]), self.prev_t, int(d[3]))
                dura = self.dura_animacion([0, int(d[1]), int(d[2]), int(d[3])])
                if dura: txt = 'Dura %s. %s' % (segundos(dura), txt)
            elif d[0] == 'luz': self.prev_luz = LUZ.valor(int(d[1]), 4000)
            elif d[0] == 'camlib':
                cp = self.camara_de_biblioteca(d[1], self.linea.play, d[2] if len(d) > 2 else None)
                if cp is None: txt = 'No encuentro el archivo de esa cámara (carpeta de juegos originales).'
                else:
                    self.prev_lib = (cp, self.prev_t)
                    cl, ska, _, motivo = self.escena.cuerpo_de(cp)
                    if ska is None: txt = 'ACÁ NO SIRVE: ' + ('ese músico no tiene una animación compatible en el cabezal.' if cl is None else 'se sale del escenario.')
        except Exception as ex:
            self.sin_previa(); txt = 'No se pudo mostrar: %r' % (ex,)
        self.que_hace.setText(txt); self.refrescar()

    CLAVES_REC = ('cortes', 'loops', 'luces', 'secs', 'ska_extra', 'cam_propias', 'momentos', 'escenas', 'fondos', 'efectos', 'tomas_escena', 'dibujos', 'modelos_3d', 'camaras_v')

    def _ruta_rec(self):
        import os
        d = carpeta_propia.DATOS / 'recuperacion'; d.mkdir(parents=True, exist_ok=True)
        return d / ('%s%s.pkl' % (self.sid, '_oficial' if self.plan.get('oficial') else ''))

    def _autoguardar(self):
        """Copia de seguridad del trabajo cada 15 s (solo si cambio): si el Studio se cuelga o se cierra mal, al volver a abrir la cancion se ofrece recuperarlo."""
        try:
            import pickle
            datos = pickle.dumps({k: self.plan.get(k) for k in self.CLAVES_REC}, protocol=4)
            if datos != self._rec_ult:
                r = self._ruta_rec(); tmp = r.with_suffix('.tmp'); tmp.write_bytes(datos); tmp.replace(r); self._rec_ult = datos
        except Exception: pass

    def _recuperar(self):
        try:
            import pickle, time
            r = self._ruta_rec()
            if not r.is_file(): return
            raw = r.read_bytes(); d = pickle.loads(raw)
            actual = pickle.dumps({k: self.plan.get(k) for k in self.CLAVES_REC}, protocol=4)
            if raw == actual or not any(d.get(k) for k in ('cam_propias', 'momentos', 'luces', 'loops', 'cortes', 'escenas')): self._rec_ult = None; return
            self._rec_tm.stop()
            q = QtWidgets.QMessageBox.question(self, 'Recuperar trabajo', 'Hay una copia automatica de esta cancion del %s (por si el Studio se cerro o se colgo). Recuperarla?' % time.strftime('%d/%m %H:%M', time.localtime(r.stat().st_mtime)))
            if q == QtWidgets.QMessageBox.Yes:
                self.push(); self.plan['camaras_v'] = None
                for k in self.CLAVES_REC:
                    if k in d and d[k] is not None: self.plan[k] = d[k]
                rb3_pak.actualizar_plan(self.plan)
                self.cargar_datos(); self.linea.resinc(); self.linea.update()
            self._rec_tm.start(15000)
        except Exception: pass

    def _dir_proyecto(self):
        import os
        base = carpeta_propia.DATOS / 'proyectos'; base.mkdir(parents=True, exist_ok=True)
        return base

    def guardar_proyecto(self):
        """Guarda todo lo editado (camaras, animaciones, luces, momentos...) en un archivo .ghws para seguir despues sin exportar."""
        import pickle
        ruta = getattr(self, '_proy_ruta', None)
        if not ruta:
            nom = ''.join(c for c in str(self.info.get('nombre') or self.sid) if c.isalnum() or c in ' _-').strip() or self.sid
            ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Guardar proyecto', str(self._dir_proyecto() / ('%s.ghws' % nom)), 'Proyecto del Studio (*.ghws)')
            if not ruta: return
        try:
            datos = {'sid': self.sid, 'version': 1, 'plan': {k: self.plan.get(k) for k in self.CLAVES_REC}}
            tmp = pathlib.Path(ruta + '.tmp'); tmp.write_bytes(pickle.dumps(datos, protocol=4)); tmp.replace(ruta); self._proy_ruta = ruta
            QtWidgets.QMessageBox.information(self, 'Proyecto', 'Proyecto guardado en: ' + ruta)
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Proyecto', 'No se pudo guardar: %s' % ex)

    def abrir_proyecto(self):
        import pickle
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Abrir proyecto', str(self._dir_proyecto()), 'Proyecto del Studio (*.ghws)')
        if not ruta: return
        try:
            d = pickle.loads(pathlib.Path(ruta).read_bytes())
            if d.get('sid') != self.sid:
                QtWidgets.QMessageBox.warning(self, 'Proyecto', 'Ese proyecto es de otra cancion. Abri primero la cancion del proyecto y despues el proyecto.'); return
            self.push(); self.plan['camaras_v'] = None
            for k in self.CLAVES_REC:
                if d['plan'].get(k) is not None: self.plan[k] = d['plan'][k]
            rb3_pak.actualizar_plan(self.plan)
            self.cargar_datos(); self.linea.resinc(); self.linea.update(); self._proy_ruta = ruta
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Proyecto', 'No se pudo abrir: %s' % ex)

    def closeEvent(self, e):
        self._autoguardar(); super().closeEvent(e)

    def soltar(self):
        """El Studio pasa a otra cancion o pantalla: para los relojes y el audio y libera la placa de video de este editor."""
        for t in self.findChildren(QtCore.QTimer): t.stop()
        p = getattr(self, 'player', None)
        if p is not None: p.pause()
        if p is not None and hasattr(p, 'setSource'): p.setSource(QtCore.QUrl())
        if getattr(self, 'vista3d', None) is not None: self.vista3d.soltar()

    def nombre_cam(self, n): return nombre_toma(n)

    def crear_vista3d(self):
        """La vista 3D se crea la primera vez que se usa; si la placa de video no puede, queda escrito el motivo."""
        if self.vista3d is not None: return self.vista3d.ok
        try:
            import vista3d
            self.vista3d = vista3d.Vista3D(self.escena); self.vista3d.etiqueta = QtWidgets.QLabel(self.vista3d); self.vista3d.etiqueta.setStyleSheet('color:#9aa0b4;background:transparent;padding:4px'); self.vista3d.etiqueta.move(8, 4); self.vista3d.al_cambiar_modo = lambda m: self.cvista.setCurrentIndex(0 if m == 'juego' else 1)
            self.vista3d.modelos = {l: c.currentData() for l, c in self.cmod_pers.items() if c.currentData()}; self.vista3d.texturas = self.ctex.isChecked(); self.vista3d.luces_on = self.cluz.isChecked(); self.pila.addWidget(self.vista3d); self.vista3d.poner_zona(self.cesc.currentData())
        except Exception as ex:
            self.vista3d = None; self.sin_3d.setText('No se pudo iniciar la vista 3D: %s' % ex); QtWidgets.QMessageBox.information(self, 'Editor', self.sin_3d.text()); return False
        return True

    def cambiar_vista(self, i):
        if not self.crear_vista3d(): self.pila.setCurrentWidget(self.sin_3d); return
        self.vista3d.modo = 'juego' if i == 0 else 'libre'; self.pila.setCurrentWidget(self.vista3d); self.vista3d.update()

    def cambiar_modelo(self, letra):
        if self.vista3d is not None: self.vista3d.modelos[letra] = self.cmod_pers[letra].currentData(); self.vista3d.update()

    def cambiar_luces(self, v):
        if self.vista3d is not None: self.vista3d.luces_on = v; self.vista3d.update()

    def cambiar_texturas(self, v):
        if self.vista3d is not None: self.vista3d.texturas = v; self.vista3d.poner_zona(self.cesc.currentData())

    def cambiar_escenario(self, i, arrancar=False):
        zona = self.cesc.itemData(i)
        if not zona: return
        import camara_real as CR_, escenario as ES_
        CR_.usar_zona(zona)
        import core as core_
        p = self._padre; raiz = (getattr(p, 'aj', {}).get('root') if p is not None else None) or juego.raiz()
        if raiz: ES_.fijar_raiz(raiz)
        if p is not None and hasattr(p, 'aj'):
            p.aj['escenario'] = zona
            try: import app as _a; _a.guardar_ajustes(p.aj)
            except Exception: pass
        if self.vista3d is not None: self.vista3d.poner_zona(zona)
    def momento(self, idx):
        cat = rb3_pak.momentos(); return cat[idx] if 0 <= idx < len(cat) else None
    MOM_CAM_TXT = {rb3_pak.nota_de_ranura(i): 'Moment%02d · %s' % (i + 1, ('Cantante o banda', 'Guitarrista', 'Bajista', 'Extra')[i // 3]) for i in range(10)}
    def cams_de_momentos(self):
        """Los cortes de camara que el export agrega solo por cada momento de banda (igual que rb3_pak): el juego los usa encima de los cortes normales.
        [(inicio, largo, nota, indice del momento en el plan, numero de toma, total de tomas)]"""
        propias = rb3_pak.tomas_de_clips(self.plan); comunes, sacadas = rb3_pak.camaras_elegidas(self.plan, None, propias)
        return [tuple(e) for e in rb3_pak.capas_camaras(self.plan, comunes, sacadas, propias)[2]]          # lo que no tapa una camara puesta despues (igual que al exportar)
    def quienes(self, m):
        return ' + '.join({'g': 'Guitarrista', 'b': 'Bajista', 'v': 'Cantante', 'd': 'Baterista'}[r] for r in sorted(m['roles'], key='gbvd'.index))
    def avanzar(self):
        """Mientras suena, el cabezal corre con el reloj de la PC: QMediaPlayer avisa la posicion unas pocas veces por segundo."""
        c = getattr(self, '_sonando', None)
        if c is None: return
        self.linea.play = min(self.dur, max(0, int(c[0] + (time.perf_counter() - c[1]) * 1000.0 * getattr(self, 'rate', 1.0))))
        self.seguir_cabezal()

    def seguir_cabezal(self):
        li = self.linea; x = li.x_de(li.play)
        if x > li.width() - 40 or x < li.cab:
            x0 = max(0, li.play / 1000.0 * li.pps - 30)
            if x0 != li.x0:
                li.x0 = x0; self.barra.setValue(int(x0)); li.update()
        li.mover_cabezal()

    def estado_audio(self, estado):
        from PySide6.QtMultimedia import QMediaPlayer
        self._sonando = (float(self.player.position()) - self.retraso(), time.perf_counter()) if estado == QMediaPlayer.PlayingState else None          # la imagen va detras del audio

    def en_reposo(self):
        """Nada se mueve: ni suena, ni hay una vista previa andando, ni se toco el mouse o el teclado en el ultimo segundo y medio."""
        if getattr(self, '_sonando', None) is not None or self._firma_quieto != (self.linea.play, id(self.vista3d), self.pila.currentIndex()): return False
        if any(getattr(self, x, None) is not None for x in ('prev', 'prev_cam', 'prev_mom', 'prev_lib', 'prev_luz', 'prev_esc')): return False
        if self.window().isActiveWindow(): self._tocado = max(self._tocado, time.perf_counter() - _sin_tocar())          # lo que se haga en otro programa no cuenta
        return time.perf_counter() - self._tocado > 1.5

    _firma_quieto = None

    def refrescar(self):
        if self.window().isMinimized(): return
        ahora = time.perf_counter()
        if self.en_reposo():                                             # quieto: unos pocos cuadros por segundo alcanzan, y se adelanta lo del play
            if self.adelantar(): self._dibujado = ahora; return
            if ahora - self._dibujado < 0.25: return
        self._dibujado = ahora
        if self._firma_quieto != (self.linea.play, id(self.vista3d), self.pila.currentIndex()): self._firma_quieto = (self.linea.play, id(self.vista3d), self.pila.currentIndex()); self._tocado = ahora
        self.avanzar()
        p = int(self.linea.play); self.reloj.setText('%02d:%06.3f / %02d:%02d' % (p // 60000, p / 1000.0 % 60, self.dur // 60000, self.dur // 1000 % 60))
        if getattr(self, 'pvideo', None): self.pvideo.actualizar()
        v3 = self.vista3d
        if v3 is not None and self.pila.currentWidget() is v3:
            v3.update()
            if v3.etiqueta.text() != v3.info: v3.etiqueta.setText(v3.info); v3.etiqueta.adjustSize()
            if v3.error and not getattr(v3, 'avisado', False):          # queda escrito tambien en vista3d.log
                v3.avisado = True; QtWidgets.QMessageBox.information(self, 'Editor', 'La vista 3D no pudo dibujar el escenario:\n%s' % v3.error[:300]); self.sin_3d.setText('La vista 3D no pudo dibujar el escenario:\n%s' % v3.error[:300]); self.pila.setCurrentWidget(self.sin_3d)
    def ir(self, ms): self.linea.play = max(0, min(self.dur, ms)); self.cabezal(); self.linea.update()
    def retraso(self): return int(getattr(self, 'sret', None).value()) if getattr(self, 'sret', None) is not None else RETRASO_JUEGO

    def cambiar_retraso(self, v):
        guardar_retraso(v)
        if self.player is not None: self.player.setPosition(int(self.linea.play) + self.retraso())

    def velocidad(self, v):
        """Reproduce la cancion mas lenta para ubicar camaras y animaciones con calma (el cabezal sigue al audio)."""
        self.avanzar()
        self.rate = float(v or 1.0)
        if getattr(self, '_sonando', None): self._sonando = (float(self.linea.play), time.perf_counter())
        if self.player is not None: self.player.setPlaybackRate(self.rate)

    def detener(self):
        if self.player is not None: self.player.pause()
        self.ir(0)
    def zoom_a(self, pps):
        """Zoom alrededor del cabezal: lo que estas mirando no se escapa de la pantalla."""
        li = self.linea; x = li.x_de(li.play) if li.cab <= li.x_de(li.play) <= li.width() else (li.cab + li.width()) / 2.0; ms = li.ms_de(x)
        li.pps = pps; li.x0 = max(0, ms / 1000.0 * pps - (x - li.cab))
        self.barra.setRange(0, int(self.dur / 1000.0 * pps)); self.barra.setValue(int(li.x0)); li.update()

    def zoom_desde_linea(self, pps):
        self.zs.blockSignals(True); self.zs.setValue(barra_de_zoom(pps)); self.zs.blockSignals(False)
        self.barra.setRange(0, int(self.dur / 1000.0 * pps))
    def agregar_item(self, it):
        d = it.data(0, QtCore.Qt.UserRole)
        if d: self.agregar(d.split(':'), self.linea.snap(self.linea.play))
    # ---- escenas de video (escenas_video.py)
    def escena_de(self, d, t):
        """El bloque de un elemento de la biblioteca: esc:<tipo>:<fondo o letra del solo>."""
        import escenas_video as EVD
        que = d[2] if len(d) > 2 else ''
        return EVD.nuevo(d[1], t, letra=que or 'v') if d[1] == 'solo' else EVD.nuevo(d[1], t, img=que or None)

    def texto_escena(self, b):
        import escenas_video as EVD
        t = EVD.NOMBRES[b[2]]
        if b[2] == 'solo': t = '%s · %s' % (t, {'g': 'guitarrista', 'b': 'bajista', 'v': 'cantante'}.get(b[3].get('letra'), ''))
        return '%s · %s' % (t, b[3].get('img')) if b[2] in EVD.CON_FONDO else t

    def imagen_propia(self):
        """Pide una imagen y la suma a los fondos de la cancion; devuelve su nombre."""
        import escenas_video as EVD
        r, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Imagen para el fondo (mejor de 360 grados: el doble de ancho que de alto)', '', 'Imagen (*.png *.jpg *.jpeg *.webp *.bmp)')
        if not r: return None
        try: n, es360 = EVD.agregar_imagen(self.plan, r)
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Escenas de video', 'No se pudo leer la imagen: %s' % ex); return None
        if not es360: QtWidgets.QMessageBox.information(self, 'Escenas de video', 'Esa imagen no es de 360 grados (el doble de ancho que de alto): la completé con su espejo para que rodee a la banda sin que se note la unión.')
        self.sucio = True; return n

    def fondo_escena(self, b, img=None):
        img = img or self.imagen_propia()
        if not img: return
        self.push(); b[3]['img'] = img
        if b[2] == 'cubo':                                                   # el cubo es uno solo por cancion
            for x in self.plan['escenas']:
                if x[2] == 'cubo': x[3]['img'] = img
        self.sin_previa(); self.linea.update(); self.refrescar()

    def menu_escena(self, m, b):
        import escenas_video as EVD
        def cambiar(campo, v): self.push(); b[3][campo] = v; self.sin_previa(); self.linea.update(); self.refrescar()
        if b[2] in EVD.CON_FONDO:
            s = m.addMenu('Cambiar el fondo')
            for n in EVD.fondos(self.plan): a = s.addAction(n, lambda n=n: self.fondo_escena(b, n)); a.setCheckable(True); a.setChecked(n == b[3].get('img'))
            s.addSeparator(); s.addAction('Una imagen mía…', lambda: self.fondo_escena(b))
        if b[2] == 'solo':
            s = m.addMenu('Músico')
            for l, n in (('v', 'Cantante'), ('g', 'Guitarrista'), ('b', 'Bajista')): a = s.addAction(n, lambda l=l: cambiar('letra', l)); a.setCheckable(True); a.setChecked(l == b[3].get('letra'))
        if b[2] == 'fondo':
            s = m.addMenu('Quiénes se ven'); ve = EVD.visibles(b)
            for l, n in (('g', 'Guitarrista'), ('b', 'Bajista'), ('v', 'Cantante'), ('d', 'Baterista')):
                a = s.addAction(n, lambda l=l: cambiar('quien', ''.join(x for x in 'gbvd' if (x in ve) != (x == l)) or ve)); a.setCheckable(True); a.setChecked(l in ve)

    def importar_mocap(self):
        import mocap
        rutas, _ = QtWidgets.QFileDialog.getOpenFileNames(self, 'Captura de movimiento', '', 'BVH (*.bvh)')
        hechos = []
        for r in rutas:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try: hechos.append(mocap.importar(r)[1])
            except Exception as ex: QtWidgets.QApplication.restoreOverrideCursor(); QtWidgets.QMessageBox.warning(self, 'Mocap', 'No se pudo importar %s: %s' % (r, ex))
            else: QtWidgets.QApplication.restoreOverrideCursor()
        if hechos: self.llenar_biblioteca(); self.nav.mostrar('anim'); self.info_sel.setText('Animación guardada en Animaciones personalizadas.')

    def buscar_demo(self):
        import escenas_video as EVD
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de la demo de Band Hero 2 / Guitar Hero 6 (la que tiene data)', '')
        if not d: return
        if not EVD.elegir_demo(d): QtWidgets.QMessageBox.warning(self, 'Escenas de video', 'En esa carpeta no está la demo (falta data\\compressed\\ZONES\\Z_TestRH.pak.xen).'); return
        import app as _a
        aj = _a.cargar_ajustes(); aj['bh2_demo'] = EVD.RAIZ; _a.guardar_ajustes(aj)
        QtWidgets.QMessageBox.information(self, 'Escenas de video', 'Listo: ya podés usar las escenas de video.')

    def rol_de_loop(self, rol, fila=None):
        """Los loops de guitarrista y bajista van a la fila donde se sueltan o, con doble clic, a la del bloque elegido."""
        if rol not in (self.ROL_G, self.ROL_B): return rol
        if fila is None and self.linea.multi: fila = self.linea.multi[0][0]
        return {'lg': self.ROL_G, 'lb': self.ROL_B}.get(fila, rol)

    def agregar(self, d, t, fila=None):
        if d[0] == 'escdemo': return self.buscar_demo()
        if d[0] == 'mocap': return self.importar_mocap()
        if d[0] in ('esc', 'escimg'):
            import escenas_video as EVD
            if EVD.carpeta_demo() is None: return self.buscar_demo()
            img = self.imagen_propia() if d[0] == 'escimg' else None
            if d[0] == 'escimg' and not img: return
            b = EVD.nuevo('fondo', t, img=img) if img else self.escena_de(d, t)
            cubo = next((x for x in self.plan.get('escenas') or [] if x[2] == 'cubo'), None)
            if b[2] == 'cubo' and cubo: b[3]['img'] = cubo[3]['img']
            self.sin_previa(); self.push(); self.plan.setdefault('escenas', []).append(b); self.ordenar(); self.linea.fijar([('esc', b)], False); self.linea.update(); self.refrescar(); return
        self.sin_previa(); self.push()
        if d[0] == 'cam':
            n = int(d[1]); largo = 4000
            if n in self.MOM_CAM_TXT:          # hasta donde llega el clip que la tiene
                q, x = rb3_pak.duenio_toma(self.plan, t, n); fin = x[0] + rb3_pak.tramo_momento(x) if q == 'mom' else next(e[0] + e[1] for e in rb3_pak.tomas_de_clips(self.plan) if e[3] == x) if q else t + largo
                largo = max(300, fin - t)
                if not q: self.info_sel.setText('Ahí no corre ningún momento o clip con esa cámara: en el juego no se ve.')
            self.plan['cortes'].append([t, largo, n])
        elif d[0] == 'luz': self.plan['luces'].append([t, LUZ.valor(int(d[1]))])
        elif d[0] == 'camlib':
            cp = self.camara_de_biblioteca(d[1], t, d[2] if len(d) > 2 else None)
            if cp is None: QtWidgets.QMessageBox.information(self, 'Editor', 'No encuentro el archivo de esa cámara (carpeta de juegos originales).'); self.hist.pop(); return
            self.plan.setdefault('cam_propias', []).append(cp); self.plan['cortes'] += [list(e[:3]) for e in rb3_pak.reparto_de_clips(rb3_pak.tomas_de_clips(self.plan)) if e[3] == len(self.plan['cam_propias']) - 1]          # el clip, y en la fila de camaras el corte que lo muestra
        elif d[0] == 'mom':
            m = self.momento(int(d[1])); self.plan['momentos'].append([t, int(round((m['fin'] - m['ini']) * 1000 / 60.0)), int(d[1])])
        else: self.plan['loops'].append([t, self.rol_de_loop(int(d[1]), fila), int(d[2]), int(d[3])])
        self.ordenar(); self.linea.update()

    def cargar_datos(self):
        secs = self.plan['secs']; qs = self.plan['qs']; self.dur = self.plan['est']['duracion_ms']
        sec = {n: items for n, tn, sz, items in secs}
        self.guit = [(struct.unpack('>I', x[:4])[0], struct.unpack('>H', x[4:6])[0], x[6] & 0x1f) for x in sec['guitarexpertinstrument']]
        self.bajo = [(struct.unpack('>I', x[:4])[0], struct.unpack('>H', x[4:6])[0], x[6] & 0x1f) for x in sec['bassexpertinstrument']]
        self.bat = [(struct.unpack('>I', x[:4])[0], x[6]) for x in sec['drumsexpertinstrument']]
        self.voz = [struct.unpack('>IHB', x) for x in sec['vocals']]
        self.secciones = [(struct.unpack('>I', x[:4])[0], qs.get(struct.unpack('>I', x[4:8])[0], '').replace('\\u[m]', '')) for x in sec['guitarmarkers']]
        self.latidos = [struct.unpack('>I', x)[0] for x in sec['fretbar']]
        self.compases = self.latidos[::4] or [0]
        self.luces = []
        div, mapa = self.plan['div'], self.plan['mapa']; import rb3
        for tick, pista, txt in self.info['venue']:
            if 'lighting' in txt or 'Fog' in txt: self.luces.append((int(rb3.ticks_a_ms(tick, div, mapa)), txt))
        import ska_wt2wor as _S, rb3_face
        completar_cara(self.info, self.plan)
        self.cara = []
        for t0, sk in self.plan['face']:
            try: self.cara.append((t0, t0 + int(_S.parse(sk).duration * 1000)))
            except Exception: self.cara.append((t0, t0 + 20000))
        self.ap = None                  # apertura de boca real (0-1) por cuadro a 30 fps, del .lipsync del milo
        try:
            ls = rb3_face.leer_lipsync(self.info.get('milo')) if self.info.get('milo') else None
            if ls and ls[1]: self.ap = rb3_face.aperturas(*ls)
        except Exception: self.ap = None

    def cantante_guitarra(self, si):
        try:
            import cantante_guitarra as CG; CG.marcar(self.sid, bool(si))
            self.statusBar().showMessage('Cantante con guitarra: %s (%s)' % ('sí' if si else 'no', 'se aplica al abrir el juego' if CG.activado() else 'el mod está apagado: no se ve en el juego hasta prenderlo'), 6000) if hasattr(self, 'statusBar') else None
        except Exception as ex:
            QtWidgets.QMessageBox.warning(self, 'Cantante con guitarra', 'No se pudo actualizar el mod: %r' % ex)

    # ---- operaciones
    def push(self): self.sucio = True; self.hist.append((copy.deepcopy(self.plan['cortes']), copy.deepcopy(self.plan['loops']), copy.deepcopy(self.plan['luces']), copy.deepcopy(self.plan['secs']), list(self.plan['ska_extra']), copy.deepcopy(self.plan.get('cam_propias', [])), copy.deepcopy(self.plan.get('momentos', [])), copy.deepcopy(self.plan.get('mom_recortes', [])), copy.deepcopy(self.plan.get('escenas') or []), copy.deepcopy(self.plan.get('efectos') or []), list(self.plan.get('modelos_3d') or []), copy.deepcopy(self.plan.get('tomas_escena') or []))); self.hist = self.hist[-80:]
    def deshacer(self):
        if self.hist:
            h = self.hist.pop(); self.plan['cortes'], self.plan['loops'], self.plan['luces'], self.plan['secs'], self.plan['ska_extra'], self.plan['cam_propias'], self.plan['momentos'] = h[:7]
            if len(h) > 7: self.plan['mom_recortes'] = h[7]
            if len(h) > 8: self.plan['escenas'] = h[8]
            if len(h) > 9: self.plan['efectos'] = h[9]
            if len(h) > 11: self.plan['modelos_3d'], self.plan['tomas_escena'] = h[10:12]
            self.cargar_datos(); self.linea.resinc(); self.linea.update()
    def ordenar(self): self.plan['cortes'].sort(key=lambda c: c[0]); self.plan['loops'].sort(key=lambda c: c[0]); self.plan['luces'].sort(key=lambda c: c[0]); self.plan.setdefault('momentos', []).sort(key=lambda c: c[0]); self.plan.setdefault('escenas', []).sort(key=lambda c: c[0]); self.plan.setdefault('efectos', []).sort(key=lambda c: c[0]); self.linea.resinc()
    def recortar_momento(self, a, b, quitar=False):
        """Oculta (o vuelve a mostrar) las tomas de momento entre a y b. Donde se oculta, sigue la camara de abajo."""
        a, b = int(min(a, b)), int(max(a, b))
        if b - a < 1: return
        self.push(); r = [list(x) for x in self.plan.get('mom_recortes', [])]
        if quitar: r = [x for x in r if x[1] <= a or x[0] >= b] if b - a > 1 else [x for x in r if not x[0] <= a < x[1]]
        else:
            r.append([a, b]); r.sort(); u = []
            for x in r:
                if u and x[0] <= u[-1][1]: u[-1][1] = max(u[-1][1], x[1])
                else: u.append(x)
            r = u
        self.plan['mom_recortes'] = r; self.sucio = True; self.linea.update(); self.cabezal()

    def momento_en(self, corte):
        """El momento con camaras que esta corriendo cuando arranca ese corte, o None."""
        for mm in sorted(self.plan.get('momentos', []), key=lambda x: -x[0]):          # si se pisan, manda el que empezo ultimo (el clip que suena en el juego)
            m = self.momento(mm[2])
            if m and mm[0] <= corte[0] < mm[0] + rb3_pak.tramo_momento(mm) and rb3_pak.notas_de_clase(m['clase']): return mm
        return None

    def filmar_momento(self, mm):
        """Saca o recorta los cortes que caen sobre el momento: lo filman sus propias camaras, repartidas en su duracion."""
        a, b = int(mm[0]), int(mm[0] + mm[1]); out = []
        for c in self.plan['cortes']:
            t0, t1 = c[0], c[0] + c[1]
            if t1 <= a or t0 >= b: out.append(c); continue
            if a - t0 > rb3_pak.HUECO_MINIMO: out.append([t0, a - t0] + list(c[2:]))
            if t1 - b >= 300: out.append([b, t1 - b] + list(c[2:]))
        self.push(); self.plan['cortes'][:] = out
        self.ordenar(); self.linea.resinc(); self.linea.update(); self.sin_previa()
        self.info_sel.setText('Al momento lo filman sus cámaras.' if not rb3_pak.momento_tapado(mm, self.plan) else 'Sigue tapado por una cámara propia que pusiste encima: movela o borrala.')

    def set_cam(self, i, n): self.push(); self.plan['cortes'][i][2] = n; self.linea.update()
    def dividir(self, i):
        c = self.plan['cortes'][i]; t = self.linea.snap(self.linea.play)
        if c[0] + 300 < t < c[0] + c[1] - 300: self.push(); resto = c[0] + c[1] - t; c[1] = t - c[0]; self.plan['cortes'].append([t, resto, c[2]]); self.ordenar(); self.linea.update()
    def borrar(self, clave, i):
        self.push(); (self.plan.setdefault('efectos', []) if clave == 'efx' else self.plan['cortes'] if clave == 'cam' else self.plan['cam_propias'] if clave == 'cp' else self.plan['luces'] if clave == 'lw' else self.plan['momentos'] if clave == 'mom' else self.plan['escenas'] if clave == 'esc' else self.plan['loops']).pop(i); self.linea.resinc(); self.linea.update()

    # ---- seleccion: copiar, cortar, pegar, duplicar y borrar varios a la vez
    def copiar(self):
        if self.linea.multi: self.portapapeles = [(k, copy.deepcopy(o)) for k, o in self.linea.multi + [('cam', c) for c in self.cortes_de(self.linea.multi)]]; self.info_sel.setText('%d elementos copiados. Ctrl+V los pega en el cabezal.' % len(self.portapapeles))

    def cortar(self):
        if self.linea.multi: self.copiar(); self.borrar_sel()

    def borrar_sel(self):
        if not self.linea.multi: return
        self.push()
        for k, o in self.linea.multi + [('cam', c) for c in self.cortes_de(self.linea.multi)]:          # con el clip se van los cortes que elegian sus camaras
            l = self.linea.lista_de(k); i = self.linea.indice(k, o)
            if i is not None: l.pop(i)
        self.linea.fijar([])

    def pegar(self, t=None):
        """Pega lo copiado a partir de t (o del cabezal), cada cosa en su fila y con las mismas distancias entre si."""
        pp = getattr(self, 'portapapeles', None)
        if not pp: return
        t = self.linea.snap(self.linea.play) if t is None else t; base = min(o[0] for k, o in pp); self.push(); nuevos = []
        for k, o in pp:
            n = copy.deepcopy(o); n[0] = int(max(0, t + (o[0] - base))); self.linea.lista_de(k).append(n); nuevos.append((k, n))
        self.ordenar(); self.linea.fijar(nuevos)

    def duplicar(self):
        if not self.linea.multi: return
        ids = {(k, i) for k, i in self.linea.sel_indices()}; fin = max(t1 for k, i, t0, t1 in self.linea.bloques() if (k, i) in ids)
        self.copiar(); self.pegar(fin)

    def seleccionar_fila(self, clave):
        """Toda una fila, o todo lo editable si clave es None."""
        filas = [clave] if clave else ['cam', 'cp', 'lg', 'lb', 'lv', 'mom', 'esc', 'efx', 'lw']; items = []
        for k, i, t0, t1 in self.linea.bloques():
            if k in filas: items.append((k, self.linea.lista_de(k)[i]))
        self.linea.fijar(items)

    def set_cam_sel(self, n):
        self.push()
        for k, o in self.linea.multi:
            if k == 'cam': o[2] = n
        self.linea.update(); self.mostrar_sel(self.linea.sel)

    def set_luz_sel(self, nota):
        self.push()
        for k, o in self.linea.multi:
            if k == 'lw': o[1] = (o[1] & 0xff00ffff) | (nota << 16)
        self.linea.update(); self.mostrar_sel(self.linea.sel)
    def nuevo_loop(self, clave, t):
        rol = {'lg': ROLES[0][1], 'lb': ROLES[1][1], 'lv': ROLES[2][1]}[clave]; a, b, n = self.rnd.choice(self.pool[rol]); self.push(); self.plan['loops'].append([t, rol, a, b]); self.ordenar()
    def otro_loop(self, i, paso):
        ev = self.plan['loops'][i]; lst = self.pool[ev[1]]; self.push()
        if paso == 0: a, b, n = self.rnd.choice(lst)
        else:
            idx = next((k for k, x in enumerate(lst) if x[0] == ev[2] and x[1] == ev[3]), 0); a, b, n = lst[(idx + paso) % len(lst)]
        ev[2], ev[3] = a, b; self.linea.update()
    def dura_animacion(self, x):
        """Milisegundos reales de una vuelta de esa animacion (su archivo, en la version del personaje elegido); 0 si no se encuentra."""
        e = getattr(self, 'escena', None); lib = getattr(self, 'lib', None)
        if lib is None: return 0
        try: k = e.version(x[1], x[2], x[3]) if e is not None else x[2]
        except Exception: k = x[2]
        cache = self.__dict__.setdefault('_duran', {})
        if k not in cache:
            try: cache[k] = int(round(struct.unpack_from('>f', lib.read(k), 0x28)[0] * 1000))
            except Exception: cache[k] = 0
        return cache[k]

    def largo_toma(self, cp):
        """Lo que se ve de una camara con animacion: su bloque, sin pasar de lo que dura su animacion."""
        e = getattr(self, 'escena', None)
        if e is None: return cp[1]
        try: cl, ska, frames, motivo = e.cuerpo_de(cp)
        except Exception: return cp[1]
        return min(int(cp[1]), frames * 1000 // 60) if cl and frames else cp[1]

    def set_luz(self, i, nota):
        self.push(); v = self.plan['luces'][i][1]; self.plan['luces'][i][1] = (v & 0xff00ffff) | (nota << 16); self.linea.update()

    def dur_luz(self, i, f):
        self.push(); v = self.plan['luces'][i][1]; d = int(max(100, min(65535, (v & 0xffff) * f))); self.plan['luces'][i][1] = (v & 0xffff0000) | d; self.linea.update()

    def toggle_nota(self, clave, t, y):
        """Edita el chart EXPERTO: doble clic en un carril pone o quita la nota."""
        yy, h = self.linea.fila_y(clave); n = 6 if clave == 'd' else 5; r = max(0, min(n - 1, int((y - yy) / (h / float(n)))))
        bit = [5, 1, 2, 3, 4, 0][r] if clave == 'd' else r
        nombre = {'g': 'guitarexpertinstrument', 'b': 'bassexpertinstrument', 'd': 'drumsexpertinstrument'}[clave]
        self.push()
        for k, (nm, tn, sz, items) in enumerate(self.plan['secs']):
            if nm != nombre: continue
            j = next((q for q, x in enumerate(items) if abs(struct.unpack('>I', x[:4])[0] - t) <= 40), None)
            if j is None:
                base = struct.pack('>IHBB', t, 1 if clave == 'd' else 0, 1 << bit, 0 if clave == 'd' else 0x1f) + (bytes(1) if clave == 'd' else b'')
                items.append(base)
            else:
                x = bytearray(items[j]); x[6] ^= (1 << bit)
                if (x[6] & 0x1f) == 0 and not (clave == 'd' and x[6] & 0x20): items.pop(j)
                else: items[j] = bytes(x)
            items.sort(key=lambda x: struct.unpack('>I', x[:4])[0]); break
        self.cargar_datos(); self.linea.update()

    def estudio(self):
        w = self.parent()
        while w is not None and not hasattr(w, 'ska_bytes'): w = w.parent()
        return w

    def camara_propia(self, i, t=0):
        """Ajusta un clip de camara que ya esta en la linea (no se crean camaras propias nuevas)."""
        from camaras_ui import CamaraPropiaDialog
        lista = self.plan.setdefault('cam_propias', [])
        if i is None or not 0 <= i < len(lista): return
        bloque = lista[i]; previo = (rb3_pak.camaras_de_cp(bloque) + [bloque])[t]
        if len(previo) < 5: previo = list(previo) + [{}]
        dlg = CamaraPropiaDialog(self, previo)
        if dlg.exec() != QtWidgets.QDialog.Accepted: return
        nombre, ska, params, dur = dlg.resultado(); self.push()
        viejos = {k: v for k, v in previo[4].items() if k not in ('cam_desde',)}
        if t == 0: bloque[2:] = [nombre, ska, {**viejos, **params}]
        else:
            tomas = list(bloque[4]['tomas']); tomas[t - 1] = dict({k: v for k, v in viejos.items() if k not in ('clip', 'letra', 'desde')}, **params, ska=ska); bloque[4] = dict(bloque[4], tomas=tomas)
        self.ordenar(); self.linea.update()

    def auto_clips(self):
        """IA (autoclip_ia.py): arma la performance segun genero, tempo, secciones y notas, o completa y corrige la que ya hay. Se deshace con Deshacer."""
        import autoclip_ia
        modo = autoclip_ia.generar
        if self.plan.get('momentos') or self.plan.get('cam_propias'):
            caja = QtWidgets.QMessageBox(self); caja.setWindowTitle('Auto clips'); caja.setText('Esta canción ya tiene clips puestos. ¿Qué hago?')
            caja.setInformativeText('Completar: deja lo tuyo, corrige lo que en el juego se vería mal y llena lo vacío.\nCrear de nuevo: reemplaza cámaras, clips, momentos y animaciones.\n\nLas dos cosas se pueden deshacer.')
            b_c = caja.addButton('Completar y corregir', QtWidgets.QMessageBox.AcceptRole); b_n = caja.addButton('Crear de nuevo', QtWidgets.QMessageBox.DestructiveRole)
            caja.addButton('Cancelar', QtWidgets.QMessageBox.RejectRole); caja.setDefaultButton(b_c); caja.exec(); r = caja.clickedButton()
            if r is b_c: modo = autoclip_ia.corregir
            elif r is not b_n: return
        self.plan['root'] = self.plan.get('root') or getattr(self._padre, 'aj', {}).get('root')
        try: nuevo, inf = self.en_espera('La IA está armando la performance…', lambda: modo(self.plan, self.info))
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Auto clips', 'No se pudo: %r' % ex); return
        self.sin_previa(); self.push(); self.plan.update(nuevo)
        if modo is autoclip_ia.generar: self.plan['mom_recortes'] = []; hecho = 'Performance nueva: %d cortes de cámara, %d clips, %d momentos y %d animaciones' % (inf['cortes'], inf['clips'], inf['momentos'], inf['loops'])
        else: hecho = ('Corregido y completado: ' + ', '.join('%s %d' % (k, v) for k, v in inf['cambios'].items())) if inf['cambios'] else 'No encontré nada para corregir ni completar'
        self.ordenar(); self.linea.update(); self.info_sel.setText('%s  ·  estilo %s, %.0f BPM' % (hecho, inf['familia'], inf['bpm']))

    def en_espera(self, texto, trabajo):
        """Corre algo largo en segundo plano, con la vista y la copia automatica quietas para que no lean el plan a medio hacer."""
        import espera
        if self.player is not None: self.player.pause()
        self.timer.stop(); self._rec_tm.stop()
        try: return espera.correr(self, texto, trabajo)
        finally: self.timer.start(16); self._rec_tm.start(15000)
    def zoom(self, f): self.zoom_a(max(2.0, min(160.0, self.linea.pps * f)))
    def desplazar(self, v): self.linea.x0 = v; self.linea.update()
    def cabezal(self):
        self.sin_previa()
        self.info_sel.setText('Cabezal: %d:%06.3f' % (int(self.linea.play) // 60000, self.linea.play / 1000.0 % 60))
        if getattr(self, '_sonando', None): self._sonando = (float(self.linea.play), time.perf_counter())
        if self.player is not None: self.player.setPosition(int(self.linea.play) + self.retraso())

    def audio_init(self):
        """Reproduce la mezcla de la cancion (MP3 generado desde el MOGG), dibuja su onda y mueve el cabezal con ella."""
        self.player = None
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            import rb3_audio
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            tmp = pathlib.Path(self.info['mid']).parent / 'mezcla_editor.mp3'
            if self.plan.get('oficial'):
                if not tmp.is_file(): QtWidgets.QApplication.restoreOverrideCursor(); self.audio_mudo(); return
            try:
                if not tmp.is_file(): rb3_audio.mezcla_mp3(self.info, tmp)
                self.picos = UI.picos(tmp, rb3_audio.FFMPEG)
            finally: QtWidgets.QApplication.restoreOverrideCursor()
            self.player = QMediaPlayer(self); self.salida = QAudioOutput(self); self.player.setAudioOutput(self.salida); self.salida.setVolume(0.8)
            self.player.errorOccurred.connect(lambda error, mensaje: self.lbl.setText('Audio: ' + mensaje))
            self.player.setSource(QtCore.QUrl.fromLocalFile(str(tmp.resolve()))); self.player.positionChanged.connect(self.pos_audio); self.player.playbackStateChanged.connect(self.estado_audio)
            if not getattr(self, '_atajos', False):
                self._atajos = True
                QtGui.QShortcut(QtGui.QKeySequence('Space'), self, activated=self.alternar); QtGui.QShortcut(QtGui.QKeySequence('Ctrl+S'), self, activated=self.guardar_proyecto)
        except Exception as ex:
            self.lbl.setText('Sin audio en el editor: %s' % str(ex)[:80])

    def audio_mudo(self):
        """Cancion oficial: su audio queda cerrado en el disco del juego. El cabezal corre igual y se puede elegir un archivo propio para escucharla."""
        self.picos = None; self.player = UI.RelojMudo(self); self.player.playbackStateChanged.connect(self.estado_audio)
        if not getattr(self, '_atajos', False):
            self._atajos = True
            QtGui.QShortcut(QtGui.QKeySequence('Space'), self, activated=self.alternar); QtGui.QShortcut(QtGui.QKeySequence('Ctrl+S'), self, activated=self.guardar_proyecto)
        self.lbl.setText('Sin sonido: elegí un audio tuyo con «Audio para escuchar…»')

    def elegir_audio(self):
        """Un archivo de audio del usuario para escuchar la cancion oficial mientras la edita; no se exporta."""
        import app as _a, subprocess, rb3_audio
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Audio para escuchar mientras editás (no se exporta)', '', 'Audio (*.mp3 *.ogg *.flac *.wav *.m4a *.opus)')
        if not f: return
        tmp = pathlib.Path(self.info['mid']).parent / 'mezcla_editor.mp3'; nuevo = tmp.with_name('nuevo.mp3')
        r = self.en_espera('Preparando el audio…', lambda: subprocess.run([rb3_audio.FFMPEG, '-v', 'error', '-y', '-i', f, '-vn', '-ar', '48000', '-b:a', '192k', str(nuevo)], capture_output=True, creationflags=0x08000000))
        if r.returncode or not nuevo.is_file(): QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo leer ese audio.'); return
        self.player.pause(); t = int(self.linea.play)
        if hasattr(self.player, 'setSource'): self.player.setSource(QtCore.QUrl())
        nuevo.replace(tmp); aj = _a.cargar_ajustes(); aj.setdefault('audio_oficiales', {})[self.sid] = f; _a.guardar_ajustes(aj)
        self.audio_init(); self.linea.rehacer_fondo(); self.ir(t)

    def exportar_oficial(self):
        """La performance editada, encima de la original: un paquete en la carpeta Mods de Ultimate Edition. El audio sigue siendo el del juego."""
        import app as _a, oficiales
        m = oficiales.carpeta_mods_ue(_a.cargar_ajustes())
        if m is None:
            d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de GHWoR: Ultimate Edition (la que tiene GHWoRRecomp.exe)', '')
            if not d: return
            import ue_export
            if not ue_export.carpeta_dlc(d): QtWidgets.QMessageBox.warning(self, 'Editor', 'En esa carpeta no está GHWoRRecomp.exe.'); return
            aj = _a.cargar_ajustes(); aj['ue_juego'] = d; _a.guardar_ajustes(aj); m = oficiales.carpeta_mods_ue(aj)
        del_juego = m
        if not self.plan['oficial'].get('importada'):          # la importada se edita en su lugar, dentro del juego
            m.mkdir(parents=True, exist_ok=True); d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Elegí la carpeta donde guardar la canción', str(m))
            if not d: return
            m = pathlib.Path(d)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: dd, est = self.en_espera('Exportando la performance…', lambda: oficiales.exportar(self.info, self.plan, m))
        except Exception as ex: QtWidgets.QApplication.restoreOverrideCursor(); QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo exportar: %s' % (ex if isinstance(ex, ValueError) else repr(ex))); return
        QtWidgets.QApplication.restoreOverrideCursor(); self.sucio = False
        li = ['Performance exportada en', str(dd), '', f"Cámaras: {est['cortes']} · loops de banda: {est['cambios_loop']} · momentos: {len(self.plan['momentos'])}"]
        if est.get('escenas'): li.append('Escenas de video: %d' % est['escenas'])
        if est.get('efectos'): li.append('Efectos 3D de escena: %d' % est['efectos'] + ('' if est.get('efectos_autorizados') else ' · AVISO: no encontré ninguna carpeta de canciones importadas de Ultimate Edition para habilitar sus guiones; importá al menos una canción con su launcher y volvé a exportar.'))
        QtWidgets.QMessageBox.information(self, 'Editor', '\n'.join(li + ['', 'Cerrá el juego si está abierto y entrá de nuevo: es la misma canción, con su audio original.', 'Para volver a la original, tocá «Volver a la original».'] if m.resolve() == del_juego.resolve() else li + ['', 'Para verla en el juego, copiá esa carpeta a la carpeta Mods de Ultimate Edition.']))

    def volver_original(self):
        """Saca del juego la version editada: la cancion vuelve a ser la del disco. Lo que esta en el editor no se toca."""
        import app as _a, oficiales
        m = oficiales.carpeta_mods_ue(_a.cargar_ajustes())
        if m is None or not oficiales.tiene_version(m, self.sid): QtWidgets.QMessageBox.information(self, 'Editor', 'En el juego ya está la original.'); return
        if QtWidgets.QMessageBox.question(self, 'Editor', '¿Sacar del juego tu versión de esta canción y volver a la original?') != QtWidgets.QMessageBox.Yes: return
        try: oficiales.quitar(m, self.sid, self.plan['oficial']['raiz'])
        except OSError as ex: QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo: cerrá el juego y probá de nuevo.\n%s' % ex); return
        QtWidgets.QMessageBox.information(self, 'Editor', 'Listo: en el juego está la original.')

    def alternar(self):
        self.sin_previa()
        if self.player is None: return
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState: self.player.pause()
        else: self.precargar(); self.player.setPosition(int(self.linea.play) + self.retraso()); self.player.setPlaybackRate(getattr(self, 'rate', 1.0)); self.player.play()

    def precargar(self):
        """Antes de dar play lee las animaciones y arma las tomas de toda la cancion: leerlas en el momento daba tirones de hasta 0,4 s."""
        if not self._por_precargar(): return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            while self._pasos: self._precargar_uno()
        finally: QtWidgets.QApplication.restoreOverrideCursor()

    def adelantar(self):
        """Con el Studio quieto, precarga de a un instante para que el play arranque sin esperar. False si ya esta todo."""
        if not self._por_precargar(): return False
        self._precargar_uno(); return True

    def _por_precargar(self):
        """Arma la lista de instantes que faltan; si cambio algo de la cancion, de nuevo."""
        v3 = self.vista3d; pl = self.plan; e = self.escena
        if v3 is None or e.sk is None: return False
        if getattr(self, '_precargado', None) is not None and not self._pasos and self._precargado_en >= self._tocado: return False          # nadie toco nada desde entonces
        firma = hash(repr((v3.zona, sorted(v3.modelos.items()), pl['cortes'], [x[:5] for x in pl['loops']], pl.get('momentos'), [(c[:3], id(c[3])) for c in pl.get('cam_propias', [])], pl.get('escenas'))))
        if getattr(self, '_precargado', None) != firma:
            ts = {0} | {x[0] for x in pl['loops']}
            for x in list(pl.get('momentos', [])) + list(pl.get('cam_propias', [])) + list(pl.get('escenas') or []): ts |= {x[0], x[0] + x[1]}
            try: ts |= {x.ini for x in e.linea_camaras()}
            except Exception: pass
            self._pasos = sorted((int(x) for x in ts if x <= self.dur), reverse=True); self._precargado = firma
        self._precargado_en = time.perf_counter(); return bool(self._pasos)

    def _precargar_uno(self):
        t = self._pasos.pop(); play = self.linea.play; e = self.escena; self.linea.play = t
        try:
            for rol, l in ((self.ROL_G, 'g'), (self.ROL_B, 'b'), (self.ROL_V, 'v'), ('d', 'd')):
                ch = self.vista3d.modelo_de(l)[1]; e.sk_char = ch.get('sk') if ch else None
                try: e.animacion(rol) if rol != 'd' else e.animacion_bateria()
                finally: e.sk_char = None
            nota = e.nota_activa()
            if nota is None: e.camara_propia()
            else: e.resolver_camara(nota)
        except Exception: pass                                           # un instante que no se puede armar lo informa la vista al dibujarlo
        finally: self.linea.play = play

    def pos_audio(self, ms):
        ms = ms - self.retraso()                                         # el juego muestra la imagen RETRASO ms despues de la musica
        c = getattr(self, '_sonando', None)
        if c is not None:                                                # sonando: solo corrige el reloj, de a poco
            ahora = time.perf_counter(); va = c[0] + (ahora - c[1]) * 1000.0 * getattr(self, 'rate', 1.0)
            dif = ms - va
            self._sonando = (float(ms) if abs(dif) > 120 else va + max(-8.0, min(8.0, dif * 0.1)), ahora)
            return
        self.linea.play = max(0, ms); self.seguir_cabezal()
    def mostrar_sel(self, s):
        self.sin_previa()
        if not s: self.info_sel.setText(''); return
        if len(self.linea.multi) > 1: self.info_sel.setText('%d elementos seleccionados · Ctrl+C copiar · Ctrl+X cortar · Ctrl+D duplicar · Supr borrar · arrastrá para moverlos juntos' % len(self.linea.multi)); return
        if s[0] == 'mom':
            import time; m = self.plan['momentos'][s[1]]; tapado = rb3_pak.momento_tapado(m, self.plan); self.prev_mom = (m[2], time.time(), tapado)
            c = self.momento(m[2]); txt = ('Momento de banda: %s (%s) · %s · %.1f s' if len(c['roles']) > 1 else 'Momento: %s (%s) · %s · %.1f s') % (c['nombre'], self.quienes(c), c['juego'], rb3_pak.tramo_momento(m) / 1000.0)
            if tapado and rb3_pak.notas_de_clase(c['clase']): txt += ' · TUS CORTES TAPAN SUS CÁMARAS: clic derecho > Que lo filmen sus cámaras'
            if m[2] in MANO_NO_LLEGA: txt += ' · OJO: ' + AVISO_MANO[MANO_NO_LLEGA[m[2]]] + ' (en el juego tampoco): tapalo con una cámara o elegí otro momento'
            self.info_sel.setText(txt); return
        if s[0] == 'efx':
            import efectos_escena as EE_; b = self.plan['efectos'][s[1]]
            if getattr(self, 'pvideo', None): self.pvideo.seleccionar(b)
            self.info_sel.setText('Letra / efecto: %s · inicio %.2f s · largo %.2f s · arrastralo para moverlo, Supr lo borra, se edita en el panel de la derecha' % (EE_.texto_de(b).rsplit('  ·  ', 1)[0], b[0] / 1000, b[1] / 1000)); return
        if s[0] == 'esc':
            import time; b = self.plan['escenas'][s[1]]; self.prev_esc = (b, time.time())
            self.info_sel.setText('Escena de video: %s · inicio %.2f s · largo %.2f s · clic derecho para cambiarla' % (self.texto_escena(b), b[0] / 1000, b[1] / 1000)); return
        if s[0] in ('lg', 'lb', 'lv'):
            import time; x = self.plan['loops'][s[1]]; self.prev = (x[1], x[2], time.time(), x[3])
        if s[0] == 'cam':
            c = self.plan['cortes'][s[1]]; txt = 'Cámara: %s · inicio %.2f s · largo %.2f s' % (self.MOM_CAM_TXT.get(c[2]) or nombre_toma(c[2], str(c[2])), c[0] / 1000, c[1] / 1000)
            hay = dict(self.tomas_en(c[0]))
            if c[2] in hay: txt += ' · ' + hay[c[2]]
            elif c[2] in self.MOM_CAM_TXT: txt += ' · OJO: acá no corre un momento con esa cámara, en el juego no se ve'
            elif hay: txt += ' · cae en un momento: con clic derecho podés usar una cámara del momento'
            self.info_sel.setText(txt)
        elif s[0] == 'cp': c = self.plan['cam_propias'][s[1]]; self.info_sel.setText('Clip con cámara: %s · inicio %.2f s · largo %.2f s · su cámara se elige en la fila de cámaras' % (NES.etiqueta_raw(c[2]), c[0] / 1000, c[1] / 1000) + (' · arranca en el cuadro %d de su animación' % round(rb3_pak.desde_de(c) * self.CUADROS_S / 1000.0) if rb3_pak.desde_de(c) else ''))
        elif s[0] == 'lw': t, v = self.plan['luces'][s[1]]; self.info_sel.setText('Luz: %s (nota %d) · inicio %.2f s · duración %d ms' % (LUZ.nombre((v >> 16) & 0xff), (v >> 16) & 0xff, t / 1000.0, v & 0xffff))
        else:
            x = self.plan['loops'][s[1]]; txt = 'Animación: %s · inicio %.2f s' % (NES.nombre_vis(x[2]), x[0] / 1000)
            a = next((q for q in self.linea.animaciones() if q[1] == s[1]), None)
            if a and a[5]:
                hasta = a[4] - a[2]; txt += ' · dura %.2f s' % (a[5] / 1000.0)
                txt += (' · el juego la repite %.1f veces, hasta la siguiente (%d:%05.2f)' % (hasta / a[5], a[4] // 60000, a[4] / 1000.0 % 60) if hasta > a[5]
                        else ' · la siguiente la corta a los %.2f s' % (hasta / 1000.0))
            self.info_sel.setText(txt)

    def destino(self, juego):
        """Carpeta donde se exporta: se pregunta siempre, parado en la de la cancion abierta, la ultima elegida o la de Mods del juego."""
        import app as _a, mod_abierto, personajes, oficiales
        aj = _a.cargar_ajustes(); clave = 'destino_' + juego; mod = self.info.get('mod'); ops = []
        if mod and mod_abierto.pak_ue(mod) is None: ops.append(pathlib.Path(mod).parent)
        if aj.get(clave): ops.append(pathlib.Path(aj[clave]))
        for m in (oficiales.carpeta_mods_ue(aj), personajes.carpeta_mods()):          # la que lee Ultimate Edition; las canciones van en Music
            if not m or not pathlib.Path(m).is_dir(): continue
            (pathlib.Path(m) / 'Music' / 'Custom Song').mkdir(parents=True, exist_ok=True); ops.append(pathlib.Path(m) / 'Music' / 'Custom Song')
        d = next((str(x) for x in ops if x.is_dir()), '')
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Elegí la carpeta donde guardar la canción', d)
        if not d: return d
        if (pathlib.Path(d) / 'song.ini').is_file() and pathlib.Path(d).name.lower() == self.sid.lower(): d = str(pathlib.Path(d).parent)          # eligio la de la cancion misma
        aj[clave] = d; _a.guardar_ajustes(aj)
        return d

    def exportar_ue(self, juego=None):
        """Cancion lista para GHWoR: Ultimate Edition: una carpeta de contenido descargable (ue_export). juego: la instalacion; sin ella se pregunta."""
        import app as _a, ue_export
        aj = _a.cargar_ajustes(); ini = aj.get('ue_juego') or str(ue_export.juego_por_defecto() or '')
        d = juego or QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de GHWoR: Ultimate Edition (la que tiene GHWoRRecomp.exe)', ini)
        if not d: return
        destino = ue_export.carpeta_dlc(d); instalado = destino is not None
        if not instalado:
            r = QtWidgets.QMessageBox.question(self, 'Editor', 'En esa carpeta no está GHWoRRecomp.exe.\n\n¿Guardar igual la canción ahí, para copiarla después a mano?')
            if r != QtWidgets.QMessageBox.Yes: return
            destino = pathlib.Path(d)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: dd, est = self.en_espera('Exportando para Ultimate Edition…', lambda: ue_export.exportar(self.info, self.plantilla, destino, self.sid, self.plan))
        except Exception as ex: QtWidgets.QApplication.restoreOverrideCursor(); QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo exportar: %r' % ex); return
        QtWidgets.QApplication.restoreOverrideCursor()
        self.sucio = False                                     # la carpeta exportada se puede reabrir
        if instalado: aj = _a.cargar_ajustes(); aj['ue_juego'] = d; _a.guardar_ajustes(aj)
        lineas = ['Canción para Ultimate Edition exportada en', str(dd), '',
                  f"Cámaras: {est['cortes']} · loops de banda: {est['cambios_loop']} · lipsync: {est['tramos_cara']}"]
        if est.get('embebidas'): lineas.append('Animaciones de World Tour o Rock Band 3 adentro de la canción: %d' % est['embebidas'])
        if est.get('sin_escenas'): lineas.append('Escenas de video y efectos de escena: %d. Este formato no los lleva: exportala a la carpeta de Mods para verlos.' % est['sin_escenas'])
        lineas += ['', 'Cerrá el juego si está abierto y entrá desde su launcher: la canción está en Quickplay+, en «Descarga de contenido».' if instalado else
                   'Copiá la carpeta entera, sin cambiarle el nombre, a userdata\\0000000000000000\\41560883\\00000002 del juego.']
        QtWidgets.QMessageBox.information(self, 'Editor', '\n'.join(lineas))

    def exportar_stagetour(self):
        '''Chart y audio para Stage Tour con el mod Stage Tour Enhanced (carga canciones de Clone Hero de la carpeta CustomSongs del juego).'''
        import stagetour_export
        ini = stagetour_export.carpeta_por_defecto()
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de canciones de Stage Tour Enhanced (Stage Tour\\CustomSongs)', str(ini or ''))
        if not d: return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: dd, est = self.en_espera('Exportando para Stage Tour…', lambda: stagetour_export.exportar(self.info, self.plan, d))
        except Exception as ex: QtWidgets.QApplication.restoreOverrideCursor(); QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo exportar: %r' % ex); return
        QtWidgets.QApplication.restoreOverrideCursor()
        QtWidgets.QMessageBox.information(self, 'Editor', '\n'.join(['Canción para Stage Tour exportada en', str(dd), '',
            'Chart: ' + ('el original de la canción' if est['chart'] == 'original' else 'armado desde el chart de WoR'),
            'Audio: ' + ', '.join(est['audio']),
            'Stage Tour arma sus propias cámaras, luces y animaciones: la performance del Studio no viaja.']))

    def exportar(self):
        """A la carpeta que elija el usuario (la de Mods del juego); si elige la del juego, como contenido descargable."""
        if self.plan.get('oficial'): return self.exportar_oficial()
        import ue_export
        d = self.destino('wor')
        if not d: return
        if ue_export.carpeta_dlc(d): return self.exportar_ue(d)
        ya = pathlib.Path(d) / self.sid; mod = self.info.get('mod')
        if ya.is_dir() and not (mod and pathlib.Path(mod).resolve() == ya.resolve()):
            if QtWidgets.QMessageBox.question(self, 'Editor', 'En esa carpeta ya está esta canción. ¿Reemplazarla?') != QtWidgets.QMessageBox.Yes: return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: dd, est = self.en_espera('Exportando para Ultimate Edition…', lambda: rb3_pak.exportar(self.info, self.plantilla, d, self.sid, self.plan))
        except Exception as ex:
            QtWidgets.QApplication.restoreOverrideCursor(); reg = _registrar_error_exportar(self)
            QtWidgets.QMessageBox.warning(self, 'Editor', 'No se pudo exportar: %r' % ex + ('\n\nDetalle guardado en:\n%s' % reg if reg else '')); return
        QtWidgets.QApplication.restoreOverrideCursor()
        self.sucio = False
        detalles = [
            'Canción para Ultimate Edition exportada en', str(dd), '',
            f"Cámaras: {est['cortes']} · loops de banda: {est['cambios_loop']} · lipsync: {est['tramos_cara']}",
        ]
        avisos = (
            ('cortes_respaldo', 'Cortes de escenario añadidos en huecos del PERF'),
            ('cam_fuera_omitidas', 'Tomas fuera del escenario'),
            ('cam_sin_cuerpo_omitidas', 'Tomas sin animación de cuerpo compatible'),
            ('loops_reemplazados', 'Loops sustituidos por el límite de precarga por músico'),
        )
        detalles.extend(f'{nombre}: {est[clave]}' for clave, nombre in avisos if est.get(clave))
        if est.get('escenas'): detalles.append('Escenas de video: %d. Se ven en la versión de Ultimate Edition que las carga.' % est['escenas'])
        if 'audio' not in est:
            detalles.append('Audio: ' + est.get('audio_error', 'no generado'))
        QtWidgets.QMessageBox.information(self, 'Editor', '\n'.join(detalles))
