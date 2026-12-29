"""Resultados que salen de leer el juego y no cambian mientras no cambien esos archivos: se guardan en la carpeta Usuario para abrir rapido.
Si algo del juego o de los mods cambia (tamano o fecha), se vuelve a leer solo."""
import hashlib, os, pathlib, pickle

import carpeta_propia

CARPETA = carpeta_propia.DATOS / 'cache_lectura'


def firma(archivos, extra=()):
    h = hashlib.sha1(repr(extra).encode())
    for a in sorted(str(x) for x in archivos):
        try: st = os.stat(a); h.update(('%s|%d|%d;' % (a, st.st_size, st.st_mtime_ns)).encode())
        except OSError: h.update((a + '|no;').encode())
    return h.hexdigest()


def leer_o_hacer(nombre, clave, hacer):
    """El resultado guardado con esa clave; si no esta (o esta roto), lo que devuelva hacer(), que queda guardado."""
    p = CARPETA / (nombre + '.pkl')
    try:
        with open(p, 'rb') as f: c, r = pickle.load(f)
        if c == clave: return r
    except (OSError, EOFError, ValueError, pickle.UnpicklingError, AttributeError, ImportError): pass
    r = hacer(); CARPETA.mkdir(parents=True, exist_ok=True); t = p.with_name('%s.%d.tmp' % (nombre, os.getpid()))
    try:
        with open(t, 'wb') as f: pickle.dump((clave, r), f, pickle.HIGHEST_PROTOCOL)
        os.replace(t, p)
    except OSError:
        import personajes; personajes._log('no se pudo guardar %s' % p)
    return r
