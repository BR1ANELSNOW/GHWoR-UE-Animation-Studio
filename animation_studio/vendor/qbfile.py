"""Reads and writes WoR QB files as trees, so data can grow without breaking file offsets.

Section: type(0x0020TT00) id file value next; struct item: type(0x0001TT00) id value next.
Arrays: type count pointer; one element is stored inline in the pointer slot.
"""
import struct

INT, FLOAT, STRING, WSTRING, PAIR, VECTOR, SCRIPT, STRUCT, ARRAY, KEY = 1, 2, 3, 4, 5, 6, 7, 0x0A, 0x0C, 0x0D
INLINE = {INT, FLOAT, KEY, 0x14, 0x1A, 0x1B, 0x1C}  # values stored directly in the slot


def u32(b, o): return struct.unpack_from('>I', b, o)[0]


class Reader:
    def __init__(self, b): self.b = b; self.end = 0

    def mark(self, e): self.end = max(self.end, (e + 3) & ~3)

    def gap(self, o):
        """Zero words the original left before an object; kept so unchanged data is rewritten exactly."""
        g = o - self.end
        return g if 0 < g <= 12 and not any(self.b[self.end:o]) else 0

    def value(self, t, v):
        b = self.b
        if t in INLINE: return v
        if t == STRING: e = b.index(b'\0', v); self.mark(e + 1); return b[v:e]
        if t == WSTRING:
            e = v
            while e < len(b) and b[e:e+2] != b'\0\0': e += 2
            self.mark(e + 2); return b[v:e]
        if t == PAIR: self.mark(v + 12); return struct.unpack_from('>I2f', b, v)
        if t == VECTOR: self.mark(v + 16); return struct.unpack_from('>I3f', b, v)
        if t == STRUCT: return self.struct(v)
        if t == ARRAY: return self.array(v)
        raise ValueError('type %x at %x' % (t, v))

    def struct(self, o):
        gap = self.gap(o); head, first = struct.unpack_from('>2I', self.b, o); self.mark(o + 8)
        items = []; p = first
        while p:
            if p >= len(self.b) or len(items) > 100000: raise ValueError('bad struct %x' % p)
            t, iid, v, nxt = struct.unpack_from('>4I', self.b, p); self.mark(p + 16)
            items.append((t, iid, self.value((t >> 8) & 0xff, v)))
            p = nxt
        return ('struct', head, items, gap)

    def array(self, o):
        gap = self.gap(o); t, n = struct.unpack_from('>2I', self.b, o); self.mark(o + 12)
        et = (t >> 8) & 0xff
        if n == 0: return ('array', t, [], u32(self.b, o + 8), gap)
        if n == 1: slots = [u32(self.b, o + 8)]
        else:
            p = u32(self.b, o + 8); slots = list(struct.unpack_from('>%dI' % n, self.b, p)); self.mark(p + 4 * n)
        if et in INLINE: return ('array', t, slots, None, gap)
        return ('array', t, [self.value(et, s) for s in slots], None, gap)


def read(b):
    head = b[:28]; secs = []; p = 28; r = Reader(b)
    while p < len(b):
        t, iid, fid, v, nxt = struct.unpack_from('>5I', b, p); r.mark(p + 20)
        tt = (t >> 8) & 0xff
        if tt == SCRIPT:
            crc, us, cs = struct.unpack_from('>3I', b, p + 20)
            secs.append([t, iid, fid, ('script', crc, us, b[p+32:p+32+cs]), nxt != 0]); r.mark(p + 32 + cs)
        else:
            compact = v == p + 16  # the data starts in the slot of the next link
            if compact: nxt = 0
            link = 'compact' if compact else 'ff' if nxt == 0xFFFFFFFF else nxt != 0
            if nxt == 0xFFFFFFFF: nxt = 0
            secs.append([t, iid, fid, r.value(tt, v), link])
        q = nxt or r.end
        if q <= p: raise ValueError('section chain stuck at %x' % p)
        p = q
    return head, secs


class Writer:
    def __init__(self): self.b = bytearray()

    def pad(self):
        while len(self.b) % 4: self.b.append(0)

    def put(self, data): o = len(self.b); self.b += data; return o

    def value(self, t, v, pad=True):
        """Returns the slot word; writes out-of-line data at the end."""
        if t in INLINE: return v
        if t == STRING: o = self.put(v + b'\0'); pad and self.pad(); return o
        if t == WSTRING: o = self.put(v + b'\0\0'); pad and self.pad(); return o
        if t == PAIR: return self.put(struct.pack('>I2f', *v))
        if t == VECTOR: return self.put(struct.pack('>I3f', *v))
        if t == STRUCT: return self.struct(v)
        if t == ARRAY: return self.array(v)
        raise ValueError(t)

    def struct(self, s):
        _, head, items, gap = (tuple(s) + (0,))[:4]
        self.put(bytes(gap or 0))
        o = self.put(struct.pack('>2I', head, 0))
        prev = o + 4
        for t, iid, v in items:
            p = self.put(struct.pack('>4I', t, iid, 0, 0))
            struct.pack_into('>I', self.b, prev, p)
            struct.pack_into('>I', self.b, p + 8, self.value((t >> 8) & 0xff, v))
            prev = p + 12
        return o

    def array(self, a):
        _, t, items, empty, gap = (tuple(a) + (0,))[:5]
        self.put(bytes(gap or 0))
        et = (t >> 8) & 0xff; n = len(items)
        o = self.put(struct.pack('>3I', t, n, empty or 0))
        if n == 0: return o
        if n == 1:
            struct.pack_into('>I', self.b, o + 8, self.value(et, items[0])); return o
        table = self.put(bytes(4 * n)); struct.pack_into('>I', self.b, o + 8, table)
        for k, v in enumerate(items):
            struct.pack_into('>I', self.b, table + 4 * k, self.value(et, v, False))
        self.pad()
        return o


def write(head, secs):
    w = Writer(); w.put(head)
    prev = None
    for t, iid, fid, v, linked in secs:
        p = w.put(struct.pack('>5I', t, iid, fid, 0, 0) if linked != 'compact' else struct.pack('>4I', t, iid, fid, 0))
        if prev is not None and prev_linked is True: struct.pack_into('>I', w.b, prev + 16, p)
        tt = (t >> 8) & 0xff
        if tt == SCRIPT:
            _, crc, us, data = v
            struct.pack_into('>I', w.b, p + 12, p + 20)
            w.put(struct.pack('>3I', crc, us, len(data)) + data); w.pad()
        else:
            struct.pack_into('>I', w.b, p + 12, w.value(tt, v))
        if linked == 'ff': struct.pack_into('>I', w.b, p + 16, 0xFFFFFFFF)
        prev = p; prev_linked = linked
    struct.pack_into('>I', w.b, 4, len(w.b))
    struct.pack_into('>I', w.b, 16, len(w.b) - 28)
    return bytes(w.b)
