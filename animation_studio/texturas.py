"""Texturas de Xbox 360 de los .tex de WoR (cabecera facecaa7): bloques DXT1/DXT5 (y ATI2 para normales) con enteros de 16 bits invertidos y
direccionamiento teselado de Xenos. Solo se lee el nivel base. Inversa de tex_pc2xenos.construir_imagen.

Entrada de 40 bytes: w0 = 0x0a280200 | (1 si ATI2), w1 = checksum, w2 = (ancho << 16) | alto, w5 = ((niveles-1) << 24) | (bytes por pixel << 16) | (formato << 8),
w8 = largo de los datos, w9 = donde empiezan los datos del nivel base. Formatos: 1 = DXT1, 5 = DXT5, 6 = ATI2.
"""
import struct

import numpy as np

SIN_COMPRIMIR = (16, 32)          # formato 0 con 16 (A1R5G5B5) o 32 (ARGB) bits por pixel: se informan con ese numero como formato
COLOR = (1, 2, 5) + SIN_COMPRIMIR    # los que sirven de textura de color
FORMATO = {1: ('DXT1', 8), 2: ('DXT1', 8), 5: ('DXT5', 16), 6: ('ATI2', 16)}          # 2: tambien bloques DXT1 (8 bytes cada 4x4: correas, cordones)


def alinear(v, a): return (v + a - 1) // a * a


def _tiled(x, y, ancho, log_bpb):
    aw = alinear(ancho, 32)
    macro = ((x >> 5) + (y >> 5) * (aw >> 5)) << (log_bpb + 7)
    micro = ((x & 7) + ((y & 0xE) << 2)) << log_bpb
    off = macro + ((micro & ~0xF) << 1) + (micro & 0xF) + ((y & 1) << 4)
    return ((((off & ~0x1FF) << 3) + ((y & 16) << 7) + ((off & 0x1C0) << 2) + (((((y & 8) >> 2) + (x >> 3)) & 3) << 6) + (off & 0x3F)) >> log_bpb)


def entradas(dt):
    """{checksum: (ancho, alto, formato, offset de datos, largo)} de un .tex descomprimido."""
    if dt[:4] != b'\xfa\xce\xca\xa7': return {}
    pos = struct.unpack_from('>I', dt, 8)[0]; out = {}
    while pos + 40 <= len(dt):
        w = struct.unpack_from('>10I', dt, pos)
        if (w[0] >> 12) not in (0x0a280, 0x0a281): break
        fm = (w[5] >> 8) & 0xff; bpp = (w[5] >> 16) & 0xff
        if fm == 0 and bpp in SIN_COMPRIMIR: fm = bpp
        out[w[1]] = (w[2] >> 16, w[2] & 0xffff, fm, w[9], w[8]); pos += 40
    return out


def _bloques(dt, ancho, alto, off, bpb):
    bw, bh = max(1, (ancho + 3) // 4), max(1, (alto + 3) // 4); lb = 3 if bpb == 8 else 4
    n = alinear(bw, 32) * alinear(bh, 32) * bpb; reg = np.frombuffer(dt, dtype=np.uint8, count=n, offset=off).reshape(-1, bpb)
    ys, xs = np.mgrid[0:bh, 0:bw]; blk = reg[_tiled(xs, ys, bw, lb)]                       # (bh, bw, bpb) en orden de pantalla
    return blk.reshape(bh, bw, bpb // 2, 2)[:, :, :, ::-1].reshape(bh, bw, bpb)          # enteros de 16 bits invertidos -> little endian de PC


def _color565(c):
    r = ((c >> 11) & 31) * 255 // 31; g = ((c >> 5) & 63) * 255 // 63; b = (c & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.int32)


def _dxt_color(bl, con_alfa_en_c0_menor):
    """Bloques de color DXT (8 bytes): (n, 16, 4) RGBA."""
    c0 = bl[:, 0].astype(np.int32) | (bl[:, 1].astype(np.int32) << 8); c1 = bl[:, 2].astype(np.int32) | (bl[:, 3].astype(np.int32) << 8)
    idx = bl[:, 4].astype(np.uint32) | (bl[:, 5].astype(np.uint32) << 8) | (bl[:, 6].astype(np.uint32) << 16) | (bl[:, 7].astype(np.uint32) << 24)
    a, b = _color565(c0), _color565(c1); n = len(bl); pal = np.zeros((n, 4, 4), np.int32); pal[:, :, 3] = 255
    pal[:, 0, :3] = a; pal[:, 1, :3] = b
    cuatro = (c0 > c1) | (not con_alfa_en_c0_menor)
    pal[:, 2, :3] = np.where(cuatro[:, None], (2 * a + b) // 3, (a + b) // 2); pal[:, 3, :3] = np.where(cuatro[:, None], (a + 2 * b) // 3, 0)
    if con_alfa_en_c0_menor: pal[:, 3, 3] = np.where(cuatro, 255, 0)
    sel = (idx[:, None] >> (2 * np.arange(16, dtype=np.uint32))[None, :]) & 3
    sel += (np.arange(n, dtype=np.uint32) * 4)[:, None]                      # cada color, un entero de 32 bits: se copia de una vez
    return pal.astype(np.uint8).view('<u4').ravel()[sel].view(np.uint8).reshape(n, 16, 4)


def _dxt_alfa(bl):
    a0 = bl[:, 0].astype(np.int32); a1 = bl[:, 1].astype(np.int32); n = len(bl)
    bits = np.zeros(n, np.uint64)
    for k in range(6): bits |= bl[:, 2 + k].astype(np.uint64) << np.uint64(8 * k)
    pal = np.zeros((n, 8), np.int32); pal[:, 0] = a0; pal[:, 1] = a1; mayor = a0 > a1
    for k in range(1, 7): pal[:, k + 1] = np.where(mayor, ((7 - k) * a0 + k * a1) // 7, np.where(k <= 4, ((5 - k) * a0 + k * a1) // 5, 0))
    pal[:, 6] = np.where(mayor, pal[:, 6], 0); pal[:, 7] = np.where(mayor, pal[:, 7], 255)
    sel = ((bits[:, None] >> (np.uint64(3) * np.arange(16, dtype=np.uint64))[None, :]) & np.uint64(7)).astype(np.int64)
    return pal.ravel()[sel + (np.arange(n) * 8)[:, None]]


def decodificar_8bit(dt, ancho, alto, off):
    """Textura de un solo canal de 8 bits (formato 0: cielos, degradados, mascaras): teselada por texeles, sin inversion de bytes. Sale como gris opaco."""
    n = alinear(ancho, 32) * alinear(alto, 32); reg = np.frombuffer(dt, dtype=np.uint8, count=n, offset=off)
    ys, xs = np.mgrid[0:alto, 0:ancho]; g = reg[_tiled(xs, ys, ancho, 0)]
    return np.stack([g, g, g, np.full_like(g, 255)], -1)


def decodificar_directa(dt, ancho, alto, bits, off):
    """Sin comprimir, teselada por texeles y big endian: 16 = A1R5G5B5 (el bit alto no es recorte en estos modelos), 32 = ARGB."""
    n = alinear(ancho, 32) * alinear(alto, 32); ys, xs = np.mgrid[0:alto, 0:ancho]
    if bits == 16:
        v = np.frombuffer(dt, dtype='>u2', count=n, offset=off)[_tiled(xs, ys, ancho, 1)].astype(np.int32)
        r, g, b = ((v >> s) & 31 for s in (10, 5, 0))
        return np.stack([r * 255 // 31, g * 255 // 31, b * 255 // 31, np.full_like(v, 255)], -1).astype(np.uint8)
    v = np.frombuffer(dt, dtype=np.uint8, count=4 * n, offset=off).reshape(-1, 4)[_tiled(xs, ys, ancho, 2)]
    return v[:, :, [1, 2, 3, 0]].copy()


def decodificar(dt, ancho, alto, formato, off):
    """Imagen RGBA (alto, ancho, 4) uint8 del nivel base; para ATI2 (normales) los canales X, Y quedan en R, G y Z se reconstruye en B."""
    if formato == 0: return decodificar_8bit(dt, ancho, alto, off)
    if formato in SIN_COMPRIMIR: return decodificar_directa(dt, ancho, alto, formato, off)
    nombre, bpb = FORMATO[formato]; blk = _bloques(dt, ancho, alto, off, bpb); bh, bw = blk.shape[:2]; flat = blk.reshape(-1, bpb)
    if nombre == 'DXT1': px = _dxt_color(flat, True)
    elif nombre == 'DXT5': px = _dxt_color(flat[:, 8:], False); px[:, :, 3] = _dxt_alfa(flat[:, :8])
    else:
        x = _dxt_alfa(flat[:, :8]); y = _dxt_alfa(flat[:, 8:]); px = np.zeros((len(flat), 16, 4), np.int32); px[:, :, 0] = x; px[:, :, 1] = y; px[:, :, 3] = 255
        nx = x / 127.5 - 1; ny = y / 127.5 - 1; nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1)); px[:, :, 2] = (nz * 127.5 + 127.5).astype(np.int32)
    if px.dtype != np.uint8: px = np.clip(px, 0, 255).astype(np.uint8)
    img = np.ascontiguousarray(px).view('<u4').reshape(bh, bw, 4, 4).transpose(0, 2, 1, 3).reshape(bh * 4, bw * 4)
    return np.ascontiguousarray(img[:alto, :ancho]).view(np.uint8).reshape(min(alto, bh * 4), min(ancho, bw * 4), 4)
