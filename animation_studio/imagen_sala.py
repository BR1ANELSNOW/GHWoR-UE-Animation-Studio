"""Ajuste final de imagen de cada sala, como lo hace el juego: saturacion y brillo, y despues la tabla de color (LUT de 32x32x32).

Las salas de WoR usan lut_default. A las importadas de otros Guitar Hero, Ultimate Edition les da lo de su juego: la lista imported_venues_*.txt que
deja al lado de los paquetes dice tone_map (una LUT, o none = sin tabla) y saturation. Las tablas se leen de z_in_game o del paquete de la sala.
"""
import functools

import numpy as np

DEFECTO = r'tex\luts\lut_default_dnc.dds'
LADO = 32


def _tiled3(x, y, z, log):
    """Lugar de un texel en una textura 3D teselada de la Xbox 360 (lado 32)."""
    fuera = ((y >> 4) + (z >> 2) * (LADO >> 4)) * (LADO >> 5)
    macro = ((x >> 5) + fuera) << (log + 7); micro = ((x & 7) + ((y & 6) << 2)) << log
    o = ((y >> 3) + (z >> 2)) & 1; o1 = o + ((((x >> 3) + (o << 1)) & 3) << 1)
    o2 = ((macro + (micro & ~15)) << 1) + (micro & 15) + ((z & 3) << (log + 6)) + ((y & 1) << 4)
    return ((((((((o1 & 1) << 3) + ((o2 >> 6) & 7)) << 3) + (o1 & ~1)) << 2) + (o2 & ~511)) << 3) + (o2 & 63)


def ajustes(zona):
    """(ruta de la LUT o None, saturacion) de la sala."""
    import escenario as ES
    for c in ES._carpetas_mods():
        for t in c.glob('imported_venues_*.txt'):
            for b in t.read_text(encoding='utf-8-sig', errors='replace').split('[venue]'):
                d = {k.strip(): v.strip() for k, v in (x.split('=', 1) for x in b.splitlines() if '=' in x)}
                if d.get('zone', '').lower() != zona.lower(): continue
                m = d.get('tone_map', '')
                return (None if m.lower() == 'none' else m or DEFECTO), float(d.get('saturation') or 1.0)
    return DEFECTO, 1.0


@functools.lru_cache(4)
def _tablas(paquete):
    import escenario as ES, rb3_pak, texturas as TX
    from qblib import key
    out = {}
    for e, d in rb3_pak.filas(ES.abrir_pak(paquete)):
        if e[0] != key('.tex'): continue
        for k, (w, h, fm, off, largo) in TX.entradas(d).items():
            if (w, h, fm) == (LADO, LADO, 32) and largo >= LADO ** 3 * 4: out[k] = d[off:off + LADO ** 3 * 4]
    return out


def tabla(ruta, zona):
    """RGBA uint8 (32, 1024, 4): las 32 capas de azul una al lado de la otra; None si no esta."""
    import escenario as ES
    from qblib import key
    k = key(ruta)
    for p in ES.paks_zona('z_in_game') + ES.paks_zona(zona):
        b = _tablas(p).get(k)
        if b is None: continue
        z, y, x = np.mgrid[0:LADO, 0:LADO, 0:LADO]
        v = np.frombuffer(b, np.uint8).reshape(-1, 4)[_tiled3(x, y, z, 2) >> 2][..., [1, 2, 3, 0]]
        return v.transpose(1, 0, 2, 3).reshape(LADO, LADO * LADO, 4).copy()
    return None
