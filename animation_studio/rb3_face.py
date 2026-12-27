"""Lipsync aproximado para WoR: clips faciales parciales (30 huesos de la cara) que abren y cierran la boca con las notas de la voz.

Las canciones nativas traen un .ska facial por tramo de ~30 s (huesos 63-92, animacion parcial) y lo disparan con band_playfacialanim.
Aqui se toma una animacion nativa como modelo: su pose de boca mas abierta y su pose mas cerrada (de TODOS los huesos de la cara) se mezclan segun
la apertura que pide la voz (RB3 PART VOCALS), y se escribe un .ska nuevo con el mismo formato parcial.
"""
import pathlib, sys

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import core
import ska_wt2wor as S

ATAQUE, SOLTAR = 70, 110            # ms
APERTURA = 0.85
VOCALES = {'a': 1.0, 'o': 0.8, 'e': 0.75, 'i': 0.55, 'u': 0.6}


def poses(plantilla):
    """(clip, huesos, pose cerrada, pose abierta) de una animacion facial nativa."""
    a = S.parse(plantilla); c = core.Clip.from_ska(plantilla)
    huesos = sorted(set(a.quats) | set(a.trans))
    # el hueso que mas se mueve es la mandibula; sus extremos fijan las poses
    def ang(b):
        ks = a.quats.get(b, {}); qs = [core.decode_q(v) for v in ks.values()]
        if len(qs) < 2: return 0, None, None
        med = qs[len(qs) // 2]; d = [2 * np.arccos(min(1.0, abs(float(np.dot(q, med))))) for q in qs]
        return max(d), int(np.argmax(d)), int(np.argmin(d))
    mejor = max(huesos, key=lambda b: ang(b)[0]); _, i_max, i_min = ang(mejor)
    tiempos = sorted(a.quats[mejor]); t_abierta, t_cerrada = tiempos[i_max], tiempos[i_min]
    nul = np.zeros(4); ident = lambda b: np.array([0, 0, 0, 1.0])
    def pose(t): return ({b: c.sample_rot(b, t, ident(b)) for b in huesos}, {b: c.sample_trans(b, t, np.zeros(3)) for b in huesos})
    return a, huesos, pose(t_cerrada), pose(t_abierta), mejor


def envolvente(notas, t_ini, t_fin, vocal_de=None):
    """[(ms, apertura 0-1)] puntos de cambio para el tramo [t_ini, t_fin] segun las notas de voz [(inicio, duracion, pitch)]."""
    pts = [(t_ini, 0.0)]
    for t0, d, p in notas:
        if t0 + d < t_ini or t0 > t_fin: continue
        v = APERTURA * (vocal_de(t0) if vocal_de else 0.8)
        pts += [(t0 - 5, 0.0), (t0 + ATAQUE, v), (max(t0 + ATAQUE + 10, t0 + d - 20), v * 0.9), (t0 + d + SOLTAR, 0.0)]
    pts.append((t_fin, 0.0))
    pts.sort(); out = []
    for t, w in pts:
        if out and t <= out[-1][0]: t = out[-1][0] + 1
        out.append((t, w))
    return out


def clip_facial(plantilla, pose_c, pose_a, huesos, pts, t0_ms):
    """Escribe un .ska facial (formato de la plantilla) con las claves de apertura de pts (tiempos absolutos de la cancion)."""
    a = S.parse(plantilla); dur = (pts[-1][0] - t0_ms) / 1000.0
    a.duration = dur; fr = lambda t: max(0, int(round((t - t0_ms) / 1000.0 * core.FPS)))
    rc, tc = pose_c; ra, ta = pose_a
    a.quats = {}; a.trans = {}
    for b in huesos:
        a.quats[b] = {}; a.trans[b] = {}
        for t, w in pts:
            f = fr(t)
            q = core.slerp(rc[b], ra[b], w); a.quats[b][f] = core.encode_q(q)
            a.trans[b][f] = tuple(float(x) for x in (tc[b] + (ta[b] - tc[b]) * w))
    a.quat_changes = sum(len(k) for k in a.quats.values())
    return S.write_wor(a, dedupe=False)


def vocal_de_letra(letras):
    """Apertura segun la vocal de la silaba mas cercana: letras = [(ms, texto)] ordenadas."""
    import bisect
    ts = [t for t, _ in letras]
    def f(t):
        if not ts: return 0.8
        i = max(0, bisect.bisect_right(ts, t + 30) - 1); txt = letras[i][1].lower()
        v = [VOCALES[c] for c in txt if c in VOCALES]
        return max(v) if v else 0.7
    return f


def tramos(notas, max_ms=28000, hueco=5000):
    """Agrupa las notas en tramos de hasta ~28 s, cortando donde haya silencios largos."""
    out = []; ini = None; ult = None
    for t0, d, p in notas:
        if ini is None: ini = t0 - 200; ult = t0 + d; continue
        if t0 - ult > hueco or t0 + d - ini > max_ms: out.append((ini, ult + 200)); ini = t0 - 200
        ult = t0 + d
    if ini is not None: out.append((ini, ult + 200))
    return out


# ---------- lipsync real (CharLipSync del .milo_xbox de RB3) ----------
MILO = None          # ruta del .milo_xbox de la cancion que se esta convirtiendo (la fija rb3_pak.plan_inicial)
# apertura de boca (0 cerrada, 1 muy abierta) de cada visema de Harmonix; _hi pesa mas que _lo
APERT = {'Neutral': 0.0, 'Bump': 0.0, 'Fave': 0.25, 'Though': 0.3, 'New': 0.35, 'Size': 0.3, 'Told': 0.35, 'Church': 0.4, 'Wet': 0.4,
         'Eat': 0.45, 'If': 0.5, 'Earth': 0.5, 'Roar': 0.6, 'Cage': 0.6, 'Oat': 0.85, 'Ox': 1.0}


def leer_lipsync(ruta):
    """(nombres, [[(visema, peso 0-1), ...] por cuadro a 30 fps]) o None si el milo no trae lipsync."""
    import struct, zlib
    try:
        d = open(ruta, 'rb').read()
        if d[:4] == bytes.fromhex('afdebecb'):          # MILO comprimido por bloques (zlib crudo)
            off, nb = struct.unpack('<II', d[4:12]); tam = struct.unpack('<%dI' % nb, d[16:16 + 4 * nb]); o = b''; p = off
            for t in tam: o += zlib.decompress(d[p:p + (t & 0xffffff)], -15); p += t & 0xffffff
        else: o = d
        i = o.find(b'song.lipsync')
        if i < 0: return None
        # lista de visemas: u32 n + n cadenas (u32 largo + texto), la primera que aparezca despues del objeto
        j = o.find(b'_hi', i)
        if j < 0: return None
        k = j
        while k > i and not (o[k - 4:k] == b'\0\0\0' + bytes([o[k - 1]]) and False): k -= 1
        p = None
        for q in range(i, j):
            n = struct.unpack('>I', o[q:q + 4])[0]
            if 8 <= n <= 120:
                r = q + 4; ok = True
                for _ in range(n):
                    L = struct.unpack('>I', o[r:r + 4])[0]
                    if not (1 <= L <= 60) or not o[r + 4:r + 4 + L].replace(b'_', b'a').isalnum(): ok = False; break
                    r += 4 + L
                if ok: p = q; break
        if p is None: return None
        n = struct.unpack('>I', o[p:p + 4])[0]; r = p + 4; nombres = []
        for _ in range(n):
            L = struct.unpack('>I', o[r:r + 4])[0]; nombres.append(o[r + 4:r + 4 + L].decode('latin1')); r += 4 + L
        nfr, tam = struct.unpack('>II', o[r:r + 8]); r += 8; fin = r + tam; cuadros = []
        while r < fin and len(cuadros) < nfr:
            c = o[r]; r += 1; cuadros.append([(o[r + 2 * x], o[r + 2 * x + 1] / 255.0) for x in range(c)]); r += 2 * c
        return nombres, cuadros
    except Exception:
        return None


def aperturas(nombres, cuadros):
    """apertura de boca (0-1) por cuadro: suma ponderada de los visemas de boca (los de cejas/expresiones no abren)."""
    tab = {}
    for i, nm in enumerate(nombres):
        b, _, sfx = nm.partition('_')
        if b in APERT and sfx in ('hi', 'lo'): tab[i] = APERT[b]
    out = []
    for c in cuadros:
        w = sum(p for v, p in c if v in tab); s = sum(p * tab[v] for v, p in c if v in tab)
        out.append(min(1.0, s / max(w, 1e-6) * min(1.0, w)) if w > 0 else 0.0)
    return out


def tramos_real(ap, hueco=1500, max_ms=28000, umbral=0.03):
    """tramos [(ini_ms, fin_ms)] donde hay boca activa; corta en silencios largos y a ~28 s."""
    ms = lambda f: int(f * 1000 / 30); out = []; ini = ult = None
    for f, a in enumerate(ap):
        if a < umbral: continue
        if ini is None: ini = ult = f; continue
        if ms(f - ult) > hueco or ms(f - ini) > max_ms: out.append((max(0, ms(ini) - 150), ms(ult) + 250)); ini = f
        ult = f
    if ini is not None: out.append((max(0, ms(ini) - 150), ms(ult) + 250))
    return out


def puntos_real(ap, ini, fin, cambio=0.12):
    """[(ms, apertura)] a 30 fps recortando cuadros redundantes (cambios < `cambio`)."""
    f0, f1 = int(ini * 30 / 1000), int(fin * 30 / 1000) + 1; pts = [(ini, 0.0)]; ult = 0.0
    for f in range(f0, min(f1, len(ap))):
        t = max(ini + 1, int(f * 1000 / 30)); w = ap[f]
        if abs(w - ult) >= cambio or f == f1 - 1: pts.append((t, w)); ult = w
    pts.append((max(fin, pts[-1][0] + 1), 0.0)); out = []
    for t, w in pts:
        if out and t <= out[-1][0]: t = out[-1][0] + 1
        out.append((t, w))
    return out


# ---- visemas completos de Rock Band: forma de boca, ojos, cejas y expresiones sobre los huesos de la cara de WoR (hijos de la cabeza, metros;
# ejes de la cabeza: x arriba, y adelante, z al costado). Comisuras 68/69, labios 70/71 y 83-90, lengua 92, parpados 64-67 y 81/82, cejas 72-76.
REDONDA = {'Oat': 0.8, 'Ox': 0.7, 'Wet': 1.0, 'Church': 0.7, 'New': 0.5, 'Roar': 0.4}
ANCHA = {'Cage': 0.8, 'Eat': 1.0, 'If': 0.7, 'Size': 0.6, 'Earth': 0.5}
CERRADA = {'Bump': 1.0, 'Fave': 0.6}
LENGUA = {'Told': 1.0, 'Though': 1.0, 'Size': 0.3}
EXPR = {  # nombre: (apertura, sonrisa, ojos cerrados, cejas arriba, cejas abajo)
    'exp_banger_oohface_01': (0.5, 0, 0, 0.4, 0), 'exp_banger_roar_01': (0.9, 0, 0.2, 0, 0.8), 'exp_banger_slackjawed_01': (0.7, 0, 0, 0, 0),
    'exp_banger_teethgrit_01': (0.1, 0.6, 0.3, 0, 0.8), 'exp_dramatic_happy_eyesclosed_01': (0.2, 0.8, 1.0, 0.5, 0), 'exp_dramatic_happy_eyesopen_01': (0.2, 0.8, 0, 0.6, 0),
    'exp_dramatic_mouthopen_01': (0.8, 0, 0, 0.6, 0), 'exp_dramatic_pouty_01': (0, -0.3, 0, 0, 0.5), 'exp_rocker_bassface_aggressive_01': (0.2, 0, 0.3, 0, 1.0),
    'exp_rocker_bassface_cool_01': (0.1, 0.2, 0.4, 0, 0.4), 'exp_rocker_shout_eyesclosed_01': (1.0, 0, 1.0, 0, 0.7), 'exp_rocker_shout_eyesopen_01': (1.0, 0, 0, 0.3, 0.5),
    'exp_rocker_shout_quick_01': (0.9, 0, 0.3, 0, 0.6), 'exp_rocker_slackjawed_01': (0.7, 0, 0, 0, 0), 'exp_rocker_smile_intense_01': (0.3, 1.0, 0.3, 0.3, 0),
    'exp_rocker_smile_mellow_01': (0.1, 0.6, 0, 0.2, 0), 'exp_rocker_soloface_01': (0.4, 0, 0.8, 0.5, 0), 'exp_rocker_teethgrit_happy_01': (0.1, 0.8, 0.2, 0, 0.3),
    'exp_rocker_teethgrit_pained_01': (0.1, 0.3, 0.6, 0, 0.9), 'exp_spazz_eyesclosed_01': (0.3, 0.2, 1.0, 0, 0), 'exp_spazz_snear_intense_01': (0.2, 0.3, 0.3, 0, 1.0),
    'exp_spazz_snear_mellow_01': (0.1, 0.3, 0, 0, 0.6), 'exp_spazz_tongueout_front_01': (0.7, 0, 0, 0.3, 0), 'exp_spazz_tongueout_side_01': (0.6, 0.3, 0, 0.3, 0)}
MANDIBULA = 63
MANDIBULA_GRADOS = float(__import__('os').environ.get('STUDIO_MANDIBULA', '-26'))


def _giro_z(grados):
    import math
    h = math.radians(grados) / 2; return np.array([0.0, 0.0, math.sin(h), math.cos(h)])


CANALES = ('abre', 'redonda', 'ancha', 'cerrada', 'lengua', 'sonrisa', 'ojos', 'cejas_arriba', 'cejas_abajo')
HUESOS_CARA = (64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 92)


def canales(nombres, cuadros):
    """Por cuadro (30 fps): dict de canales a partir de los pesos de los visemas de Rock Band."""
    info = [(nm.partition('_')[0], nm.partition('_')[2], nm) for nm in nombres]; out = []
    for c in cuadros:
        k = dict.fromkeys(CANALES, 0.0); wb = 0.0; ab = 0.0
        for v, p in c:
            if v >= len(info): continue
            b, sfx, nm = info[v]
            if b in APERT and sfx in ('hi', 'lo'):
                wb += p; ab += p * APERT[b]
                k['redonda'] += p * REDONDA.get(b, 0); k['ancha'] += p * ANCHA.get(b, 0); k['cerrada'] += p * CERRADA.get(b, 0); k['lengua'] += p * LENGUA.get(b, 0)
            elif nm == 'Blink': k['ojos'] = max(k['ojos'], p)
            elif nm == 'Squint': k['ojos'] = max(k['ojos'], 0.45 * p)
            elif nm in ('Brow_up', 'Wide_eyed', 'Brow_dramatic', 'Brow_openmouthed'): k['cejas_arriba'] += p
            elif nm in ('Brow_down', 'Brow_aggressive', 'Brow_pouty'): k['cejas_abajo'] += p
            elif nm in EXPR:
                e = EXPR[nm]; k['abre'] = max(k['abre'], e[0] * p); k['sonrisa'] += e[1] * p; k['ojos'] = max(k['ojos'], e[2] * p)
                k['cejas_arriba'] += e[3] * p; k['cejas_abajo'] += e[4] * p
        if wb > 0: k['abre'] = max(k['abre'], min(1.0, ab / wb * min(1.0, wb)))
        for x in CANALES: k[x] = float(max(-1.0, min(1.0, k[x])))
        out.append(k)
    return out


def desplazamientos(k):
    """{hueso: (dx, dy, dz)} en metros (ejes de la cabeza) para los canales de un cuadro."""
    D = {}
    def add(b, v): D[b] = D.get(b, np.zeros(3)) + np.array(v, dtype=float)
    r, a, cz, so = k['redonda'], k['ancha'], k['cerrada'], k['sonrisa']
    for b, lado in ((68, 1), (69, -1)): add(b, (0.004 * so + 0.001 * a, 0.002 * r, lado * (-0.007 * r + 0.006 * a + 0.003 * so)))
    for b, lado in ((83, 1), (84, -1), (85, 1), (86, -1), (87, 1), (88, -1), (89, 1), (90, -1), (70, 0), (71, 0)): add(b, (0, 0.005 * r, lado * -0.003 * r))
    for b in (70, 85, 86): add(b, (0.004 * cz, 0, 0))
    for b in (70, 85, 86, 92): add(b, (-0.010 * k['abre'] * (1 - 0.85 * cz), -0.002 * k['abre'], 0))          # labio de abajo baja con la boca abierta
    add(92, (0.002 * k['lengua'], 0.006 * k['lengua'], 0))
    for b in (64, 65, 66, 67, 81, 82): add(b, (-0.006 * k['ojos'], 0, 0))
    ce = 0.005 * k['cejas_arriba'] - 0.004 * k['cejas_abajo']
    for b in (72, 73, 74, 75, 76): add(b, (ce - (0.002 * k['cejas_abajo'] if b in (74, 75, 76) else 0), 0, 0))
    for b in (79, 80): add(b, (0.003 * so, 0.001 * so, 0))
    return D


def tramos_canales(K, hueco=1500, max_ms=28000):
    """Tramos con actividad en cualquier canal (no solo la boca)."""
    ms = lambda f: int(f * 1000 / 30); out = []; ini = ult = None
    for f, k in enumerate(K):
        if max(abs(v) for v in k.values()) < 0.03: continue
        if ini is None: ini = ult = f; continue
        if ms(f - ult) > hueco or ms(f - ini) > max_ms: out.append((max(0, ms(ini) - 150), ms(ult) + 250)); ini = f
        ult = f
    if ini is not None: out.append((max(0, ms(ini) - 150), ms(ult) + 250))
    return out


_PB = None


def poses_boca():
    """Biblioteca de poses de boca de caras nativas de WoR (datos_banda.poses): apertura y ancho medidos en el modelo, y sus rotaciones."""
    global _PB
    if _PB is None:
        try:
            d = __import__('datos_juego').cargar('poses.pkl'); A_ = d['apertura']; W_ = d['ancho']
            a0, a1 = np.percentile(A_, 1), np.percentile(A_, 99.5); w0, w1 = np.percentile(W_, 5), np.percentile(W_, 95)
            _PB = dict(a=(A_ - a0) / max(a1 - a0, 1e-6), w=(W_ - w0) / max(w1 - w0, 1e-6), rot=d['rot'], wm=float(np.median((W_ - w0) / max(w1 - w0, 1e-6))))
        except Exception: _PB = False
    return _PB or None


PERA = 0.4
LABIO_ABAJO = (70, 83, 84, 85, 86)
LABIO_ARRIBA = (71, 87, 88, 89, 90)


def labios(k):
    """Desplazamientos de los huesos de los labios (metros, ejes de la cabeza: x arriba, y adelante, z al costado): en los personajes del juego
    los labios estan pegados a sus huesos, si solo baja la mandibula quedan juntos y se estira el menton. Con esto la boca se abre de verdad."""
    ab = 0.85 * k['abre'] * (1.0 - 0.9 * k['cerrada']); an = 0.8 * k['ancha']; ro = 0.85 * k['redonda']; T = {}
    for b in LABIO_ABAJO: T[b] = (-0.014 * ab, -0.002 * ab + 0.006 * ro, 0.0)
    for b in LABIO_ARRIBA: T[b] = (0.003 * ab + 0.001 * an, 0.006 * ro, 0.0)
    for b, lado in ((68, 1), (69, -1)): T[b] = (-0.003 * ab + 0.001 * an, 0.002 * ro, lado * (0.005 * an - 0.010 * ro))          # O/U: comisuras bien juntas
    for b, lado in ((83, 1), (84, -1), (87, 1), (88, -1)): T[b] = (T[b][0], T[b][1] + 0.002 * ro, lado * (0.003 * an - 0.006 * ro))
    for b, lado in ((85, 1), (86, -1), (89, 1), (90, -1)): T[b] = (T[b][0], T[b][1], lado * (0.001 * an - 0.003 * ro))
    return T


def expresion(k):
    """Ojos, cejas y mejillas: parpadeos, cejas que suben en las notas fuertes o se fruncen, ojos entrecerrados y sonrisa."""
    D = {}; o = k['ojos']; ca = k['cejas_arriba']; cb = k['cejas_abajo']; so = k['sonrisa']
    for b in (64, 65, 66, 67, 81, 82): D[b] = (-0.0065 * o, 0.0, 0.0)
    for b in (72, 73): D[b] = (0.004 * ca - 0.003 * cb, 0.0, 0.0)
    for b in (74, 75, 76): D[b] = (0.005 * ca - 0.005 * cb, 0.0005 * cb, 0.0)
    for b in (79, 80): D[b] = (0.003 * so, 0.001 * so, 0.0)
    return D


def pose_para(PB, k):
    """Rotaciones de la pose nativa mas parecida a lo que pide el cuadro: apertura (volumen + vocal) y ancho (i/e ancha, o/u angosta)."""
    ab = k['abre'] * (1.0 - 0.9 * k['cerrada'])
    an = min(1.0, max(0.0, PB['wm'] + 0.5 * k['ancha'] - 0.6 * k['redonda'] + 0.2 * k['sonrisa']))
    d = (PB['a'] - ab) ** 2 * 4.0 + (PB['w'] - an) ** 2
    return PB['rot'][int(np.argmin(d))]


def clip_visemas(plantilla, pose_c, pose_a, huesos, K, ini, fin, cambio=0.14):
    """.ska facial del tramo: la apertura mezcla las poses de la plantilla y los demas canales mueven labios, ojos y cejas."""
    a = S.parse(plantilla); f0, f1 = int(ini * 30 / 1000), min(len(K), int(fin * 30 / 1000) + 1)
    neutro = dict.fromkeys(CANALES, 0.0); sel = [(ini, neutro)]; ult = neutro
    for f in range(f0, f1):
        t = max(sel[-1][0] + 1, int(f * 1000 / 30)); k = K[f]
        if max(abs(k[x] - ult[x]) for x in CANALES) >= cambio or f == f1 - 1: sel.append((t, k)); ult = k
    sel.append((max(fin, sel[-1][0] + 1), neutro))
    a.duration = (sel[-1][0] - ini) / 1000.0; fr = lambda t: max(0, int(round((t - ini) / 1000.0 * core.FPS)))
    rc, tc = pose_c; ra, ta = pose_a; todos = sorted(set(huesos) | set(HUESOS_CARA))
    a.quats = {b: {} for b in huesos}; a.trans = {b: {} for b in todos}
    PB = poses_boca()
    if PB is not None:                                       # como el juego: solo rotaciones, con poses de caras nativas de WoR
        a.trans = {b: {} for b in huesos}
        for t, k in sel:
            f = fr(t); rot = pose_para(PB, k); T = labios(k)
            for b, v in expresion(k).items(): T[b] = tuple(np.add(T.get(b, (0.0, 0.0, 0.0)), v))
            for b in huesos:
                q = rot.get(b, rc[b])
                if b in (63, 77, 78): q = core.slerp(rc[b], q, PERA)          # la pera acompaña a la boca, no se descuelga sola
                a.quats[b][f] = core.encode_q(q); a.trans[b][f] = tuple(float(x) for x in T.get(b, (0.0, 0.0, 0.0)))
        a.quat_changes = sum(len(x) for x in a.quats.values())
        return S.write_wor(a, dedupe=True, tol=6, ttol=0.0004)
    for t, k in sel:
        f = fr(t); w = k['abre'] * (1.0 - 0.85 * k['cerrada']); D = desplazamientos(k); wp = w * 0.25          # la pose abierta de la plantilla es una O: solo una parte
        for b in huesos:
            q = core.slerp(rc[b], ra[b], wp)
            if b == MANDIBULA: q = core.qmul(q, _giro_z(MANDIBULA_GRADOS * w))          # la mandibula abre de verdad (la plantilla casi no la mueve)
            a.quats[b][f] = core.encode_q(q)
        for b in todos:
            base = (tc[b] + (ta[b] - tc[b]) * wp) if b in tc else np.zeros(3)
            a.trans[b][f] = tuple(float(x) for x in (base + D.get(b, 0)))
    a.quat_changes = sum(len(x) for x in a.quats.values())
    return S.write_wor(a, dedupe=True, tol=6, ttol=0.0004)


FORM = None           # formantes F1/F2 de la pista de voz por cuadro (las fija quien llama)
VOZ = None            # envolvente de la pista de voz de la cancion que se convierte (la fija quien llama; None = solo visemas)


def generar_real(plantilla, ruta_milo, env=None):
    """[(inicio_ms, .ska)] con los visemas completos de Rock Band (boca, ojos, cejas, expresiones), o None si el milo no trae lipsync.
    Con env (volumen de la voz por cuadro) la boca solo se mueve cuando suena la voz."""
    ls = leer_lipsync(ruta_milo) if ruta_milo else None
    if not ls or not ls[1]: return None
    usa_env = env if env is not None else VOZ
    K = aplicar_frecuencias(canales(*ls), usa_env, FORM, NOTAS) if usa_env is not None else canales(*ls); a, huesos, pc, pa, _ = poses(plantilla); res = []
    usa = env if env is not None else VOZ
    if usa is not None:                                        # con audio: tramos seguidos toda la cancion, asi la cara nunca vuelve a la pose del loop (boca entreabierta)
        tot = int(len(K) * 1000 / 30); tr = tramos_fijos(tot)
    else: tr = tramos_canales(K)
    for ini, fin in tr: res.append((ini, clip_visemas(plantilla, pc, pa, huesos, K, ini, fin)))
    return res or None


def generar_real_apertura(plantilla, ruta_milo):
    """[(inicio_ms, .ska)] a partir de los visemas reales, o None si el milo no tiene lipsync."""
    ls = leer_lipsync(ruta_milo) if ruta_milo else None
    if not ls or not ls[1]: return None
    ap = aperturas(*ls); a, huesos, pc, pa, _ = poses(plantilla); res = []
    for ini, fin in tramos_real(ap): res.append((ini, clip_facial(plantilla, pc, pa, huesos, puntos_real(ap, ini, fin), ini)))
    return res or None


def generar(plantilla, notas, letras):
    """[(inicio_ms, .ska)] de la cara de la cancion: la boca (_boca) y los gestos de ojos, cejas y mejillas (gestos_cara)."""
    import gestos_cara
    return gestos_cara.poner(_boca(plantilla, notas, letras))


def _boca(plantilla, notas, letras):
    """Devuelve [(inicio_ms, bytes del .ska)] de los tramos de la voz (lipsync real si el milo lo trae; si no, por frecuencias del audio; si no, el aproximado)."""
    global NOTAS
    NOTAS = notas or NOTAS
    r = generar_rb3(plantilla, MILO)                     # Rock Band con lipsync: el sistema de Rock Band 3 (poses de visema del juego)
    if r: return r
    if LS_EXTERNO:                                       # Stage Tour: su propio lipsync con las poses de Rock Band 3 (no depende del volumen de la voz)
        r = generar_rb3(plantilla, None, ls=LS_EXTERNO)
        if r: return r
        K = canales(*LS_EXTERNO); _, huesos, pc, pa, _ = poses(plantilla)          # sin esas poses: el mismo lipsync con las bocas nativas de WoR
        return [(t, clip_visemas(plantilla, pc, pa, huesos, K, t, f)) for t, f in tramos_fijos(int(len(K) * 1000 / 30))]
    if SINTETICO and VOZ is not None:                    # «Crear chart»: el lipsync de Rock Band 3 se arma desde la voz (volumen + formantes)
        r = generar_rb3(plantilla, None, ls=lipsync_de_voz(VOZ, FORM, NOTAS))
        if r: return r
    r = generar_real(plantilla, MILO)
    if r: return r
    if VOZ is not None:
        K = aplicar_frecuencias([dict.fromkeys(CANALES, 0.0) for _ in range(len(VOZ))], VOZ, FORM, NOTAS)
        a, huesos, pc, pa, _ = poses(plantilla); tot = int(len(K) * 1000 / 30)
        return [(t, clip_visemas(plantilla, pc, pa, huesos, K, t, f)) for t, f in tramos_fijos(tot)]
    a, huesos, pc, pa, mandibula = poses(plantilla); vocal = vocal_de_letra(letras); res = []
    for ini, fin in tramos(notas):
        ini = max(0, ini); pts = envolvente(notas, ini, fin, vocal)
        res.append((ini, clip_facial(plantilla, pc, pa, huesos, pts, ini)))
    return res


def voz_pcm(info):
    """(hz, pcm int16 (n, canales)) de la voz: el audio de lipsync de la carpeta si lo hay («Crear chart»), si no la pista de voz de la cancion."""
    import tempfile
    if info.get('voz_lipsync'):
        import subprocess, shutil
        from beat_sync import FFMPEG
        r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', str(info['voz_lipsync']), '-ac', '1', '-ar', '48000', '-f', 's16le', '-'], capture_output=True)
        if r.returncode == 0 and r.stdout: return 48000, np.frombuffer(r.stdout, np.int16).reshape(-1, 1)
    import rb3_audio
    with tempfile.TemporaryDirectory() as tmp:
        hz, s, _ = rb3_audio.fuentes(info, tmp)
    return hz, s.get('vocals')


def envolvente_voz(info):
    """Volumen de la pista de voz (0-1) por cuadro a 30 fps, suavizado como se mueve una boca (abre rapido, cierra un poco mas lento).
    Se guarda en cache junto a los temporales; None si la cancion no tiene pista de voz separada."""
    import hashlib, tempfile
    try:
        src = str(info.get('voz_lipsync') or info.get('mogg') or sorted(map(str, (info.get('stems') or {}).keys())))
        cache = pathlib.Path(tempfile.gettempdir()) / ('ghwor_voz5_%s.npy' % hashlib.md5(src.encode('utf8', 'replace')).hexdigest()[:16])
        if cache.is_file(): return np.load(cache)
        hz, v = voz_pcm(info)
        if v is None or not np.any(v): return None
        m = np.abs(v.astype(np.float32)).mean(1); paso = hz / 30.0; n = int(len(m) / paso)
        rms = np.array([np.sqrt(np.mean(m[int(i * paso):int((i + 1) * paso)] ** 2) + 1e-9) for i in range(n)], np.float32)
        ref = float(np.percentile(rms[rms > rms.max() * 0.02], 92)) if np.any(rms > rms.max() * 0.02) else float(rms.max())
        if info.get('voz_lipsync'):
            # audio hecho para el lipsync (solo la voz): la boca abre cada vez que suena. El volumen se mide por tramos de ~4 s (las estrofas suenan
            # mas bajo que el estribillo) y el corte va contra el ruido de fondo del archivo, no contra lo mas fuerte de la cancion
            from numpy.lib.stride_tricks import sliding_window_view
            w = 121; pad = np.pad(rms, (w // 2, w // 2), mode='edge')
            loc = np.maximum(np.percentile(sliding_window_view(pad, w), 90, axis=1), ref * 0.15)
            ruido = float(np.percentile(rms, 10)); piso = np.maximum(ruido * 4.0 + 1e-6, loc * 0.22)
            e = np.clip((rms - piso) / np.maximum(loc - piso, 1e-6), 0, 1) ** 0.8
        else:
            piso = ref * 0.45                                  # mas tolerancia al silencio: respiraciones y sangrado de otros instrumentos no abren
            e = np.clip((rms - piso) / max(ref - piso, 1e-6), 0, 1) ** 0.8
        out = np.zeros_like(e); a = 0.0
        for i, x in enumerate(e):                              # abre en ~2 cuadros, cierra en ~4
            a = a + (x - a) * (0.28 if x > a else 0.2); out[i] = a
        out = np.convolve(out, np.array([0.2, 0.6, 0.2], np.float32), mode='same')          # sin temblores de un cuadro
        np.save(cache, out); return out
    except Exception:
        return None


def aplicar_voz(K, env):
    """La boca solo se mueve cuando suena la voz: la apertura y la forma de la boca se escalan con el volumen real; ojos y cejas quedan igual."""
    if env is None: return K
    for f, k in enumerate(K):
        v = float(env[f]) if f < len(env) else 0.0
        if v <= 0.15:                                          # voz en silencio: boca cerrada del todo (labios juntos)
            k['abre'] = 0.0; k['cerrada'] = 1.0; k['redonda'] = k['ancha'] = k['lengua'] = 0.0; k['sonrisa'] *= 0.5; continue
        forma = 0.25 + 0.75 * k['abre']                         # el visema da la forma de la silaba; el audio, cuanto abre
        k['abre'] = min(0.95, 0.3 + 0.65 * min(1.0, v * forma * 1.4))
        k['cerrada'] *= max(0.0, 1.0 - v)
        k['redonda'] *= 0.5 * min(1.0, v * 1.4)
        for x in ('ancha', 'lengua'): k[x] *= min(1.0, v * 1.4)
        k['sonrisa'] *= 0.6 + 0.4 * v
    return K


# ---- Lectura de la voz por frecuencias (como Rock Band): las dos primeras resonancias de la voz (formantes) dicen la vocal que suena,
# en cualquier idioma: F1 alta = boca abierta (a), F2 alta = boca ancha (i, e), F2 baja = boca redonda (o, u). La letra del chart
# (notas de voz) dice cuando hay silaba, asi el sangrado de otros instrumentos en la pista no mueve la boca.
NOTAS = None          # [(inicio_ms, duracion_ms, ...)] notas de voz del chart de la cancion que se convierte (las fija quien llama)


def _lpc(x, orden):
    r = np.correlate(x, x, 'full')[len(x) - 1:len(x) + orden]
    if r[0] <= 1e-9: return None
    a = np.zeros(orden + 1); a[0] = 1.0; e = r[0]
    for i in range(1, orden + 1):
        k = -(r[i] + np.dot(a[1:i], r[i - 1:0:-1])) / e
        a[1:i] = a[1:i] + k * a[i - 1:0:-1]; a[i] = k; e *= (1 - k * k)
        if e <= 0: return None
    return a


def formantes_voz(info):
    """{'f1': hz, 'f2': hz} por cuadro a 30 fps de la pista de voz (0 donde no hay voz clara). Cache en temporales."""
    import hashlib, tempfile
    try:
        src = str(info.get('voz_lipsync') or info.get('mogg') or sorted(map(str, (info.get('stems') or {}).keys())))
        cache = pathlib.Path(tempfile.gettempdir()) / ('ghwor_form1_%s.npz' % hashlib.md5(src.encode('utf8', 'replace')).hexdigest()[:16])
        if cache.is_file(): z = np.load(cache); return {'f1': z['f1'], 'f2': z['f2']}
        hz, v = voz_pcm(info)
        if v is None or not np.any(v): return None
        m = v.astype(np.float32).mean(1)
        q = max(1, int(round(hz / 11025.0))); m = m[:len(m) // q * q].reshape(-1, q).mean(1); sr = hz / q      # ~11 kHz alcanza para F1/F2
        m = np.append(m[0], m[1:] - 0.94 * m[:-1])                                                            # pre-enfasis
        paso = sr / 30.0; L = int(sr * 0.04); win = np.hamming(L); n = int(len(m) / paso)
        f1 = np.zeros(n, np.float32); f2 = np.zeros(n, np.float32); rms = np.zeros(n, np.float32)
        for i in range(n):
            c = int(i * paso + paso / 2 - L / 2)
            if c < 0 or c + L > len(m): continue
            x = m[c:c + L] * win; rms[i] = np.sqrt(np.mean(x * x))
            if rms[i] < 1e-3: continue
            a = _lpc(x, 12)
            if a is None: continue
            rt = np.roots(a); rt = rt[np.imag(rt) > 0.01]
            fr = np.sort(np.angle(rt) * sr / (2 * np.pi)); bw = -0.5 * sr / (2 * np.pi) * np.log(np.abs(rt[np.argsort(np.angle(rt))]) + 1e-9)
            fr = fr[(fr > 200) & (bw < 450)]
            if len(fr) >= 2: f1[i], f2[i] = fr[0], fr[1]
        ref = np.percentile(rms[rms > 0], 90) if np.any(rms > 0) else 1.0
        f1[rms < ref * 0.12] = 0; f2[rms < ref * 0.12] = 0
        np.savez(cache, f1=f1, f2=f2); return {'f1': f1, 'f2': f2}
    except Exception:
        return None


def en_letra(notas, n_cuadros, antes=60, despues=90):
    """mascara por cuadro: True dentro de una silaba de la letra del chart (con un margen)."""
    if not notas: return None
    mk = np.zeros(n_cuadros, bool)
    for nt in notas:
        t0, d = int(nt[0]), int(nt[1]); a = max(0, int((t0 - antes) * 30 / 1000)); b = min(n_cuadros, int((t0 + d + despues) * 30 / 1000) + 1)
        mk[a:b] = True
    return mk


VOCALES_F = {   # vocal: (F1, F2 tipicos al cantar, Hz), (abre, ancha, redonda)
    'a': ((780, 1350), (1.0, 0.35, 0.0)), 'e': ((520, 1950), (0.6, 0.85, 0.0)), 'i': ((340, 2350), (0.35, 1.0, 0.0)),
    'o': ((540, 950), (0.75, 0.0, 0.85)), 'u': ((360, 820), (0.4, 0.0, 1.0))}


def vocal_de_formantes(F1, F2):
    """(abre, ancha, redonda) mezclando las 5 vocales segun lo cerca que esten F1/F2 de cada una (en escala logaritmica, como el oido)."""
    import math
    pes = {}; tot = 0.0
    for v, ((f1, f2), _) in VOCALES_F.items():
        d = ((math.log(F1 / f1)) / 0.25) ** 2 + ((math.log(F2 / f2)) / 0.22) ** 2
        w = math.exp(-d); pes[v] = w; tot += w
    if tot < 1e-6: return 0.5, 0.3, 0.0
    return tuple(sum(pes[v] * VOCALES_F[v][1][c] for v in pes) / tot for c in range(3))


def aplicar_frecuencias(K, env, form, notas):
    """La forma de la boca sale de las frecuencias de la voz (vocal que suena) y solo se mueve dentro de la letra; fuera, cerrada."""
    if env is None: return K
    letra = en_letra(notas, len(K))
    f1 = form['f1'] if form else None; f2 = form['f2'] if form else None
    for f, k in enumerate(K):
        v = float(env[f]) if f < len(env) else 0.0
        if letra is not None and not (f < len(letra) and letra[f]): v = 0.0
        if v <= 0.15:
            k['abre'] = 0.0; k['cerrada'] = 1.0; k['redonda'] = k['ancha'] = k['lengua'] = 0.0; k['sonrisa'] *= 0.5; continue
        F1 = float(f1[f]) if f1 is not None and f < len(f1) else 0.0; F2 = float(f2[f]) if f2 is not None and f < len(f2) else 0.0
        vis = (k['cerrada'], k['redonda'], k['ancha'], k['lengua'])            # lo que marca el lipsync de Rock Band (consonantes)
        if F1 > 0 and F2 > 0: ab, an, ro = vocal_de_formantes(F1, F2)
        else: ab, an, ro = (k['abre'] if k['abre'] > 0 else 0.5), k['ancha'], k['redonda']
        # consonantes del lipsync: M/B/P cierran, F/V muerden el labio, CH/SH/W redondean, S/T/D dientes juntos
        if vis[0] > 0.5: ab, an, ro = 0.05, 0.3, 0.0
        elif vis[1] > 0.6 and ro < vis[1]: ro = max(ro, vis[1]); ab = min(ab, 0.45); an = 0.0
        elif vis[3] > 0.6: ab = min(ab, 0.3); an = max(an, 0.6)
        k['abre'] = min(0.95, 0.25 + 0.7 * min(1.0, v * (0.3 + 0.7 * ab) * 1.4))
        k['ancha'] = an * min(1.0, v * 1.5); k['redonda'] = ro * min(1.0, v * 1.5)
        k['cerrada'] = 0.0 if vis[0] <= 0.5 else 0.8; k['lengua'] *= min(1.0, v * 1.4); k['sonrisa'] *= 0.6 + 0.4 * v
    import random
    rnd = random.Random(len(K)); prox = rnd.randint(60, 140); vv = np.array([float(env[f]) if f < len(env) else 0.0 for f in range(len(K))])
    for f, k in enumerate(K):                                                                               # vida: parpadeos y cejas
        if f >= prox:
            for j, w in enumerate((0.5, 1.0, 1.0, 0.6, 0.2)):
                if f + j < len(K): K[f + j]['ojos'] = max(K[f + j]['ojos'], w)
            prox = f + rnd.randint(75, 170)
        fuerte = float(vv[max(0, f - 6):f + 1].mean()) if f else 0.0
        if fuerte > 0.75: k['cejas_arriba'] = max(k['cejas_arriba'], 0.6 * (fuerte - 0.75) / 0.25)     # notas fuertes: cejas arriba
        if fuerte > 0.9 and k['ojos'] < 0.3: k['ojos'] = 0.3                                              # y ojos un poco cerrados
    for x in ('ojos', 'cejas_arriba', 'cejas_abajo', 'sonrisa'):
        a = np.array([k[x] for k in K], np.float32); a = np.convolve(a, np.array([0.15, 0.2, 0.3, 0.2, 0.15], np.float32), mode='same') if x != 'ojos' else a
        for k, y in zip(K, a): k[x] = float(min(1.0, y))
    for x in ('abre', 'ancha', 'redonda'):                                                                   # suavizado: transiciones de boca naturales
        a = np.array([k[x] for k in K], np.float32); a = np.convolve(a, np.array([0.04, 0.08, 0.12, 0.16, 0.2, 0.16, 0.12, 0.08, 0.04], np.float32), mode='same')          # ~1/4 s: sin movimientos nerviosos
        for k, y in zip(K, a): k[x] = float(y)
    return K


# ---- Sistema de Rock Band 3: el lipsync de la cancion da, por cuadro, el peso de cada visema; cada visema es una pose de la cara
# (data/visemas_rb3.pkl, sacada de viseme_male.milo_xbox del juego: desplazamientos de labios, comisuras, cejas, mejillas y lengua, y el giro
# de la mandibula). Se suman las poses con sus pesos, igual que Rock Band, y se llevan a los huesos de la cara de WoR.
RB3_MANDIBULA = 0.75
_VRB3 = None
BAJAN_CON_MANDIBULA = (70, 83, 84, 85, 86, 92)
BOCA_RB3 = (68, 69, 70, 71, 83, 84, 85, 86, 87, 88, 89, 90, 92)


def visemas_rb3():
    global _VRB3
    if _VRB3 is None:
        try:
            _VRB3 = __import__('datos_juego').aparte('visemas_rb3.pkl') or False
        except Exception: _VRB3 = False
    return _VRB3 or None


def _rot(v):
    a = float(np.linalg.norm(v))
    if a < 1e-9: return np.array([0, 0, 0, 1.0])
    s = np.sin(a / 2) / a; return np.array([v[0] * s, v[1] * s, v[2] * s, np.cos(a / 2)])


def _mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def cuadros_rb3(nombres, cuadros, V):
    """[(T {hueso: desplazamiento m}, giro de mandibula)] por cuadro (30 fps): suma de las poses de visema con los pesos del lipsync."""
    sk = core.Skeleton(); piv = np.array(sk.rest_t[63], float)
    brazo = {b: np.array(sk.rest_t[b], float) - piv for b in BAJAN_CON_MANDIBULA}
    out = []
    for c in cuadros:
        T = {}; jaw = np.zeros(3)
        for v, p in c:
            if v >= len(nombres) or p <= 0: continue
            pose = V.get(nombres[v])
            if pose is None: continue
            jaw = jaw + p * pose['jaw']
            for b, d in pose['T'].items(): T[b] = T.get(b, 0) + p * d
        jaw = jaw * RB3_MANDIBULA
        if np.linalg.norm(jaw) > 1e-6:                                     # los labios de abajo acompañan a la mandibula (en Rock Band son sus hijos)
            R = _mat(_rot(jaw)).T                                            # convencion de giro de WoR (la misma que abre la mandibula hacia abajo)
            for b, r in brazo.items(): T[b] = T.get(b, 0) + (R @ r - r)
        out.append((T, jaw))
    return out


def clip_rb3(plantilla, rc, huesos, Q, ini, fin, cambio=0.0012):
    """.ska facial del tramo [ini, fin] ms con las poses de Q (cuadros_rb3)."""
    a = S.parse(plantilla); f0, f1 = int(ini * 30 / 1000), min(len(Q), int(fin * 30 / 1000) + 1)
    sel = []; ult = None
    for f in range(f0, f1):
        T, jaw = Q[f]; t = int(f * 1000 / 30)
        vec = np.concatenate([jaw] + [np.asarray(T.get(b, np.zeros(3)), float) for b in (70, 71, 68, 69, 72, 73, 74, 75, 76)])
        if ult is None or f == f1 - 1 or np.abs(vec - ult).max() >= cambio: sel.append((max(t, ini if not sel else sel[-1][0] + 1), T, jaw)); ult = vec
    if not sel: sel = [(ini, {}, np.zeros(3))]
    sel.append((max(fin, sel[-1][0] + 1), {}, np.zeros(3)))
    a.duration = (sel[-1][0] - ini) / 1000.0; fr = lambda t: max(0, int(round((t - ini) / 1000.0 * core.FPS)))
    a.quats = {b: {} for b in huesos}; a.trans = {b: {} for b in huesos}
    quieto = {b: core.encode_q(rc[b]) for b in huesos if b != 63}          # solo la mandibula gira
    for t, T, jaw in sel:
        f = fr(t)
        for b in huesos:
            a.quats[b][f] = quieto[b] if b != 63 else core.encode_q(core.qmul(rc[b], _rot(jaw))); a.trans[b][f] = tuple(float(x) for x in np.asarray(T.get(b, np.zeros(3)), float))
    a.quat_changes = sum(len(x) for x in a.quats.values())
    return S.write_wor(a, dedupe=True, tol=6, ttol=0.0004)


RB3_MANDIBULA = 0.75          # la mandibula de WoR arrastra mas menton que la de Rock Band


INICIO_CARA = 3000


def tramos_fijos(tot):
    """[(ini, fin)] de 28 s; el primero corto (0 a 3 s) porque el juego pierde el evento de cara del instante 0."""
    c = [0] + list(range(INICIO_CARA, tot, 28000)) if tot > INICIO_CARA else [0]
    return [(t, min(tot, c[i + 1] if i + 1 < len(c) else t + 28000)) for i, t in enumerate(c)]


SINTETICO = False     # True: la cancion no trae lipsync de Rock Band; se arma desde la voz (lo fija rb3_pak.preparar_cara)
LS_EXTERNO = None     # (nombres, cuadros) de un lipsync que trae la cancion de otro juego (Stage Tour), lo fija rb3_pak.preparar_cara

# Stage Tour (lipsync.bin, 'STlp'): u32 version, u32 n, n x (LEB128 delta en microsegundos, u8 visema, u8 peso). Visema 255 con peso 0 = boca
# cerrada. Que boca es cada numero se saco cruzando los 112 000 eventos de las 95 canciones con la letra del chart (2026-12-13).
# El 15 es el mas comun y cae en cualquier vocal: boca entreabierta (If_lo). El 10 va con t/d ('the'): Though_hi abre de mas la mandibula.
VISEMA_STAGETOUR = {0: 'Ox_hi', 1: 'Cage_hi', 3: 'Oat_hi', 4: 'Wet_hi', 5: 'Eat_hi', 6: 'Roar_hi', 8: 'Size_hi', 9: 'Fave_hi',
                    10: 'Told_hi', 11: 'Bump_hi', 12: 'Church_hi', 15: 'If_lo'}
PESO_STAGETOUR = 1.0          # con 1.0 el 99 % de los cuadros abre como el lipsync real de Rock Band 3 (medido 2026-12-13)
CAMBIO_STAGETOUR = 70.0       # ms de fundido entre una boca y la siguiente


def leer_stagetour(ruta):
    import struct
    d = open(ruta, 'rb').read()
    if d[:4] != b'STlp': return None
    n = struct.unpack_from('<I', d, 8)[0]; i = 12; t = 0; out = []
    for _ in range(n):
        v = s = 0
        while True:
            b = d[i]; i += 1; v |= (b & 0x7f) << s; s += 7
            if b < 0x80: break
        t += v; out.append((t / 1000.0, d[i], d[i + 1] / 255.0)); i += 2
    return out


def lipsync_stagetour(ruta, largo_ms=None):
    '''(nombres, cuadros a 30 fps) con el formato del lipsync de Rock Band 3, desde el lipsync.bin de Stage Tour.'''
    ev = leer_stagetour(ruta)
    if not ev: return None
    nombres = sorted(set(VISEMA_STAGETOUR.values())); col = {n: k for k, n in enumerate(nombres)}
    fin = max(largo_ms or 0, ev[-1][0] + 1000); n = int(fin * 30 / 1000) + 1
    W = np.zeros((n, len(nombres)), np.float32)
    def pose(e):
        t, v, p = e
        return (col[VISEMA_STAGETOUR[v]], p) if v in VISEMA_STAGETOUR and p > 0 else (None, 0.0)
    for k, e in enumerate(ev):
        a = e[0]; z = ev[k + 1][0] if k + 1 < len(ev) else a + 300
        c, p = pose(e); cp, pp = pose(ev[k - 1]) if k else (None, 0.0)
        dur = max(1.0, min(CAMBIO_STAGETOUR, (z - a) / 2))
        for f in range(int(a * 30 / 1000), min(n, int(z * 30 / 1000) + 1)):
            tf = f * 1000.0 / 30
            if tf < a or tf >= z: continue
            b = min(1.0, (tf - a) / dur)
            if c is not None: W[f, c] += p * b * PESO_STAGETOUR
            if cp is not None: W[f, cp] += pp * (1 - b) * PESO_STAGETOUR
    cuadros = [[(j, float(min(1.0, W[f, j]))) for j in np.nonzero(W[f] > 0.01)[0]] for f in range(n)]
    return nombres, cuadros
# vocal -> visema de Rock Band 3 (nombres de Harmonix: Ox = a abierta, Cage = e, Eat = i, Oat = o, Wet = u / w)
ABRE_VOZ = 0.78       # medido: asi la mandibula abre en promedio como en el lipsync real de Rock Band 3 (0,15 cantando)
VISEMA_VOCAL = {'a': 'Ox', 'e': 'Cage', 'i': 'Eat', 'o': 'Oat', 'u': 'Wet'}


def pesos_vocales(F1, F2):
    """{vocal: peso 0-1} segun lo cerca que esten F1/F2 de cada vocal cantada (escala logaritmica)."""
    import math
    pes = {}
    for v, ((f1, f2), _) in VOCALES_F.items():
        pes[v] = math.exp(-(((math.log(F1 / f1)) / 0.25) ** 2 + ((math.log(F2 / f2)) / 0.22) ** 2))
    tot = sum(pes.values())
    if tot < 1e-6: return {'a': 0.6, 'e': 0.4}
    return {v: w / tot for v, w in pes.items()}


def lipsync_de_voz(env, form, notas):
    """(nombres, cuadros) con el formato del lipsync de Rock Band 3 (30 cuadros/s, [(visema, peso)]) armado desde la voz:
    el volumen dice cuanto abre la boca y las formantes que vocal suena; fuera de la letra del chart (si la hay) la boca queda cerrada."""
    nombres = []
    for v in ('a', 'e', 'i', 'o', 'u'): nombres += [VISEMA_VOCAL[v] + '_hi', VISEMA_VOCAL[v] + '_lo']
    nombres.append('Bump_lo'); col = {n: i for i, n in enumerate(nombres)}
    n = len(env); W = np.zeros((n, len(nombres)), np.float32); letra = en_letra(notas, n)
    f1 = form['f1'] if form else None; f2 = form['f2'] if form else None; ult = {'a': 0.6, 'e': 0.4}
    for f in range(n):
        v = float(env[f])
        if letra is not None and not (f < len(letra) and letra[f]): v = 0.0
        if v <= 0.15: continue
        F1 = float(f1[f]) if f1 is not None and f < len(f1) else 0.0; F2 = float(f2[f]) if f2 is not None and f < len(f2) else 0.0
        pes = pesos_vocales(F1, F2) if F1 > 0 and F2 > 0 else ult; ult = pes
        a = min(1.0, (v - 0.15) / 0.6)
        for voc, p in pes.items():
            p *= ABRE_VOZ
            W[f, col[VISEMA_VOCAL[voc] + '_hi']] += p * a; W[f, col[VISEMA_VOCAL[voc] + '_lo']] += p * (1.0 - a) * 0.8
    for f in range(1, n):                                                    # silaba que arranca despues de un silencio: labios juntos un cuadro antes
        if W[f].sum() > 0.3 and W[f - 1].sum() < 0.05: W[f - 1, col['Bump_lo']] = 0.6
    k = np.array([0.2, 0.6, 0.2], np.float32)
    for j in range(W.shape[1]): W[:, j] = np.convolve(W[:, j], k, mode='same')
    cuadros = [[(j, float(min(1.0, W[f, j]))) for j in np.nonzero(W[f] > 0.01)[0]] for f in range(n)]
    return nombres, cuadros


def generar_rb3(plantilla, ruta_milo, ls=None):
    """[(inicio_ms, .ska)] con el sistema de Rock Band 3 (poses de visema del juego + lipsync de la cancion, o el armado desde la voz), o None."""
    V = visemas_rb3(); ls = ls or (leer_lipsync(ruta_milo) if ruta_milo else None)
    if not V or not ls or not ls[1]: return None
    Q = cuadros_rb3(ls[0], ls[1], V); a, huesos, pc, pa, _ = poses(plantilla); rc = pc[0]
    for T, jaw in Q:                                                       # parpados: la pose de Rock Band no cae en los mismos huesos de WoR (ojos raros)
        for b in (64, 65, 66, 67, 81, 82): T.pop(b, None)
    if VOZ is not None:                                                    # vocales A E I O U por las frecuencias de la voz, sobre la pose de Rock Band
        K = aplicar_frecuencias(canales(*ls), VOZ, FORM, NOTAS)
        for f, (T, jaw) in enumerate(Q):
            if f >= len(K): break
            k = K[f]; ab = min(1.0, float(np.linalg.norm(jaw)) / 0.2); an = k['ancha'] * ab; ro = min(1.0, k['redonda'] * 1.7) * ab * 0.8
            for b, lado in ((68, 1), (69, -1)): T[b] = T.get(b, 0) + np.array([0.002 * an, 0.005 * ro, lado * (0.006 * an - 0.016 * ro)])
            for b, lado in ((83, 1), (84, -1), (87, 1), (88, -1)): T[b] = T.get(b, 0) + np.array([0.0, 0.007 * ro, lado * (0.003 * an - 0.010 * ro)])
            for b, lado in ((85, 1), (86, -1), (89, 1), (90, -1)): T[b] = T.get(b, 0) + np.array([0.0, 0.008 * ro, lado * (0.001 * an - 0.005 * ro)])
            for b in (70, 71): T[b] = T.get(b, 0) + np.array([0.0, 0.008 * ro, 0.0])
    letra = en_letra(NOTAS, len(Q), antes=40, despues=60)
    if letra is not None:                                                  # entre palabras la boca se cierra del todo (con una rampa corta)
        m = np.convolve(letra.astype(float), np.ones(3) / 3.0, mode='same')
        for f, (T, jaw) in enumerate(Q):
            w = float(m[f]) if f < len(m) else 0.0
            if w >= 0.999: continue
            for b in list(T):
                if b in BOCA_RB3: T[b] = T[b] * w
            Q[f] = (T, jaw * w)
    tot = int(len(Q) * 1000 / 30)
    # el evento de cara en el instante 0 el juego lo pierde (el cantante todavia no esta listo) y la boca quedaba quieta los primeros 28 s:
    # el primer clip es cortito (solo la intro) y el siguiente arranca a los 3 s, cuando la banda ya esta en escena
    cortes = [0] + list(range(INICIO_CARA, tot, 28000)) if tot > INICIO_CARA else [0]
    return [(t, clip_rb3(plantilla, rc, huesos, Q, t, min(tot, cortes[i + 1] if i + 1 < len(cortes) else t + 28000))) for i, t in enumerate(cortes)]
