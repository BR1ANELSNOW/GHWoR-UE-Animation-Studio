"""Dibujos propios para los efectos 3D de escena: se dibujan aca (o se trae una imagen) y el efecto «Dibujo propio» los pone en la sala.

Se guardan en el plan: plan['dibujos'] = {nombre: PNG con transparencia}. Al exportar (efectos_escena), cada color del dibujo se lleva al color mas
parecido de la paleta de las escenas (16 colores) y cada mancha de color se vuelve una pieza plana con volumen."""
import io

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

LADO = 512          # el dibujo es de 512 x 512


def colores():
    """Los 16 colores de la paleta (el del medio del degrade de cada uno)."""
    import formas3d as F
    return [tuple(int((a + b) / 2) for a, b in zip(x, y)) for x, y in F.PALETA]


def capas(png):
    """[(indice de color, mascara 0/255)] del dibujo, cada pixel al color de la paleta mas parecido (los transparentes no cuentan)."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert('RGBA'); im.thumbnail((LADO, LADO)); a = np.asarray(im).astype(int)
    lleno = a[..., 3] > 110; cs = np.array(colores()); d = ((a[..., None, :3] - cs[None, None]) ** 2).sum(-1); cual = d.argmin(-1)
    out = []
    for i in range(len(cs)):
        m = lleno & (cual == i)
        if m.sum() >= 30: out.append((i, (m * 255).astype(np.uint8)))
    return out


def forma(png, alto, grosor=.06):
    """La pieza 3D de un dibujo, de ese alto en metros, centrada; cada color un poco mas adelante que el anterior para que no se pisen."""
    import formas3d as F
    cs = capas(png)
    if not cs: raise ValueError('El dibujo está vacío.')
    h = max(m.shape[0] for _, m in cs); piezas = []
    for j, (i, m) in enumerate(cs):
        try: P, T, I = F.de_mascara(m, alto * m.shape[0] / h, i, grosor, None, 1.2)
        except ValueError: continue
        P = np.asarray(P, float).copy(); P[:, 2] += j * .012; piezas.append((P, T, I))
    if not piezas: raise ValueError('El dibujo está vacío.')
    return F.unir(*piezas)


HERRAMIENTAS = (('pincel', '🖌', 'Pincel: trazo suave'), ('lapiz', '✏', 'Lápiz: trazo duro, sin suavizar'), ('goma', '🧽', 'Goma: borra (deja transparente)'),
                ('linea', '╱', 'Línea recta: apretá y arrastrá'), ('rect', '▭', 'Rectángulo: apretá y arrastrá (Shift: cuadrado)'), ('elipse', '◯', 'Elipse: apretá y arrastrá (Shift: círculo)'),
                ('balde', '🪣', 'Balde: rellena la zona del mismo color'), ('spray', '💨', 'Aerosol: puntitos'), ('texto', 'A', 'Texto: escribilo abajo y hacé clic donde va'),
                ('gotero', '💧', 'Cuentagotas: toma el color del dibujo'))


def rellenar(img, x, y, color):
    """Balde: pinta la zona conectada del mismo color (con un poco de tolerancia) desde (x, y)."""
    w, h = img.width(), img.height()
    if not (0 <= x < w and 0 <= y < h): return
    im = img.convertToFormat(QtGui.QImage.Format_RGBA8888); a = np.frombuffer(im.constBits(), np.uint8).reshape(h, im.bytesPerLine() // 4, 4)[:, :w].astype(int)
    base = a[y, x]; parecido = (np.abs(a - base).sum(-1) <= 60)
    if base[3] < 20: parecido = a[..., 3] < 20          # transparente: todo lo transparente vecino
    hecho = np.zeros((h, w), bool); pila = [(x, y)]
    while pila:
        cx, cy = pila.pop()
        if hecho[cy, cx] or not parecido[cy, cx]: continue
        x0 = cx
        while x0 > 0 and parecido[cy, x0 - 1] and not hecho[cy, x0 - 1]: x0 -= 1
        x1 = cx
        while x1 < w - 1 and parecido[cy, x1 + 1] and not hecho[cy, x1 + 1]: x1 += 1
        hecho[cy, x0:x1 + 1] = True
        for ny in (cy - 1, cy + 1):
            if 0 <= ny < h:
                fila = parecido[ny, x0:x1 + 1] & ~hecho[ny, x0:x1 + 1]
                if fila.any():
                    idx = np.flatnonzero(fila); cortes = np.flatnonzero(np.diff(idx) > 1)
                    for k in np.concatenate(([idx[0]], idx[cortes + 1])): pila.append((x0 + int(k), ny))
    out = a.astype(np.uint8); out[hecho] = (color.red(), color.green(), color.blue(), 255)
    q = QtGui.QImage(np.ascontiguousarray(out).data, w, h, w * 4, QtGui.QImage.Format_RGBA8888).convertToFormat(QtGui.QImage.Format_ARGB32)
    p = QtGui.QPainter(img); p.setCompositionMode(QtGui.QPainter.CompositionMode_Source); p.drawImage(0, 0, q); p.end()


class Lienzo(QtWidgets.QWidget):
    cambio = QtCore.Signal()
    color_tomado = QtCore.Signal(QtGui.QColor)

    def __init__(self, minimo=LADO):
        super().__init__(); self.img = QtGui.QImage(LADO, LADO, QtGui.QImage.Format_ARGB32); self.img.fill(QtCore.Qt.transparent)
        self.color = QtGui.QColor(*colores()[1]); self.ancho = 18; self.herr = 'pincel'; self.relleno = False; self.texto = 'Woo Hoo!'; self.fuente = QtGui.QFont('Arial Black')
        self._ult = None; self._ini = None; self._hist = []; self._rehacer = []; self.setMinimumSize(minimo, minimo); self.setCursor(QtCore.Qt.CrossCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

    # compatibilidad con el dialogo viejo
    @property
    def goma(self): return self.herr == 'goma'
    @goma.setter
    def goma(self, v): self.herr = 'goma' if v else ('pincel' if self.herr == 'goma' else self.herr)

    def sizeHint(self): return QtCore.QSize(LADO, LADO)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return w
    def _escala(self): return min(self.width(), self.height()) / LADO
    def _punto(self, p): s = self._escala(); return QtCore.QPointF(p.x() / s, p.y() / s)

    def paintEvent(self, e):
        q = QtGui.QPainter(self); s = self._escala(); r = QtCore.QRectF(0, 0, LADO * s, LADO * s)
        for y in range(0, int(r.height()), 16):          # cuadriculado: lo transparente
            for x in range(0, int(r.width()), 16): q.fillRect(x, y, 16, 16, QtGui.QColor(58, 60, 70) if (x // 16 + y // 16) % 2 else QtGui.QColor(44, 46, 54))
        q.drawImage(r, self.img)
        if self._ini is not None and self._ult is not None and self.herr in ('linea', 'rect', 'elipse'):          # la forma mientras se arrastra
            q.scale(s, s); self._forma(q, self._ini, self._ult); q.resetTransform()
        q.setPen(QtGui.QColor(120, 120, 140)); q.drawRect(r.adjusted(0, 0, -1, -1))

    def guardar_paso(self): self._hist.append(self.img.copy()); self._hist = self._hist[-40:]; self._rehacer = []

    def deshacer(self):
        if self._hist: self._rehacer.append(self.img.copy()); self.img = self._hist.pop(); self.update(); self.cambio.emit()

    def rehacer(self):
        if self._rehacer: self._hist.append(self.img.copy()); self.img = self._rehacer.pop(); self.update(); self.cambio.emit()

    def _lapiz(self, q):
        q.setRenderHint(QtGui.QPainter.Antialiasing, self.herr != 'lapiz')
        if self.herr == 'goma': q.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
        q.setPen(QtGui.QPen(self.color, self.ancho, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap if self.herr != 'lapiz' else QtCore.Qt.SquareCap, QtCore.Qt.RoundJoin))

    def _forma(self, q, a, b):
        self._lapiz(q); q.setBrush(self.color if self.relleno else QtCore.Qt.NoBrush)
        if self.herr == 'linea': q.drawLine(a, b); return
        r = QtCore.QRectF(a, b).normalized()
        if QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.ShiftModifier: m = max(r.width(), r.height()); r = QtCore.QRectF(a, QtCore.QSizeF(m if b.x() >= a.x() else -m, m if b.y() >= a.y() else -m)).normalized()
        q.drawRect(r) if self.herr == 'rect' else q.drawEllipse(r)

    def mousePressEvent(self, e):
        if e.button() != QtCore.Qt.LeftButton: return
        p = self._punto(e.position()); x, y = int(p.x()), int(p.y())
        if self.herr == 'gotero':
            if 0 <= x < LADO and 0 <= y < LADO:
                c = self.img.pixelColor(x, y)
                if c.alpha() > 20: c.setAlpha(255); self.color = c; self.color_tomado.emit(c)
            return
        self.guardar_paso()
        if self.herr == 'balde': rellenar(self.img, x, y, self.color); self.update(); self.cambio.emit(); return
        if self.herr == 'texto':
            q = QtGui.QPainter(self.img); q.setRenderHint(QtGui.QPainter.Antialiasing); f = QtGui.QFont(self.fuente); f.setPixelSize(max(8, self.ancho * 3)); q.setFont(f)
            q.setPen(self.color); q.drawText(p, self.texto); q.end(); self.update(); self.cambio.emit(); return
        self._ini = self._ult = p
        if self.herr in ('pincel', 'lapiz', 'goma', 'spray'): self._trazo(p)

    def mouseMoveEvent(self, e):
        if self._ult is None: return
        p = self._punto(e.position())
        if self.herr in ('linea', 'rect', 'elipse'): self._ult = p; self.update(); return
        self._trazo(p); self._ult = p

    def mouseReleaseEvent(self, e):
        if self._ini is not None and self.herr in ('linea', 'rect', 'elipse'):
            q = QtGui.QPainter(self.img); self._forma(q, self._ini, self._punto(e.position())); q.end(); self.update()
        if self._ini is not None: self.cambio.emit()
        self._ult = self._ini = None

    def _trazo(self, p):
        q = QtGui.QPainter(self.img)
        if self.herr == 'spray':
            r = np.random.default_rng(); q.setPen(QtCore.Qt.NoPen); q.setBrush(self.color)
            for _ in range(max(6, self.ancho)):
                ang, d = r.uniform(0, 6.283), self.ancho * np.sqrt(r.uniform()); q.drawEllipse(QtCore.QPointF(p.x() + d * np.cos(ang), p.y() + d * np.sin(ang)), 1.2, 1.2)
        else: self._lapiz(q); q.drawLine(self._ult, p)
        q.end(); self.update()

    def limpiar(self): self.guardar_paso(); self.img.fill(QtCore.Qt.transparent); self.update(); self.cambio.emit()

    def espejar(self):
        self.guardar_paso(); self.img = self.img.mirrored(True, False); self.update(); self.cambio.emit()

    def poner_imagen(self, im):
        self.guardar_paso(); im = im.convertToFormat(QtGui.QImage.Format_ARGB32).scaled(LADO, LADO, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        self.img.fill(QtCore.Qt.transparent); q = QtGui.QPainter(self.img); q.drawImage((LADO - im.width()) // 2, (LADO - im.height()) // 2, im); q.end(); self.update(); self.cambio.emit()

    def png(self):
        b = QtCore.QBuffer(); b.open(QtCore.QIODevice.WriteOnly); self.img.save(b, 'PNG'); return bytes(b.data())


class Herramientas(QtWidgets.QWidget):
    """Las herramientas estilo Paint para un Lienzo: herramienta, colores de la paleta del juego, grosor, relleno, texto y fuente, deshacer/rehacer."""

    def __init__(self, lienzo, columnas=5):
        super().__init__(); self.lienzo = lienzo; d = QtWidgets.QVBoxLayout(self); d.setContentsMargins(0, 0, 0, 0); d.setSpacing(5)
        d.addWidget(QtWidgets.QLabel('Herramienta'))
        g = QtWidgets.QGridLayout(); g.setSpacing(3); d.addLayout(g); self._herr = {}; grupo = QtWidgets.QButtonGroup(self); grupo.setExclusive(True)
        for i, (k, ic, tip) in enumerate(HERRAMIENTAS):
            b = QtWidgets.QToolButton(); b.setText(ic); b.setToolTip(tip); b.setCheckable(True); b.setFixedSize(34, 34); b.setStyleSheet('font-size:16px')
            b.clicked.connect(lambda _=False, k=k: self.herramienta(k)); grupo.addButton(b); g.addWidget(b, i // columnas, i % columnas); self._herr[k] = b
        self._herr['pincel'].setChecked(True)
        self.ayuda = QtWidgets.QLabel(HERRAMIENTAS[0][2]); self.ayuda.setWordWrap(True); self.ayuda.setStyleSheet('color:#8d93a5'); d.addWidget(self.ayuda)
        d.addWidget(QtWidgets.QLabel('Colores (los de las escenas del juego)'))
        g = QtWidgets.QGridLayout(); g.setSpacing(3); d.addLayout(g); self._botones = []
        for i, c in enumerate(colores()):
            b = QtWidgets.QPushButton(); b.setFixedSize(26, 26); b.setCheckable(True); b.setStyleSheet('QPushButton{background:rgb(%d,%d,%d);border:2px solid #333} QPushButton:checked{border:3px solid #fff}' % c)
            b.clicked.connect(lambda _=False, c=c, b=b: self.elegir(c, b)); g.addWidget(b, i // 8, i % 8); self._botones.append(b)
        self._botones[1].setChecked(True)
        f = QtWidgets.QFormLayout(); d.addLayout(f)
        self.ancho = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.ancho.setRange(1, 80); self.ancho.setValue(lienzo.ancho); self.ancho.valueChanged.connect(lambda v: setattr(self.lienzo, 'ancho', v)); f.addRow('Grosor', self.ancho)
        self.relleno = QtWidgets.QCheckBox('Formas rellenas'); self.relleno.toggled.connect(lambda v: setattr(self.lienzo, 'relleno', v)); f.addRow('', self.relleno)
        self.texto = QtWidgets.QLineEdit(lienzo.texto); self.texto.textChanged.connect(lambda t: setattr(self.lienzo, 'texto', t)); f.addRow('Texto', self.texto)
        self.fuente = QtWidgets.QFontComboBox(); self.fuente.setCurrentFont(lienzo.fuente); self.fuente.currentFontChanged.connect(lambda fu: setattr(self.lienzo, 'fuente', fu)); f.addRow('Fuente', self.fuente)
        h = QtWidgets.QHBoxLayout(); d.addLayout(h)
        for txt, fn, tip in (('↶', lienzo.deshacer, 'Deshacer'), ('↷', lienzo.rehacer, 'Rehacer'), ('⇋', lienzo.espejar, 'Espejar el dibujo'), ('🗑', lienzo.limpiar, 'Borrar todo')):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); h.addWidget(b)
        lienzo.color_tomado.connect(self._tomado)

    def herramienta(self, k):
        self.lienzo.herr = k; self._herr[k].setChecked(True); self.ayuda.setText(next(t for kk, _, t in HERRAMIENTAS if kk == k))

    def elegir(self, c, b):
        for x in self._botones: x.setChecked(x is b)
        self.lienzo.color = QtGui.QColor(*c)
        if self.lienzo.herr in ('goma', 'gotero'): self.herramienta('pincel')

    def _tomado(self, c):
        cs = colores(); i = min(range(len(cs)), key=lambda j: sum((a - b) ** 2 for a, b in zip(cs[j], (c.red(), c.green(), c.blue()))))
        self.elegir(cs[i], self._botones[i]); self.herramienta('pincel')


def previa_pixmap(png, lado=200):
    """El dibujo con los colores de la paleta, como va a salir en el juego."""
    cs = colores(); img = np.zeros((LADO, LADO, 4), np.uint8)
    for i, m in capas(png): img[:m.shape[0], :m.shape[1]][m > 0] = cs[i] + (255,)
    q = QtGui.QImage(img.data, LADO, LADO, LADO * 4, QtGui.QImage.Format_RGBA8888).copy()
    return QtGui.QPixmap.fromImage(q).scaled(lado, lado, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)


class Dibujar(QtWidgets.QDialog):
    """Dibujar (o traer una imagen) y guardarlo con un nombre en los dibujos de la cancion."""

    def __init__(self, padre, nombre='', png=None):
        super().__init__(padre); self.setWindowTitle('Dibujo para un efecto'); l = QtWidgets.QHBoxLayout(self)
        self.lienzo = Lienzo(); l.addWidget(self.lienzo, 1)
        if png: self.lienzo.poner_imagen(QtGui.QImage.fromData(png)); self.lienzo._hist = []
        d = QtWidgets.QVBoxLayout(); l.addLayout(d)
        self.herr = Herramientas(self.lienzo); d.addWidget(self.herr)
        b = QtWidgets.QPushButton('🖼  Traer una imagen…'); b.setToolTip('Pone una imagen tuya (PNG con transparencia es lo mejor); sus colores se llevan a los de la paleta'); b.clicked.connect(self.traer); d.addWidget(b)
        d.addWidget(QtWidgets.QLabel('Así queda en el juego (colores de la paleta):'))
        self.vista = QtWidgets.QLabel(); self.vista.setFixedSize(200, 200); self.vista.setStyleSheet('background:#222'); d.addWidget(self.vista)
        self.lienzo.cambio.connect(self.previa)
        f2 = QtWidgets.QFormLayout(); d.addLayout(f2); self.nombre = QtWidgets.QLineEdit(nombre or 'Mi dibujo'); f2.addRow('Nombre', self.nombre)
        d.addStretch(1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); d.addWidget(bb)
        self.previa()

    def traer(self):
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Imagen para el efecto', '', 'Imágenes (*.png *.jpg *.jpeg *.bmp *.webp)')
        if f:
            im = QtGui.QImage(f)
            if im.isNull(): QtWidgets.QMessageBox.warning(self, self.windowTitle(), 'No pude abrir esa imagen.'); return
            self.lienzo.poner_imagen(im)

    def previa(self): self.vista.setPixmap(previa_pixmap(self.lienzo.png()))

    def resultado(self): return (self.nombre.text().strip() or 'Mi dibujo'), self.lienzo.png()
