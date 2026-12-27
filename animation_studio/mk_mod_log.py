import struct
from qbtok import tokens
NL = b"\x01"
def pad4(b): return b + NL * (-len(b) % 4)                               # el relleno de las estructuras 4A depende de la posicion: largo multiplo de 4

def insertar(b, pos, ins):
    """Inserta ins en b en pos (limite de token) y suma len(ins) a todo salto 47/48/49 que va de antes de pos a despues de pos."""
    assert len(ins) % 4 == 0
    T = tokens(b); n = len(ins); out = bytearray(b)
    assert pos in {p for p, t, e in T} or pos == len(b)
    for p, t, e in T:
        if t in (0x47, 0x48, 0x49) and p < pos:
            o = struct.unpack('<H', b[p+1:p+3])[0]
            if p + o >= pos: out[p+1:p+3] = struct.pack('<H', o + n)
        elif t in (0x27, 0x2E, 0x2F) and p < pos:
            raise ValueError('salto de tipo %02x antes del punto de insercion: no soportado' % t)
    return bytes(out[:pos]) + ins + bytes(out[pos:])

