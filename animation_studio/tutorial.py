"""Tutorial paso a paso del editor de canciones, para alguien que nunca animo nada en Guitar Hero. Se abre con el boton «❓ Tutorial» del panel derecho.
Las imagenes son capturas del propio Studio (data/tutorial), sacadas con pruebas_dev/mk_tutorial.py: si cambia la interfaz, volver a correrlo."""
import pathlib
from PySide6 import QtCore, QtGui, QtWidgets

IMG = pathlib.Path(__file__).resolve().parent / 'data' / 'tutorial'

PASOS = (
    ('Bienvenido', '00_bienvenida', '''<p>Este editor arma <b>lo que se ve</b> mientras suena una canción en Guitar Hero: qué hace cada músico, desde dónde filma la cámara,
las luces y los efectos (letras 3D, dibujos, videoclips).</p>
<p>No hace falta saber animar: todo se hace <b>eligiendo cosas de una lista y poniéndolas en el tiempo</b>, como en un editor de video. Usá <b>Siguiente</b> para avanzar.</p>'''),
    ('Las cuatro zonas de la pantalla', '01_zonas', '''<p><b>1 Biblioteca:</b> todo lo que podés usar. Un clic lo muestra, doble clic lo pone. &nbsp; <b>2 Vista previa:</b> cómo se ve en el juego.
&nbsp; <b>3 Línea de tiempo:</b> la canción de izquierda a derecha; cada fila es una cosa distinta y cada bloque de color es algo que pusiste. &nbsp; <b>4 Panel:</b> letras, efectos, dibujos y videoclips.</p>'''),
    ('El cabezal: el "ahora"', '02_cabezal', '''<p>La línea roja vertical es el <b>cabezal</b>. <b>Hacé clic en la regla de números</b> para moverlo; con ▶ suena la canción desde ahí y ■ la frena.
Con <b>Ctrl + rueda del mouse</b> acercás o alejás la línea de tiempo.</p>
<p>Casi todo lo que agregás <b>aparece donde está el cabezal</b>: primero poné el cabezal donde querés que pase algo.</p>'''),
    ('La vista 3D: como lo filma el juego', '02b_vista_juego', '''<p>Con la vista en <b>"3D · simulación de cámara"</b> ves exactamente lo que va a mostrar el juego en ese momento: el escenario, los músicos moviéndose y la cámara que pusiste.</p>
<p>Arriba elegís el <b>escenario</b> (la sala) para ver cómo queda en cada una. "Luces y niebla" y "Texturas" prenden o apagan esos detalles si la compu va lenta.</p>'''),
    ('La vista 3D libre: mirar desde cualquier lado', '02c_vista_libre', '''<p>Con <b>"3D · libre (orbitar)"</b> manejás vos la cámara del Studio, sin cambiar nada de la canción:</p>
<ul><li><b>Arrastrar</b> con el botón izquierdo: girar alrededor.</li><li><b>Rueda:</b> acercar y alejar.</li><li><b>Botón derecho</b> arrastrando: correrte.</li><li><b>Doble clic:</b> volver al centro.</li></ul>
<p>Sirve para ver dónde está cada cosa en el escenario. Para volver a ver lo del juego, elegí otra vez "simulación de cámara".</p>'''),
    ('Qué músico se ve', '02d_musicos', '''<p>Con estas listas elegís qué personaje se ve de cada músico en la vista previa. Poné <b>el mismo que usás en el juego</b>
(o uno del mismo sexo): los movimientos de hombre y de mujer son distintos y así ves cómo queda de verdad.</p>'''),
    ('Las cámaras: elegir la toma', '03b_camaras_biblio', '''<p>En la Biblioteca abrí <b>Cámaras</b>. Cada una es un lugar desde donde filma el juego (guitarrista cerca, escenario lejos, público, órbita…).
<b>Un clic</b> te la muestra en la vista previa; <b>doble clic</b> o arrastrarla la pone en la línea de tiempo, en el cabezal.</p>
<p><b>Cámaras de momentos y clips</b>: Moment01 a 03 son las del cantante o la banda, 04 a 06 las del guitarrista y 07 a 09 las del bajista. Muestran el clip que esté corriendo ahí.</p>'''),
    ('Las cámaras en la línea de tiempo', '03_camaras', '''<p>La fila <b>Cámaras (Dirección)</b> dice qué toma se ve en cada momento.</p>
<ul><li><b>Doble clic</b> en un lugar vacío crea una cámara.</li><li><b>Clic derecho</b> sobre un bloque para cambiar la toma o dividirla.</li>
<li><b>Arrastrá</b> el bloque para moverlo y el <b>borde</b> para alargarlo.</li></ul>
<p>Consejo: cambiá de cámara cuando cambia la canción (estribillo, solo). Las secciones de arriba (Verse, Chorus…) te ayudan a ubicarte.</p>'''),
    ('Que los músicos se muevan', '04_animaciones', '''<p>Las filas <b>Guitarrista, Bajista y Vocalista</b> tienen las <b>animaciones</b>: cómo se mueve cada uno.</p>
<ul><li>En la Biblioteca abrí <b>Loops</b>: se repiten hasta el siguiente (vienen de GH5, World Tour, Rock Band 3 y otros). Un clic la muestra; arrastrala a la fila del músico.</li>
<li>El bloque dice cuánto dura; estiralo o recortalo del borde.</li>
<li>Los <b>Momentos</b> se hacen una sola vez y después el músico sigue con su loop. <b>Momentos por músico</b> son de uno solo; en <b>Momentos de banda</b> se mueven juntos (se acercan, saltan). Van en la fila Momentos, y los que tienen varias cámaras las traen todas juntas.</li>
<li>Con <b>clic derecho</b> sobre un bloque, <b>Elegir el cuadro inicial…</b> hace que arranque por la mitad de su animación.</li></ul>
<p>Si no ponés nada, el juego usa sus movimientos de siempre.</p>'''),
    ('Letras 3D y efectos', '05_letras', '''<p>Pestaña <b>✨ Letras y efectos</b>: <b>1</b> elegí qué poner y escribí el texto, <b>2</b> apretá <b>Poner en el cabezal</b>.
<b>3</b> Aparece un bloque amarillo en la fila «Letras y efectos 3D»: arrastralo para cambiar cuándo sale; Supr lo borra.</p>
<p><b>4</b> En la vista previa se ve un <b>recuadro amarillo</b> donde va a estar la letra: <b>arrastralo para ubicarla</b> (con Shift, más cerca o más lejos). En el juego aparece ahí.</p>'''),
    ('Cambiar lo que pusiste', '05b_lista', '''<p>En <b>Lo que pusiste</b> está todo, ordenado por tiempo. Elegí uno y abajo le cambiás el texto, el color, el <b>lugar</b>
(↔ derecha/izquierda, ↕ altura, ⤢ cerca/lejos; ⟲ lo vuelve a su lugar), cuándo empieza y cuánto dura. ◀ 0,5 s ▶ lo corre de a medio segundo.</p>'''),
    ('Tus propios dibujos', '06_dibujar', '''<p>Pestaña <b>🎨 Dibujar</b>: un Paint chiquito. Pincel, lápiz, goma, línea, rectángulo, elipse, balde, aerosol, texto con la fuente que quieras y cuentagotas.</p>
<p>Los colores son los que puede mostrar el juego; lo cuadriculado es transparente. Ponele nombre y apretá <b>Guardar y poner en el cabezal</b>: sale en 3D, con volumen, y lo ubicás igual que una letra.</p>'''),
    ('Guardar y llevarlo al juego', '07_exportar', '''<p><b>Guardar proyecto</b> guarda tu trabajo para seguir otro día. <b>Deshacer</b> (o Ctrl+Z) vuelve un paso atrás.
<b>Exportar</b> te pregunta la carpeta y arma la canción para el juego (Ultimate Edition); las letras, efectos y dibujos se ven en <b>Ultimate Edition</b> con la canción en la carpeta Mods.</p>
<p>¡Listo! Empezá simple: dos o tres cambios de cámara, una animación para el guitarrista y una letra en el estribillo.</p>'''),
)


class Tutorial(QtWidgets.QDialog):
    def __init__(self, padre=None):
        super().__init__(padre); self.setWindowTitle('Tutorial del editor'); self.resize(1000, 760); self.i = 0
        l = QtWidgets.QVBoxLayout(self)
        self.tit = QtWidgets.QLabel(); self.tit.setStyleSheet('font-size:19px; font-weight:bold; color:#f7b538'); l.addWidget(self.tit)
        self.img = QtWidgets.QLabel(); self.img.setAlignment(QtCore.Qt.AlignCenter); self.img.setMinimumHeight(200); self.img.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Expanding); l.addWidget(self.img, 3)
        self.txt = QtWidgets.QTextBrowser(); self.txt.setStyleSheet('font-size:14px'); self.txt.setMaximumHeight(190); l.addWidget(self.txt, 1)
        h = QtWidgets.QHBoxLayout(); l.addLayout(h)
        self.cuenta = QtWidgets.QLabel(); h.addWidget(self.cuenta); h.addStretch(1)
        self.ant = QtWidgets.QPushButton('◀ Anterior'); self.ant.clicked.connect(lambda: self.ir(self.i - 1)); h.addWidget(self.ant)
        self.sig = QtWidgets.QPushButton('Siguiente ▶'); self.sig.setDefault(True); self.sig.clicked.connect(lambda: self.ir(self.i + 1)); h.addWidget(self.sig)
        self._pm = QtGui.QPixmap(); self.ir(0)

    def ir(self, i):
        if i >= len(PASOS): self.accept(); return
        self.i = max(0, i); t, img, html = PASOS[self.i]; self.tit.setText(t); self.txt.setHtml(html)
        self._pm = QtGui.QPixmap(str(IMG / (img + '.png'))); self._escalar()
        self.cuenta.setText('Paso %d de %d' % (self.i + 1, len(PASOS))); self.ant.setEnabled(self.i > 0); self.sig.setText('Terminar ✔' if self.i == len(PASOS) - 1 else 'Siguiente ▶')

    def _escalar(self):
        if self._pm.isNull(): self.img.clear(); return
        s = self.img.size(); pm = self._pm if self._pm.width() <= s.width() and self._pm.height() <= s.height() else self._pm.scaled(s, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        self.img.setPixmap(pm)

    def resizeEvent(self, e): super().resizeEvent(e); self._escalar()
