# -*- coding: utf-8 -*-
"""Tokenizador minimo de scripts QB compilados (copia de la logica de qbdis.py) + inyeccion de printf con arreglo de saltos."""
import struct, zlib
def key(s): return zlib.crc32(s.lower().encode('latin1')) ^ 0xFFFFFFFF
def tokens(b):
    """Lista de (pos, tipo, fin). Los saltos 0x47/0x48/0x49 (2 bytes) y 0x27/0x2E (4 bytes) llevan desplazamiento."""
    i = 0; out = []
    while i < len(b):
        p = i; t = b[i]; i += 1
        if t in (0x16, 0x17, 0x1A, 0x4E): i += 4
        elif t == 0x1E: i += 12
        elif t == 0x1F: i += 8
        elif t in (0x1B, 0x1C): n = struct.unpack('<I', b[i:i+4])[0]; i += 4 + n
        elif t in (0x47, 0x48, 0x49): i += 2
        elif t == 0x4A:
            n = struct.unpack('<H', b[i:i+2])[0]; i += 2; i = (i + 3) & ~3; i += n
        elif t in (0x2E, 0x27): i += 4
        elif t == 0x2F: n = struct.unpack('<I', b[i:i+4])[0]; i += 4 + 6 * n
        out.append((p, t, i))
    return out
