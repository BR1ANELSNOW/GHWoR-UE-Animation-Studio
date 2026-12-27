"""Animaciones de cuerpo de Rock Band 3 (CharClip de los .milo de char/main/anim) llevadas al esqueleto de WoR.

Formato (medido): lista de canales 'bone_X.pos|quat|rotz' (u32 largo + texto + float peso), 10 u32 =
(0, fin pos, fin escala, fin quat, fin rotx, fin roty, fin rotz, compresion, muestras, tiempos), tiempos en float y las muestras:
pos 3 x int16, quat 4 x int16 / 32767, rot 1 x int16; cada muestra alineada a 16 bytes. Esqueleto RB3: matrices de FILAS, Z arriba, mira a +Y."""
import re, struct, pickle, pathlib, sys
import numpy as np

AQUI = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).resolve().parent))
ESCALA_POS = 1300.0 / 32767          # pulgadas por unidad (se ajusta en pruebas)
ESCALA_ROT = 4 * np.pi / 32767          # codo hasta ~95 grados, dedos ~65 (medido)


def partes(dec):
    """[(tipo, nombre, bytes del objeto)] de un .milo ya descomprimido (objetos separados por ADDEADDE, en el orden del directorio)."""
    p = dec.split(b'\xad\xde\xad\xde')
    lista = [(a.decode(), b.decode()) for a, b in re.findall(rb'\x00\x00\x00[\x03-\x20]([A-Za-z]{3,30})\x00\x00\x00[\x03-\x40]([ -~]{3,64})', p[0])]
    return [(t, n, d) for (t, n), d in zip(lista[1:], p[1:])]


def canales_y_muestras(d):
    """(canales, cabecera, muestras) del bloque de muestras de un CharClip, o None."""
    m = re.search(rb'\x00\x00\x00[\x03-\x30]bone_[ -~]+?\.(pos|quat|rotz|rotx|roty|scale)', d)
    if not m: return None
    p = m.start(); can = []
    while p + 8 <= len(d):
        L = struct.unpack_from('>I', d, p)[0]
        if not 3 <= L <= 64 or d[p + 4:p + 9] != b'bone_': break
        can.append(d[p + 4:p + 4 + L].decode()); p += 8 + L
    hd = struct.unpack_from('>10I', d, p); nt = hd[9]; q = p + 40 + 4 * nt
    npos, nesc, nq, nrx, nry, nrz = hd[1], hd[2] - hd[1], hd[3] - hd[2], hd[4] - hd[3], hd[5] - hd[4], hd[6] - hd[5]
    sz = npos * 6 + nesc * 6 + nq * 8 + (nrx + nry + nrz) * 2; paso = (sz + 15) // 16 * 16; ns = hd[8]
    if hd[7] != 2 or q + ns * paso > len(d): return None
    out = []
    for k in range(ns):
        b = q + k * paso; s = {}; o = b
        for c in can[:npos]: s[c] = np.frombuffer(d, '>i2', 3, o).astype(float) * ESCALA_POS; o += 6
        for c in can[npos:npos + nesc]: o += 6
        for c in can[hd[2]:hd[3]]: s[c] = np.frombuffer(d, '>i2', 4, o).astype(float) / 32767; o += 8
        for c in can[hd[3]:hd[6]]: s[c] = float(np.frombuffer(d, '>i2', 1, o)[0]) * ESCALA_ROT; o += 2
        out.append(s)
    ts = np.frombuffer(d, '>f4', nt, p + 40).astype(float)          # por cada cuadro a 30 fps, la muestra (fraccionaria) que corresponde
    return can, hd, out, ts


def _mezclar(a, b, f):
    out = {}
    for c, v in a.items():
        w = b.get(c, v)
        if c.endswith('.quat'):
            if np.dot(v, w) < 0: w = -w
            q = v * (1 - f) + w * f; out[c] = q / (np.linalg.norm(q) or 1)
        else: out[c] = v * (1 - f) + w * f
    return out


def por_cuadro(muestras, ts):
    """Una pose por cuadro (30 fps): las muestras de RB3 no son parejas en el tiempo, la tabla de tiempos dice cual va en cada cuadro."""
    out = []
    for t in ts:
        i = int(np.floor(t)); f = t - i; i = max(0, min(i, len(muestras) - 1)); j = min(i + 1, len(muestras) - 1)
        out.append(muestras[i] if f < 1e-6 or i == j else _mezclar(muestras[i], muestras[j], f))
    return out


def clips(dec):
    """{nombre: [muestra por cuadro]} de un CharClipSet."""
    r = {}
    for t, n, d in partes(dec):
        if t != 'CharClip': continue
        x = canales_y_muestras(d)
        if x: r[n] = por_cuadro(x[2], x[3]) if len(x[3]) > 1 else x[2]
    return r


# ---------------------------------------------------------------- esqueleto RB3 y paso a WoR
MAPA = {1: 'pelvis', 2: 'spine1', 3: 'spine2', 4: 'spine3', 5: 'neck', 6: 'head',
        7: 'L-clavicle', 8: 'L-upperArm', 9: 'L-foreArm', 10: 'L-hand', 11: 'R-clavicle', 12: 'R-upperArm', 13: 'R-foreArm', 14: 'R-hand',
        15: 'L-thigh', 16: 'L-knee', 17: 'L-ankle', 25: 'L-toe', 18: 'R-thigh', 19: 'R-knee', 20: 'R-ankle', 26: 'R-toe'}
for lado, base in (('L', 33), ('R', 36)):
    for k, dedo in enumerate(('index', 'middlefinger', 'ringfinger', 'pinky')):
        for j in range(3): MAPA[base + 6 * k + j] = '%s-%s0%d' % (lado, dedo, j + 1)
for lado, base in (('L', 57), ('R', 60)):
    for j in range(3): MAPA[base + j] = '%s-thumb0%d' % (lado, j + 1)
M_RB3 = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])          # RB3 (mira a +Y, izquierda -X) -> WoR (mira a -X, izquierda -Y), Z arriba
FPS_RB3 = 30.0


def esqueleto():
    return __import__('datos_juego').aparte('esqueleto_rb3.pkl')


def _qm(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]).T          # en filas, como Milo


def _rz(a): c, s = np.cos(a), np.sin(a); return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.0]])


def globales(sk, s=None):
    """{hueso: matriz 4x4 en FILAS} del esqueleto RB3 con la muestra s (None = reposo)."""
    G = {}
    def g(n):
        if n in G: return G[n]
        l, w, p = sk[n]; M = np.eye(4); M[:3, :3] = l[:3]; M[3, :3] = l[3]
        if s is not None:
            if n + '.quat' in s: M[:3, :3] = _qm(s[n + '.quat'])
            if n + '.rotz' in s: M[:3, :3] = _rz(s[n + '.rotz'])
            if n + '.pos' in s: M[3, :3] = s[n + '.pos']
        G[n] = M if not p or p not in sk else M @ g(p); return G[n]
    for n in sk: g(n)
    return G


def a_wor(muestras, sk_rb3, sk, guitarra=False, microfono=False):
    """core.Clip de WoR con la animacion RB3: cada hueso copia el giro (en el mundo, respecto del reposo) de su par de RB3."""
    import core, judy
    Gw0 = judy.rest_globales(sk); R0 = globales(sk_rb3)
    altura = Gw0[1][2, 3] / R0['bone_pelvis'][3, 2]
    c = core.Clip(sk.n); c.frames = max(1, int(round((len(muestras) - 1) * core.FPS / FPS_RB3)) + 1)
    orden = sorted(MAPA, key=lambda b: (0 if b == 1 else 1, b))
    for k, s in enumerate(muestras):
        R = globales(sk_rb3, s); f = int(round(k * core.FPS / FPS_RB3)); G = dict(enumerate(Gw0))
        def glob(b):
            if b in nuevos: return nuevos[b]
            p = sk.parent[b]; return glob(p) @ judy.local(sk, b) if p >= 0 else judy.local(sk, b)
        nuevos = {}
        for b in sorted(MAPA):                                                   # de la raiz hacia afuera (los padres tienen indice menor)
            n = 'bone_' + MAPA[b]
            if n not in R: continue
            D = M_RB3 @ (R[n][:3, :3].T @ R0[n][:3, :3]) @ M_RB3.T                # giro respecto del reposo, en el marco de WoR (columnas)
            Gb = np.eye(4); Gb[:3, :3] = D @ Gw0[b][:3, :3]
            Pg = glob(sk.parent[b])
            if b == 1:
                pos = Gw0[1][:3, 3] + M_RB3 @ (R[n][3, :3] - R0[n][3, :3]) * altura
            else:
                pos = (Pg @ judy.local(sk, b))[:3, 3]
            Gb[:3, 3] = pos; nuevos[b] = Gb
            L = np.linalg.inv(Pg) @ Gb
            c.set_rot(b, f, core.mat_to_quat(L[:3, :3]))
            if b == 1: c.trans.setdefault(1, {})[f] = L[:3, 3] - sk.rest_t[1]
        # blancos que el juego usa por IK: pies (93, 94) donde quedaron los tobillos; guitarra (112 cuerpo, 113 mastil) como la lleva RB3,
        # asi el juego conecta las manos al instrumento (traste al 114, rasgueo al 115)
        blancos = {93: nuevos[17] @ np.linalg.inv(Gw0[17]) @ Gw0[93] if 17 in nuevos else None, 94: nuevos[20] @ np.linalg.inv(Gw0[20]) @ Gw0[94] if 20 in nuevos else None}
        if guitarra and 'bone_guitar' in R and 1 in nuevos:
            ref = _ref_guitarra(); n = 'bone_pelvis'
            Dr = M_RB3 @ (R[n][:3, :3].T @ R0[n][:3, :3]) @ M_RB3.T; Dw = nuevos[1][:3, :3] @ Gw0[1][:3, :3].T
            gp = Dr.T @ (M_RB3 @ (R['bone_guitar'][3, :3] - R[n][3, :3]) * altura); gr = Dr.T @ (M_RB3 @ R['bone_guitar'][:3, :3].T @ M_RB3.T)
            Gg = np.eye(4); Gg[:3, :3] = Dw @ gr @ ref['gr_rot'].T @ ref['gw_rot']; Gg[:3, 3] = nuevos[1][:3, 3] + Dw @ (gp - ref['gr_pos'] + ref['gw_pos'])
            blancos[112] = Gg
        raiz = judy.local(sk, 0)
        for b, Gb in blancos.items():
            if Gb is None: continue
            L = np.linalg.inv(raiz) @ Gb
            c.set_rot(b, f, core.mat_to_quat(L[:3, :3])); c.trans.setdefault(b, {})[f] = L[:3, 3] - sk.rest_t[b]
        if microfono and 1 in nuevos:                                            # pie (122), microfono (125) y agarres de cada mano (126, 127) como en RB3
            def como_rb3(bw, nr):
                if nr not in R: return None
                D = M_RB3 @ (R[nr][:3, :3].T @ R0[nr][:3, :3]) @ M_RB3.T; Gb = np.eye(4); Gb[:3, :3] = D @ Gw0[bw][:3, :3]
                Gb[:3, 3] = nuevos[1][:3, 3] + M_RB3 @ (R[nr][3, :3] - R['bone_pelvis'][3, :3]) * altura; return Gb
            G122 = como_rb3(122, 'bone_mic_stand_bottom')
            if G122 is not None:
                G122[:3, :3] = Gw0[122][:3, :3]                                   # el pie siempre derecho
                L = np.linalg.inv(raiz) @ G122; c.set_rot(122, f, core.mat_to_quat(L[:3, :3])); c.trans.setdefault(122, {})[f] = L[:3, 3] - sk.rest_t[122]
            else: G122 = Gw0[122]
            G124 = G122 @ judy.local(sk, 123) @ judy.local(sk, 124); G125 = como_rb3(125, 'bone_mic')
            if G125 is not None:
                L = np.linalg.inv(G124) @ G125; c.set_rot(125, f, core.mat_to_quat(L[:3, :3])); c.trans.setdefault(125, {})[f] = L[:3, 3] - sk.rest_t[125]
                for bw, nr in ((126, 'bone_L-hand_mic'), (127, 'bone_R-hand_mic')):
                    Gh = como_rb3(bw, nr)
                    if Gh is None: continue
                    L = np.linalg.inv(G125) @ Gh; c.set_rot(bw, f, core.mat_to_quat(L[:3, :3])); c.trans.setdefault(bw, {})[f] = L[:3, 3] - sk.rest_t[bw]
    return c


_REF = None


def _ref_guitarra():
    """Donde lleva la guitarra un guitarrista de WoR (guit_tara_4horsemen_120) y uno de RB3 (stand_idle_norm_c_med_01), respecto de la pelvis."""
    global _REF
    if _REF is None: _REF = __import__('datos_juego').aparte('rb3_ref_guitarra.pkl')
    return _REF


# ---------------------------------------------------------------- lo que genero mk_mod_rb3.py (en la carpeta Mods del usuario)
_IDX = None


def _indice():
    """{clave: (pab, desplazamiento, largo)} de las animaciones del mod 'Rock Band 3 - animaciones'."""
    global _IDX
    if _IDX is None:
        _IDX = {}
        try:
            import core, personajes          # core pone vendor en el path
            m = personajes.MODS or personajes.carpeta_mods()
            if not m:                                                  # sin ghwor.toml: Mis documentos de Windows
                import ctypes
                buf = ctypes.create_unicode_buffer(260); ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
                m = pathlib.Path(buf.value) / 'Guitar Hero - Warriors of Rock' / 'Mods'
            mods = pathlib.Path(m)
            d = mods / 'System' / 'Rock Band 3 - animaciones'
            for e in pickle.load(open(d / 'anim_loops.pak', 'rb')): _IDX[e[4]] = (d / 'anim_loops.pab', e[1], e[2])
        except Exception: pass
    return _IDX


def leer_clave(k):
    """.ska (WoR) de una animacion de RB3 del mod, o None."""
    r = _indice().get(k)
    if not r: return None
    import chnk
    with open(r[0], 'rb') as f: f.seek(r[1]); d = f.read(r[2])
    return chnk.unpack(d) if d[:4] == b'CHNK' else d


# ---------------------------------------------------------------- animaciones que cada cancion de RB3 pide (eventos [idle] [play] [mellow] [intense])
PISTAS = {'g': 'PART GUITAR', 'b': 'PART BASS', 'v': 'PART VOCALS'}
ESTILO_DE_GENERO = {'metal': 'banger', 'numetal': 'banger', 'prog': 'banger', 'grunge': 'banger', 'hardrock': 'banger',
                    'punk': 'spazz', 'reggaeska': 'spazz', 'newwave': 'spazz', 'popdanceelectronic': 'spazz', 'emo': 'spazz', 'hiphoprap': 'spazz', 'urban': 'spazz',
                    'alternative': 'dramatic', 'indierock': 'dramatic', 'inspirational': 'dramatic', 'country': 'dramatic', 'rbsoulfunk': 'dramatic',
                    'jazz': 'dramatic', 'fusion': 'dramatic', 'latin': 'dramatic', 'poprock': 'rocker', 'pop': 'dramatic'}
TEMPO_DE = {'ktemposlow': 'slow', '16': 'slow', 'ktempomedium': 'medium', '32': 'medium', 'ktempofast': 'fast', '64': 'fast'}


def estados(pistas, div):
    """{letra: [(ms, estado)]} con estado en idle / play / mellow / intense / solo (idle_mellow e idle_intense cuentan como idle de ese animo)."""
    import rb3
    mapa = rb3.tempos(pistas); out = {}; P = dict(pistas)
    for letra, pista in PISTAS.items():
        ev = P.get(pista) or (P.get('PART GUITAR') if letra == 'b' else None) or []
        for e in ev:
            if e[1] != 'meta' or e[2] != 1: continue
            tx = e[3].decode('latin1').strip().strip('[]').lower()
            if tx.startswith(('idle', 'play', 'mellow', 'intense')):
                out.setdefault(letra, []).append((int(round(rb3.ticks_a_ms(e[0], div, mapa))), tx))
    return {k: sorted(v) for k, v in out.items()}


def _familia(clip, letra, estado):
    """True si el clip de RB3 corresponde a ese estado de la cancion."""
    animo = 'ext' if 'intense' in estado else 'mel' if 'mellow' in estado else 'norm'
    animos = {'ext': ('_ext', '_int'), 'mel': ('_mel',), 'norm': ('_norm', '_local', 'headbob', 'pump', 'swaphands')}[animo]
    reposo = estado.startswith('idle')
    if animo == 'norm' and any(x in clip for x in ('_ext', '_int', '_mel')): return False
    if letra in 'gb':
        if clip.startswith('walk'): return False
        tipo = 'stand_idle' if reposo else ('stand_solo' if 'solo' in estado else 'stand_rhythm')
        return clip.startswith(tipo) and any(a in clip for a in animos)
    if any(x in clip for x in ('cowbell', 'tambourine', 'clap', 'drums', 'closeup')): return False
    es_reposo = 'idle' in clip
    return es_reposo == reposo and any(a in clip for a in animos)


def loops_de_cancion(pistas, div, genero, tempo, duracion_ms, semilla=0):
    """[(ms, rol, clave, clave)] de animaciones de Rock Band 3 siguiendo los estados de la cancion, o [] si no hay con que."""
    import random, rb3_pak
    meta = __import__('datos_juego').aparte('rb3_meta.pkl') or {}
    if not meta: return []
    est = ESTILO_DE_GENERO.get(str(genero or '').lower(), 'rocker'); tem = TEMPO_DE.get(str(tempo or '').lower(), 'medium')
    rnd = random.Random(semilla); out = []
    for letra, marcas in estados(pistas, div).items():
        inst = 'mic' if letra == 'v' else 'guitar'; rol = rb3_pak.ROL_DE_LETRA[letra]
        cand = lambda e, filtro: [(k, m[4]) for k, m in meta.items() if m[0] == inst and filtro(m) and _familia(m[3], letra, e)]
        for i, (t, e) in enumerate(marcas):
            fin = marcas[i + 1][0] if i + 1 < len(marcas) else duracion_ms
            opciones = (cand(e, lambda m: m[1] == tem and m[2] == est) or cand(e, lambda m: m[1] == tem) or cand(e, lambda m: True)
                        or cand('play', lambda m: m[1] == tem))
            if not opciones: continue
            previo = None
            while t < fin - 500:
                k, seg = rnd.choice([o for o in opciones if o[0] != previo] or opciones); previo = k
                out.append((int(t), rol, k, k)); t += max(4000, int(seg * 1000) * rnd.randint(1, 2))
    return sorted(out)
