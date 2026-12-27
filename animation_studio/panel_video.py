"""Panel derecho del editor, en dos pestañas:
- Letras y efectos: los efectos 3D de escena (efectos_escena.py). Cada uno puesto es un bloque en la fila 'efx' de la linea de tiempo (plan['efectos']).
  Las letras y los dibujos se pueden ubicar a gusto: arrastrando su recuadro en la vista 3D o con los numeros de 'Lugar' (parametro 'pos', lo respeta el export).
- Videoclips: las escenas de video (escenas_video.py), sus imagenes y los efectos del cubo y de la esfera (efectos_video.py).
Todo va dentro de un QScrollArea: lo que se muestra u oculta en el panel nunca cambia su altura minima (antes empujaba la linea de tiempo hacia abajo)."""
from PySide6 import QtCore, QtGui, QtWidgets

import escenas_video as EVD
import efectos_video as EF
import efectos_escena as EE

BOTONES = (('fondo', 'Fondo 360°'), ('solo', 'Solo'), ('flotar', 'Sphere'), ('flotar_largo', 'Sphere larga'), ('cubo', 'Cubo'))
GRUPOS = (('Letras', ('letras', 'letras_salta', 'letras_vuelan', 'estallido', 'pila', 'palabras', 'avion', 'blanco')),
          ('Efectos de escena', ('pintura', 'neon', 'arco', 'rayas', 'notas', 'humo', 'brillos', 'munecos', 'iconos', 'chispas', 'flechas', 'pared', 'ciudad', 'barras', 'monedas')),
          ('Sobre un músico', ('estelas', 'cinta_guitarra', 'luz_manos', 'cintas', 'chispazo', 'captura')),
          ('Tuyo', ('dibujo',)))
COLOR_EFX = '#f7b538'          # el mismo de la fila 'efx' de la linea de tiempo


def _scroll(w):
    """La pestaña con barra vertical; nada de adentro puede pedir mas ancho que el panel (si no, los textos se cortan a la derecha)."""
    for c in w.findChildren(QtWidgets.QLabel): c.setWordWrap(True)
    for c in w.findChildren(QtWidgets.QAbstractButton):
        if not isinstance(c, QtWidgets.QToolButton) and c.minimumWidth() == 0 and c.maximumWidth() > 1000: c.setMinimumWidth(30)
    for c in w.findChildren(QtWidgets.QComboBox): c.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon); c.setMinimumContentsLength(6)
    for c in w.findChildren(QtWidgets.QAbstractSpinBox): c.setMinimumWidth(48)
    s =QtWidgets.QScrollArea(); s.setWidgetResizable(True); s.setFrameShape(QtWidgets.QFrame.NoFrame); s.setWidget(w)
    s.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); return s


def _ayuda(t):
    x = QtWidgets.QLabel(t); x.setWordWrap(True); x.setStyleSheet('color:#a9afc0; background:#20232c; border-radius:6px; padding:6px'); return x


def _reloj(ms): return '%d:%05.2f' % (int(ms) // 60000, ms / 1000.0 % 60)


class PanelVideo(QtWidgets.QFrame):
    def __init__(self, ed):
        super().__init__(); self.ed = ed; self.setObjectName('panel'); self._firma = None; self._minis = {}; self._firma_ef = None
        raiz = QtWidgets.QVBoxLayout(self); raiz.setContentsMargins(4, 4, 4, 4)
        b = QtWidgets.QPushButton('❓  Tutorial: cómo se usa el editor'); b.setToolTip('Guía paso a paso para quien nunca animó nada'); b.clicked.connect(self.tutorial); raiz.addWidget(b)
        self.tabs = QtWidgets.QTabWidget(); raiz.addWidget(self.tabs, 1); self.setMinimumHeight(0)
        self._armar_efectos(); self._armar_dibujar(); self._armar_videoclips()
        self._tipo_elegido(); self.ef_llenar()
        self.actualizar()

    # ================= pestaña 1: letras y efectos 3D
    def _armar_efectos(self):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); l.setContentsMargins(6, 6, 6, 6); l.setSpacing(6)
        l.addWidget(_ayuda('<b>Cómo se usa:</b> 1) elegí una letra o un efecto. 2) Mové el cabezal (la línea blanca) adonde tiene que aparecer. 3) Apretá <b>Poner</b>.<br>'
                           'Queda como bloque amarillo en la fila <b>«Letras y efectos 3D»</b> de la línea de tiempo: arrastralo para moverlo, estiralo del borde, Supr lo borra. '
                           'Las letras y los dibujos se ubican a gusto arrastrando su recuadro en la vista 3D.'))
        t = QtWidgets.QLabel('1 · Qué poner'); t.setObjectName('titulo'); l.addWidget(t)
        self.ef_tipo = QtWidgets.QListWidget(); self.ef_tipo.setMinimumHeight(170)
        def item(k):
            it = QtWidgets.QListWidgetItem('   ' + EE.EFECTOS[k][0]); it.setData(QtCore.Qt.UserRole, k); it.setToolTip(EE.EFECTOS[k][1]); self.ef_tipo.addItem(it)
        for nombre, tipos in GRUPOS:
            it = QtWidgets.QListWidgetItem(nombre.upper()); it.setFlags(QtCore.Qt.NoItemFlags); f = it.font(); f.setBold(True); it.setFont(f); it.setForeground(QtGui.QColor(COLOR_EFX)); self.ef_tipo.addItem(it)
            for k in tipos:
                if k in EE.EFECTOS: item(k)
        for k in EE.ORDEN:                      # por si se agrega uno nuevo y no esta en GRUPOS
            if not any(k in tp for _, tp in GRUPOS): item(k)
        self.ef_tipo.setCurrentRow(1); self.ef_tipo.currentRowChanged.connect(self._tipo_elegido); self.ef_tipo.itemDoubleClicked.connect(lambda *_: self.ef_poner())
        l.addWidget(self.ef_tipo, 2)
        self.ef_desc = QtWidgets.QLabel(''); self.ef_desc.setWordWrap(True); self.ef_desc.setMinimumHeight(48); self.ef_desc.setAlignment(QtCore.Qt.AlignTop); l.addWidget(self.ef_desc)
        h = QtWidgets.QHBoxLayout(); self.nuevo_texto_lab = QtWidgets.QLabel('Texto:'); h.addWidget(self.nuevo_texto_lab)
        self.nuevo_texto = QtWidgets.QLineEdit(); self.nuevo_texto.setPlaceholderText('Lo que dicen las letras'); h.addWidget(self.nuevo_texto, 1); l.addLayout(h)
        self.ef_cam = QtWidgets.QCheckBox('Con su cámara'); self.ef_cam.setToolTip('Le suma la cámara pensada para ese efecto; después la podés cambiar en «Cámaras de la escena»'); l.addWidget(self.ef_cam)
        t = QtWidgets.QLabel('2 · Dónde'); t.setObjectName('titulo'); l.addWidget(t)
        self.donde = QtWidgets.QLabel(''); l.addWidget(self.donde)
        self.b_poner = QtWidgets.QPushButton('➕  Poner en el cabezal'); self.b_poner.setMinimumHeight(34)
        self.b_poner.setStyleSheet('QPushButton{background:%s; color:#15161a; font-weight:bold; border-radius:6px} QPushButton:hover{background:#ffc95a}' % COLOR_EFX)
        self.b_poner.setToolTip('Pone lo elegido donde está el cabezal (también: doble clic en la lista)'); self.b_poner.clicked.connect(self.ef_poner); l.addWidget(self.b_poner)
        self.lista_tit = QtWidgets.QLabel('3 · Lo que pusiste'); self.lista_tit.setObjectName('titulo'); l.addWidget(self.lista_tit)
        self.ef_lista = QtWidgets.QListWidget(); self.ef_lista.setMinimumHeight(120); self.ef_lista.currentRowChanged.connect(self.ef_elegir); l.addWidget(self.ef_lista, 1)
        self.ef_vacio = QtWidgets.QLabel('Todavía no pusiste nada.'); self.ef_vacio.setStyleSheet('color:#8d93a5'); l.addWidget(self.ef_vacio)
        # lo elegido: se edita aca (el recuadro siempre ocupa su lugar dentro del scroll)
        self.caja = QtWidgets.QGroupBox('Elegido'); f = QtWidgets.QFormLayout(self.caja); l.addWidget(self.caja)
        self.ef_texto = QtWidgets.QLineEdit(); self.ef_texto.setPlaceholderText('Texto del efecto'); self.ef_texto.editingFinished.connect(lambda: self.ef_cambiar('texto', self.ef_texto.text()))
        self.ef_color = QtWidgets.QComboBox()
        for k, n in EE.COLORES.items(): self.ef_color.addItem(n, k)
        self.ef_color.activated.connect(lambda i: self.ef_cambiar('color', self.ef_color.itemData(i)))
        self.ef_quien = QtWidgets.QComboBox()
        for k, n in EE.QUIEN.items(): self.ef_quien.addItem(n, k)
        self.ef_quien.activated.connect(lambda i: self.ef_cambiar('quien', self.ef_quien.itemData(i)))
        self.ef_lado = QtWidgets.QComboBox(); self.ef_lado.addItem('Izquierda', 'izq'); self.ef_lado.addItem('Derecha', 'der'); self.ef_lado.activated.connect(lambda i: self.ef_cambiar('lado', self.ef_lado.itemData(i)))
        self.ef_img = QtWidgets.QComboBox(); self.ef_img.activated.connect(lambda i: self.ef_cambiar('imagen', self.ef_img.itemData(i)))
        self.ef_img_w = QtWidgets.QWidget(); hh = QtWidgets.QHBoxLayout(self.ef_img_w); hh.setContentsMargins(0, 0, 0, 0); hh.addWidget(self.ef_img, 1)
        b = QtWidgets.QPushButton('✏'); b.setToolTip('Dibujar uno nuevo o traer una imagen'); b.setFixedWidth(30); b.clicked.connect(self.ef_dibujar); hh.addWidget(b)
        b = QtWidgets.QPushButton('🖌'); b.setToolTip('Retocar el dibujo elegido'); b.setFixedWidth(30); b.clicked.connect(lambda: self.ef_dibujar(True)); hh.addWidget(b)
        self.ef_mueve = QtWidgets.QComboBox()
        for k, n in (('aparece', 'Aparece y se acerca'), ('flota', 'Flota'), ('vuela', 'Vuela a la cámara'), ('salta', 'Salta del piso')): self.ef_mueve.addItem(n, k)
        self.ef_mueve.activated.connect(lambda i: self.ef_cambiar('mueve', self.ef_mueve.itemData(i)))
        self.ef_alto = QtWidgets.QDoubleSpinBox(); self.ef_alto.setRange(.3, 12); self.ef_alto.setSingleStep(.25); self.ef_alto.setSuffix(' m'); self.ef_alto.editingFinished.connect(lambda: self.ef_cambiar('alto', self.ef_alto.value()))
        # lugar: cuanto se corre de su lugar de siempre (metros, ejes del juego)
        self.ef_lugar_w = QtWidgets.QWidget(); hl = QtWidgets.QHBoxLayout(self.ef_lugar_w); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(3); self.ef_pos = []
        for n, tip in (('↔', 'Metros a la derecha (+) o a la izquierda (−), vistos desde el público'), ('↕', 'Metros más arriba (+) o más abajo (−)'), ('⤢', 'Metros hacia el público (+) o hacia atrás (−)')):
            s = QtWidgets.QDoubleSpinBox(); s.setRange(-30, 30); s.setDecimals(1); s.setSingleStep(.2); s.setPrefix(n + ' '); s.setToolTip(tip); s.editingFinished.connect(self.ef_lugar); hl.addWidget(s, 1); self.ef_pos.append(s)
        b = QtWidgets.QPushButton('⟲'); b.setToolTip('Volver a su lugar de siempre'); b.setFixedWidth(28); b.clicked.connect(self.ef_centrar); hl.addWidget(b)
        self.ef_ini, self.ef_largo = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for s, mn in ((self.ef_ini, 0), (self.ef_largo, .3)): s.setRange(mn, 1200); s.setDecimals(2); s.setSingleStep(.1); s.setSuffix(' s'); s.editingFinished.connect(self.ef_tiempos)
        self.ef_filas = []
        for n, w_ in (('Texto', self.ef_texto), ('Color', self.ef_color), ('Músico', self.ef_quien), ('Lado', self.ef_lado), ('Dibujo', self.ef_img_w), ('Movimiento', self.ef_mueve), ('Alto', self.ef_alto),
                      ('Lugar', self.ef_lugar_w), ('Empieza', self.ef_ini), ('Largo', self.ef_largo)):
            f.addRow(n, w_); self.ef_filas.append((f.labelForField(w_), w_))
        h = QtWidgets.QHBoxLayout(); f.addRow(h)
        for txt, tip, fn in (('◀ 0,5 s', 'Lo adelanta medio segundo', lambda: self.ef_correr(-500)), ('0,5 s ▶', 'Lo atrasa medio segundo', lambda: self.ef_correr(500)),
                             ('🗑  Borrar', 'Saca el efecto elegido (también Supr en la línea de tiempo)', self.ef_sacar)):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); h.addWidget(b)
        b = QtWidgets.QPushButton('🎥  Cámaras de la escena…'); b.setToolTip('Las cámaras propias de los efectos: moverlas, cambiar adónde miran, el zoom, agregar o sacar. Se ven en la vista 3D mientras editás.'); b.clicked.connect(self.tomas); l.addWidget(b)
        l.addWidget(_ayuda('Los efectos se ven en Ultimate Edition, con la canción exportada en la carpeta Mods. En el Studio las letras y dibujos se ven como un recuadro amarillo en la vista 3D: '
                           'arrastralo para ubicarlo (con Shift, más cerca o más lejos) y en el juego aparece ahí.'))
        self.tabs.addTab(_scroll(w), '✨ Letras y efectos')

    # ================= pestaña 2: dibujar (estilo Paint): letras, logos, formas propias que despues van con el efecto «Dibujo propio»
    def _armar_dibujar(self):
        import dibujo
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); l.setContentsMargins(6, 6, 6, 6); l.setSpacing(6)
        l.addWidget(_ayuda('<b>Dibujá tus propias letras, logos o efectos.</b> Usá las herramientas como en Paint, ponele nombre y apretá <b>Guardar y poner</b>: '
                           'queda como «Dibujo propio» en el cabezal, con volumen en 3D. Lo transparente (cuadriculado) no se ve en el juego.'))
        h = QtWidgets.QHBoxLayout(); h.addWidget(QtWidgets.QLabel('Dibujo:')); self.dib_cual = QtWidgets.QComboBox(); self.dib_cual.activated.connect(self.dib_abrir); h.addWidget(self.dib_cual, 1); l.addLayout(h)
        self.lienzo = dibujo.Lienzo(240); l.addWidget(self.lienzo)
        self.dib_herr = dibujo.Herramientas(self.lienzo); l.addWidget(self.dib_herr)
        h = QtWidgets.QHBoxLayout(); l.addLayout(h)
        b = QtWidgets.QPushButton('🖼  Traer imagen…'); b.setToolTip('Pone una imagen tuya (PNG con transparencia es lo mejor)'); b.clicked.connect(self.dib_traer); h.addWidget(b)
        b = QtWidgets.QPushButton('⤢  Abrir grande…'); b.setToolTip('El mismo dibujo en una ventana grande'); b.clicked.connect(self.dib_grande); h.addWidget(b)
        h = QtWidgets.QHBoxLayout(); l.addLayout(h)
        self.dib_previa = QtWidgets.QLabel(); self.dib_previa.setFixedSize(96, 96); self.dib_previa.setStyleSheet('background:#222'); self.dib_previa.setToolTip('Así queda en el juego (colores de la paleta)'); h.addWidget(self.dib_previa)
        v = QtWidgets.QVBoxLayout(); h.addLayout(v, 1); v.addWidget(QtWidgets.QLabel('Nombre')); self.dib_nombre = QtWidgets.QLineEdit('Mi dibujo'); v.addWidget(self.dib_nombre); v.addStretch(1)
        self.lienzo.cambio.connect(lambda: self.dib_previa.setPixmap(dibujo.previa_pixmap(self.lienzo.png(), 96)))
        b = QtWidgets.QPushButton('💾  Guardar'); b.setToolTip('Lo guarda en los dibujos de la canción (para usarlo después en «Dibujo propio»)'); b.clicked.connect(lambda: self.dib_guardar(False)); l.addWidget(b)
        b = QtWidgets.QPushButton('➕  Guardar y poner en el cabezal'); b.setMinimumHeight(32)
        b.setStyleSheet('QPushButton{background:%s; color:#15161a; font-weight:bold; border-radius:6px} QPushButton:hover{background:#ffc95a}' % COLOR_EFX); b.clicked.connect(lambda: self.dib_guardar(True)); l.addWidget(b)
        l.addStretch(1); self.dib_llenar()
        self.tabs.addTab(_scroll(w), '🎨 Dibujar')

    def dib_llenar(self, actual=None):
        self.dib_cual.blockSignals(True); self.dib_cual.clear(); self.dib_cual.addItem('(uno nuevo)', '')
        for n in (self.ed.plan.get('dibujos') or {}): self.dib_cual.addItem(n, n)
        self.dib_cual.setCurrentIndex(max(0, self.dib_cual.findData(actual or ''))); self.dib_cual.blockSignals(False)

    def dib_abrir(self, *_):
        n = self.dib_cual.currentData(); png = (self.ed.plan.get('dibujos') or {}).get(n)
        if png: self.lienzo.poner_imagen(QtGui.QImage.fromData(png)); self.dib_nombre.setText(n)
        else: self.lienzo.limpiar(); self.dib_nombre.setText('Mi dibujo')

    def dib_traer(self):
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Imagen para el dibujo', '', 'Imágenes (*.png *.jpg *.jpeg *.bmp *.webp)')
        if f:
            im = QtGui.QImage(f)
            if im.isNull(): QtWidgets.QMessageBox.warning(self, 'Dibujar', 'No pude abrir esa imagen.'); return
            self.lienzo.poner_imagen(im)

    def dib_grande(self):
        import dibujo
        dlg = dibujo.Dibujar(self, self.dib_nombre.text(), self.lienzo.png())
        if dlg.exec() == QtWidgets.QDialog.Accepted: n, png = dlg.resultado(); self.lienzo.poner_imagen(QtGui.QImage.fromData(png)); self.dib_nombre.setText(n)

    def dib_guardar(self, poner):
        import dibujo
        png = self.lienzo.png(); n = self.dib_nombre.text().strip() or 'Mi dibujo'
        try: dibujo.forma(png, 3)
        except ValueError as ex: QtWidgets.QMessageBox.warning(self, 'Dibujar', str(ex)); return
        self.ed.plan.setdefault('dibujos', {})[n] = png; self.ed.sucio = True; self.dib_llenar(n); self.ef_imagenes(self.ef_actual()[3].get('imagen') if self.ef_actual() else None)
        if not poner:
            if hasattr(self.ed, 'info_sel'): self.ed.info_sel.setText('Dibujo «%s» guardado en la canción.' % n)
            return
        t = int(self.ed.linea.snap(self.ed.linea.play)); b = EE.nuevo('dibujo', t); b[3]['imagen'] = n; self.ed.push(); self.efectos().append(b)
        self.ed.plan.setdefault('tomas_escena', []).extend(EE.toma_defecto('dibujo', t, b[1]))
        self.efectos().sort(key=lambda x: x[0]); self.ef_llenar(self._fila_de(b)); self.ed.linea.fijar([('efx', b)], False); self.ed.linea.update(); self._vista()
        if hasattr(self.ed, 'info_sel'): self.ed.info_sel.setText('Puesto: dibujo «%s» en %s · arrastrá su recuadro en la vista 3D para ubicarlo' % (n, _reloj(t)))

    # ================= pestaña 3: videoclips
    def _armar_videoclips(self):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); l.setContentsMargins(6, 6, 6, 6); l.setSpacing(6)
        def titulo(t): x = QtWidgets.QLabel(t); x.setObjectName('titulo'); l.addWidget(x)
        l.addWidget(_ayuda('<b>Cómo se usa:</b> poné una escena con los botones (va al cabezal, en la fila violeta <b>«Escenas de video»</b>). '
                           'Después hacé clic en su bloque y elegí abajo la imagen de fondo o el efecto del cubo y la esfera.'))
        titulo('Videoclips')
        g = QtWidgets.QGridLayout(); g.setSpacing(4); l.addLayout(g)
        for i, (tipo, n) in enumerate(BOTONES):
            b = QtWidgets.QPushButton(n); b.setToolTip(EVD.NOMBRES[tipo] + ' · lo pone en el cabezal'); b.clicked.connect(lambda _=False, t=tipo: self.poner(t)); g.addWidget(b, i // 3, i % 3)
        self.cual = QtWidgets.QLabel(''); self.cual.setWordWrap(True); l.addWidget(self.cual)
        titulo('Imágenes')
        self.lista = QtWidgets.QListWidget(); self.lista.setViewMode(QtWidgets.QListView.IconMode); self.lista.setIconSize(QtCore.QSize(96, 48))
        self.lista.setResizeMode(QtWidgets.QListView.Adjust); self.lista.setMovement(QtWidgets.QListView.Static); self.lista.setWordWrap(True); self.lista.setMinimumHeight(150)
        self.lista.itemClicked.connect(self.elegir_imagen); l.addWidget(self.lista, 1)
        b = QtWidgets.QPushButton('Agregar una imagen mía…'); b.clicked.connect(self.agregar_imagen); l.addWidget(b)
        titulo('Efecto del cubo y la hypersphere')
        self.efecto = QtWidgets.QComboBox(); self.efecto.setMaxVisibleItems(20); self.efecto.addItem(self.icono(''), 'El de siempre', '')
        for k, n in EF.NOMBRES.items(): self.efecto.addItem(n, '%08x' % k)
        self.efecto.activated.connect(lambda i: self.poner_efecto(self.efecto.itemData(i))); l.addWidget(self.efecto)
        self.propio = QtWidgets.QPushButton('Crear con mi color…'); self.propio.setToolTip('Toma los dibujos y movimientos del efecto elegido arriba y los pinta del color que quieras'); self.propio.clicked.connect(self.crear); l.addWidget(self.propio)
        l.addStretch(1)
        self.tabs.addTab(_scroll(w), '🎬 Videoclips')

    def tutorial(self):
        import tutorial; tutorial.Tutorial(self).exec()

    # ---- efectos 3D de escena (efectos_escena.py)
    def tipo(self):
        it = self.ef_tipo.currentItem(); k = it.data(QtCore.Qt.UserRole) if it else None
        return k if k in EE.EFECTOS else EE.ORDEN[0]

    def _tipo_elegido(self, *_):
        k = self.tipo(); e = EE.EFECTOS[k]
        self.ef_desc.setText('<b>%s</b><br>%s <span style="color:#8d93a5">(dura %.1f s%s)</span>' % (e[0], e[1], e[2] / 1000, ', se puede ubicar a gusto' if k in EE.ANCLA else '')); self.ef_cam.setChecked(e[4])
        con_texto = 'texto' in e[3]; self.nuevo_texto_lab.setVisible(con_texto); self.nuevo_texto.setVisible(con_texto)
        if con_texto: self.nuevo_texto.setText(e[3]['texto'])

    def efectos(self): return self.ed.plan.setdefault('efectos', [])
    def _firma_efectos(self): return tuple((b[0], b[1], b[2], repr(b[3])) for b in self.ed.plan.get('efectos') or [])
    def _vista(self):
        v = getattr(self.ed, 'vista3d', None)
        if v is not None: v.update()

    def ef_llenar(self, fila=None):
        lst = self.efectos(); lst.sort(key=lambda b: b[0]); self.ef_lista.blockSignals(True); self.ef_lista.clear()
        for b in lst:
            it = QtWidgets.QListWidgetItem('%s   %s' % (_reloj(b[0]), EE.texto_de(b).rsplit('  ·  ', 1)[0])); it.setToolTip('Desde %.2f s hasta %.2f s' % (b[0] / 1000, (b[0] + b[1]) / 1000)); self.ef_lista.addItem(it)
        if fila is not None and lst: self.ef_lista.setCurrentRow(max(0, min(fila, len(lst) - 1)))
        self.ef_lista.blockSignals(False); self._firma_ef = self._firma_efectos()
        self.lista_tit.setText('3 · Lo que pusiste (%d)' % len(lst) if lst else '3 · Lo que pusiste'); self.ef_vacio.setVisible(not lst)
        self.ef_elegir(self.ef_lista.currentRow(), mover=False)

    def ef_actual(self):
        i = self.ef_lista.currentRow(); lst = self.efectos(); return lst[i] if 0 <= i < len(lst) else None

    def _fila_de(self, b): return next((j for j, x in enumerate(self.efectos()) if x is b), -1)

    def ef_poner(self):
        k = self.tipo(); t = int(self.ed.linea.snap(self.ed.linea.play)); b = EE.nuevo(k, t)
        if 'texto' in b[3] and self.nuevo_texto.text().strip(): b[3]['texto'] = self.nuevo_texto.text().strip()
        self.ed.push(); self.efectos().append(b)
        if self.ef_cam.isChecked(): self.ed.plan.setdefault('tomas_escena', []).extend(EE.toma_defecto(k, t, b[1]))
        self.ed.sucio = True; self.efectos().sort(key=lambda x: x[0]); self.ef_llenar(self._fila_de(b))
        self.ed.linea.fijar([('efx', b)], False); self.ed.linea.update(); self._vista()
        if hasattr(self.ed, 'info_sel'): self.ed.info_sel.setText('Puesto: %s en %s · está en la fila «Letras y efectos 3D»' % (EE.texto_de(b).rsplit('  ·  ', 1)[0], _reloj(t)))

    def seleccionar(self, b):
        """La linea de tiempo o la vista 3D eligieron este efecto: se marca en la lista (sin mover el cabezal)."""
        if self._firma_ef != self._firma_efectos(): self.ef_llenar()
        i = self._fila_de(b)
        if i < 0: return
        self.tabs.setCurrentIndex(0); self.ef_lista.blockSignals(True); self.ef_lista.setCurrentRow(i); self.ef_lista.blockSignals(False); self.ef_elegir(i, mover=False); self._vista()

    def ef_elegir(self, i, mover=True):
        b = self.ef_actual(); p = b[3] if b else {}; usa = set(p) if b else set()
        if b and b[2] == 'captura': usa |= {'quien', 'lado'}
        if b and b[2] in EE.ANCLA: usa.add('pos')
        for (lab, w), k in zip(self.ef_filas, ('texto', 'color', 'quien', 'lado', 'imagen', 'mueve', 'alto', 'pos', None, None)):
            ver = b is not None and (k is None or k in usa); lab.setVisible(ver); w.setVisible(ver)
        self.caja.setEnabled(b is not None); self.caja.setTitle('Elegido' if b else 'Elegí uno de arriba'); self.caja.setToolTip(EE.nombre(b[2]) if b else '')
        if not b: return
        self.ef_texto.setText(p.get('texto', '')); self.ef_color.setCurrentIndex(max(0, self.ef_color.findData(p.get('color'))))
        self.ef_quien.setCurrentIndex(max(0, self.ef_quien.findData(p.get('quien')))); self.ef_lado.setCurrentIndex(max(0, self.ef_lado.findData(p.get('lado'))))
        self.ef_imagenes(p.get('imagen')); self.ef_mueve.setCurrentIndex(max(0, self.ef_mueve.findData(p.get('mueve')))); self.ef_alto.setValue(float(p.get('alto') or 3))
        self.mostrar_lugar(b)
        for s, v in ((self.ef_ini, b[0]), (self.ef_largo, b[1])): s.blockSignals(True); s.setValue(v / 1000); s.blockSignals(False)
        if mover:
            self.ed.linea.play = b[0]; self.ed.linea.fijar([('efx', b)], False); self.ed.linea.update()
            try: self.ed.cabezal()
            except Exception: pass
            self._vista()

    def mostrar_lugar(self, b):
        d = (list(b[3].get('pos') or (0, 0, 0)) + [0, 0, 0])[:3]
        for s, v in zip(self.ef_pos, d): s.blockSignals(True); s.setValue(float(v)); s.blockSignals(False)
        self._firma_ef = self._firma_efectos()          # el arrastre en la vista no rearma la lista

    def ef_lugar(self):
        b = self.ef_actual()
        if b is None: return
        d = [round(s.value(), 2) for s in self.ef_pos]
        if d == (list(b[3].get('pos') or (0, 0, 0)) + [0, 0, 0])[:3]: return
        self.ed.push(); b[3]['pos'] = d; self.ed.sucio = True; self._firma_ef = self._firma_efectos(); self._vista()

    def ef_centrar(self):
        b = self.ef_actual()
        if b is None or not b[3].get('pos'): return
        self.ed.push(); b[3].pop('pos', None); self.ed.sucio = True; self.mostrar_lugar(b); self._vista()

    def ef_imagenes(self, actual=None):
        self.ef_img.blockSignals(True); self.ef_img.clear(); self.ef_img.addItem('(elegí o dibujá uno)', '')
        for n in (self.ed.plan.get('dibujos') or {}): self.ef_img.addItem(n, n)
        self.ef_img.setCurrentIndex(max(0, self.ef_img.findData(actual or ''))); self.ef_img.blockSignals(False)

    def ef_dibujar(self, retocar=False):
        import dibujo
        b = self.ef_actual(); ds = self.ed.plan.setdefault('dibujos', {}); viejo = (b[3].get('imagen') if b else '') if retocar else ''
        dlg = dibujo.Dibujar(self, viejo or '', ds.get(viejo) if viejo else None)
        if dlg.exec() != QtWidgets.QDialog.Accepted: return
        n, png = dlg.resultado()
        try: dibujo.forma(png, 3)
        except ValueError as ex: QtWidgets.QMessageBox.warning(self, 'Dibujo', str(ex)); return
        ds[n] = png; self.ed.sucio = True
        if b is None or b[2] != 'dibujo':
            t = int(self.ed.linea.snap(self.ed.linea.play)); b = EE.nuevo('dibujo', t); self.ed.push(); self.efectos().append(b)
            if self.ef_cam.isChecked(): self.ed.plan.setdefault('tomas_escena', []).extend(EE.toma_defecto('dibujo', t, b[1]))
        b[3]['imagen'] = n; self.efectos().sort(key=lambda x: x[0]); self.ef_llenar(self._fila_de(b)); self.ed.linea.update(); self._vista()

    def ef_cambiar(self, k, v):
        b = self.ef_actual()
        if b is None or b[3].get(k) == v: return
        b[3][k] = v; self.ed.sucio = True; self.ef_llenar(self._fila_de(b)); self.ed.linea.update(); self._vista()

    def ef_tiempos(self):
        b = self.ef_actual()
        if b is None: return
        a, z = int(self.ef_ini.value() * 1000), int(self.ef_largo.value() * 1000)
        if (a, z) == (b[0], b[1]): return
        self.ed.push(); b[0], b[1] = a, z; self.ed.sucio = True; self.efectos().sort(key=lambda x: x[0]); self.ef_llenar(self._fila_de(b)); self.ed.linea.update()

    def ef_correr(self, dms):
        b = self.ef_actual()
        if b is None: return
        self.ed.push(); b[0] = max(0, int(b[0] + dms)); self.ed.sucio = True; self.efectos().sort(key=lambda x: x[0]); self.ef_llenar(self._fila_de(b)); self.ef_elegir(self.ef_lista.currentRow())

    def ef_sacar(self):
        b = self.ef_actual()
        if b is None: return
        i = self.ef_lista.currentRow(); self.ed.push(); self.efectos().remove(b); self.ed.sucio = True; self.ed.linea.resinc(); self.ef_llenar(i); self.ed.linea.update(); self._vista()

    def tomas(self):
        import tomas_escena
        if getattr(self, '_tomas', None) is None or not self._tomas.isVisible(): self._tomas = tomas_escena.TomasEscena(self.ed)
        self._tomas.show(); self._tomas.raise_()

    # ---- escenas de video
    def icono(self, efecto):
        pm = QtGui.QPixmap(16, 16); c = EF.color(efecto) if efecto else (170, 80, 242); pm.fill(QtGui.QColor(*c) if c else QtGui.QColor(90, 90, 110)); return QtGui.QIcon(pm)

    def bloque(self, tipos):
        """El bloque de video al que se le aplica: el seleccionado o, si no, el del cabezal."""
        linea = getattr(self.ed, 'linea', None)
        if linea is None: return None
        lst = self.ed.plan.get('escenas') or []; s = linea.sel
        if s and s[0] == 'esc' and s[1] is not None and s[1] < len(lst) and lst[s[1]][2] in tipos: return lst[s[1]]
        v = EVD.en(self.ed.plan, linea.play)
        return v[2] if v and v[2][2] in tipos else None

    def poner(self, tipo): self.ed.agregar(['esc', tipo], self.ed.linea.snap(self.ed.linea.play)); self.actualizar()

    def elegir_imagen(self, it):
        b = self.bloque(EVD.CON_FONDO); nombre = it.data(QtCore.Qt.UserRole)
        if b is None: self.ed.agregar(['esc', 'fondo', nombre], self.ed.linea.snap(self.ed.linea.play))          # sin bloque: la imagen entra como fondo 360 en el cabezal
        else: self.ed.fondo_escena(b, nombre)
        self.actualizar()

    def agregar_imagen(self):
        n = self.ed.imagen_propia()
        if not n: return
        b = self.bloque(EVD.CON_FONDO)
        if b is not None: self.ed.fondo_escena(b, n)
        self.actualizar()

    def poner_efecto(self, efecto):
        b = self.bloque(EVD.CON_EFECTO)
        if b is None: self.actualizar(); return
        self.ed.push()
        if efecto: b[3]['efecto'] = efecto
        else: b[3].pop('efecto', None)
        self.ed.sin_previa(); self.ed.linea.update(); self.ed.refrescar(); self.actualizar()

    def crear(self):
        b = self.bloque(EVD.CON_EFECTO)
        if b is None: return
        e = b[3].get('efecto') or ''; base, color = EF.partir(e)
        c = QtWidgets.QColorDialog.getColor(QtGui.QColor(*(color or EF.color(e) or (170, 80, 242))), self, 'Color del efecto')
        if not c.isValid(): return
        nuevo = '%08x@%02x%02x%02x' % (base, c.red(), c.green(), c.blue())
        try: EF.propio(nuevo)
        except ValueError as ex: QtWidgets.QMessageBox.warning(self, 'Escenas de video', str(ex)); return
        self.poner_efecto(nuevo)

    def actualizar(self):
        linea = getattr(self.ed, 'linea', None)
        if linea is not None: self.donde.setText('Cabezal en <b>%s</b> · ahí va a aparecer' % _reloj(linea.play))
        if self._firma_ef != self._firma_efectos():          # se movio, borro o deshizo desde la linea de tiempo
            b = self.ef_actual(); self.ef_llenar(self._fila_de(b) if b is not None and self._fila_de(b) >= 0 else None)
        fondos = EVD.fondos(self.ed.plan); con_img = self.bloque(EVD.CON_FONDO); con_ef = self.bloque(EVD.CON_EFECTO)
        firma = (tuple(fondos), con_img and con_img[3].get('img'), con_ef and con_ef[3].get('efecto'), con_img is None, con_ef is None)
        if firma == self._firma: return
        self._firma = firma
        if [self.lista.item(i).data(QtCore.Qt.UserRole) for i in range(self.lista.count())] != fondos:
            self.lista.clear()
            for n in fondos:
                it = QtWidgets.QListWidgetItem(self.mini(n), n); it.setData(QtCore.Qt.UserRole, n); it.setToolTip(n); it.setSizeHint(QtCore.QSize(108, 72)); self.lista.addItem(it)
        self.lista.clearSelection()
        for i in range(self.lista.count()):
            if con_img and self.lista.item(i).data(QtCore.Qt.UserRole) == con_img[3].get('img'): self.lista.item(i).setSelected(True)
        e = (con_ef[3].get('efecto') if con_ef else '') or ''
        self.efecto.blockSignals(True)
        while self.efecto.count() > len(EF.NOMBRES) + 1: self.efecto.removeItem(self.efecto.count() - 1)
        i = self.efecto.findData(e)
        if i < 0: self.efecto.addItem(self.icono(e), EF.nombre(e), e); i = self.efecto.count() - 1
        self.efecto.setCurrentIndex(i); self.efecto.blockSignals(False)
        self.efecto.setEnabled(con_ef is not None); self.propio.setEnabled(con_ef is not None)
        b = con_ef or con_img
        self.cual.setText('Cambiando: %s' % self.ed.texto_escena(b) if b else 'Poné una escena en el cabezal, o hacé clic en una de la línea de tiempo para cambiarla.')

    def mini(self, nombre):
        dat = (self.ed.plan.get('fondos') or {}).get(nombre); k = (nombre, id(dat))
        if k not in self._minis:
            pm = QtGui.QPixmap()
            if dat: pm.loadFromData(dat)
            else: pm.load(str(EVD.AQUI / 'data' / 'fondos' / ('%s.png' % nombre)))
            self._minis[k] = QtGui.QIcon(pm.scaled(96, 48, QtCore.Qt.KeepAspectRatioByExpanding, QtCore.Qt.SmoothTransformation))
        return self._minis[k]
