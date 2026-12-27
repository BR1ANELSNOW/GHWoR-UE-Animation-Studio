"""Editor de las tomas de camara propias de los efectos de escena (efectos_escena.py), para la cancion abierta en el Studio.

Las tomas viven en el plan: plan['tomas_escena'] (se guardan con el proyecto y viajan al exportar a la carpeta Mods).
Cada toma: inicio y fin en ms de la cancion y sus puntos: [momento 0..1, donde esta la camara (x, y, z), adonde mira (x, y, z), campo visual, giro].
Ejes del juego: x a la derecha del publico, y para arriba, z hacia el publico; (0, 0, 0) es el lugar del cantante.
Mientras la ventana esta abierta, la vista 3D del Studio (modo Juego) muestra la toma que cae en el cabezal."""
import json, math, pathlib

import numpy as np
from PySide6 import QtCore, QtWidgets

COLUMNAS = ('Momento %', 'X', 'Altura', 'Distancia', 'Mira X', 'Mira altura', 'Mira distancia', 'Zoom (°)', 'Giro (°)')
AYUDA_COL = ('Dónde cae el punto dentro de la toma: 0 = al empezar, 100 = al terminar',
             'Cámara: metros a la derecha (+) o a la izquierda (−) del cantante, vistos desde el público', 'Cámara: metros de altura sobre el piso',
             'Cámara: metros hacia el público (+) o hacia atrás del escenario (−)', 'Adónde mira: derecha/izquierda', 'Adónde mira: altura', 'Adónde mira: hacia el público o hacia atrás',
             'Campo visual en grados: más chico = más cerca (zoom)', 'Inclinación de la cámara en grados')


def en(tomas, t):
    """(posicion, giro 3x3, campo visual) de la toma en t (ms), como la arma el juego; None si no hay toma."""
    for x in tomas:
        if x['a'] <= t < x['z'] and len(x['claves']) >= 2: return calcular(x['claves'], (t - x['a']) / max(1, x['z'] - x['a']))
    return None


def calcular(cl, u):
    """La misma cuenta que escena_objetos.Escena._toma: entre dos puntos, suave al salir y al llegar."""
    cl = sorted(cl, key=lambda k: k[0]); u = min(max(u, cl[0][0]), cl[-1][0])
    j = next((k for k in range(len(cl) - 1) if u <= cl[k + 1][0] + 1e-9), len(cl) - 2); x, y = cl[j], cl[j + 1]
    w = (u - x[0]) / max(1e-9, y[0] - x[0]); w = w * w * (3 - 2 * w)
    p = np.add(np.multiply(x[1], 1 - w), np.multiply(y[1], w)); q = np.add(np.multiply(x[2], 1 - w), np.multiply(y[2], w))
    f = q - p; f /= (np.linalg.norm(f) + 1e-9); r = np.cross([0, 1.0, 0], f); r /= (np.linalg.norm(r) + 1e-9)
    g = math.radians((x[4] if len(x) > 4 else 0) * (1 - w) + (y[4] if len(y) > 4 else 0) * w); h = np.cross(f, r)
    r, h = r * math.cos(g) + h * math.sin(g), h * math.cos(g) - r * math.sin(g)
    return p, np.stack([r, h, f], 1), float(x[3] * (1 - w) + y[3] * w)


class TomasEscena(QtWidgets.QDialog):
    def __init__(self, ed):
        super().__init__(ed); self.ed = ed; self.setWindowTitle('Cámaras de la escena'); self.resize(900, 560)
        self.tomas = ed.plan.setdefault('tomas_escena', []); self._llenando = False
        l = QtWidgets.QVBoxLayout(self)
        ayuda = QtWidgets.QLabel('Las cámaras propias de los efectos de escena: elegí una a la izquierda y cambiá sus puntos. Mientras tanto, en las demás partes siguen las cámaras de la canción. '
                                 'La vista 3D (modo Juego) muestra la toma que cae en el cabezal. Tip: acomodá la vista 3D libre como te guste y apretá «Copiar la vista 3D».')
        ayuda.setWordWrap(True); l.addWidget(ayuda)
        self.origen = QtWidgets.QLabel(); l.addWidget(self.origen)
        h = QtWidgets.QHBoxLayout(); l.addLayout(h, 1)
        iz = QtWidgets.QVBoxLayout(); h.addLayout(iz, 1)
        self.lista = QtWidgets.QListWidget(); self.lista.currentRowChanged.connect(self.elegir); iz.addWidget(self.lista, 1)
        for txt, fn, tip in (('➕  Toma en el cabezal', self.nueva, 'Agrega una toma de 2 segundos donde está el cabezal'),
                             ('🗑  Borrar la toma', self.borrar, 'Saca la toma elegida: ahí vuelven las cámaras originales de la canción'),
                             ('▶  Ir a la toma', self.ir, 'Lleva el cabezal al principio de la toma')):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); iz.addWidget(b)
        de = QtWidgets.QVBoxLayout(); h.addLayout(de, 3)
        f = QtWidgets.QHBoxLayout(); de.addLayout(f)
        self.ini, self.fin = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for n, s in (('Empieza (s)', self.ini), ('Termina (s)', self.fin)):
            s.setRange(0, 1000); s.setDecimals(2); s.setSingleStep(.1); s.valueChanged.connect(self.tiempos); f.addWidget(QtWidgets.QLabel(n)); f.addWidget(s)
        f.addStretch(1)
        self.tabla = QtWidgets.QTableWidget(0, len(COLUMNAS)); self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        for i, a in enumerate(AYUDA_COL): self.tabla.horizontalHeaderItem(i).setToolTip(a)
        self.tabla.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch); self.tabla.itemChanged.connect(self.celda); self.tabla.currentCellChanged.connect(lambda *a: self.ver_punto())
        de.addWidget(self.tabla, 1)
        b = QtWidgets.QHBoxLayout(); de.addLayout(b)
        for txt, fn, tip in (('➕  Punto', self.punto_nuevo, 'Agrega un punto a mitad de camino'), ('🗑  Punto', self.punto_borrar, 'Saca el punto elegido (quedan al menos dos)'),
                             ('📷  Copiar la vista 3D', self.copiar_vista, 'Pone en el punto elegido la cámara y el lugar adonde mira la vista 3D libre'),
                             ('👁  Ver el punto', self.ver_punto, 'Lleva el cabezal al momento del punto elegido')):
            x = QtWidgets.QPushButton(txt); x.setToolTip(tip); x.clicked.connect(fn); b.addWidget(x)
        b.addStretch(1)
        p = QtWidgets.QHBoxLayout(); l.addLayout(p)
        p.addStretch(1)
        x = QtWidgets.QPushButton('Listo'); x.setDefault(True); x.setToolTip('Los cambios ya quedan en la canción: se guardan con el proyecto y van al exportar'); x.clicked.connect(self.close); p.addWidget(x)
        ed.toma_escena = lambda t: en(self.tomas, t); self.origen_txt(); self.llenar_lista(0)

    # ---- lista de tomas
    def origen_txt(self): self.origen.setText('%d cámaras propias en esta canción' % len(self.tomas))

    def llenar_lista(self, fila):
        self.tomas.sort(key=lambda x: x['a']); self.lista.blockSignals(True); self.lista.clear()
        for i, x in enumerate(self.tomas): self.lista.addItem('%d · %.2f – %.2f s · %d puntos' % (i + 1, x['a'] / 1000, x['z'] / 1000, len(x['claves'])))
        self.lista.blockSignals(False); self.lista.setCurrentRow(min(fila, len(self.tomas) - 1)); self.elegir(self.lista.currentRow())

    def actual(self):
        i = self.lista.currentRow(); return self.tomas[i] if 0 <= i < len(self.tomas) else None

    def elegir(self, i):
        x = self.actual(); self._llenando = True
        for s, v in ((self.ini, x['a'] if x else 0), (self.fin, x['z'] if x else 0)): s.blockSignals(True); s.setValue(v / 1000); s.blockSignals(False)
        self.tabla.setRowCount(0)
        if x:
            for k in sorted(x['claves'], key=lambda k: k[0]):
                r = self.tabla.rowCount(); self.tabla.insertRow(r)
                for c, v in enumerate([k[0] * 100] + list(k[1]) + list(k[2]) + [k[3], k[4] if len(k) > 4 else 0]): self.tabla.setItem(r, c, QtWidgets.QTableWidgetItem('%g' % round(v, 3)))
        self._llenando = False; self.mover()

    def tocado(self):
        self.ed.sucio = True; self.origen_txt()
        v = getattr(self.ed, 'vista3d', None)
        if v is not None and hasattr(v, 'update'): v.update()

    def tiempos(self):
        x = self.actual()
        if not x: return
        x['a'], x['z'] = int(self.ini.value() * 1000), int(max(self.fin.value(), self.ini.value() + .1) * 1000); i = self.lista.currentRow()
        self.lista.item(i).setText('%d · %.2f – %.2f s · %d puntos' % (i + 1, x['a'] / 1000, x['z'] / 1000, len(x['claves']))); self.tocado()

    def nueva(self):
        t = int(getattr(self.ed.linea, 'play', 0)); self.tomas.append(dict(a=t, z=t + 2000, claves=[[0.0, [0.0, 3.0, 16.0], [0.0, 2.6, 0.0], 50.0], [1.0, [0.0, 2.8, 13.0], [0.0, 2.6, 0.0], 46.0]]))
        self.llenar_lista(next(i for i, x in enumerate(sorted(self.tomas, key=lambda x: x['a'])) if x['a'] == t)); self.tocado()

    def borrar(self):
        i = self.lista.currentRow()
        if 0 <= i < len(self.tomas): self.tomas.pop(i); self.llenar_lista(i); self.tocado()

    def ir(self):
        x = self.actual()
        if x: self.ed.linea.play = x['a']; self.mover()

    def mover(self):
        for f in ('buscar', 'seek'):
            if hasattr(self.ed, f):
                try: getattr(self.ed, f)(self.ed.linea.play)
                except Exception: pass
                break
        self.ed.linea.update()
        v = getattr(self.ed, 'vista3d', None)
        if v is not None and hasattr(v, 'update'): v.update()

    # ---- puntos
    def leer_tabla(self):
        x = self.actual()
        if not x: return
        cl = []
        for r in range(self.tabla.rowCount()):
            try: v = [float(self.tabla.item(r, c).text().replace(',', '.')) for c in range(len(COLUMNAS))]
            except (ValueError, AttributeError): return
            cl.append([min(max(v[0] / 100, 0), 1), v[1:4], v[4:7], min(max(v[7], 5), 120), v[8]])
        x['claves'] = sorted(cl, key=lambda k: k[0])

    def celda(self, *_):
        if self._llenando: return
        self.leer_tabla(); self.tocado()

    def fila(self): r = self.tabla.currentRow(); return r if r >= 0 else None

    def punto_nuevo(self):
        x = self.actual()
        if not x: return
        cl = sorted(x['claves'], key=lambda k: k[0]); r = self.fila(); r = min(r if r is not None else 0, len(cl) - 2)
        a, b = cl[r], cl[r + 1]; u = (a[0] + b[0]) / 2; p, R, fov = calcular(cl, u); mira = list(p + R[:, 2] * np.linalg.norm(np.subtract(a[2], a[1])))
        x['claves'] = cl + [[u, list(map(float, p)), list(map(float, mira)), fov, 0.0]]; self.elegir(self.lista.currentRow()); self.tocado()

    def punto_borrar(self):
        x = self.actual(); r = self.fila()
        if not x or r is None or len(x['claves']) <= 2: return
        x['claves'] = sorted(x['claves'], key=lambda k: k[0]); x['claves'].pop(r); self.elegir(self.lista.currentRow()); self.tocado()

    def copiar_vista(self):
        v = getattr(self.ed, 'vista3d', None); x = self.actual(); r = self.fila()
        if v is None or not x or r is None or not hasattr(v, 'obj'):
            QtWidgets.QMessageBox.information(self, self.windowTitle(), 'Elegí un punto de la tabla y acomodá la vista 3D en modo libre.'); return
        cx = v.obj + v.dist * np.array([math.cos(v.el) * math.sin(v.az), math.sin(v.el), math.cos(v.el) * math.cos(v.az)])
        x['claves'] = sorted(x['claves'], key=lambda k: k[0]); k = x['claves'][r]; k[1] = [round(float(c), 2) for c in cx]; k[2] = [round(float(c), 2) for c in v.obj]
        self.elegir(self.lista.currentRow()); self.tabla.setCurrentCell(r, 1); self.tocado()

    def ver_punto(self):
        x = self.actual(); r = self.fila()
        if not x or r is None: return
        k = sorted(x['claves'], key=lambda k: k[0])[r]; self.ed.linea.play = int(x['a'] + k[0] * (x['z'] - x['a'])); self.mover()

    def closeEvent(self, e):
        self.ed.toma_escena = None; v = getattr(self.ed, 'vista3d', None)
        if v is not None: v.update()
        super().closeEvent(e)
