"""Auto clips con IA: arma la performance de una cancion (camaras, clips con animacion, momentos de banda y loops) como lo hacen los Guitar Hero.

Aprendio de todas las canciones de World Tour, Metallica, Smash Hits, Van Halen, GH5, Band Hero y Warriors of Rock (mk_autoclip_ia.py). Son tres redes
chicas (numpy, sin nada instalado aparte) que miran genero, tempo, seccion, lugar en la cancion y que instrumentos suenan en ese momento:
  camara   que camara sigue, segun las dos anteriores
  largo    cuantos golpes dura ese corte
  clip     si en este compas arranca un clip, y de quien (cantante, guitarrista, bajista o varios)
y una memoria: en que situaciones uso cada juego cada animacion. El clip que se pone es uno que los juegos usaron en situaciones parecidas.
Todo queda en data/autoclip_ia.pkl. Este archivo tiene lo que comparten el entrenamiento y el Studio."""
import bisect, math, pathlib, pickle, re, struct, sys
import numpy as np

AQUI = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).resolve().parent))
FAMILIAS = ('rock', 'metal', 'clasico', 'punk', 'pop', 'alternativo', 'raiz', 'ritmo')
CERCANAS = {frozenset(x) for x in (('rock', 'clasico'), ('rock', 'alternativo'), ('rock', 'metal'), ('punk', 'alternativo'), ('pop', 'ritmo'), ('clasico', 'raiz'), ('rock', 'punk'), ('pop', 'alternativo'))}
SECCIONES = ('intro', 'verse', 'prechorus', 'chorus', 'bridge', 'solo', 'outro', 'breakdown', 'interlude', 'riff', 'jam', 'break', 'otro')
NOTAS = (8, 10, 11, 13, 14, 15, 16, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 38, 43, 45, 46, 48, 57, 58, 60, 61, 74, 75)
PARECIDAS = {9: 60, 33: 8, 63: 8, 69: 8, 62: 14, 64: 24, 65: 19, 68: 24, 66: 24, 67: 24, 34: 8, 35: 23, 36: 18}          # faltan en muchos escenarios o WoR no las usa
LARGOS = (1, 2, 3, 4, 6, 8, 12, 16, 24)                        # golpes
CLASES = ('nada', 'v', 'g', 'b', 'varios')
QUIEN = {**{n: 'g' for n in (8, 10, 11, 60)}, **{n: 'v' for n in (13, 14, 15, 16, 61)}, **{n: 'b' for n in (18, 19, 20, 21)}, **{n: 'd' for n in (23, 24, 25, 26)}}


def familia(genero):
    g = re.sub(r'[^a-z&]', '', str(genero or '').lower())
    for f, claves in (('punk', ('punk', 'hardcore', 'emo', 'ska')), ('metal', ('metal', 'thrash', 'grind', 'djent')), ('ritmo', ('r&b', 'rnb', 'soul', 'funk', 'disco', 'dance', 'hip', 'rap', 'reggae', 'latin', 'electro', 'techno', 'house', 'urban')),
                      ('raiz', ('blues', 'country', 'southern', 'folk', 'rockabilly', 'jazz')), ('pop', ('pop', 'newwave')),
                      ('alternativo', ('alter', 'indie', 'grunge', 'modern', 'industrial', 'goth', 'newwave')), ('clasico', ('classic', 'hard', 'glam', 'prog', 'surf', 'psyche', 'oldies'))):
        if any(c in g for c in claves): return f
    return 'rock'


def tipo_seccion(t):
    t = re.sub(r'\\u\[m\]', '', str(t or '')); t = re.sub(r'[^a-z ]', ' ', t.lower().replace('_', ' ')).strip()
    for k in ('prechorus', 'pre chorus', 'chorus', 'verse', 'bridge', 'solo', 'intro', 'outro', 'breakdown', 'interlude', 'riff', 'jam', 'break'):
        if k in t: return k.replace(' ', '')
    if any(k in t for k in ('ending', 'finale')): return 'outro'
    return 'otro'


class Cancion:
    """Lo que la IA mira de una cancion. notas = {'g','b','d','v': tiempos en ms}."""
    def __init__(self, beats, secciones, notas, dur, genero='rock', cantante=''):
        self.dur = float(dur); b = sorted({int(x) for x in beats if 0 <= x < dur + 5000})
        if len(b) < 8: b = list(range(0, int(dur), 500))
        while b[0] > 900: b.insert(0, b[0] - max(200, b[1] - b[0]))          # golpes antes del primero: los cortes arrancan en 0
        while b[-1] < dur: b.append(b[-1] + max(200, b[-1] - b[-2]))
        self.beats = np.array(b, dtype=float); self.fam = genero if genero in FAMILIAS else familia(genero); self.cantante = cantante
        self.sec = sorted((float(t), tipo_seccion(n)) for t, n in secciones) or [(0.0, 'otro')]; self.st = [x[0] for x in self.sec]
        self.n = {k: np.sort(np.array(notas.get(k, ()), dtype=float)) for k in 'gbdv'}
        self.media = {k: max(0.25, len(v) / max(1.0, len(self.beats))) for k, v in self.n.items()}

    def golpe(self, t): return max(0, bisect.bisect_right(self.beats, t + 40) - 1)
    def paso(self, i): i = min(max(0, i), len(self.beats) - 2); a = max(0, i - 4); z = min(len(self.beats) - 1, i + 5); return (self.beats[z] - self.beats[a]) / (z - a)
    def bpm(self, t): return 60000.0 / max(150.0, self.paso(self.golpe(t)))
    def seccion(self, t): return self.sec[max(0, bisect.bisect_right(self.st, t + 60) - 1)]

    def suena(self, k, t, golpes=4):
        """Cuanto toca ese instrumento en los golpes que siguen, contra lo que toca en promedio en la cancion (0 = callado, 1 = lo normal)."""
        i = self.golpe(t); z = min(len(self.beats) - 1, i + golpes); v = self.n[k]
        c = np.searchsorted(v, self.beats[z]) - np.searchsorted(v, t - 30); return float(min(3.0, max(0, c) / max(1, z - i) / self.media[k]))

    def rasgos(self, t):
        f = [1.0 if self.fam == x else 0.0 for x in FAMILIAS]; bpm = self.bpm(t); ts, nom = self.seccion(t)
        f += [bpm / 120.0 - 1, float(bpm < 85), float(bpm > 145)] + [1.0 if nom == x else 0.0 for x in SECCIONES]
        f += [float(abs(t - ts) < 400), min(4.0, (t - ts) / self.paso(self.golpe(t)) / 16.0), t / self.dur, float(t < 9000), float(t > self.dur - 12000)]
        s = [self.suena(k, t) for k in 'gbdv']; f += s + [float(x > 0) for x in s] + [float(s[3] == 0 and s[0] > 1.2), sum(s) / 4.0]
        return f

    def contexto(self, t, seg=6.0):
        """Resumen para comparar situaciones: familia, tempo, seccion, energia, quienes suenan mientras dura, si es el principio o el final."""
        g = max(2, int(round(seg * 1000 / self.paso(self.golpe(t))))); s = [self.suena(k, t, g) for k in 'gbdv']
        return (FAMILIAS.index(self.fam), round(self.bpm(t), 1), SECCIONES.index(self.seccion(t)[1]), round(sum(s) / 4.0, 2), round(min(1.5, s[0]), 2), round(min(1.5, s[1]), 2),
                round(min(1.5, s[3]), 2), 1 if t < max(9000, self.dur * .04) else 2 if t > self.dur - max(12000, self.dur * .05) else 0)


def uno_de(n, i): v = [0.0] * n; v[i] = 1.0; return v
def rasgos_camara(c, t, p1, p2, l1): return c.rasgos(t) + uno_de(len(NOTAS) + 1, p1) + uno_de(len(NOTAS) + 1, p2) + [min(3.0, l1 / 8.0)]
def rasgos_largo(c, t, n, l1): return c.rasgos(t) + uno_de(len(NOTAS), n) + [min(3.0, l1 / 8.0)]
def rasgos_clip(c, t, previa, hace): return c.rasgos(t) + uno_de(len(CLASES), previa) + [min(4.0, hace / 8.0), float(hace < 1), float(hace > 12)]


class Red:
    """Una capa oculta (tanh) y salida de probabilidades."""
    def __init__(self, W): self.W = W

    def prob(self, X):
        m, s, A, a, B, b = self.W; H = np.tanh((np.atleast_2d(np.asarray(X, dtype=np.float32)) - m) / s @ A + a); Z = H @ B + b
        Z = Z - Z.max(1, keepdims=True); P = np.exp(Z); return P / P.sum(1, keepdims=True)


_M = None


def modelo():
    global _M
    if _M is None:
        with open(AQUI / 'data' / 'autoclip_ia.pkl', 'rb') as f: d = pickle.load(f)
        _M = dict(d, camara=Red(d['camara']), largo=Red(d['largo']), clip=Red(d['clip']))
    return _M


def parecido(a, b):
    """Que tan parecidas son dos situaciones (mas alto = mas parecidas)."""
    fa, fb = FAMILIAS[a[0]], FAMILIAS[b[0]]; p = 1.2 if fa == fb else 0.6 if frozenset((fa, fb)) in CERCANAS else 0.0
    p += 1.5 * math.exp(-(math.log(max(40, a[1]) / max(40, b[1])) / 0.18) ** 2); p += 0.7 if a[2] == b[2] and SECCIONES[a[2]] != 'otro' else 0.0
    p -= 0.5 * min(1.5, abs(a[3] - b[3])) + sum(0.35 * abs(x - y) for x, y in zip(a[4:7], b[4:7]))
    return p - (2.0 if a[7] != b[7] and b[7] else 0.0)


def de_plan(plan, info=None):
    """La cancion que esta abierta en el Studio, como la mira la IA."""
    S = {s[0]: s[3] for s in plan['secs']}; qs = plan.get('qs', {}); info = info or {}; T = lambda n: [struct.unpack('>I', x[:4])[0] for x in S.get(n, ())]
    secc = []
    for x in S.get('guitarmarkers', ()): t, k = struct.unpack('>II', x[:8]); secc.append((t, qs.get(k, '')))
    nt = {'g': T('guitarexpertinstrument'), 'b': T('bassexpertinstrument'), 'd': T('drumsexpertinstrument'), 'v': T('vocals')}
    return Cancion(T('fretbar'), secc, nt, max(1000, int(plan['est'].get('duracion_ms', 0))), info.get('genero') or 'rock', str((info.get('ini') or {}).get('singer', '') if isinstance(info.get('ini'), dict) else ''))


# ---------------------------------------------------------------- generador
PESO_CLIPS, PESO_LOOPS = 4_300_000, 1_900_000          # bytes de animaciones por cancion: el resto del pak es chart, lipsync y lo que se retoma
SEPARA = 4                      # golpes de aire despues de un clip


class Memoria:
    """Candidatos con las situaciones en que los usaron los juegos, para comparar de a miles."""
    def __init__(self, items):
        self.items = [x for x, usos in items]; filas = []; self.corte = []
        for x, usos in items: self.corte.append(len(filas)); filas += usos
        self.sin = np.array([not usos for x, usos in items], bool); self.F = np.array(filas, dtype=float).reshape(-1, 8); self.usado = np.zeros(len(items))
        self.conocida = np.flatnonzero(~self.sin); self.inicios = np.array([self.corte[i] for i in self.conocida], dtype=int)

    def puntos(self, a):
        p = np.full(len(self.items), -1.0)
        if len(self.F):
            F = self.F; cer = np.array([1.2 if i == a[0] else .6 if frozenset((f, FAMILIAS[a[0]])) in CERCANAS else 0. for i, f in enumerate(FAMILIAS)])
            q = cer[F[:, 0].astype(int)] + 1.5 * np.exp(-(np.log(np.maximum(40, F[:, 1]) / max(40, a[1])) / .18) ** 2) + (.7 * (F[:, 2] == a[2]) if SECCIONES[a[2]] != 'otro' else 0)
            q = q - .5 * np.minimum(1.5, np.abs(F[:, 3] - a[3])) - .35 * np.abs(F[:, 4:7] - np.array(a[4:7])).sum(1) - 2. * ((F[:, 7] != a[7]) & (F[:, 7] > 0))
            p[self.conocida] = np.maximum.reduceat(q, self.inicios)
        return p - 2.5 * self.usado

    def elegir(self, a, rnd, sirve=None, azar=.35):
        """Indices de mejor a peor, con algo de azar para que cada pulsacion de otra version."""
        p = self.puntos(a) + azar * rnd.gumbel(size=len(self.items))
        if sirve is not None: p = np.where(sirve, p, -99.)
        return [int(i) for i in np.argsort(-p)[:25] if p[i] > -50]


def peso_de(plan):
    """Funcion clave de animacion -> bytes que suma al pak."""
    import rb3_pak
    P = modelo().get('pesos', {}); idx = rb3_pak.biblioteca(plan).idx
    return lambda k: P.get(k) or (idx[k][4] if k in idx else 90_000)


RX_PRINCIPIO, RX_FINAL = re.compile(r'(?i)(?<![a-z])(song)?(start|intro|waiting|wait|countoff|count ?in)(?![a-z])'), re.compile(r'(?i)(?<![a-z])(song)?(end|ending|endstrum|outro|finale|finish|bow|encore)(?![a-z])')


def lugar(nombre, usos):
    """1 = solo sirve al principio de la cancion (espera sin tocar), 2 = solo al final, 0 = en cualquier lado."""
    if RX_PRINCIPIO.search(nombre or ''): return 1
    if RX_FINAL.search(nombre or ''): return 2
    v = {u[7] for u in usos}
    return v.pop() if len(v) == 1 else 0


def candidatos(plan):
    """{clase: Memoria} de lo que el Studio puede poner: momentos de banda y clips de camara revisados de un musico."""
    import rb3_pak
    M = modelo(); L = {c: [] for c in CLASES[1:]}; mc = rb3_pak.momentos(); lib = rb3_pak.biblioteca(plan)
    for i, m in enumerate(rb3_pak.momentos()):
        if m.get('evento') or m.get('estudio') or m.get('falta'): continue                                           # clip propio de la cancion oficial abierta
        r = {l: k for l, k in (m.get('roles') or {}).items()}; de = set(r) & set('gbv'); ms = (m['fin'] - m['ini']) * 1000 // 60
        if not de or not 2000 <= ms <= 20000: continue
        camaras = len(rb3_pak.notas_de_clase(m['clase']))
        if len(de) == 1 and not camaras: continue                              # un musico solo, sin camara: no se lo veria
        usos = M['usos'].get(tuple(sorted(r.items())), []) or [u for x in r.items() for u in M['anims'].get(x, [])][:12]
        L['varios' if len(de) > 1 else next(iter(de))].append((('momento', i, ms, r, camaras, tuple(m.get('skas', ()))), usos))
    if lib.available():
        for l, lista in rb3_pak.camaras_seguras().items():
            for k, n, dur, met in lista:
                if l not in 'gbv': continue
                a = re.match(r'(?i)^(.+)_c0\d$', n or ''); ka = rb3_pak.key(a.group(1)) if a else 0
                L[l].append((('clip', k, int(min(dur * 1000, 9000)), {l: ka}, 1, (k, ka), n), M['anims'].get((l, ka), [])))
    out = {c: Memoria(v) for c, v in L.items()}
    for c, v in L.items(): out[c].lugar = np.array([lugar(mc[x[1]]['nombre'] if x[0] == 'momento' else x[6], u) for x, u in v], dtype=int)
    return out


def hacer_clip(plan, t, it, letra):
    """Entrada de cam_propias para un clip de camara revisado; None si la toma se sale del escenario."""
    import rb3_pak, camaras
    _, k, largo, r, _, _, n = it; data = rb3_pak.biblioteca(plan).read(k)
    if data is None or rb3_pak.clip_de_camara(plan, k, letra) is None: return None
    p = {'dx': 0.0, 'dy': 0.0, 'dz': 0.0, 'rx': 0.0, 'ry': 0.0, 'rz': 0.0, 'fov': 1.0, 'base': k, 'letra': letra}
    if camaras.necesita_espejo(n, letra): p['espejo'] = True
    ska = camaras.ajustar(data, espejo=p.get('espejo', False)); return None if rb3_pak.camara_fuera(ska) else [int(t), int(largo), n, ska, p]


def tapados(momentos, propias):
    """Tramos que ya tienen camara propia: [(inicio, fin)] unidos."""
    import rb3_pak
    mc = rb3_pak.momentos(); v = [(m[0], m[0] + rb3_pak.tramo_momento(m)) for m in momentos if 0 <= m[2] < len(mc) and rb3_pak.notas_de_clase(mc[m[2]]['clase'])] + [(c[0], c[0] + c[1]) for c in propias if c[3] is not None]
    out = []
    for a, b in sorted(v):
        if out and a <= out[-1][1] + 50: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out


def huecos(ocupado, dur, minimo=50):
    t = 0; out = []
    for a, b in sorted(ocupado):
        if a - t > minimo: out.append((int(t), int(a)))
        t = max(t, b)
    if dur - t > minimo: out.append((int(t), int(dur)))
    return out


def poner_camaras(c, tramos, rnd, permitidas, previas=()):
    """Cortes para esos tramos, en los golpes de la cancion."""
    M = modelo(); out = []; p1 = p2 = len(NOTAS); l1 = 4.0; ok = np.array([n in permitidas for n in NOTAS], float)
    for a, z in tramos:
        t = float(a)
        ant = max((x for x in previas if x[0] < a), key=lambda x: x[0], default=None)
        if ant is not None and ant[2] in NOTAS and (not out or ant[0] > out[-1][0]): p2, p1 = p1, NOTAS.index(ant[2])
        while z - t > 50:
            pr = M['camara'].prob(rasgos_camara(c, t, p1, p2, l1))[0] * ok
            for x in (p1, p2): pr[x:x + 1] *= 0.0 if x == p1 else .35
            for i, n in enumerate(NOTAS):                                       # nadie mira al que esta callado
                q = QUIEN.get(n)
                if q and len(c.n[q]) and c.suena(q, t, 8) == 0: pr[i] *= .12
            if pr.sum() <= 0: pr = ok.copy()
            k = int(rnd.choice(len(NOTAS), p=pr / pr.sum())); lp = M['largo'].prob(rasgos_largo(c, t, k, l1))[0].copy(); lp[-1] *= .3
            g = LARGOS[int(rnd.choice(len(LARGOS), p=lp / lp.sum()))]; i = c.golpe(t)
            while g < 24 and c.beats[min(len(c.beats) - 1, i + g)] - t < 900: g += 1          # menos de un segundo marea
            fin = min(float(z), float(c.beats[min(len(c.beats) - 1, i + g)]), t + 14000)
            if z - fin < 900: fin = float(z)
            if fin <= t: fin = float(z)
            out.append([int(t), int(round(fin)) - int(t), NOTAS[k]]); p2, p1, l1 = p1, k, (fin - t) / c.paso(i); t = int(round(fin))
    return out


def poner_clips(plan, c, rnd, ocupado, desde=3000.0, aviso=None):
    """(momentos, cam_propias) nuevos en los lugares libres. ocupado = tramos donde ya hay algo del usuario."""
    M = modelo(); cand = candidatos(plan); mom, pro = [], []; peso = 0; vistos = set(); tam = peso_de(plan); sobra = PESO_CLIPS - sum(tam(k) for k in ya_pesa(plan)) if ocupado else PESO_CLIPS
    ritmo = sobra / max(1.0, c.dur - desde)          # bytes por ms: que no se gaste todo en la primera mitad
    pr = 0; hace = 4.0; i = c.golpe(desde); libre = 0.0
    while c.beats[i] < desde - 60: i += 1
    while i < len(c.beats) - 5:
        t = float(c.beats[i]); sig = min([a for a, b in ocupado if b > t] + [c.dur - 4000])
        if t < libre or any(a - 60 <= t < b for a, b in ocupado): i += 1; continue
        if sig - t < 2000 or t > c.dur - 7000: i += 4; continue
        p = M['clip'].prob(rasgos_clip(c, t, pr, hace))[0].copy(); p = np.array([p[j] if j == 0 or (j in (1, 2, 3, 4) and len(cand[CLASES[j]].items)) else 0.0 for j in range(5)])
        if len(c.n['v']) and c.suena('v', t, 8) == 0: p[1] *= .2                  # la cantante callada no lleva un clip suyo
        if hace > 8: p[0] *= max(.15, 1 - (hace - 8) * .12)                     # que no quede un minuto sin nada
        k = int(rnd.choice(5, p=p / p.sum())); hace += 1
        if k:
            clase = CLASES[k]; m = cand[clase]; donde = c.contexto(t)[7]; sirve = np.array([x[2] <= sig - t for x in m.items], bool) & ((m.lugar == 0) | (m.lugar == donde)); rev = np.array([x[0] == 'clip' for x in m.items], bool)
            if (rev & sirve).any() and rnd.random() < .35: sirve &= rev                  # de los revisados de camara con animacion tambien
            for j in m.elegir(c.contexto(t, 7.0), rnd, sirve):
                it = m.items[j]; nuevo = sum(tam(x) for x in it[5] if x not in vistos)
                if peso + nuevo > min(sobra, 700_000 + ritmo * (t - desde + it[2])): continue
                if it[0] == 'momento': mom.append([int(t), int(it[2]), it[1]])
                else:
                    x = hacer_clip(plan, t, it, clase)
                    if x is None: m.usado[j] = 40; continue
                    pro.append(x)
                m.usado[j] += 1; vistos |= set(it[5]); peso += nuevo; pr = k; hace = 0.0; libre = c.beats[min(len(c.beats) - 1, c.golpe(t + it[2]) + SEPARA)]; break
        i += 4
    return mom, pro


def ya_pesa(plan):
    """Animaciones que el plan del usuario ya mete en la cancion."""
    import rb3_pak
    mc = rb3_pak.momentos(); k = set()
    for m in plan.get('momentos', []):
        if 0 <= m[2] < len(mc): k |= set(mc[m[2]].get('skas', ()))
    for x in plan.get('cam_propias', []):
        p = x[4] if len(x) > 4 and isinstance(x[4], dict) else {}; k |= {p.get('base'), (p.get('clip') or {}).get('anim')} - {None}
    return k


def poner_loops(plan, c, rnd, roles, momentos=(), solo_fondo=False, cada=24000):
    """Animaciones de fondo y sus cambios por seccion: [ms, rol, A, B]."""
    import rb3_pak
    M = modelo(); pool = rb3_pak.pool_loops(); mc = rb3_pak.momentos(); out = []; cambios = [0.0]; tam = peso_de(plan); dentro = set(); tope = PESO_LOOPS / max(1, len(roles))
    for t in c.st:
        if t - cambios[-1] >= cada and t < c.dur - min(12000, cada): cambios.append(float(c.beats[min(len(c.beats) - 1, c.golpe(t))]))
    for l in roles:
        rol = rb3_pak.ROL_DE_LETRA[l]; m = Memoria([(x, M['loops'].get((l, x[0]), []) + M['loops'].get((l, x[1]), []) + M['anims'].get((l, x[0]), [])) for x in pool.get(rol, [])])
        if not m.items: continue
        vent = [(x[0], x[0] + rb3_pak.tramo_momento(x)) for x in momentos if 0 <= x[2] < len(mc) and l in (mc[x[2]].get('roles') or {})]; ant = -1e9; peso = 0
        for t in (cambios[:1] if solo_fondo else cambios):
            if t:
                for a, b in sorted(vent):                                         # encima de un momento de banda no sale: va cuando termina
                    if a <= t < b: t = float(c.beats[min(len(c.beats) - 1, c.golpe(b) + 1)])
                if t - ant < 10000 or t > c.dur - 10000: continue
            js = [j for j in m.elegir(c.contexto(t, 12.0), rnd) if t == 0 or m.items[j][0] in dentro or peso + tam(m.items[j][0]) <= tope * min(1.0, .35 + t / c.dur)]
            if not js: continue
            x = m.items[js[0]]; m.usado[js[0]] += 1
            if t > 0 and x[0] not in dentro: peso += tam(x[0]); dentro.add(x[0])
            out.append([int(t), rol, x[0], x[1]]); ant = t
    return out


def permitidas():
    """Notas de camara que se pueden usar: las que existen en todos los escenarios del juego elegido."""
    return set(NOTAS)


def generar(plan, info=None, semilla=None):
    """Performance nueva para la cancion abierta. Devuelve ({'cortes', 'loops', 'momentos', 'cam_propias'}, informe)."""
    rnd = np.random.default_rng(semilla); c = de_plan(plan, info); mom, pro = poner_clips(plan, c, rnd, [])
    loops = poner_loops(plan, c, rnd, 'gbv', mom); cortes = poner_camaras(c, huecos(tapados(mom, pro), c.dur), rnd, permitidas())
    return dict(cortes=cortes, loops=sorted(loops, key=lambda x: x[0]), momentos=mom, cam_propias=pro), dict(familia=c.fam, bpm=c.bpm(c.dur / 2), cortes=len(cortes), loops=len(loops), momentos=len(mom), clips=len(pro))


def corregir(plan, info=None, semilla=None):
    """Deja lo que puso el usuario, arregla lo que en el juego se veria mal y completa lo que falta. Mismo resultado que generar()."""
    import rb3_pak
    rnd = np.random.default_rng(semilla); c = de_plan(plan, info); ok = permitidas(); mc = rb3_pak.momentos(); inf = collections_counter()
    mom = [list(m) for m in plan.get('momentos', [])]; pro = [list(x) for x in plan.get('cam_propias', [])]; loops = [list(x) for x in plan['loops']]; cortes = sorted([list(x) for x in plan['cortes']], key=lambda x: x[0])
    n = len(mom) + len(pro) + len(loops) + len(cortes)
    mom = [m for m in mom if 0 <= m[2] < len(mc) and m[0] < c.dur - 500]; pro = [x for x in pro if x[0] < c.dur - 500]; loops = [x for x in loops if x[0] < c.dur - 500]; cortes = [x for x in cortes if x[0] < c.dur]
    inf['fuera de la canción'] = n - len(mom) - len(pro) - len(loops) - len(cortes)
    de_mom = [(m[0], m[0] + rb3_pak.tramo_momento(m), set(rb3_pak.notas_de_clase(mc[m[2]]['clase']))) for m in mom] + [(e[0], e[0] + e[1], {e[2]}) for e in rb3_pak.tomas_de_clips(plan)]          # cortes que eligen una camara del momento o del clip: son suyos
    propia = lambda x: any(a <= x[0] < b and x[2] in ns for a, b, ns in de_mom); bien = []
    for x in cortes:
        if not propia(x):
            if x[2] not in ok and x[2] in PARECIDAS and PARECIDAS[x[2]] in ok: x[2] = PARECIDAS[x[2]]; inf['cámaras que faltan en escenarios'] += 1
            elif x[2] in rb3_pak.CAMARAS_DE_RELLENO and len(ok) == len(NOTAS): x[2] = rb3_pak.CAMARAS_DE_RELLENO[x[2]]; inf['cámaras que faltan en escenarios'] += 1
            if bien and x[2] == bien[-1][2] and 0 <= x[0] - bien[-1][0] - bien[-1][1] <= 60 and x[1] + bien[-1][1] <= 14000 and not propia(bien[-1]):
                bien[-1][1] = x[0] + x[1] - bien[-1][0]; inf['cortes repetidos unidos'] += 1; continue
            if x[1] < 300 and bien and abs(x[0] - bien[-1][0] - bien[-1][1]) <= 60: bien[-1][1] = x[0] + x[1] - bien[-1][0]; inf['cortes demasiado cortos'] += 1; continue
        bien.append(x)
    cortes = bien; tengo = [[m[0] - 1500, m[0] + rb3_pak.tramo_momento(m) + 1500] for m in mom] + [[x[0] - 1500, x[0] + x[1] + 1500] for x in pro]
    vacios = [(a, b) for a, b in huecos(tengo, c.dur, 18000)]; nm, np_ = [], []
    if vacios: nm, np_ = poner_clips(plan, c, rnd, huecos(vacios, c.dur, 1))
    mom_n = mom + nm; pro_n = pro + np_; inf['clips nuevos'] = len(nm) + len(np_)
    if nm or np_:                                                                # un corte del usuario taparia el clip nuevo: se lo recorta ahi
        nuevos = tapados(nm, np_); r = []
        for x in cortes:
            tr = [(x[0], x[0] + x[1])]
            for a, b in nuevos: tr = [q for s, e in tr for q in ((s, min(e, a)), (max(s, b), e)) if q[1] - q[0] > 250 or (q == (s, e))]
            r += [[int(s), int(e - s), x[2]] for s, e in tr]
        cortes = r
    faltan = huecos(tapados(mom_n, pro_n) + [[x[0], x[0] + x[1]] for x in cortes], c.dur); extra = poner_camaras(c, faltan, rnd, ok, cortes); inf['huecos de cámara cubiertos'] = len(faltan)
    sin = [l for l in 'gbv' if not any(x[1] == rb3_pak.ROL_DE_LETRA[l] and not rb3_pak.pedazo(x) for x in loops)]
    if sin: loops += poner_loops(plan, c, rnd, sin, mom_n, solo_fondo=True); inf['músicos sin animación de fondo'] = len(sin)
    return dict(cortes=sorted(cortes + extra, key=lambda x: x[0]), loops=sorted(loops, key=lambda x: x[0]), momentos=sorted(mom_n, key=lambda x: x[0]), cam_propias=sorted(pro_n, key=lambda x: x[0])), dict(familia=c.fam, bpm=c.bpm(c.dur / 2), cambios={k: v for k, v in inf.items() if v})


def collections_counter():
    import collections
    return collections.Counter()
