"""Trabajos largos fuera del hilo de la ventana, con un cartel modal: la ventana sigue respondiendo y no se puede editar mientras tanto.

Lo que se pase a correr() no puede tocar widgets.
"""
import threading
import time

from PySide6 import QtCore, QtWidgets


class _Cartel(QtWidgets.QDialog):
    def __init__(self, padre, texto):
        super().__init__(padre, QtCore.Qt.Dialog | QtCore.Qt.CustomizeWindowHint | QtCore.Qt.WindowTitleHint)
        self.setWindowTitle('GHWoR UE Animation Studio'); self.setModal(True); self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.setMinimumWidth(380); self.texto = texto; self.t0 = time.time(); self.listo = False
        v = QtWidgets.QVBoxLayout(self); self.lbl = QtWidgets.QLabel(texto); v.addWidget(self.lbl)
        b = QtWidgets.QProgressBar(); b.setRange(0, 0); b.setTextVisible(False); v.addWidget(b)

    def reject(self):                       # Esc no lo cierra
        if self.listo: super().reject()

    def closeEvent(self, e):
        if self.listo: e.accept()
        else: e.ignore()


def correr(padre, texto, trabajo):
    """Devuelve lo que devuelva trabajo(), o relanza su excepcion."""
    res = {}

    def hacer():
        try: res['valor'] = trabajo()
        except BaseException as ex: res['error'] = ex
    hilo = threading.Thread(target=hacer, daemon=True, name='trabajo')
    d = _Cartel(padre, texto); tm = QtCore.QTimer(d)

    def mirar():
        if hilo.is_alive():
            d.lbl.setText('%s  (%d s)' % (texto, time.time() - d.t0)); return
        tm.stop(); d.listo = True; d.accept()
    tm.timeout.connect(mirar); tm.start(80); hilo.start()
    while hilo.is_alive(): d.exec()
    hilo.join(); tm.stop(); d.deleteLater()
    if 'error' in res: raise res['error']
    return res.get('valor')
