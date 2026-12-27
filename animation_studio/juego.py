r"""Donde esta la copia de Warriors of Rock del usuario, y las carpetas que salen de ella.

El Studio no trae personajes ni escenarios: los lee de esa copia. La primera vez que se abre la busca y la propone (pantalla_juego.py); lo elegido
queda en los ajustes ('root'). Sirve la carpeta del juego (la que tiene data\compressed), la que lo contiene junto a otros Guitar Hero
(ahi aparecen tambien las animaciones de esos juegos) o la de Ultimate Edition (que lo tiene en assets).
"""
import json, os, pathlib, re, string, sys, time

NOMBRE = 'Guitar Hero - Warriors of Rock'
AJUSTES = pathlib.Path(os.environ.get('APPDATA', pathlib.Path.home())) / 'GHWoR UE Animation Studio' / 'ajustes.json'
SIN_JUEGO = pathlib.Path('sin_juego')          # no existe: las lecturas fallan como si faltara el archivo
_RAIZ = None
_DATOS = {}


def _vale(d):
    # FreeRide es de Warriors of Rock nomas: GH5 y Band Hero tienen las mismas carpetas
    return (d / 'compressed' / 'ZONES').is_dir() and (d / 'pak' / 'archive' / 'cas_pieces.pak.xen').is_file() and (d / 'compressed' / 'songs' / 'FreeRide_song.pak.xen').is_file()


def datos_de(carpeta):
    """La carpeta data del juego a partir de cualquiera de las que se aceptan; None si ahi no esta."""
    if not carpeta: return None
    k = str(carpeta)
    if _DATOS.get(k) is None:
        c = pathlib.Path(carpeta)
        try: _DATOS[k] = next((d for d in (c / NOMBRE / 'data', c / 'data', c / 'assets' / 'data', c) if _vale(d)), None)
        except OSError: _DATOS[k] = None
    return _DATOS[k]


def es_ue(carpeta):
    """True si es una instalacion de GHWoR: Ultimate Edition."""
    from fuentes_ue import instalacion
    return instalacion(carpeta) is not None


def raiz():
    """La carpeta elegida ('' si todavia no hay)."""
    global _RAIZ
    if _RAIZ is None:
        r = os.environ.get('GHWOR_JUEGOS')
        if not r:
            try: r = json.loads(AJUSTES.read_text(encoding='utf8')).get('root')
            except Exception: r = None
        _RAIZ = r or ''
    return _RAIZ


def datos(carpeta=None):
    """La carpeta data del juego elegido; una que no existe si no hay juego."""
    return datos_de(carpeta or raiz()) or SIN_JUEGO


def raiz_de(archivo):
    """La carpeta elegible de la que sale un archivo del juego (data\\compressed\\songs\\x)."""
    d = pathlib.Path(archivo).parents[2]
    return d.parent.parent if d.parent.name.lower() == NOMBRE.lower() else d.parent


def fijar(carpeta):
    """Cambia de juego: lo que ya se leyo del anterior se olvida. False si ahi no esta."""
    global _RAIZ
    d = datos_de(carpeta)
    if d is None:
        if not carpeta and _RAIZ: _RAIZ = ''; _olvidar(datos())          # sin juego
        return False
    if str(carpeta) != _RAIZ or _olvidar.antes != d: _RAIZ = str(carpeta); _olvidar(d)
    return True


def _olvidar(d):
    _olvidar.antes = d
    import escenario, personajes, camara_real
    escenario.ZONAS = d / 'compressed' / 'ZONES'
    escenario._CACHE.clear(); personajes.MODS = None; personajes.olvidar(); camara_real.olvidar()
    import utileria
    utileria._TABLA = None; utileria._CACHE.clear(); utileria._MARCAS.clear(); utileria._REPOSO.clear(); utileria._ARMADAS.clear()
    import datos_juego, rb3_pak
    datos_juego._MEM.clear()
    rb3_pak._MOM = None


_olvidar.antes = None


def carpeta_para_elegir(c):
    """La que conviene guardar: si al lado hay otros Guitar Hero, la que los contiene a todos."""
    c = pathlib.Path(c); d = datos_de(c)
    if d is None: return None
    j = d.parent
    if j.name.lower() == NOMBRE.lower() and any(x.is_dir() and x != j and re.match(r'(guitar|band) hero', x.name, re.I) for x in j.parent.iterdir()): return j.parent
    return j.parent if j.name.lower() in ('assets', NOMBRE.lower()) and datos_de(j.parent) == d else j


SALTAR = {'windows', 'programdata', '$recycle.bin', 'system volume information', 'appdata', 'node_modules', 'winsxs', '.git', 'recovery', 'perflogs', '$windows.~ws', 'msocache', 'onedrivetemp'}


def buscar(limite=25.0, hondo=5, avisar=None, parar=None):
    """Carpetas de los discos donde esta el juego, las menos hondas primero."""
    t0 = time.time(); salida = []; vistas = set()
    discos = [pathlib.Path(x + ':\\') for x in string.ascii_uppercase if x > 'B' and os.path.isdir(x + ':\\')]
    nivel = sorted(discos, key=lambda d: d.drive == 'C:')
    for _ in range(hondo + 1):
        sig = []
        for c in nivel:
            if time.time() - t0 > limite or (parar is not None and parar()): return salida
            try: hijos = [x for x in os.scandir(c) if x.is_dir(follow_symlinks=False)]
            except OSError: continue
            nombres = {x.name.lower() for x in hijos}
            if 'data' in nombres and datos_de(c / 'data') is not None:
                e = carpeta_para_elegir(c)
                if e is not None and str(e).lower() not in vistas:
                    vistas.add(str(e).lower()); salida.append(str(e))
                    if avisar is not None: avisar(str(e))
                continue
            sig += [pathlib.Path(x.path) for x in hijos if x.name.lower() not in SALTAR and not x.name.startswith('.')]
        nivel = sig
    return salida


# ---------------------------------------------------------------- carpeta Mods
def mods():
    """Carpeta Mods del usuario: la de los ajustes, la que usa Ultimate Edition o la de Documentos. None si no hay."""
    try: aj = json.loads(AJUSTES.read_text(encoding='utf8'))
    except Exception: aj = {}
    if os.environ.get('GHWOR_MODS'): return os.environ['GHWOR_MODS']
    if aj.get('mods') and os.path.isdir(aj['mods']) and (not aj.get('mods_root') or aj.get('mods_root') == str(raiz())): return aj['mods']
    from fuentes_ue import mods as mods_ue
    m = mods_ue(raiz())
    if m and m.is_dir(): return str(m)
    try:
        import oficiales
        m = oficiales.carpeta_mods_ue(aj)
        if m and os.path.isdir(m): return str(m)
    except Exception: pass
    if sys.platform == 'win32':
        import ctypes
        buf = ctypes.create_unicode_buffer(260); ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf); m = pathlib.Path(buf.value) / NOMBRE / 'Mods'
        if m.is_dir(): return str(m)
    return None
