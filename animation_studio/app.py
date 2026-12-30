"""GHWoR UE Animation Studio: editor de canciones para Warriors of Rock."""
import carpeta_propia
import json, os, pathlib, struct, sys

from PySide6 import QtCore, QtGui, QtWidgets

import core
import juego
import rb3
import rb3_chart
import rb3_pak
import editor

APPDATA = carpeta_propia.DATOS
AJUSTES = APPDATA / 'ajustes.json'
TITULO = 'GHWoR UE Animation Studio'


def cargar_ajustes():
    try: return json.loads(AJUSTES.read_text(encoding='utf8'))
    except Exception: return {}


def guardar_ajustes(d):
    try: APPDATA.mkdir(parents=True, exist_ok=True); AJUSTES.write_text(json.dumps(d), encoding='utf8')
    except Exception: pass


def mezcla_guardada(info, mp3):
    """La mezcla para escuchar. La de un custom tarda y es siempre la misma: quedan guardadas las de los ultimos diez."""
    import hashlib, shutil, rb3_audio
    g = None
    if info.get('mod'):
        import mod_abierto
        a = sorted(pathlib.Path(mod_abierto.musica(info['mod'])).glob('*.fsb.xen')); d = APPDATA / 'mezclas'
        g = d / (hashlib.md5(repr([(str(x).lower(), x.stat().st_size, x.stat().st_mtime_ns) for x in a]).encode()).hexdigest()[:16] + '.mp3')
        if g.is_file(): shutil.copyfile(g, mp3); os.utime(g); return
    rb3_audio.mezcla_mp3(info, mp3)
    if g is not None and mp3.is_file():
        d.mkdir(parents=True, exist_ok=True); t = g.with_suffix('.tmp'); shutil.copyfile(mp3, t); t.replace(g)
        for x in sorted(d.glob('*.mp3'), key=lambda x: -x.stat().st_mtime)[10:]: x.unlink(missing_ok=True)


# ---------------------------------------------------------------- visor 3D


# ---------------------------------------------------------------- linea de tiempo




class VistaChart(QtWidgets.QWidget):
    """Vista previa del chart convertido: una fila por carril, tiempo hacia la derecha."""
    COL = [QtGui.QColor(60, 200, 80), QtGui.QColor(230, 60, 60), QtGui.QColor(240, 210, 50), QtGui.QColor(60, 120, 240), QtGui.QColor(250, 150, 40)]

    def __init__(self):
        super().__init__(); self.items = []; self.dur = 1; self.drums = False; self.setMinimumHeight(220)

    def set(self, items, dur, drums):
        self.items = items; self.dur = max(1, dur); self.drums = drums; self.update()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self); p.fillRect(self.rect(), QtGui.QColor(24, 26, 31)); w = self.width() - 20; lanes = 6 if self.drums else 5
        h = (self.height() - 20) / lanes
        for l in range(lanes): p.setPen(QtGui.QColor(50, 54, 62)); p.drawLine(10, int(10 + (l + .5) * h), 10 + w, int(10 + (l + .5) * h))
        for t, d, mask in self.items:
            x = 10 + t / self.dur * w
            for b in range(6 if self.drums else 5):
                if mask & (1 << b):
                    y = 10 + (b + .5) * h; col = self.COL[b % 5]; p.setBrush(col); p.setPen(QtCore.Qt.NoPen)
                    if d: p.drawRect(QtCore.QRectF(x, y - 2, max(2, d / self.dur * w), 4))
                    p.drawEllipse(QtCore.QPointF(x, y), 3, 3)
        p.end()


# ---------------------------------------------------------------- canciones de Rock Band 3
class VentanaCancion(QtWidgets.QDialog):
    """Cancion de Rock Band 3 abierta: datos, pistas del MIDI, camaras/luces y audio."""
    def __init__(self, padre, paquete):
        super().__init__(padre); self.setWindowTitle('Canción abierta'); self.resize(980, 640)
        self.paquete = pathlib.Path(paquete)
        import hashlib; self.temp = APPDATA / 'canciones' / hashlib.md5(str(self.paquete).encode('utf8')).hexdigest()[:10]
        import shutil
        if self.temp.exists(): shutil.rmtree(self.temp, ignore_errors=True)
        self.temp.mkdir(parents=True, exist_ok=True)
        self.car = rb3.extraer(self.paquete, self.temp); self.i = rb3.info(self.car)
        i = self.i; v = QtWidgets.QVBoxLayout(self)
        t = QtWidgets.QLabel('<h2>%s</h2><b>%s</b> · %s · %s · %s BPM · %d:%02d' % (i['nombre'], i['artista'], i['anio'], i['genero'], i['bpm'], int(i['longitud_ms']) // 60000, int(i['longitud_ms']) // 1000 % 60))
        v.addWidget(t); tabs = QtWidgets.QTabWidget(); v.addWidget(tabs, 1)
        # pistas
        tb = QtWidgets.QTableWidget(0, 3); tb.setHorizontalHeaderLabels(['Pista', 'Notas', 'Detalle'])
        for p_ in i['pistas']:
            r = tb.rowCount(); tb.insertRow(r)
            for c, x in enumerate((p_['nombre'], str(p_['notas']), ', '.join('%s: %d' % kv for kv in p_['por_dificultad'].items()))): tb.setItem(r, c, QtWidgets.QTableWidgetItem(x))
        tb.horizontalHeader().setStretchLastSection(True); tb.setColumnWidth(0, 200); tabs.addTab(tb, 'Pistas del MIDI')
        # venue
        vt = QtWidgets.QTableWidget(0, 3); vt.setHorizontalHeaderLabels(['Tiempo', 'Pista', 'Evento'])
        for tick, pista, txt in i['venue']:
            r = vt.rowCount(); vt.insertRow(r); ms = rb3.ticks_a_ms(tick, i['div'], i['tempos'])
            for c, x in enumerate(('%d:%06.3f' % (int(ms) // 60000, ms / 1000 % 60), pista, txt)): vt.setItem(r, c, QtWidgets.QTableWidgetItem(x))
        vt.horizontalHeader().setStretchLastSection(True); tabs.addTab(vt, 'Cámaras, luces y secciones (%d)' % vt.rowCount())
        # chart
        ch = QtWidgets.QWidget(); cl = QtWidgets.QVBoxLayout(ch)
        self.chart_secs, self.chart_qs, self.chart_est = rb3_chart.convertir(*rb3.midi(i['mid']))
        fila = QtWidgets.QHBoxLayout(); self.cinst = QtWidgets.QComboBox(); self.cinst.addItems(['guitar', 'bass', 'drums']); self.cdif = QtWidgets.QComboBox(); self.cdif.addItems(['easy', 'medium', 'hard', 'expert']); self.cdif.setCurrentIndex(3)
        fila.addWidget(self.cinst); fila.addWidget(self.cdif); fila.addStretch(1); cl.addLayout(fila)
        self.vista = VistaChart(); cl.addWidget(self.vista, 1)
        e = self.chart_est; self.lchart = QtWidgets.QLabel(); cl.addWidget(self.lchart)
        cl.addWidget(QtWidgets.QLabel('Resumen: %d compases · %d secciones · %d notas de voz · %d frases · %d letras · %d fills de batería. Carriles de batería sin verificar en el juego.' % (e['compases'], e['secciones'], e['notas_voz'], e['frases'], e['letras'], e['fills'])))
        bn = QtWidgets.QPushButton('Exportar chart como .note de WoR…'); bn.clicked.connect(self.exportar_note); cl.addWidget(bn)
        self.cinst.currentIndexChanged.connect(self.vista_chart); self.cdif.currentIndexChanged.connect(self.vista_chart); self.vista_chart()
        tabs.addTab(ch, 'Chart convertido')
        # audio
        au = QtWidgets.QWidget(); al = QtWidgets.QVBoxLayout(au)
        al.addWidget(QtWidgets.QLabel('Canales del audio (MOGG) por instrumento:' + chr(10) + chr(10).join('  %s: canales %s' % (k, x) for k, x in i['canales'].items())))
        b1 = QtWidgets.QPushButton('Extraer audio a OGG…'); b1.clicked.connect(self.audio); al.addWidget(b1); al.addStretch(1); tabs.addTab(au, 'Audio')
        h = QtWidgets.QHBoxLayout(); b2 = QtWidgets.QPushButton('Extraer todo a una carpeta…'); b2.clicked.connect(self.todo)
        b3 = QtWidgets.QPushButton('Crear custom de WoR con esta canción…'); b3.clicked.connect(self.crear)
        b4 = QtWidgets.QPushButton('Abrir en el editor de línea de tiempo…'); b4.clicked.connect(self.abrir_editor); h.addWidget(b4)
        h.addWidget(b2); h.addWidget(b3); h.addStretch(1); v.addLayout(h)


    def vista_chart(self):
        inst, dif = self.cinst.currentText(), self.cdif.currentText(); nom = inst + dif + 'instrument'
        import struct
        for name, tn, sz, items in self.chart_secs:
            if name == nom:
                lst = []
                for x in items:
                    t, d, m = struct.unpack('>IHB', x[:7]); lst.append((t, d, m & 0x7f))
                self.vista.set(lst, self.chart_est['duracion_ms'], inst == 'drums'); self.lchart.setText('%s %s: %d notas' % (inst, dif, len(items))); return

    def exportar_note(self):
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Guardar chart', self.i['id'] + '.note', 'Chart de WoR (*.note)')
        if f: pathlib.Path(f).write_bytes(rb3_chart.a_note(self.chart_secs, self.i['id'])); QtWidgets.QMessageBox.information(self, TITULO, 'Chart guardado.')

    def audio(self):
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Guardar audio', self.i['id'] + '.ogg', 'Ogg (*.ogg)')
        if not f: return
        try: rb3.mogg_a_ogg(self.i['mogg'], f); QtWidgets.QMessageBox.information(self, TITULO, 'Audio guardado (multicanal, %d canales).' % (max(max(v) for v in self.i['canales'].values()) + 1))
        except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, str(ex))

    def todo(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de destino')
        if not d: return
        import shutil
        shutil.copytree(self.temp, pathlib.Path(d) / self.i['id'], dirs_exist_ok=True)
        QtWidgets.QMessageBox.information(self, TITULO, 'Extraído en %s' % (pathlib.Path(d) / self.i['id']))

    def plantilla(self):
        aj = cargar_ajustes(); raiz = aj.get('root') or juego.raiz()
        try: return rb3_pak.dir_plantilla(raiz)
        except Exception:
            d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta con los juegos originales (la que tiene "Guitar Hero - Warriors of Rock")')
            if not d: return None
            aj['root'] = d; guardar_ajustes(aj)
            try: return rb3_pak.dir_plantilla(d)
            except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, str(ex)); return None

    def abrir_editor(self):
        pl = self.plantilla()
        if pl is None: return
        sid = ''.join(c for c in self.i['id'].lower() if c.isalnum())[:40]
        try: ed = editor.Editor(self, self.i, pl, sid)
        except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, 'No se pudo abrir el editor: %r' % ex); return
        ed.exec()

    def crear(self):
        aj = cargar_ajustes(); raiz = aj.get('root') or juego.raiz()
        try: pl = rb3_pak.dir_plantilla(raiz)
        except Exception:
            d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta con los juegos originales (la que tiene "Guitar Hero - Warriors of Rock")')
            if not d: return
            aj['root'] = d; guardar_ajustes(aj)
            try: pl = rb3_pak.dir_plantilla(d)
            except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, str(ex)); return
        dest = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta donde crear el custom (por ejemplo Mods)')
        if not dest: return
        try:
            d, est = rb3_pak.exportar(self.i, pl, dest)
        except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, 'No se pudo crear: %r' % ex); return
        QtWidgets.QMessageBox.information(self, TITULO, 'Custom creado en:' + chr(10) + str(d) + chr(10) + chr(10) + 'Chart: listo. Cámaras: %d cortes. Eventos de banda: %d.' % (est['cortes'], est['eventos_banda'])
                                          + chr(10) + ('Audio: listo (%.0f s).' % est['audio']['duracion_s'] if 'audio' in est else 'Audio: ' + est.get('audio_error', 'no generado') + ' (hace falta ffmpeg en el PATH)'))


# ---------------------------------------------------------------- estado y ventana




class Estudio(QtWidgets.QMainWindow):
    """Ventana principal: se elige una cancion de Rock Band 3 y se abre su editor de linea de tiempo para modificarla o crear un custom."""
    def setCentralWidget(self, w):
        """Lo que estaba en la ventana se suelta antes de irse (ver Editor.soltar)."""
        v = self.centralWidget()
        if isinstance(v, editor.Editor) and v is not w: v.soltar()
        super().setCentralWidget(w)

    def __init__(self, archivo=None):
        super().__init__(); self.setWindowTitle(TITULO); self.resize(1560, 900); self.setStyleSheet(editor.UI.ESTILO)
        self.ed = None; self.aj = cargar_ajustes(); self.archivo_inicial = archivo
        if self.aj.get('root'): juego.fijar(self.aj['root'])
        if juego.datos_de(self.aj.get('root')) is not None and (juego.es_ue(self.aj['root']) or self.aj.get('sin_ue')): self.eleccion()
        else: self.buscar_juego()

    def buscar_juego(self):
        """Donde esta la copia de Warriors of Rock: la primera vez que se abre, o cuando la que habia ya no esta."""
        import pantalla_juego
        if not self.confirmar_cambios(): return
        if self.ed is not None and getattr(self.ed, 'player', None) is not None: self.ed.player.pause()
        self.ed = None; w = pantalla_juego.PantallaJuego(self.aj, guardar_ajustes); w.elegido.connect(self.juego_listo, QtCore.Qt.QueuedConnection); self.setCentralWidget(w); self.setWindowTitle(TITULO); self.juego_elegido = False

    def juego_listo(self, ok):
        self.eleccion()

    def eleccion(self):
        """Primera pantalla: crear una performance para Ultimate Edition o un chart nuevo."""
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); l.addStretch(1)
        ic = QtWidgets.QLabel(); ic.setPixmap(QtGui.QPixmap(str(core.AQUI / 'data' / 'icon.png')).scaled(120, 120, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)); ic.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(ic)
        t = QtWidgets.QLabel('<h1>%s</h1><p style="color:#8d93a5">Creá una performance para WoR Ultimate Edition o el chart de una canción nueva.</p>' % TITULO); t.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(t)
        f = QtWidgets.QHBoxLayout(); f.addStretch(1)
        b1 = QtWidgets.QPushButton('🎸   Crear Performance para Ultimate Edition'); b1.setObjectName('export'); b1.setMinimumHeight(64); b1.setMinimumWidth(380); b1.clicked.connect(lambda: self.elegir_juego('wor')); f.addWidget(b1)
        b3 = QtWidgets.QPushButton('🎼   Crear chart (canción nueva)'); b3.setObjectName('export'); b3.setMinimumHeight(64); b3.setMinimumWidth(380); b3.clicked.connect(self.crear_chart); f.addWidget(b3)
        f.addStretch(1); l.addLayout(f)
        n = QtWidgets.QLabel('<p style="color:#8d93a5">'
                             'Crear chart: elegís la carpeta con los audios de la canción (pistas separadas, con la voz), carteás guitarra, bajo, batería y voz,<br>'
                             'y después la abrís en el editor para exportarla a Ultimate Edition (el lipsync sale de la pista de voz).</p>'); n.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(n)
        f = QtWidgets.QHBoxLayout(); f.addStretch(1); d = juego.datos_de(self.aj.get('root')); b = QtWidgets.QPushButton('📁   Carpeta del juego…'); b.setToolTip(str(d.parent) if d is not None else ''); b.clicked.connect(self.buscar_juego); f.addWidget(b); f.addStretch(1); l.addLayout(f)
        l.addStretch(2); self.setCentralWidget(w); self.setWindowTitle(TITULO); self.juego_elegido = False

    def crear_chart(self):
        """Tercera opcion del inicio: proyecto de chart nuevo desde una carpeta con los audios de la cancion."""
        import charter
        p = getattr(self, 'proyecto_chart', None)
        if p is not None and p.audios:
            box = QtWidgets.QMessageBox(self); box.setWindowTitle(TITULO); box.setText('Ya hay un chart abierto: %s' % (p.meta.get('name') or pathlib.Path(p.audios[0][0]).parent.name))
            bs = box.addButton('Seguir con ese', QtWidgets.QMessageBox.AcceptRole); bn = box.addButton('Empezar uno nuevo', QtWidgets.QMessageBox.DestructiveRole)
            box.addButton('Cancelar', QtWidgets.QMessageBox.RejectRole); box.exec(); r = box.clickedButton()
            if r is bs: return self.pantalla_chart()
            if r is not bn: return
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta con los audios de la canción (pistas separadas: guitarra, bajo, batería, voz…)', self.aj.get('ultima_dir', ''))
        if not d: return
        self.proyecto_chart = charter.Proyecto(); ch = self.pantalla_chart()
        if not ch.cargar_carpeta(d): self.eleccion()

    def pantalla_chart(self):
        import charter
        if getattr(self, 'proyecto_chart', None) is None: self.proyecto_chart = charter.Proyecto()
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); f = QtWidgets.QHBoxLayout(); l.addLayout(f)
        b = QtWidgets.QPushButton('◀  Volver al inicio'); b.clicked.connect(self.eleccion); f.addWidget(b)
        f.addWidget(QtWidgets.QLabel('<b>Crear chart</b>  <span style="color:#8d93a5">· cuando termines, «Abrir en el Studio» la abre en el editor para exportarla a Ultimate Edition</span>')); f.addStretch(1)
        ch = charter.Charter(self, self.proyecto_chart); l.addWidget(ch, 1)
        self.setCentralWidget(w); self.setWindowTitle(TITULO + ' · Crear chart'); self.juego_elegido = False
        return ch

    def elegir_juego(self, modo):
        if self.plantilla_juego() is None: return
        self.juego_elegido = True
        self.inicio()
        if self.archivo_inicial:
            a = self.archivo_inicial; self.archivo_inicial = None; QtCore.QTimer.singleShot(200, lambda: self.abrir_cancion(a))




    def inicio(self):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); l.addStretch(1)
        ic = QtWidgets.QLabel(); ic.setPixmap(QtGui.QPixmap(str(core.AQUI / 'data' / 'icon.png')).scaled(120, 120, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)); ic.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(ic)
        t = QtWidgets.QLabel('<h1>GHWoR UE Animation Studio</h1><p style="color:#8d93a5">Abrí una canción de Rock Band 3 (CON / LIVE), una de Clone Hero o un custom que ya convertiste, para modificarla o crear un custom para Warriors of Rock:<br>cámaras, animaciones de banda, luces, lipsync y chart en una línea de tiempo.</p>')
        self.setWindowTitle(TITULO)
        t.setAlignment(QtCore.Qt.AlignCenter); l.addWidget(t)
        f = QtWidgets.QHBoxLayout(); f.addStretch(1)
        b = QtWidgets.QPushButton('📂   Abrir archivo de Rock Band 3…'); b.setObjectName('export'); b.setMinimumHeight(48); b.clicked.connect(self.elegir_cancion); f.addWidget(b)
        b3 = QtWidgets.QPushButton('📁   Abrir carpeta: Clone Hero o custom ya convertido…'); b3.setObjectName('export'); b3.setMinimumHeight(48); b3.clicked.connect(self.elegir_carpeta); f.addWidget(b3)
        b6 = QtWidgets.QPushButton('🎤   Canción oficial o importada…'); b6.setObjectName('export'); b6.setMinimumHeight(48); b6.setToolTip('Se lee de tu copia del juego, con las cámaras, animaciones y momentos que trae.'); b6.clicked.connect(self.elegir_oficial); f.addWidget(b6)
        f.addStretch(1); l.addLayout(f)
        import idioma                                                   # Idioma / Language: se aplica al volver a abrir el Studio
        fi = QtWidgets.QHBoxLayout(); fi.addStretch(1); fi.addWidget(QtWidgets.QLabel('Idioma / Language:')); ci = QtWidgets.QComboBox()
        for cod, nom in idioma.IDIOMAS: ci.addItem(nom, cod)
        ci.setCurrentIndex([c for c, _ in idioma.IDIOMAS].index(idioma.actual())); fi.addWidget(ci); fi.addStretch(1); l.addLayout(fi)
        def _cambiar_idioma(i, ci=ci):
            idioma.guardar(ci.itemData(i))
            QtWidgets.QMessageBox.information(self, 'Idioma / Language', 'El idioma se aplica la próxima vez que abras el Studio.' + chr(10) + 'The language is applied the next time you open the Studio.')
        ci.currentIndexChanged.connect(_cambiar_idioma)
        vistos = set(); rec = []
        for r in self.aj.get('recientes', []):                     # sin repetidos (la misma ruta con / o con barra invertida)
            k_ = os.path.normcase(os.path.normpath(r))
            if k_ not in vistos and pathlib.Path(r).exists(): vistos.add(k_); rec.append(os.path.normpath(r))
        if rec:
            l.addWidget(QtWidgets.QLabel('<p style="color:#8d93a5">Recientes · doble clic para abrir</p>'), 0, QtCore.Qt.AlignCenter)
            lw = QtWidgets.QListWidget(); lw.setMinimumWidth(1000); lw.setMaximumWidth(1300); lw.setMinimumHeight(300); lw.setTextElideMode(QtCore.Qt.ElideMiddle)
            lw.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection); lw.setStyleSheet('QListWidget::item { padding: 6px; }')
            for r in rec:
                it = QtWidgets.QListWidgetItem(pathlib.Path(r).name + '      —      ' + r); it.setData(QtCore.Qt.UserRole, r); it.setToolTip(r); lw.addItem(it)
            lw.itemDoubleClicked.connect(lambda it: self.abrir_cancion(it.data(QtCore.Qt.UserRole)))
            def quitar(todo=False):
                sel = {it.data(QtCore.Qt.UserRole) for it in (lw.findItems('*', QtCore.Qt.MatchWildcard) if todo else lw.selectedItems())}
                if not sel: return
                if todo and QtWidgets.QMessageBox.question(self, TITULO, 'Borrar toda la lista de recientes? (los archivos no se tocan)') != QtWidgets.QMessageBox.Yes: return
                cl = {os.path.normcase(os.path.normpath(x)) for x in sel}
                self.aj['recientes'] = [r for r in self.aj.get('recientes', []) if os.path.normcase(os.path.normpath(r)) not in cl]; guardar_ajustes(self.aj); self.inicio()
            sc = QtGui.QShortcut(QtGui.QKeySequence.Delete, lw); sc.activated.connect(lambda: quitar())
            lh = QtWidgets.QHBoxLayout(); lh.addStretch(1); lh.addWidget(lw, 4); lh.addStretch(1); l.addLayout(lh)
            bh = QtWidgets.QHBoxLayout(); bh.addStretch(1)
            bq = QtWidgets.QPushButton('Quitar de la lista los seleccionados  (Supr)'); bq.clicked.connect(lambda: quitar()); bh.addWidget(bq)
            bt = QtWidgets.QPushButton('Borrar toda la lista'); bt.clicked.connect(lambda: quitar(True)); bh.addWidget(bt); bh.addStretch(1); l.addLayout(bh)
        l.addStretch(2)
        import charter                                                   # pestaña para cartear una cancion desde su audio (tempo sincronizado solo)
        if getattr(self, 'proyecto_chart', None) is None: self.proyecto_chart = charter.Proyecto()
        tabs = QtWidgets.QTabWidget(); tabs.addTab(w, 'Canciones'); tabs.addTab(charter.Charter(self, self.proyecto_chart), 'Crear chart')
        tabs.setCurrentIndex(getattr(self, 'pestana_inicio', 0)); tabs.currentChanged.connect(lambda i: setattr(self, 'pestana_inicio', i))
        self.setCentralWidget(tabs)

    def confirmar_cambios(self):
        """True si se puede seguir: sin cambios sin exportar, o el usuario exporto o eligio descartarlos."""
        if self.ed is None or not getattr(self.ed, 'sucio', False): return True
        box = QtWidgets.QMessageBox(self); box.setIcon(QtWidgets.QMessageBox.Warning); box.setWindowTitle(TITULO)
        box.setText('Hay cambios sin exportar en esta canción.'); box.setInformativeText('Si seguís sin exportar, se pierden.')
        bx = box.addButton('Exportar…', QtWidgets.QMessageBox.AcceptRole); bd = box.addButton('Descartar cambios', QtWidgets.QMessageBox.DestructiveRole); bc = box.addButton('Cancelar', QtWidgets.QMessageBox.RejectRole)
        box.setDefaultButton(bx); box.exec(); r = box.clickedButton()
        if r is bx: self.ed.exportar(); return not self.ed.sucio
        return r is bd

    def closeEvent(self, e):
        if not self.confirmar_cambios(): e.ignore(); return
        e.accept()


    def elegir_cancion(self):
        if not self.confirmar_cambios(): return
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Canción: archivo de Rock Band 3 (CON / LIVE), o el song.ini de una de Clone Hero o de un custom ya convertido', self.aj.get('ultima_dir', ''), 'Todos los archivos (*)')
        if f: self.abrir_cancion(f)

    def elegir_oficial(self):
        """Lista de las canciones del disco, leida de la copia del juego del usuario."""
        import espera, oficiales
        if not self.confirmar_cambios() or self.plantilla_juego() is None: return
        raiz = self.aj.get('root') or juego.raiz()
        try: lista = espera.correr(self, 'Leyendo las canciones del juego…', lambda: [dict(x, de='Warriors of Rock') for x in oficiales.listar(raiz)] + oficiales.listar_importadas())
        except Exception as ex: QtWidgets.QMessageBox.warning(self, TITULO, 'No se pudo leer la lista de canciones: %s' % ex); return
        m = oficiales.carpeta_mods_ue(self.aj); hechas = {x['id'] for x in lista if oficiales.tiene_version(m, x['id'])}
        d = QtWidgets.QDialog(self); d.setWindowTitle('Canción oficial o importada'); d.resize(760, 640); l = QtWidgets.QVBoxLayout(d)
        cj = QtWidgets.QComboBox(); cj.addItem('Todos los juegos', ''); juegos = list(dict.fromkeys(x['de'] for x in lista))
        for j in juegos: cj.addItem('%s (%d)' % (j, sum(x['de'] == j for x in lista)), j)
        if len(juegos) > 1: l.addWidget(cj)
        lista.sort(key=lambda x: (x['titulo'].lower(), x['artista'].lower()))
        b = QtWidgets.QLineEdit(); b.setPlaceholderText('Buscar por título o artista…'); l.addWidget(b); lw = QtWidgets.QListWidget(); lw.setStyleSheet('QListWidget::item { padding: 5px; }'); l.addWidget(lw, 1)
        for x in lista:
            it = QtWidgets.QListWidgetItem('%s  —  %s%s%s' % (x['titulo'], x['artista'], '   ·   ' + x['de'] if len(juegos) > 1 else '', '   ★' if x['id'] in hechas else '')); it.setData(QtCore.Qt.UserRole + 1, x['de']); it.setData(QtCore.Qt.UserRole, x['id']); lw.addItem(it)
        if hechas: l.addWidget(QtWidgets.QLabel('★ ya tiene tu versión en el juego'))
        def filtrar(*_):
            t = b.text().lower().strip(); j = cj.currentData(); ver = []
            for i in range(lw.count()):
                it = lw.item(i); si_ = t in it.text().lower() and (not j or it.data(QtCore.Qt.UserRole + 1) == j); it.setHidden(not si_)
                if si_: ver.append(it)
            if ver and (lw.currentItem() is None or lw.currentItem().isHidden()): lw.setCurrentItem(ver[0])
        b.textChanged.connect(filtrar); cj.currentIndexChanged.connect(filtrar); lw.itemDoubleClicked.connect(lambda it: d.accept())
        bb = QtWidgets.QHBoxLayout(); bb.addStretch(1); no = QtWidgets.QPushButton('Cancelar'); no.clicked.connect(d.reject); si = QtWidgets.QPushButton('Abrir'); si.setDefault(True); si.clicked.connect(d.accept); bb.addWidget(no); bb.addWidget(si); l.addLayout(bb)
        lw.setCurrentRow(0)
        if d.exec() != QtWidgets.QDialog.Accepted or lw.currentItem() is None or lw.currentItem().isHidden(): return
        self.abrir_cancion(oficiales.pak_de(raiz, lw.currentItem().data(QtCore.Qt.UserRole)))

    def elegir_carpeta(self):
        if not self.confirmar_cambios(): return
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de una canción de Clone Hero, de Stage Tour (extraída: song.json + chart.stct) o de un custom ya convertido', self.aj.get('ultima_dir', ''))
        if d: self.abrir_cancion(d)

    def abrir_cancion(self, f):
        pl = self.plantilla_juego()
        if pl is None: return
        import hashlib, shutil
        import espera
        viejo = getattr(self, 'ed', None); f = pathlib.Path(f)
        import oficiales, personajes
        import datos_juego
        if datos_juego.importaciones_cambiaron(): espera.correr(self, 'Leyendo lo que importaste con el launcher de Ultimate Edition…', datos_juego.actualizar_importaciones)
        personajes.MODS = juego.mods()
        personajes.actualizar()
        de_disco = f.is_file() and f.name.lower().endswith('_song.pak.xen') and f.parent.name.lower() == 'songs' and f.parent.parent.name.lower() == 'compressed'; seguir = False
        imp = oficiales.de_importada(f) if f.is_file() else None; de_disco = de_disco or bool(imp); sid_of = imp or f.name.lower()[:-len('_song.pak.xen')]
        if de_disco and oficiales.archivo_edicion(sid_of).is_file():
            box = QtWidgets.QMessageBox(self); box.setWindowTitle(TITULO); box.setText('Ya editaste esta canción. ¿Con cuál seguimos?')
            b1 = box.addButton('Seguir con mi versión', QtWidgets.QMessageBox.AcceptRole); b2 = box.addButton('Empezar de la original', QtWidgets.QMessageBox.DestructiveRole); box.addButton('Cancelar', QtWidgets.QMessageBox.RejectRole); box.exec()
            if box.clickedButton() not in (b1, b2): return
            seguir = box.clickedButton() is b1
        if de_disco: pass
        elif f.is_file() and f.name.lower().endswith('_song.pak.xen'): f = f.parent.parent
        elif f.is_file() and f.name.lower() in ('song.ini', 'notes.mid', 'notes.chart', 'song.json', 'chart.stct'): f = f.parent

        def adelantar():
            """Sala y musicos con los que arranca la vista 3D: se leen mientras se arma el audio."""
            try:
                import camara_real, escenario, personajes
                z = [k for k, _ in camara_real.zonas()]; e = self.aj.get('escenario', 'z_epicstage'); e = e if e in z else z[0] if z else None
                if e: camara_real.usar_zona(e); escenario.cargar_completo(e)
                sk = core.Skeleton()
                for l in 'gbvd': personajes.cargar(personajes.por_defecto(l), sk)
            except Exception: pass                                    # lo informa la vista 3D

        def preparar():                                                   # todo lo pesado, fuera del hilo de la ventana
            import threading
            h = threading.Thread(target=adelantar, daemon=True); h.start()
            try: return leer()
            finally: h.join()

        def leer():
            import mod_abierto, clonehero, rb3_audio, rb3_pak, stagetour
            plan = None
            temp = APPDATA / 'canciones' / hashlib.md5(str(f).encode('utf8')).hexdigest()[:10]
            shutil.rmtree(temp, ignore_errors=True); temp.mkdir(parents=True, exist_ok=True); oficiales.poner(None)
            if de_disco:
                info, plan, sid = oficiales.leer(self.aj.get('root') or juego.raiz() if imp else juego.raiz_de(f), sid_of, temp)
                if seguir: oficiales.seguir_edicion(plan)
                a = self.aj.get('audio_oficiales', {}).get(sid)
                if a and pathlib.Path(a).is_file():
                    import subprocess
                    subprocess.run([rb3_audio.FFMPEG, '-v', 'error', '-y', '-i', a, '-vn', '-ar', '48000', '-b:a', '192k', str(temp / 'mezcla_editor.mp3')], capture_output=True, creationflags=0x08000000)
                elif imp:
                    try: oficiales.audio_importada(sid, temp / 'mezcla_editor.mp3')
                    except Exception: pass                              # sin audio: queda el reloj mudo
                return info, sid, plan
            if f.is_dir() and mod_abierto.es_mod(f): info, plan, sid = mod_abierto.leer(f, pl, temp)
            elif f.is_dir() and clonehero.es_cancion(f): info = clonehero.info(f, temp)
            elif f.is_dir() and stagetour.es_cancion(f): info = stagetour.info(f, temp)
            elif f.is_dir(): raise ValueError('En esa carpeta no hay una canción de Clone Hero (song.ini + notes.mid o notes.chart), de Stage Tour (song.json + chart.stct + audio.native) ni un custom ya convertido (song.ini + Content).')
            else: info = rb3.info(rb3.extraer(f, temp))
            with rb3_audio.una_sola_decodificacion():                     # la voz y la mezcla salen del mismo audio
                if plan is None:
                    sid = ''.join(c for c in info['id'].lower() if c.isalnum())[:40]
                    plan = rb3_pak.plan_inicial(info, pl, sid, cara=False)
                editor.completar_cara(info, plan)
                try:
                    mp3 = pathlib.Path(info['mid']).parent / 'mezcla_editor.mp3'
                    if not mp3.is_file(): mezcla_guardada(info, mp3)
                except Exception: pass                                    # lo informa el editor al iniciar el audio
            return info, sid, plan
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if viejo is not None and getattr(viejo, 'player', None) is not None: viejo.player.pause()
            info, sid, plan = espera.correr(self, 'Abriendo la canción…', preparar)
            ed = editor.Editor(self, info, pl, sid, plan)
        except Exception as ex:
            oficiales.poner(getattr(viejo, 'plan', None))
            QtWidgets.QApplication.restoreOverrideCursor(); QtWidgets.QMessageBox.warning(self, TITULO, 'No se pudo abrir la canción:' + chr(10) * 2 + str(ex if isinstance(ex, ValueError) else repr(ex))); return
        QtWidgets.QApplication.restoreOverrideCursor()
        ed.setWindowFlags(QtCore.Qt.Widget); self.setCentralWidget(ed); ed.show(); self.ed = ed; self.setWindowTitle('%s — %s' % (TITULO, info['nombre']))
        rec = [r for r in self.aj.get('recientes', []) if r != str(f)]; self.aj['recientes'] = ([str(f)] + rec)[:8]; self.aj['ultima_dir'] = str(pathlib.Path(f).parent); guardar_ajustes(self.aj)
        if plan and plan.get('clips_sin_lugar'): QtWidgets.QMessageBox.information(self, TITULO, 'Volviste a importar esta canción y pasé tu edición a la nueva. No encontré lugar para %d clip(s): revisalos.' % plan.pop('clips_sin_lugar'))

    def plantilla_juego(self):
        try: return rb3_pak.dir_plantilla(self.aj.get('root') or juego.raiz())
        except Exception: self.buscar_juego(); return None


    def ska_bytes(self):
        if self.biblioteca is None: raise ValueError('Abrí la biblioteca de animaciones y una animación primero')
        return self.biblioteca.ska_bytes()


def _sin_consolas():
    """Windows: ningun proceso hijo (ffmpeg, onyx) abre una ventana de consola."""
    if sys.platform != 'win32': return
    import subprocess
    orig = subprocess.Popen.__init__
    def init(self, *a, **k):
        k['creationflags'] = k.get('creationflags', 0) | 0x08000000
        si = k.get('startupinfo') or subprocess.STARTUPINFO(); si.dwFlags |= subprocess.STARTF_USESHOWWINDOW; si.wShowWindow = 0; k['startupinfo'] = si
        orig(self, *a, **k)
    subprocess.Popen.__init__ = init


def main():
    _sin_consolas()
    fmt = QtGui.QSurfaceFormat(); fmt.setVersion(3, 3); fmt.setProfile(QtGui.QSurfaceFormat.CoreProfile); fmt.setDepthBufferSize(24); fmt.setSamples(4); QtGui.QSurfaceFormat.setDefaultFormat(fmt)   # vista 3D
    os.environ.setdefault('QT_QPA_PLATFORM', 'windows:nouia')       # sin UI Automation de Windows (lectores y overlays consultan cada item del arbol y pueden trabarlo)
    app = QtWidgets.QApplication(sys.argv)
    try:
        import idioma; idioma.instalar()                               # ingles: traduce los textos de la interfaz
    except Exception: pass
    app.setStyle('Fusion'); app.setWindowIcon(QtGui.QIcon(str(core.AQUI / 'data' / 'icon.png'))); app.setApplicationName('GHWoR UE Animation Studio')
    pal = QtGui.QPalette(); pal.setColor(QtGui.QPalette.Window, QtGui.QColor(36, 38, 45)); pal.setColor(QtGui.QPalette.WindowText, QtGui.QColor(225, 228, 235))
    pal.setColor(QtGui.QPalette.Base, QtGui.QColor(26, 28, 33)); pal.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(36, 38, 45)); pal.setColor(QtGui.QPalette.Text, QtGui.QColor(225, 228, 235))
    pal.setColor(QtGui.QPalette.Button, QtGui.QColor(48, 51, 60)); pal.setColor(QtGui.QPalette.ButtonText, QtGui.QColor(225, 228, 235)); pal.setColor(QtGui.QPalette.Highlight, QtGui.QColor(255, 150, 40))
    pal.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor(20, 20, 20)); app.setPalette(pal)
    try:                                                                  # si la ventana no responde, deja la pila en cuelgue.log (junto al exe)
        import vigia
        vigia.instalar(app, pathlib.Path(sys.executable).resolve().parent / 'cuelgue.log')
    except Exception: pass
    w = Estudio(next((a for a in sys.argv[1:] if pathlib.Path(a).is_file()), None)); w.show(); sys.exit(app.exec())


if __name__ == '__main__':
    main()
