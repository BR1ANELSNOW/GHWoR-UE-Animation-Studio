"""CHNK files of data\\compressed: raw deflate in chunks of up to 0x80000 bytes.

Chunk header (0x80 bytes, big endian): 'CHNK', header size, compressed size, offset of the next chunk from this
one (0xFFFFFFFF on the last), size of the next chunk, decompressed size, offset of this chunk in the output.
chnk.py unpack <in> <out> | pack <in> <out>
"""
import struct, sys, zlib

CHUNK, ALIGN = 0x80000, 0x800


def unpack(b):
    out = bytearray(); p = 0
    while True:
        magic, hsz, csz, nxt, nsize, dsz, doff = struct.unpack_from('>4s6I', b, p)
        if magic != b'CHNK': raise ValueError('no CHNK at %x' % p)
        data = zlib.decompress(b[p + hsz:p + hsz + csz], -15)
        if len(data) != dsz or doff != len(out): raise ValueError('chunk %x' % p)
        out += data
        if nxt == 0xFFFFFFFF: return bytes(out)
        p += nxt


def pack(data, total_align=0x8000):
    parts = []
    for off in range(0, len(data), CHUNK):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        z = c.compress(data[off:off + CHUNK]) + c.flush()
        parts.append((off, len(data[off:off + CHUNK]), z))
    sizes = [(0x80 + len(z) + ALIGN - 1) // ALIGN * ALIGN for _, _, z in parts]
    out = bytearray()
    for i, (off, dsz, z) in enumerate(parts):
        last = i == len(parts) - 1
        head = struct.pack('>4s6I', b'CHNK', 0x80, len(z), 0xFFFFFFFF if last else sizes[i],
                           0 if last else sizes[i + 1], dsz, off)
        chunk = head + bytes(0x80 - len(head)) + z
        out += chunk + bytes(sizes[i] - len(chunk))
    while len(out) % total_align: out.append(0)
    return bytes(out)


if __name__ == '__main__':
    mode, src, dst = sys.argv[1:4]
    b = open(src, 'rb').read()
    r = unpack(b) if mode == 'unpack' else pack(b)
    open(dst, 'wb').write(r); print(mode, len(b), '->', len(r))
