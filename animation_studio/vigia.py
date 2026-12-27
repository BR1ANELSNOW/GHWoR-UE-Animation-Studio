"""Si la ventana deja de responder, anota en cuelgue.log donde esta trabada.

NO usar faulthandler.dump_traceback_later: lee las pilas sin el GIL mientras el hilo corre y tira el proceso (0xc0000005 en
_Py_DumpTraceback). Aca la pila se pide con sys._current_frames, con el GIL tomado. Tampoco se tocan objetos de Qt desde el hilo.
"""
import collections
import sys
import threading
import time
import traceback

from PySide6 import QtCore

NO_ANOTAR = (QtCore.QEvent.Paint, QtCore.QEvent.Timer, QtCore.QEvent.UpdateRequest, QtCore.QEvent.MouseMove, QtCore.QEvent.HoverMove, QtCore.QEvent.Wheel)


class _Eventos(QtCore.QObject):
    def __init__(self, padre):
        super().__init__(padre); self.ultimos = collections.deque(maxlen=40)

    def eventFilter(self, o, e):
        try:
            if e.type() not in NO_ANOTAR:
                self.ultimos.append('%.1f %s -> %s %s' % (time.time() % 1000, str(e.type()).split('.')[-1], type(o).__name__, o.objectName()))
        except Exception: pass
        return False


def instalar(app, ruta, espera=5.0, cada=30.0):
    lg = open(ruta, 'a', buffering=1, encoding='utf8', errors='replace')
    ev = _Eventos(app); app.installEventFilter(ev)
    ult = [time.time()]; principal = threading.get_ident()
    tm = QtCore.QTimer(app); tm.timeout.connect(lambda: ult.__setitem__(0, time.time())); tm.start(300)
    app._vigia = (lg, ev, tm)

    def mirar():
        avisado = 0.0
        while True:
            time.sleep(1.0)
            ahora = time.time()
            if ahora - ult[0] <= espera or ahora - avisado <= cada: continue
            avisado = ahora
            try:
                marco = sys._current_frames().get(principal)
                pila = ''.join(traceback.format_stack(marco)) if marco is not None else ''
                del marco
                lg.write('=== %s la ventana lleva %.0f s sin responder ===\n%s--- ultimos eventos ---\n%s\n'
                         % (time.strftime('%Y-%m-%d %H:%M:%S'), ahora - ult[0], pila, '\n'.join(list(ev.ultimos))))
            except Exception:
                pass
    threading.Thread(target=mirar, daemon=True, name='vigia').start()
