"""Camaras propias: se parte de una camara nativa de WoR (ska de 3 huesos: raiz, camara, auxiliar) y se ajusta su posicion, giro y zoom."""
import pathlib, pickle, struct, sys

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import core
import ska_wt2wor as S

BODY, CLIPKEY, START, END, TIME, KIND = 0x01de43a7, 0x52dfeb98, 0x289bdeeb, 0x39e03f6d, 0x906b67ba, 0xa6d2d890
OUT_EVENTS, OUT_CAMS, OUT_EXTRA = 0xc5d6bef1, 0x94a0d895, 0x65c1ecd3
CAM_INDICE, CAM_NOMBRE, CAM_KEY = 0x53f1df98, 0xa1dc81f9, 0x98549ba4
T_INT, T_KEY, T_STR, T_STRUCT, T_ARRAY = 65792, 68864, 66304, 68096, 68608


def lista_camaras(lib, juegos=('Warriors',)):
    """[(clave, duracion s, juego, paquete)] de las animaciones de camara de la copia del usuario (lo arma datos_juego), sin las de escenas gigantes."""
    import datos_juego
    f = pathlib.Path(AQUI) / 'data' / 'camaras_fuera_mapa.pkl'
    fuera = pickle.load(open(f, 'rb')) if f.is_file() else set()          # Ampzilla, batalla final: fuera de cualquier escenario
    return [x for x in datos_juego.cargar('camaras.pkl', None) or buscar_camaras(lib) if x[0] not in fuera]


def buscar_camaras(lib):
    """Las animaciones de camara (<= 3 huesos) de la biblioteca, sin repetidas."""
    import hashlib
    try: conocidas = set(pickle.load(open(pathlib.Path(AQUI) / 'data' / 'camaras_apunta.pkl', 'rb')))          # de dos tomas iguales queda la que usa el catalogo
    except Exception: conocidas = set()
    out = []; vistos = set()
    for k, v in sorted(lib.idx.items(), key=lambda kv: (kv[0] not in conocidas, kv[1][0] != 'Guitar Hero - Warriors of Rock', str(kv[1][0]))):      # primero las de WoR: si una camara esta repetida en otros juegos se queda esa
        try:
            d = lib.read(k)
            if d is None or len(d) < 0x80 or d[0x2d] > 3 or struct.unpack_from('>I', d, 0x20)[0] != 0x68: continue
            dur = struct.unpack_from('>f', d, 0x28)[0]
            h = hashlib.md5(d[0x28:]).hexdigest()                    # mismo contenido (sin la cabecera de offsets) = misma camara
            if dur > 1 and h not in vistos:
                vistos.add(h)
                try:                                              # misma toma con otro nombre: se compara el recorrido (posicion y giro en 6 instantes)
                    c = core.Clip.from_ska(d); fr = max(1, c.frames) - 1; firma = [round(dur, 1)]
                    for f in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
                        firma += [round(float(x) / 0.1) for x in c.sample_trans(1, f * fr, np.zeros(3))]
                        firma += [round(float(x) / 0.05) for x in c.sample_rot(1, f * fr, np.array([0, 0, 0, 1.0]))]
                    firma = tuple(firma)
                    if firma in vistos: continue
                    vistos.add(firma)
                except Exception: pass
                out.append((k, dur, v[0], pathlib.Path(v[1]).name.replace('.pak.xen', '')))
        except Exception: continue
    return out


def necesita_espejo(nombre, letra):
    """Las camaras de guitarrista (a la derecha del escenario) puestas en el bajista (a la izquierda) se espejan para que queden del lado de afuera."""
    n = (nombre or '').lower()
    return letra == 'b' and (n.startswith(('g_', 'guit')) or 'guit' in n)


def espejar_clip(c):
    """Espeja un Clip (core.Clip) respecto del plano X=0: x de las posiciones y (qx, -qy, -qz, qw) de los giros."""
    for b, ks in c.rot.items(): c.rot[b] = {t: np.array([q[0], -q[1], -q[2], q[3]]) for t, q in ks.items()}
    for b, ks in c.trans.items(): c.trans[b] = {t: np.array([-v[0], v[1], v[2]]) for t, v in ks.items()}
    return c


def _recortar(a, hasta):
    """Deja solo los primeros `hasta` segundos de la animacion ya leida (claves, claves propias y duracion). Una camara de cancion entera
    (minutos, con la bandera de tiempos largos) usada como bloque de pocos segundos viaja asi chica y sin esa bandera."""
    if hasta is None or a.duration <= hasta + 0.05: return a
    F = max(2, int(round(hasta * 60)))
    for dic in (a.quats, a.trans):
        for b, ks in list(dic.items()):
            antes = {t: v for t, v in ks.items() if t <= F}; desp = sorted(t for t in ks if t > F)
            if desp and F not in antes:
                ta = max(antes) if antes else None; td = desp[0]
                antes[F] = ks[td] if (ta is None or td - F < F - ta) else ks[ta]
            dic[b] = antes
    if a.ckeys and a.ckey_raw:
        raw = a.ckey_raw; q = 0; fuera = bytearray(); n = 0
        for _ in range(a.ckeys):
            t, typ = struct.unpack_from('>fI', raw, q); tam = 16 if typ == 1 else 12
            if t <= hasta + 1e-3: fuera += raw[q:q + tam]; n += 1
            q += tam
        a.ckey_raw = bytes(fuera); a.ckeys = n
    a.duration = float(hasta)
    if hasta < 34.0: a.flags &= ~S.BIG_TIME
    return a


def cortar(data, desde):
    """La camara a partir de `desde` segundos, como animacion nueva que empieza en 0 (para el clip que arranca por la mitad)."""
    F = int(round(desde * 60))
    if data is None or F <= 0: return data
    a = S.parse(data); F = min(F, max(0, int(round(a.duration * 60)) - 2)); desde = F / 60.0
    def giro(p, q, u):
        p, q = np.asarray(core.decode_q(p), float), np.asarray(core.decode_q(q), float)
        if float(np.dot(p, q)) < 0: q = -q
        r = p + (q - p) * u; return core.encode_q(r / np.linalg.norm(r))
    def lugar(p, q, u): return tuple(float(x + (y - x) * u) for x, y in zip(p, q))
    for dic, mezcla in ((a.quats, giro), (a.trans, lugar)):
        for b, ks in list(dic.items()):
            if not ks: continue
            antes = [t for t in ks if t <= F]; desp = [t for t in ks if t > F]
            ini = ks[max(antes)] if antes else ks[min(desp)]
            if antes and desp and max(antes) < F: t0, t1 = max(antes), min(desp); ini = mezcla(ks[t0], ks[t1], (F - t0) / float(t1 - t0))
            dic[b] = {0: ini, **{t - F: ks[t] for t in sorted(desp)}}
    if a.ckeys and a.ckey_raw:
        raw = a.ckey_raw; q = 0; previo = None; sigue = []
        for _ in range(a.ckeys):
            t, typ = struct.unpack_from('>fI', raw, q); tam = 16 if typ == 1 else 12; e = raw[q + 4:q + tam]; q += tam
            if t <= desde + 1e-3:
                if typ == 1: previo = struct.pack('>f', 0.0) + e          # el zoom que tenia en ese momento
            else: sigue.append(struct.pack('>f', t - desde) + e)
        todas = ([previo] if previo else []) + sigue; a.ckey_raw = b''.join(todas); a.ckeys = len(todas)
    a.duration = float(a.duration - desde); out = bytearray(S.write_wor(a, dedupe=False)); out[36:40] = data[36:40]
    return bytes(out)


def reparar(data):
    """Camaras exportadas antes del arreglo: cuerpo sin comprimir con las banderas comprimidas del original (el motor lo lee mal y se cuelga
    o la camara sale volando). Si no se puede leer tal cual, se prueban las banderas de camara de WoR."""
    if data is None or len(data) < 0x40: return data
    try: S.parse(data); return data
    except Exception: pass
    fl = struct.unpack_from('>I', data, 36)[0]
    for nf in (0x96011000 | (fl & S.BIG_TIME), 0x96011000 | S.BIG_TIME, 0x96011000):
        d = bytearray(data); struct.pack_into('>I', d, 36, nf)
        try: S.parse(bytes(d)); return bytes(d)
        except Exception: continue
    return data


def ajustar(data, d=(0, 0, 0), r=(0, 0, 0), fov=1.0, espejo=False, hasta=None):
    """Aplica a una camara: desplazamiento (en el sistema del padre de la camara), giro propio en grados y escala del zoom (FOV); espejo = invertir izquierda/derecha."""
    a = S.parse(data)
    if hasta is not None: a = _recortar(a, hasta)
    if espejo:
        a.quats = {b: {t: core.encode_q(np.array([q[0], -q[1], -q[2], q[3]])) for t, q in ((t, core.decode_q(v)) for t, v in ks.items())} for b, ks in a.quats.items()}
        a.trans = {b: {t: (-v[0], v[1], v[2]) for t, v in ks.items()} for b, ks in a.trans.items()}
    if 1 in a.trans: a.trans[1] = {t: (v[0] + d[0], v[1] + d[1], v[2] + d[2]) for t, v in a.trans[1].items()}
    if 1 in a.quats and any(r):
        dq = core.euler_to_quat(*r)
        a.quats[1] = {t: core.encode_q(core.qmul(core.decode_q(v), dq)) for t, v in a.quats[1].items()}
    if a.ckeys and fov != 1.0:
        raw = bytearray(a.ckey_raw); q = 0
        for _ in range(a.ckeys):
            typ = struct.unpack_from('>I', raw, q + 4)[0]
            if typ == 1: val = struct.unpack_from('>f', raw, q + 12)[0]; struct.pack_into('>f', raw, q + 12, val * fov)
            q += 16 if typ == 1 else 12
        a.ckey_raw = bytes(raw)
    out = bytearray(S.write_wor(a, dedupe=False))
    fl = struct.unpack_from('>I', data, 36)[0]
    if fl & S.COMP_FLAGS:                        # origen comprimido (GH5/WT/BH...): el cuerpo se reescribio sin comprimir; sus banderas mentirian el formato
        fl = (struct.unpack_from('>I', out, 36)[0] & ~S.POINTERS) | (fl & S.BIG_TIME)
    out[36:40] = struct.pack('>I', fl)           # las camaras nativas llevan sus propias banderas (sin el bit de punteros de los clips de cuerpo)
    if hasta is not None and not (a.flags & S.BIG_TIME): out[38] &= 0xFE          # recortada: ya no usa tiempos largos
    return bytes(out)


def clase_y_evento(sid, i, t_ms, largo_ms, clave_ska, key):
    """(id de la clase, seccion qb de la clase, evento BODY que la dispara)."""
    cid = key('%s_playclip_cam%d' % (sid, i))
    cam = ('struct', 256, [(T_INT, CAM_INDICE, 0), (T_STR, CAM_NOMBRE, b'CAM_PROPIA'), (T_KEY, CAM_KEY, clave_ska)], 0)
    clase = ('struct', 256, [(T_ARRAY, OUT_EVENTS, ('array', T_STRUCT, [], None, 0)), (T_ARRAY, OUT_CAMS, ('array', T_STRUCT, [cam], None, 0)),
                             (T_ARRAY, OUT_EXTRA, ('array', 65536, [], 0, 0))], 0)
    ev = ('struct', 256, [(T_INT, TIME, int(t_ms)), (T_KEY, KIND, BODY),
                          (T_STRUCT, 0x7031f10c, ('struct', 256, [(T_KEY, CLIPKEY, cid), (T_INT, START, 1), (T_INT, END, max(2, int(largo_ms / 1000.0 * 60)))], 0))], 0)
    return cid, clase, ev


def fijar_toma(base, muestras, largo):
    """Camara propia fija: genera la animacion de camara EXACTA de una toma. `base` = ska de una camara nativa de WoR (se usa su estructura de huesos y
    banderas); `muestras` = [(segundo, posicion relativa a la marca del musico, matriz de giro camara->mundo 3x3, campo visual en grados)];
    `largo` en segundos. El hueso 0 queda como identidad y el hueso 1 lleva posicion y giro de cada muestra: asi camara_real.camara_de_clip la lee igual
    que la toma original, y el juego no puede elegir otra."""
    a = S.parse(base)
    if a.duration > largo + 0.05: a = _recortar(a, largo)
    a.duration = float(largo); F = lambda t: int(round(t * 60.0))
    q1, t1, prev = {}, {}, None
    for t, C, R, fov in sorted(muestras, key=lambda m: m[0]):
        f = F(t); q = np.asarray(core.mat_to_quat(np.array(R, dtype=float)), dtype=float)       # OJO: core.mat_to_quat devuelve el cuaternion de la TRANSPUESTA; camara_de_clip hace quat_to_mat(q).T = R
        if prev is not None and float(np.dot(prev, q)) < 0: q = -q
        prev = q; q1[f] = core.encode_q(q); t1[f] = tuple(float(x) for x in C)
    a.quats[0] = {0: core.encode_q(np.array([0.0, 0.0, 0.0, 1.0]))}; a.quats[1] = q1; a.trans[1] = t1; a.trans.pop(0, None)
    fovs = [m[3] for m in muestras]
    if a.ckeys and fovs:
        raw = bytearray(a.ckey_raw); q = 0; val = float(np.radians(float(np.mean(fovs))))
        for _ in range(a.ckeys):
            typ = struct.unpack_from('>I', raw, q + 4)[0]
            if typ == 1: struct.pack_into('>f', raw, q + 12, val)
            q += 16 if typ == 1 else 12
        a.ckey_raw = bytes(raw)
    out = bytearray(S.write_wor(a, dedupe=False)); fl = struct.unpack_from('>I', base, 36)[0]
    if fl & S.COMP_FLAGS: fl = (struct.unpack_from('>I', out, 36)[0] & ~S.POINTERS) | (fl & S.BIG_TIME)
    out[36:40] = struct.pack('>I', fl)
    if not (a.flags & S.BIG_TIME): out[38] &= 0xFE
    return bytes(out)
