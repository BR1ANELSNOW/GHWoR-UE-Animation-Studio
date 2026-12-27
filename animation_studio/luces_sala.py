"""Luces de una sala de WoR tal como las guarda el juego: el .snp de la zona trae "fotos" de luces (snapshots).

Formato (descifrado 2026-12-21, igual en todas las salas):
- cabecera: fe17e481, cantidad de fotos (dword 1), tabla de offsets desde 0x18 (relativos a 0x104).
- cada foto: 3f830e42, nombre (hash), cantidad de registros, 0, 0, tabla de offsets (cantidad-1), registros alineados a 16.
- registro de luz (clase 259ae4ce, 144 bytes): +0x30 posicion, +0x40 cuaternion (xyzw), +0x60 color rgb, +0x6c intensidad,
  +0x70 especular, +0x7c/+0x80 alcance (empieza a caer / se apaga), +0x84/+0x88 angulo interior / exterior del cono (grados; 80/100 = relleno ancho).
- registro 7166a8b8 (224 bytes): volumen de luz / lente del aparato (haz visible); color en +0x90, tamano en +0x98.
Las fotos de 8 registros son los colores forzados (azul, verde...), las de 79 los ambientes que van cambiando con las notas de luces.
"""
import math, struct

import numpy as np

CLASE_LUZ, CLASE_HAZ, TIPO = 0x259ae4ce, 0x7166a8b8, 0x4be5e3a5
COLORES = {0x073df0ab: 'azul', 0x8f090763: 'verde', 0xfaa0b3e9: 'magenta', 0x26bd8866: 'apagado', 0x574aeda0: 'naranja', 0xa00a2e3e: 'violeta', 0xf7608aaa: 'rojo', 0x1d5c24e6: 'blanco', 0x9a8bb047: 'amarillo'}
_CACHE = {}


def mat_q(q):
    x, y, z, w = q; n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0; x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def leer_snp(d):
    """[(nombre, [luz])] de un .snp. luz = dict(clase, nombre, pos, dir, color, int, esp, r0, r1, a0, a1)."""
    U = lambda o: struct.unpack_from('>I', d, o)[0]; Fl = lambda o: struct.unpack_from('>f', d, o)[0]
    n = U(4); offs = [0] + [U(0x18 + 4 * i) for i in range(n)]; fotos = []
    i0 = d.find(b'\x3f\x83\x0e\x42', 0x18 + 4 * n)          # cabecera de la primera foto (el relleno antes cambia segun la sala)
    if i0 < 0: return fotos
    for s in offs:
        a = i0 + 0x14 + s; h = a - 0x14
        if h < 0 or h + 12 > len(d) or U(h) != 0x3f830e42: continue
        nombre = U(h + 4); c = U(h + 8)
        if not 0 < c < 4096: continue
        r0 = (a + 4 * (c - 1) + 15) // 16 * 16; regs = [r0] + [r0 + U(a + 4 * k) for k in range(c - 1)]; luces = []
        for r in regs:
            if r + 0x90 > len(d) or U(r) != TIPO: continue
            cl = U(r + 0x20); pos = [Fl(r + 0x30 + 4 * j) for j in range(3)]; q = [Fl(r + 0x40 + 4 * j) for j in range(4)]
            R = mat_q(q)
            if cl == CLASE_LUZ:
                luces.append(dict(clase='luz', nombre=U(r + 4), pos=pos, dir=list(-R[:, 1]), R=R, color=[Fl(r + 0x60 + 4 * j) for j in range(3)], int=Fl(r + 0x6c), esp=Fl(r + 0x70),
                                  r0=Fl(r + 0x7c), r1=Fl(r + 0x80), a0=Fl(r + 0x84), a1=Fl(r + 0x88)))
            elif cl == CLASE_HAZ and r + 0xa0 <= len(d):
                luces.append(dict(clase='haz', nombre=U(r + 4), pos=pos, dir=list(-R[:, 1]), R=R, color=[Fl(r + 0x60 + 4 * j) for j in range(3)], tam=Fl(r + 0xa8)))
        fotos.append((nombre, luces))
    return fotos


def fotos_zona(zona):
    """{'colores': {nombre: [luces]}, 'ambientes': [(hash, [luces])] en el orden del archivo, 'todas': {hash: [luces]}}."""
    if zona in _CACHE: return _CACHE[zona]
    out = {'colores': {}, 'ambientes': [], 'todas': {}}
    try:
        import escenario as ES, rb3_pak
        from qblib import key
        b = ES.abrir_pak(ES._pak_zona(zona)); d = [x for e, x in rb3_pak.filas(b) if e[0] == key('.snp')][0]
        nodos = None
        for nm, luces in leer_snp(d):
            for l in luces:                                                    # GH5/BH: el .snp no trae donde va la luz; la ubica el nodo de la sala con su nombre
                if max(abs(x) for x in l['pos']) < 1e-6 and abs(l['R'] - np.eye(3)).max() < 1e-6 or not np.isfinite(l['R']).all():
                    if nodos is None: nodos = ES.nodos_level_object(rb3_pak.filas(b), 'todas')
                    if l['nombre'] in nodos:
                        R, p = nodos[l['nombre']]; l['pos'] = [float(x) for x in p]; l['R'] = R; l['dir'] = list(-R[:, 1])
            out['todas'][nm] = luces
            if nm in COLORES: out['colores'][COLORES[nm]] = luces
            elif luces: out['ambientes'].append((nm, luces))
    except Exception as ex: out['error'] = repr(ex)
    _CACHE[zona] = out; return out
