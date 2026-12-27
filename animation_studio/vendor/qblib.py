import struct, json, zlib
def key(s): return zlib.crc32(s.lower().encode('latin1')) ^ 0xFFFFFFFF

def lzss(src, out_size):
    N, F, TH = 4096, 18, 2
    ring = bytearray(b' ' * N); r = N - F      # el juego (sub_824819F8) arranca el bufer lleno de 0x20, no de ceros
    out = bytearray(); i = 0; flags = 0
    while len(out) < out_size and i < len(src):
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xff00; i += 1
        if flags & 1:
            c = src[i]; i += 1; out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
        else:
            if i + 1 >= len(src): break
            a, b = src[i], src[i+1]; i += 2
            pos = a | ((b & 0xf0) << 4); ln = (b & 0x0f) + TH + 1
            for k in range(ln):
                c = ring[(pos + k) & (N - 1)]; out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)

def files(pak_path, pab_path):
    pak = open(pak_path, 'rb').read(); pab = open(pab_path, 'rb').read()
    for i in range(0, len(pak), 32):
        ext, off, size, pakn, fn, nm, unk, flags = struct.unpack('>8I', pak[i:i+32])
        if ext == 0x2cb3ef3b: break
        yield fn, pab[off:off+size]

def scripts(q, fid):
    p = 28
    while p + 32 <= len(q):
        t, iid, f2 = struct.unpack('>3I', q[p:p+12])
        if t == 0x00200700 and f2 == fid:
            crc, us, cs = struct.unpack('>3I', q[p+20:p+32])
            raw = q[p+32:p+32+cs]
            body = raw if cs == us else lzss(raw, us)
            if body[-1:] == b'\x24': yield iid, body, us, cs
        p += 4
