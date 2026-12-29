"""Donde guarda el Studio lo suyo (ajustes, caches, temporales, recuperacion): la carpeta Usuario, al lado del programa y en su mismo disco.

Si ahi no se puede escribir (Archivos de programa), queda en la carpeta de datos de Windows, como antes. Hay que importarlo antes que nada: tambien
manda ahi los temporales de Python.
"""
import os, pathlib, shutil, sys, tempfile, time

NOMBRES = ['GHWoR UE Animation Studio']


def _viejas():
    for v in ('APPDATA', 'LOCALAPPDATA'):
        for n in NOMBRES:
            if os.environ.get(v): yield pathlib.Path(os.environ[v]) / n


def _elige():
    if getattr(sys, 'frozen', False):
        d = pathlib.Path(sys.executable).resolve().parent
        # recien compilado: la carpeta del programa se rehace entera, asi que va un nivel mas arriba
        if d.name == 'Programa' or d.parent.name == 'dist': d = d.parent
    else: d = pathlib.Path(__file__).resolve().parent.parent; d = d.parent if d.name == 'Codigo' else d
    d = d / 'Usuario'; nueva = not d.exists()
    try:
        d.mkdir(parents=True, exist_ok=True); p = d / ('prueba_%d' % os.getpid()); p.write_bytes(b''); p.unlink()
    except OSError:
        d = pathlib.Path(os.environ.get('LOCALAPPDATA', str(pathlib.Path.home()))) / NOMBRES[0]; d.mkdir(parents=True, exist_ok=True); return d
    if nueva:
        # la primera vez trae lo que habia en la carpeta de Windows; las caches se vuelven a armar solas
        for v in _viejas():
            if v.is_dir() and v != d: shutil.copytree(v, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns('cache_*', 'mezclas', 'canciones', 'oficiales'))
    return d


DATOS = _elige()
TEMPORALES = DATOS / 'temporales'; TEMPORALES.mkdir(exist_ok=True); tempfile.tempdir = str(TEMPORALES)
for _f in TEMPORALES.iterdir():
    # lo que quedo de otros dias
    try:
        if time.time() - _f.stat().st_mtime > 3 * 86400: shutil.rmtree(_f) if _f.is_dir() else _f.unlink()
    except OSError: pass
