"""Dialogo para crear/ajustar una camara propia a partir de una camara nativa."""
import pathlib, struct

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

import camaras, core
import editor_ui as UI
import ska_wt2wor as S


class Trayecto(QtWidgets.QWidget):
    """Recorrido de la camara visto desde arriba, de lado y de frente (en el sistema del padre de la camara)."""
    def __init__(self):
        super().__init__(); self.pts = np.zeros((0, 3)); self.setMinimumHeight(150)

    def poner(self, pts): self.pts = pts; self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); p.fillRect(self.rect(), QtGui.QColor(24, 26, 31))
        if not len(self.pts): return
        w = self.width() / 3.0; lo = self.pts.min(0); hi = self.pts.max(0); span = max(float((hi - lo).max()), 0.5)
        for n, (a, b, nom) in enumerate(((0, 1, 'XY'), (0, 2, 'XZ'), (1, 2, 'YZ'))):
            x0 = n * w + 8; sc = (w - 16) / span; cy = self.height() - 10
            p.setPen(QtGui.QColor(90, 95, 110)); p.drawText(int(x0), 14, nom); p.drawRect(int(x0 - 4), 18, int(w - 8), self.height() - 24)
            pts = [(x0 + (q[a] - lo[a]) * sc, cy - (q[b] - lo[b]) * sc) for q in self.pts]
            p.setPen(QtGui.QPen(QtGui.QColor('#ff6ad5'), 2))
            for i in range(len(pts) - 1): p.drawLine(QtCore.QPointF(*pts[i]), QtCore.QPointF(*pts[i + 1]))
            if pts: p.setBrush(QtGui.QColor('#6ab04c')); p.drawEllipse(QtCore.QPointF(*pts[0]), 4, 4); p.setBrush(QtGui.QColor('#d9534f')); p.drawEllipse(QtCore.QPointF(*pts[-1]), 4, 4)
        p.end()


class CamaraPropiaDialog(QtWidgets.QDialog):
    def __init__(self, padre, previo=None):
        super().__init__(padre); self.setWindowTitle('Cámara propia'); self.resize(900, 640)
        self.lib = core.Library(); self.base = None; self.dur = 4000
        v = QtWidgets.QHBoxLayout(self); izq = QtWidgets.QVBoxLayout(); v.addLayout(izq, 1)
        izq.addWidget(QtWidgets.QLabel('1) Elegí una cámara nativa como base (el recorrido y el giro vienen de ahí):'))
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('Filtrar por clave, juego o paquete…'); self.busca.textChanged.connect(self.filtrar); izq.addWidget(self.busca)
        self.lista = QtWidgets.QListWidget(); self.lista.currentItemChanged.connect(self.elegir); izq.addWidget(self.lista, 1)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: self.cams = sorted(camaras.lista_camaras(self.lib, ('Warriors',)), key=lambda x: (x[2] != 'Guitar Hero - Warriors of Rock', x[3], x[0]))
        finally: QtWidgets.QApplication.restoreOverrideCursor()
        self.filtrar()
        der = QtWidgets.QVBoxLayout(); v.addLayout(der, 1)
        self.nombre = QtWidgets.QLineEdit('mi_camara'); f = QtWidgets.QFormLayout(); f.addRow('Nombre:', self.nombre)
        self.sp = {}
        for k, (txt, lo, hi, paso) in {'dx': ('Desplazar X (m)', -20, 20, 0.05), 'dy': ('Desplazar Y (m)', -20, 20, 0.05), 'dz': ('Desplazar Z (m)', -20, 20, 0.05),
                                         'rx': ('Girar X (°)', -180, 180, 1), 'ry': ('Girar Y (°)', -180, 180, 1), 'rz': ('Girar Z (°)', -180, 180, 1), 'fov': ('Zoom (FOV ×)', 0.3, 3.0, 0.05)}.items():
            s = QtWidgets.QDoubleSpinBox(); s.setRange(lo, hi); s.setSingleStep(paso); s.setDecimals(2); s.setValue(1.0 if k == 'fov' else 0.0); s.valueChanged.connect(self.actualizar); f.addRow(txt, s); self.sp[k] = s
        der.addLayout(f)
        self.tray = Trayecto(); der.addWidget(self.tray)
        self.info = QtWidgets.QLabel('Los ejes son los de la cámara nativa: probalos en el juego y ajustá. Verde = inicio, rojo = fin.'); self.info.setWordWrap(True); der.addWidget(self.info)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); der.addWidget(bb)
        if previo:
            self.nombre.setText(previo[2]); p = previo[4]
            for k, s in self.sp.items(): s.setValue(p.get(k, s.value()))
            it = next((self.lista.item(i) for i in range(self.lista.count()) if self.lista.item(i).data(QtCore.Qt.UserRole) == p.get('base')), None)
            if it: self.lista.setCurrentItem(it)

    def filtrar(self, *_):
        q = self.busca.text().strip().lower().replace('0x', ''); self.lista.clear()
        for k, dur, juego, pk in self.cams:
            txt = '%s · %.1f s · %s · %s' % (__import__('nombres_es').nombre_vis(k), dur, juego.split(' (')[0].replace('Guitar Hero', 'GH'), pk)
            if q and q not in txt.lower(): continue
            it = QtWidgets.QListWidgetItem(txt); it.setData(QtCore.Qt.UserRole, k); self.lista.addItem(it)

    def elegir(self, it, _):
        if not it: return
        k = it.data(QtCore.Qt.UserRole); self.base = k; self.data = self.lib.read(k); self.dur = int(struct.unpack_from('>f', self.data, 0x28)[0] * 1000); self.actualizar()

    def params(self):
        return {k: s.value() for k, s in self.sp.items()} | {'base': self.base}

    def actualizar(self, *_):
        if self.base is None: return
        a = S.parse(self.data); tr = a.trans.get(1, {}); ts = sorted(tr)
        d = (self.sp['dx'].value(), self.sp['dy'].value(), self.sp['dz'].value())
        self.tray.poner(np.array([np.array(tr[t]) + d for t in ts]) if ts else np.zeros((0, 3)))
        self.info.setText('Cámara %08x · %.1f s · %d claves de posición. Los ejes son los de la cámara nativa; probalos en el juego y ajustá.' % (self.base, self.dur / 1000.0, len(ts)))

    def resultado(self):
        p = self.params(); ska = camaras.ajustar(self.data, (p['dx'], p['dy'], p['dz']), (p['rx'], p['ry'], p['rz']), p['fov'])
        return self.nombre.text().strip() or 'camara', ska, p, self.dur

    def accept(self):
        if self.base is None: QtWidgets.QMessageBox.information(self, 'Cámara propia', 'Elegí primero una cámara base de la lista.'); return
        super().accept()
