"""Rutas de Ultimate Edition resueltas desde la instalación elegida."""
from pathlib import Path
import os
import tomllib


def instalacion(raiz):
    if not raiz:
        return None
    path = Path(raiz)
    for folder in (path, *path.parents):
        if (folder / 'GHWoRRecomp.exe').is_file():
            return folder
    return None


def mods(raiz):
    ue = instalacion(raiz)
    if not ue:
        return None
    settings = ue / 'userdata' / 'folders.txt'
    if settings.is_file():
        for line in settings.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            key, _, value = line.partition('=')
            if key.strip().lower() == 'mods' and value.strip():
                path = Path(os.path.expandvars(value.strip()))
                return path if path.is_absolute() else ue / path
    return ue / 'userdata' / 'Mods'


def carpetas_custom(raiz):
    ue = instalacion(raiz)
    if not ue:
        return []
    try:
        options = tomllib.loads((ue / 'ghwor_options.toml').read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return []
    paths = []
    for entry in options.get('launcher_clonehero_folders', '').split('|'):
        if not entry.strip():
            continue
        p = Path(os.path.expandvars(entry.strip()))
        p = p if p.is_absolute() else ue / p
        if p.is_dir() and p not in paths:
            paths.append(p)
    return paths


def paquetes(raiz, carpeta_mods):
    ue = instalacion(raiz)
    locations = []
    if ue:
        locations.extend((ue / 'userdata').glob('*/41560883/00000002/imported-songs-*'))
    if carpeta_mods:
        folder = Path(carpeta_mods)
        locations.extend(folder.glob('imported-*/files'))
        locations.extend(folder.glob('Venue/*/files'))
        locations.extend(folder.glob('Characters/*/files'))
        locations.append(folder / 'Music')
    locations.extend(carpetas_custom(raiz))
    result = set()
    for folder in locations:
        if folder.is_dir():
            result.update(p for p in folder.rglob('*.pak.xen') if p.is_file())
    return sorted(result)


def firma(raiz, carpeta_mods):
    """Cambio de contenido sin leer de nuevo cada paquete grande."""
    output = []
    for path in paquetes(raiz, carpeta_mods):
        try:
            st = path.stat()
            output.append((str(path), st.st_size, st.st_mtime_ns))
        except OSError:
            continue
    return output
