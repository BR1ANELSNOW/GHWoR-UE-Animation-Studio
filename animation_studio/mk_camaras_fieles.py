import struct
def piezas(d):
    """[(inicio, token, fin)] del bytecode."""
    i, out = 0, []
    while i < len(d):
        a = i; t = d[i]; i += 1
        if t in (0x16, 0x17, 0x1a, 0x27, 0x2e, 0x4e): i += 4
        elif t == 0x1e: i += 12
        elif t == 0x1f: i += 8
        elif t in (0x1b, 0x1c): i += 4 + struct.unpack_from('<I', d, i)[0]
        elif t in (0x47, 0x48, 0x49): i += 2
        elif t == 0x4a:
            n = struct.unpack_from('<H', d, i)[0]; i = ((i + 5) & ~3) + n
        elif t == 0x2f: i += 4 + 6 * struct.unpack_from('<I', d, i)[0]
        out.append((a, t, i))
    return out


def saltos(d):
    """[(posicion del desplazamiento, desde donde se cuenta, destino)] de if / else / elseif / jmp."""
    out = []
    for a, t, _ in piezas(d):
        campos = [a + 1] if t in (0x47, 0x48, 0x49) else [a + 1, a + 3] if t == 0x27 else []
        if t in (0x2e, 0x2f): raise ValueError('salto que no se sabe reubicar')
        for c in campos: out.append((c, c, c + struct.unpack_from('<H', d, c)[0]))
    return out


