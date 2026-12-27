"""Native .ska converter: GH World Tour band animations (version 0x68, flags 0x068B....) -> GH5 / WoR layout.

WT stores quaternion keys compressed (per-key flag word saying which components are 1 or 2 bytes) and translation
keys with a packed time; GH5/WoR stores quaternion keys raw (time + x,y,z shorts, 16-byte aligned per bone) and
translation keys as four floats (time, x, y, z). Header, key times, bone order, partial-anim mask and custom keys are
the same, so the animation itself is unchanged.
"""
import struct
TOLERANTE = False

NO_OFF = 0xFFFFFFFF
TRANS_FLOAT_TIME, NO_SEP_TIME, POINTERS, COMP_FLAGS, PARTIAL_ANIM, BIG_TIME = 1 << 31, 1 << 28, 1 << 22, 1 << 23, 1 << 19, 1 << 8
K_COMP, K_X, K_Y, K_Z = 1 << 14, 1 << 13, 1 << 12, 1 << 11
DEAD = 0xDEAD


class Ska:
    pass


def s16(v): return v - 0x10000 if v & 0x8000 else v


def parse(d):
    a = Ska()
    (a.size, a.anim_off, a.null_off, a.bp_off, a.b_off, a.c_off, a.partial_off, a.d_off,
     a.version, a.flags) = struct.unpack_from('>10I', d, 0)
    if a.version != 0x68: raise ValueError('ska version %#x' % a.version)
    a.duration, = struct.unpack_from('>f', d, 0x28)
    a.unk, a.bones, a.quat_changes = struct.unpack_from('>BBH', d, 0x2c)
    a.floats = d[0x30:0x70]
    a.trans_changes, a.ckeys = struct.unpack_from('>HH', d, 0x70)
    a.ckey_pos, a.quat_pos, a.trans_pos, a.qsize_pos, a.tsize_pos = struct.unpack_from('>5I', d, 0x74)
    qs = struct.unpack_from('>%dH' % a.bones, d, a.qsize_pos)
    ts = struct.unpack_from('>%dH' % a.bones, d, a.tsize_pos)
    a.partial = None
    if a.flags & PARTIAL_ANIM and a.partial_off not in (0, NO_OFF):
        a.partial = d[a.partial_off:a.partial_off + 20]
    # quaternions
    a.quats = {}
    p = a.quat_pos
    comp = a.flags & COMP_FLAGS
    sep_time = comp and not (a.flags & NO_SEP_TIME) and (a.flags & BIG_TIME)
    for bone in range(a.bones):
        n = qs[bone]
        if not n: continue
        end = p + n; keys = {}
        while p < end:
            if comp:
                if sep_time: t, w = struct.unpack_from('>HH', d, p); p += 4
                else: w, = struct.unpack_from('>H', d, p); t = w & 0x7ff; p += 2
                if w & K_COMP:
                    if not w & (K_X | K_Y | K_Z):
                        vals = (0, 0, 0); p += 2
                    else:                                           # each component 1 byte (signed) or 2, 2-byte ones aligned
                        vals, q = [], p
                        for bit in (K_X, K_Y, K_Z):
                            if w & bit: vals.append(struct.unpack_from('>b', d, q)[0]); q += 1
                            else:
                                if (q - p) & 1: q += 1
                                vals.append(struct.unpack_from('>h', d, q)[0]); q += 2
                        if (q - p) & 1: q += 1
                        p = q
                else:
                    vals = struct.unpack_from('>3h', d, p); p += 6
            else:
                t, *vals = struct.unpack_from('>H3h', d, p); p += 8
            if t != DEAD: keys[t] = tuple(vals)
        if p != end:
            if not TOLERANTE: raise ValueError('quat stream bone %d: %d != %d' % (bone, p, end))
            p = end
        a.quats[bone] = keys
        if not comp and p % 16: p += 16 - p % 16
    # translations
    a.trans = {}
    p = a.trans_pos; first = True
    for bone in range(a.bones):
        n = ts[bone]
        if not n: continue
        end = p + n; keys = {}
        while p < end:
            if a.flags & TRANS_FLOAT_TIME:
                t, x, y, z = struct.unpack_from('>4f', d, p); p += 16; t = int(t)
            else:
                ft, lt, _ = struct.unpack_from('>BHB', d, p); p += 4
                t = ft - 64 if lt == 0 else lt
                if first and not keys: p += 12
                x, y, z = struct.unpack_from('>3f', d, p); p += 12
            keys[t] = (x, y, z)
        if p != end: raise ValueError('trans stream bone %d' % bone)
        a.trans[bone] = keys; first = False
    a.ckey_raw = b''
    if a.ckeys:
        q = a.ckey_pos
        for _ in range(a.ckeys):
            typ, = struct.unpack_from('>I', d, q + 4)
            q += 16 if typ == 1 else 12
        a.ckey_raw = d[a.ckey_pos:q]
    return a


def decimate(keys, tol):
    """Drops keys the engine rebuilds anyway by interpolating its neighbours (error <= tol of 32767 per component).
    Same result as the original pure-Python loop, done with numpy (the old one took minutes on long lipsync clips)."""
    if len(keys) < 3: return keys
    import numpy as np
    T = np.array([k[0] for k in keys], dtype=np.float64); V = np.array([k[1][:3] for k in keys], dtype=np.float64)
    out = [keys[0]]; n = len(keys); i = 0
    if tol >= 0 and (V == V[0]).all(): return [keys[0], keys[-1]]          # quieto todo el tramo: lo mismo que da el bucle, sin recorrerlo
    while i < n - 1:
        j = i + 1
        while j + 1 < n:
            t0 = T[i]; v0 = V[i]; t1 = T[j + 1]; v1 = V[j + 1]
            seg = V[i + 1:j + 1]; tm = T[i + 1:j + 1, None]
            if np.all(np.abs(v0 + (v1 - v0) * (tm - t0) / (t1 - t0) - seg) <= tol): j += 1
            else: break
        out.append(keys[j]); i = j
    return out


MENOR_VISIBLE = frozenset(range(33, 128))     # dedos y huesos auxiliares: se pueden decimar mas que el cuerpo y los brazos


def write_wor(a, dedupe=False, tol=3, ttol=None, fino=False):
    """WoR layout: header | quats | trans | bone sizes | custom keys | partial mask | seek table (20 points)."""
    qdata, qsz, qchanges, seek = bytearray(), [0] * a.bones, 0, {}
    for bone in sorted(a.quats):
        keys = sorted(a.quats[bone].items()); body = bytearray(); start = len(qdata)
        if dedupe: keys = decimate(keys, tol * 8 if (fino and bone in MENOR_VISIBLE) else tol)
        seek[bone] = [(t, start + 8 * i) for i, (t, v) in enumerate(keys)]
        for t, v in keys: body += struct.pack('>H3h', t, *v); qchanges += 1
        qsz[bone] = len(body); qdata += body
        if len(qdata) % 16: qdata += bytes.fromhex('DEADDEADDEADDEAD')
    qdata += bytes(-len(qdata) % 128)
    tdata, tsz, tchanges = bytearray(), [0] * a.bones, 0
    for bone in sorted(a.trans):
        body = bytearray()
        keys = sorted(a.trans[bone].items())
        # la mayoría de los huesos no se desplazan: con dedupe quedan solo la primera y la última clave
        if dedupe: keys = decimate(keys, 0.00005 * tol if ttol is None else ttol)
        for t, v in keys: body += struct.pack('>4f', float(t), *v); tchanges += 1
        tsz[bone] = len(body); tdata += body
    tdata += bytes(-len(tdata) % 128)
    blocks = struct.pack('>%dH' % a.bones, *qsz); blocks += bytes(max(0, 256 - len(blocks)))
    blocks += struct.pack('>%dH' % a.bones, *tsz); blocks += bytes(-len(blocks) % 4)
    # seek table: for 20 evenly spaced times, the offset (from 0x100) of each bone's last key at or before it
    frames = a.duration * 60
    table = bytearray(struct.pack('>20I', *[80 + i * a.bones * 4 for i in range(20)]))
    for i in range(20):
        target = int(i * frames / 20) - 2      # at or before the stock seek point (a seek may start early, never late)
        for bone in range(a.bones):
            ks = seek.get(bone)
            if not ks: table += bytes.fromhex('FFFFFFFF'); continue
            off = ks[0][1]
            for t, o in ks:
                if t > target: break
                off = o
            table += struct.pack('>I', off)
    camera = a.bones <= 3 and not a.partial
    flags = (0x96011000 if camera else 0x960B5000) | POINTERS
    if not a.partial: flags &= ~PARTIAL_ANIM
    if a.duration > 34.11 or a.flags & BIG_TIME: flags |= BIG_TIME
    quat_pos = 256
    trans_pos = quat_pos + len(qdata)
    qsize_pos = trans_pos + len(tdata)
    ckey_pos = qsize_pos + len(blocks) if a.ckey_raw else NO_OFF
    partial_off = qsize_pos + len(blocks) + len(a.ckey_raw) if a.partial else NO_OFF
    bp_off = qsize_pos + len(blocks) + len(a.ckey_raw) + (len(a.partial) if a.partial else 0)
    total = bp_off + len(table)
    head = struct.pack('>10I', total, 0x20, 500, bp_off, NO_OFF, NO_OFF, partial_off, 0, 0x68, flags)
    head += struct.pack('>fBBH', a.duration, 0, a.bones, qchanges & 0xffff) + a.floats
    head += struct.pack('>HH5I', tchanges & 0xffff, a.ckeys, ckey_pos, quat_pos, trans_pos, qsize_pos, qsize_pos + 256)
    head += bytes(256 - len(head))
    return bytes(head + qdata + tdata + blocks + a.ckey_raw + (a.partial or b'') + table)


def is_wt(d):
    return len(d) > 0x28 and struct.unpack_from('>I', d, 0x20)[0] == 0x68 and struct.unpack_from('>I', d, 0x24)[0] & COMP_FLAGS


def convert(d):
    return write_wor(parse(d), dedupe=True, tol=80)   # ~0.3 deg max error; keeps a song pak under WoR's ~9 MB song heap
