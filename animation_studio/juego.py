r"""Donde esta la copia de Warriors of Rock del usuario, y las carpetas que salen de ella.

El Studio no trae personajes ni escenarios: los lee de esa copia. La primera vez que se abre la busca y la propone (pantalla_juego.py); lo elegido
queda en los ajustes ('root'). Sirve la carpeta del juego (la que tiene data\compressed), la que lo contiene junto a otros Guitar Hero
(ahi aparecen tambien las animaciones de esos juegos) o la de Ultimate Edition (que lo tiene en assets).
"""
import carpeta_propia
import json, os, pathlib, re, string, struct, sys, time

NOMBRE = 'Guitar Hero - Warriors of Rock'
AJUSTES = carpeta_propia.DATOS / 'ajustes.json'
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


def archivo_pak(nombre, d=None):
    """Un pak general del juego (qb.pak.xen, qs.pak.xen): el juego limpio los trae comprimidos en data\\compressed\\PAK; algunas copias con mods, sueltos en data\\pak."""
    d = d or datos(); lugares = [d / 'compressed' / 'PAK' / nombre, d / 'compressed' / nombre, d / 'pak' / nombre]
    return next((p for p in lugares if p.is_file()), lugares[0])


def leer_pak(nombre, d=None):
    import chnk
    b = archivo_pak(nombre, d).read_bytes()
    return chnk.unpack(b) if b[:4] == b'CHNK' else b


def qb(d=None):
    """(archivo, contenido) de cada .qb general del juego."""
    pak, pab = leer_pak('qb.pak.xen', d), leer_pak('qb.pab.xen', d); base = struct.unpack_from('>I', pak, 4)[0]
    for o in range(0, len(pak) - 31, 32):
        e = struct.unpack_from('>8I', pak, o)
        if e[0] in (0x2cb3ef3b, 0xb524565f): break
        # cuenta desde el principio del .pab, desde el primer archivo o desde la fila, segun la copia
        for b in (e[1], e[1] - base, o + e[1] - len(pak)):
            q = pab[b:b + e[2]] if 0 <= b < len(pab) else b''
            if len(q) == e[2] >= 8 and struct.unpack_from('>I', q, 4)[0] == len(q): yield e[4], q; break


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
