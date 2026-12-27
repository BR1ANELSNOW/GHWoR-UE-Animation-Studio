"""Pantalla para decirle al Studio donde esta la copia de Warriors of Rock (la primera vez que se abre, o desde «Carpeta del juego»).

La busca sola en los discos, muestra que encontro en cada copia y guarda la elegida en los ajustes ('root', 'mods', 'juego_elegido').
"""
import pathlib, threading

from PySide6 import QtCore, QtGui, QtWidgets

import core, juego

GRIS = '<span style="color:#8d93a5">%s</span>'


def contenido(carpeta):
    """(personajes, escenarios, canciones, [otros Guitar Hero al lado]) de una copia del juego."""
    import personajes, camara_real
    juego.fijar(carpeta); d = juego.datos_de(carpeta); j = d.parent
    z = [k for k, n in camara_real.zonas()]; c = sum(1 for x in (d / 'compressed' / 'songs').iterdir() if x.name.lower().endswith('_song.pak.xen'))
    otros = [x.name.split(' (')[0] for x in sorted(pathlib.Path(carpeta).iterdir()) if x.is_dir() and x != j and 'hero' in x.name.lower() and (x / 'data').is_dir()] if pathlib.Path(carpeta) == j.parent else []
    return len(personajes.disponibles()), len(z), c, otros


class PantallaJuego(QtWidgets.QWidget):
    elegido = QtCore.Signal(bool)          # True = quedo elegido un juego; False = seguir sin el
    encontrado = QtCore.Signal(str)
    termino = QtCore.Signal()

    def __init__(self, ajustes, guardar):
        super().__init__(); self.aj = ajustes; self.guardar = guardar; self.antes = juego.raiz(); self.cerrada = False
        l = QtWidgets.QVBoxLayout(self); l.addStretch(1)
        ic = QtWidgets.QLabel(); ic.setPixmap(QtGui.QPixmap(str(core.AQUI / 'data' / 'icon.png')).scaled(96, 96, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)); ic.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(ic)
        t = QtWidgets.QLabel('<h1>¿Dónde está tu GHWoR Ultimate Edition?</h1>'); t.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(t)
        t = QtWidgets.QLabel('Personajes, instrumentos, escenarios, cámaras, animaciones y luces se leen de ahí. La elegís una vez y queda guardada.'); t.setStyleSheet('color:#8d93a5'); t.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(t)
        m = QtWidgets.QWidget(); m.setMaximumWidth(860); c = QtWidgets.QVBoxLayout(m); l.addWidget(m, 0, QtCore.Qt.AlignHCenter); m.setMinimumWidth(860)
        self.estado = QtWidgets.QLabel('Buscando en tus discos…'); c.addWidget(self.estado)
        self.lista = QtWidgets.QListWidget(); self.lista.setMinimumHeight(150); self.lista.setStyleSheet('QListWidget::item { padding: 8px; }'); self.lista.setTextElideMode(QtCore.Qt.ElideMiddle); c.addWidget(self.lista)
        self.detalle = QtWidgets.QLabel(' '); self.detalle.setWordWrap(True); self.detalle.setMinimumHeight(44); c.addWidget(self.detalle)
        f = QtWidgets.QHBoxLayout(); f.addWidget(QtWidgets.QLabel('Carpeta Mods (opcional):')); self.mods = QtWidgets.QLineEdit(juego.mods() or ''); self.mods.setReadOnly(True); f.addWidget(self.mods, 1)
        b = QtWidgets.QPushButton('Cambiar…'); b.clicked.connect(self.elegir_mods); f.addWidget(b); c.addLayout(f)
        f = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton('Seguir sin el juego'); b.setToolTip('Solo se puede crear charts.'); b.setMinimumHeight(48); b.clicked.connect(self.seguir_sin); f.addWidget(b); f.addStretch(1)
        b = QtWidgets.QPushButton('📁   Elegir otra carpeta…'); b.setMinimumHeight(48); b.clicked.connect(self.otra); f.addWidget(b)
        self.usar = QtWidgets.QPushButton('Usar esta copia'); self.usar.setObjectName('export'); self.usar.setMinimumHeight(48); self.usar.setMinimumWidth(220); self.usar.setEnabled(False); self.usar.clicked.connect(self.aceptar); f.addWidget(self.usar); c.addLayout(f)
        l.addStretch(2)
        self.lista.currentItemChanged.connect(lambda *a: self.mostrar()); self.lista.itemDoubleClicked.connect(lambda it: self.aceptar())
        self.encontrado.connect(self.agregar); self.termino.connect(self.fin)
        self.solo = not juego.es_ue(self.antes)          # sin una Ultimate Edition elegida de antes: se marca la primera que aparezca
        if juego.datos_de(self.antes) is not None: self.agregar(self.antes)
        threading.Thread(target=self._buscar, daemon=True, name='buscar juego').start()

    def _avisar(self, señal, *a):
        try:
            if not self.cerrada: señal.emit(*a)
        except RuntimeError: self.cerrada = True          # la ventana ya no existe

    def _buscar(self):
        juego.buscar(avisar=lambda c: self._avisar(self.encontrado, c), parar=lambda: self.cerrada); self._avisar(self.termino)

    def fin(self):
        self.estado.setText('Copias encontradas en tus discos:' if self.lista.count() else 'No la encontré sola: elegí la carpeta con «Elegir otra carpeta…».')

    def agregar(self, c, elegir=False):
        c = str(pathlib.Path(c))
        if elegir: self.solo = False
        elif self.solo and juego.es_ue(c): elegir = True; self.solo = False
        for i in range(self.lista.count()):
            if self.lista.item(i).data(QtCore.Qt.UserRole).lower() == c.lower(): it = self.lista.item(i); break
        else: it = QtWidgets.QListWidgetItem(c); it.setData(QtCore.Qt.UserRole, c); self.lista.addItem(it)
        if elegir or self.lista.currentItem() is None: self.lista.setCurrentItem(it)

    def actual(self):
        it = self.lista.currentItem(); return it.data(QtCore.Qt.UserRole) if it is not None else None

    def mostrar(self):
        c = self.actual(); self.usar.setEnabled(False)
        if not c: return
        try: p, z, n, otros = contenido(c)
        except Exception as ex: self.detalle.setText('No se pudo leer esta copia: %s' % ex); return
        texto = 'Personajes: %d  ·  Escenarios: %d  ·  Canciones: %d' % (p, z, n)
        if not juego.es_ue(c): texto = 'Esta copia no es Ultimate Edition: no se ven las canciones ni los personajes importados con el launcher.' + chr(10) + texto
        if otros: texto += chr(10) + 'Animaciones también de: %s' % ', '.join(otros)
        if not p:
            texto += chr(10) + 'No se detectaron personajes; podés continuar y configurar la carpeta Mods más tarde.'
            import personajes
            errores = getattr(personajes, 'errores_lectura', lambda: [])()
            if errores: texto += chr(10) + 'Error al leer personajes: ' + errores[0]
            texto += chr(10) + 'Registro: ' + str(getattr(personajes, 'ruta_log', lambda: juego.AJUSTES.parent / 'personajes.log')())
        if not z: texto += chr(10) + 'No se detectaron escenarios; podés continuar con esta copia.'
        self.detalle.setText(texto); self.usar.setEnabled(True)

    def otra(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de GHWoR Ultimate Edition (la que tiene GHWoRRecomp.exe)', self.actual() or '')
        if not d: return
        c = juego.carpeta_para_elegir(d)
        if c is None: QtWidgets.QMessageBox.warning(self, 'GHWoR UE Animation Studio', 'En esa carpeta no está Warriors of Rock (falta data/compressed/ZONES o data/pak/archive).'); return
        self.agregar(c, True)

    def elegir_mods(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta Mods', self.mods.text())
        if not d: return
        import personajes
        self.mods.setText(d); self.aj['mods'] = d; self.aj['mods_root'] = str(self.actual()); self.guardar(self.aj); personajes.MODS = d; personajes.olvidar(); self.mostrar()

    def seguir_sin(self):
        self.cerrada = True; juego.fijar(self.antes); self.elegido.emit(False)

    def aceptar(self):
        c = self.actual()
        if not c or not self.usar.isEnabled(): return
        self.cerrada = True; juego.fijar(c); self.aj['root'] = c; self.aj['juego_elegido'] = True; self.aj['sin_ue'] = not juego.es_ue(c); self.guardar(self.aj); self.elegido.emit(True)
