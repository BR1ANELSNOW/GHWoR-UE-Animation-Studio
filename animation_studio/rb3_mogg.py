"""Lector propio del audio .mogg de Rock Band (versiones 10 a 16): quita la cabecera y, si el audio viene cifrado, lo descifra.
No usa programas externos. El cifrado es AES-128 en modo contador; la clave sale de la cabecera del archivo y de las tablas del formato."""
import pathlib, struct

import numpy as np

M32 = 0xFFFFFFFF

# ---------------------------------------------------------------- AES-128 (propio; el cifrado por bloques va vectorizado con numpy)
def _tablas():
    sbox = [0] * 256; p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 0xFF
        if q & 0x80: q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) & 0xFF ^ ((q << 2) | (q >> 6)) & 0xFF ^ ((q << 3) | (q >> 5)) & 0xFF ^ ((q << 4) | (q >> 4)) & 0xFF
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1: break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox): inv[v] = i
    return sbox, inv


SBOX, INV = _tablas()
def _xt(a): return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = _xt(a); b >>= 1
    return r
NS = np.array(SBOX, dtype=np.uint8); M2 = np.array([_mul(i, 2) for i in range(256)], dtype=np.uint8); M3 = np.array([_mul(i, 3) for i in range(256)], dtype=np.uint8)
SHIFT = np.array([0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12, 1, 6, 11])


def _expandir(clave):
    w = [list(clave[i:i + 4]) for i in range(0, 16, 4)]; rc = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0: t = [SBOX[t[1]] ^ rc, SBOX[t[2]], SBOX[t[3]], SBOX[t[0]]]; rc = _xt(rc)
        w.append([a ^ b for a, b in zip(w[i - 4], t)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(11)]


def aes_cifrar_bloques(bloques, clave):
    """bloques: array (n,16) uint8. Devuelve el cifrado AES-128-ECB de cada fila."""
    rk = [np.frombuffer(k, dtype=np.uint8) for k in _expandir(clave)]; s = bloques ^ rk[0]
    for r in range(1, 11):
        s = NS[s][:, SHIFT]
        if r < 10:
            a = s.reshape(-1, 4, 4); a0, a1, a2, a3 = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
            s = np.stack([M2[a0] ^ M3[a1] ^ a2 ^ a3, a0 ^ M2[a1] ^ M3[a2] ^ a3, a0 ^ a1 ^ M2[a2] ^ M3[a3], M3[a0] ^ a1 ^ a2 ^ M2[a3]], axis=2).reshape(-1, 16)
        s = s ^ rk[r]
    return s


def aes_descifrar_bloque(bloque, clave):
    rk = _expandir(clave); s = [a ^ b for a, b in zip(bloque, rk[10])]
    inv_shift = [0] * 16
    for i, j in enumerate(SHIFT): inv_shift[j] = i
    for r in range(9, -1, -1):
        s = [INV[s[inv_shift[i]]] for i in range(16)]; s = [a ^ b for a, b in zip(s, rk[r])]
        if r:
            o = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                o += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9), _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                      _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11), _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
            s = o
    return bytes(s)


# ---------------------------------------------------------------- tablas del formato (Rock Band 2 / 3 / Lego / Green Day)
CLAVE_V11 = bytes.fromhex('37B2E2B91C74FA9E388108EA3623DBE4')
CLAVES_HV = bytes.fromhex('01220038D201788BDDCDD0F0FE3E247F' '5173ADE5B399B861581AF9B81EA7BEBF' 'C6229430D83C841408737CF223F6EB5A' '021A83F397E9D4B80674146B304C0091')
OCULTAS = bytes.fromhex(
    '7F955B9D94BA12F1D75A67D9164528DD615555AF2391D60A3A428118B4F7F304' '78965D9292B047AC8F5B6DDC1C417EDA6A5553AF20C8DC0A6643DD1CB2A5A40C'
    '7E925C9390ED4AAD8B0736D31041788F600855A826CFD00F65118445B1A0FA57' '79970B9092B044AD8A0E60D914117E8D355D5CFB219CD30E3240D148B8A7A10D'
    '28C35D97C1EC42F1DC5D37DA1447798A325C54F2729DD30D674CD649B4A2F350' '28965E95C5E945AD8A5D648E17402E87365806FD7590D05F3A40D44CB0F7A704'
    '2C9601969BBC15A6DE0E658D17472FDD635455AF76CA845F6244804AB3F4F40C' '7EC40EC69AEB43A0DB0A64DF1C422489635C55F37190DC5D6040D14DB2A3A70D'
    '2C9A0B909ABE47A7885A6DDF131D2E8B605E55F2749CD70E6040801CB7A1F402' '28965B95C1E940A38F0C32DF431D248D610954AB279AD3586016844FB3A4F30D'
    '259308C09ABD10A2D609608F111D7A8F630B5DF221ECD70862408449B0ADF207' '29C30C9696EB10A0DA5932D3174125DC630804AE77CB845A604DDD45B5F4A005')


def _rotr(v, n): v &= 0xFF; return ((v >> n) | (v << (8 - n))) & 0xFF
OPS = [lambda b, f: f ^ b, lambda b, f: f + b, lambda b, f: _rotr(f, b & 7), lambda b, f: _rotr(f, int(b == 0)), lambda b, f: _rotr(int(f == 0), int(b == 0)),
       lambda b, f: _rotr(0xFF ^ f, b & 7), lambda b, f: b ^ int(f == 0), lambda b, f: b + int(f == 0), lambda b, f: b ^ (f + b), lambda b, f: b + (f ^ b),
       lambda b, f: b ^ _rotr(f, int(b == 0)), lambda b, f: b ^ _rotr(f, b & 7), lambda b, f: b + _rotr(f, b & 7), lambda b, f: b + _rotr(f, int(b == 0)),
       lambda b, f: b + _rotr(f, 1), lambda b, f: b + _rotr(f, 2), lambda b, f: b + _rotr(f, 3), lambda b, f: b + _rotr(f, 4), lambda b, f: b + _rotr(f, 5),
       lambda b, f: b + _rotr(f, 6), lambda b, f: b + _rotr(f, 7), lambda b, f: b ^ _rotr(f, 1), lambda b, f: b ^ _rotr(f, 2), lambda b, f: b ^ _rotr(f, 3),
       lambda b, f: b ^ _rotr(f, 4), lambda b, f: b ^ _rotr(f, 5), lambda b, f: b ^ _rotr(f, 6), lambda b, f: b ^ _rotr(f, 7), lambda b, f: b ^ (b + _rotr(f, 5)),
       lambda b, f: b ^ (b + _rotr(f, 3)), lambda b, f: b + (b ^ _rotr(f, 3)), lambda b, f: b + (b ^ _rotr(f, 5)),
       # 32 operaciones mas, solo para las versiones 14 a 16
       lambda b, f: b ^ _rotr(f, 3) ^ 0x1F, lambda b, f: b ^ _rotr(f, 5) ^ 0x07, lambda b, f: b ^ _rotr(f, 2) ^ 0x3F, lambda b, f: b ^ _rotr(f, 6) ^ 0x03,
       lambda b, f: b ^ _rotr(f, 2) ^ 0xC0, lambda b, f: b ^ _rotr(f, 5) ^ 0xF8, lambda b, f: b ^ _rotr(f, 6) ^ 0xFC, lambda b, f: b ^ _rotr(f, 3) ^ 0xE0,
       lambda b, f: b ^ _rotr(f, 6) ^ 0x01, lambda b, f: b ^ _rotr(f, 2) ^ 0x17, lambda b, f: b ^ _rotr(f, 3) ^ 0x0B, lambda b, f: b ^ _rotr(f, 5) ^ 0x02,
       lambda b, f: b ^ _rotr(f, 2) ^ 0x0D, lambda b, f: b ^ _rotr(f, 3) ^ 0x06, lambda b, f: b ^ _rotr(f, 4) ^ 0x03, lambda b, f: b ^ _rotr(f, 1) ^ 0x1B,
       lambda b, f: b ^ (_rotr(f, 4) | 0x05) ^ 0x02, lambda b, f: b ^ (_rotr(f, 3) | 0x0B) ^ 0x04, lambda b, f: b ^ (_rotr(f, 5) | 0x02) ^ 0x01,
       lambda b, f: b ^ (_rotr(f, 6) | 0x01), lambda b, f: b ^ (_rotr(f, 1) | 0x1B) ^ 0x24, lambda b, f: b ^ _rotr(f, 7), lambda b, f: b ^ (_rotr(f, 3) | 0x06) ^ 0x09,
       lambda b, f: b ^ (_rotr(f, 5) | 0x01) ^ 0x02, lambda b, f: b ^ (_rotr(f, 4) | 0x06) ^ 0x01, lambda b, f: b ^ (_rotr(f, 5) | 0x03), lambda b, f: b ^ _rotr(f, 6) ^ 0x01,
       lambda b, f: b ^ (_rotr(f, 2) | 0x19) ^ 0x06, lambda b, f: b ^ (_rotr(f, 4) | 0x0A) ^ 0x05, lambda b, f: f ^ ((b << 5) | 0x1F), lambda b, f: b ^ ((f << 3) + 0x07),
       lambda b, f: b ^ (_rotr(f, 6) | 0x02) ^ 0x01]


def _orden32(semilla):
    """Permutacion de 0..31 con el generador congruencial del formato."""
    usados = [False] * 32; out = []; s = semilla & M32
    for _ in range(32):
        while True:
            s = (s * 0x19660D + 0x3C6EF35F) & M32; t = (s >> 2) & 0x1F
            if not usados[t]: break
        usados[t] = True; out.append(t)
    return out


def _tabla_ops():
    O = [None] * 64
    for i, pos in enumerate(_orden32(0xD5)): O[pos] = OPS[i]
    for i, pos in enumerate(_orden32(0x23E)): O[pos + 32] = OPS[32 + i]
    return O


def _moler(s1, s2, clave, version):
    if version > 13: mapa = []; s = s2
    else: mapa = []; s = s1
    for _ in range(256):
        mapa.append((s >> 2) & 0x3F if version > 13 else (s >> 3) & 0x1F); s = (0x19660D * s + 0x3C6EF35F) & M32
    casos = _orden32(s2)
    if version > 13: casos += [x + 32 for x in _orden32(s1)]
    O = _tabla_ops(); k = bytearray(clave)
    for i in range(16):
        foo = k[i]
        for ix in range(0, 16, 2): foo = O[casos[mapa[k[ix]]]](k[ix + 1], foo) & 0xFF
        k[i] = foo
    return bytes(k)


def _clave_maestra():
    s = 0xEB; out = b''
    for _ in range(8):
        s = (s * 0x19660E + 0x3C6EF35F) & M32; out += struct.pack('<I', s)
    return out


def _revelar(indice):
    k = bytearray(OCULTAS[32 * indice:32 * indice + 32]); roll = lambda a: (a + 19) % 32
    def sw(a, b): k[a], k[b] = k[b], k[a]
    for _ in range(14):
        for i in range(8): sw(roll(i * 4), i * 4 + 2); sw(roll(i * 4 + 3), i * 4 + 1)
        for i in range(8): sw(29 - i * 4, i * 4 + 2); sw(28 - i * 4, i * 4 + 3)
        for i in range(8): sw(roll(4 * (7 - i) + 1), i * 4 + 2); sw(4 * (7 - i), i * 4 + 3)
        for i in range(8): sw(29 - i * 4, i * 4 + 2); sw(roll(4 * (7 - i)), i * 4 + 3)
        for i in range(8): sw(29 - i * 4, roll(i * 4 + 2)); sw(28 - i * 4, i * 4 + 3)
        for i in range(8): sw(29 - i * 4, i * 4 + 2); sw(28 - i * 4, roll(i * 4 + 3))
    m = _clave_maestra(); txt = bytes(a ^ b for a, b in zip(k, m))
    def nib(a): return a - 87 if a > 96 else a - 55 if a > 64 else a - 48 if a > 47 else 0
    return bytes(((nib(txt[2 * i]) << 4) | nib(txt[2 * i + 1])) & 0xFF for i in range(16))


def _magico(semilla, tipo):
    if tipo == 1: v = (0x19660D * ((0x19660D * (semilla ^ 0x5C5C5C5C) + 0x3C6EF35F) & M32) + 0x3C6EF35F) & M32
    else: v = (0x19660D * (semilla ^ 0x36363636) + 0x3C6EF35F) & M32
    return struct.unpack('<I', struct.pack('>I', v))[0]


def descifrar(d):
    """Bytes de un .mogg -> bytes del .ogg que lleva dentro."""
    ver, off = struct.unpack_from('<II', d, 0)
    if ver == 10: return d[off:]
    if not 11 <= ver <= 16: raise ValueError('version de MOGG no soportada: %d' % ver)
    n = struct.unpack_from('<I', d, 16)[0]; p = 20 + n * 8
    nonce = d[p:p + 16]; p += 16; s1 = s2 = 0
    if ver == 11: clave = CLAVE_V11
    else:
        s1 = struct.unpack_from('<I', d, p)[0]; s2 = struct.unpack_from('<I', d, p + 8)[0]; p += 16 + 16
        metodo = {14: 1, 15: 2, 16: 3}.get(ver, 0)
        clave_archivo = aes_descifrar_bloque(d[p:p + 16], CLAVES_HV[16 * metodo:16 * metodo + 16]); p += 16
        indice = struct.unpack_from('<I', d, p)[0] % 6 + 6
        molida = _moler(s1, s2, _revelar(indice), ver); clave = bytes(a ^ b for a, b in zip(molida, clave_archivo))
    datos = np.frombuffer(d, dtype=np.uint8, offset=off); total = len(datos); out = np.empty(total, dtype=np.uint8)
    lo, hi = struct.unpack('<QQ', nonce); PASO = 1 << 19
    for b0 in range(0, (total + 15) // 16, PASO):
        nb = min(PASO, (total + 15) // 16 - b0); idx = np.arange(b0, b0 + nb, dtype=np.uint64)
        bajo = (np.uint64(lo) + idx); alto = np.where(bajo < np.uint64(lo), np.uint64((hi + 1) & 0xFFFFFFFFFFFFFFFF), np.uint64(hi))
        ctr = np.empty((nb, 16), dtype=np.uint8); ctr[:, :8] = bajo.astype('<u8').view(np.uint8).reshape(-1, 8); ctr[:, 8:] = alto.astype('<u8').view(np.uint8).reshape(-1, 8)
        ks = aes_cifrar_bloques(ctr, clave).reshape(-1); a = b0 * 16; z = min(total, a + nb * 16)
        out[a:z] = datos[a:z] ^ ks[:z - a]
    ogg = bytearray(out.tobytes())
    if ogg[:4] == b'HMXA':                                     # cabecera Ogg disfrazada: se restauran la marca y dos campos
        ogg[0:4] = b'OggS'
        for pos, sem, tipo in ((12, s1, 1), (20, s2, 2)):
            v = struct.unpack_from('<I', ogg, pos)[0] ^ _magico(sem, tipo); struct.pack_into('<I', ogg, pos, v)
    if ogg[:4] != b'OggS': raise ValueError('no se pudo descifrar el audio (version %d)' % ver)
    return bytes(ogg)


def a_ogg(mogg, destino):
    pathlib.Path(destino).write_bytes(descifrar(pathlib.Path(mogg).read_bytes())); return pathlib.Path(destino)
