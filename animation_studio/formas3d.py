"""Formas 3D simples para las escenas de una cancion: letras con volumen, cintas, manchas de pintura, iconos, avion, publico en silueta.
Cada forma es (P, T, I): posiciones (n, 3) con Y arriba y de frente a +Z, coordenadas en la paleta y triangulos. La paleta son 16 columnas, cada una un degrade."""
import math, random
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

PALETA = [((250, 170, 80), (225, 70, 12)), ((245, 205, 40), (225, 120, 0)), ((235, 238, 245), (190, 196, 212)), ((235, 80, 195), (195, 20, 130)),
          ((255, 96, 40), (225, 30, 20)), ((90, 225, 255), (20, 130, 255)), ((70, 255, 110), (0, 160, 45)), ((190, 110, 255), (105, 45, 230)),
          ((6, 6, 9), (2, 2, 4)), ((240, 215, 160), (225, 160, 80)), ((120, 42, 6), (60, 18, 2)), ((112, 110, 66), (46, 46, 30)),
          ((214, 218, 226), (188, 192, 202)), ((40, 90, 255), (20, 40, 210)), ((135, 72, 0), (66, 32, 0)), ((255, 236, 160), (255, 210, 90))]
LETRA, AMARILLO, BLANCO, ROSA, ROJO, CIAN, VERDE, VIOLETA, NEGRO, CREMA, LADO, EDIFICIO, GRIS, AZUL, LADO_ORO, LUZ = range(16)


def paleta():
    a = np.zeros((128, 256, 3), np.uint8); t = np.linspace(0, 1, 128)[:, None]
    for i, (x, y) in enumerate(PALETA): a[:, i * 16:i * 16 + 16] = (np.array(x) * (1 - t) + np.array(y) * t)[:, None]
    return Image.fromarray(a)


# cuanto tapa cada color en los objetos translucidos (1 = solido)
ALFA = {LETRA: .5, AMARILLO: .5, BLANCO: .5, ROSA: .42, ROJO: .45, CIAN: .42, VERDE: .42, VIOLETA: .42, NEGRO: .7, CREMA: .6, LADO: .28, LADO_ORO: .28, AZUL: .42, GRIS: .45, LUZ: .9}
MANCHA = 32          # columna + MANCHA = ese color, mucho mas transparente (pintura sobre la sala)
PUNTO = 48          # columnas de las particulas: colores propios, que se esfuman hacia abajo de la paleta
PUNTOS = [(60, 235, 205), (20, 150, 120), (40, 225, 255), (40, 230, 70), (20, 120, 60), (255, 140, 30), (255, 70, 20), (255, 80, 200), (165, 90, 255), (255, 205, 70), (240, 245, 255), (255, 235, 170), (60, 120, 255)] + [(240, 245, 255)] * 3
TURQUESA, TURQUESA_OSC, CELESTE, PVERDE, PVERDE_OSC, PNARANJA, PROJO, PROSA, PVIOLETA, PORO, PBLANCO, PCREMA, PAZUL = range(PUNTO, PUNTO + 13)
HUMO = 16          # columna + HUMO = ese color, que se va esfumando hacia el borde (solo en objetos translucidos)


def paleta_vidrio():
    """64 columnas: los 16 colores, los mismos en humo y los mismos en pintura transparente."""
    a = np.array(paleta().convert('RGBA')); a = np.concatenate([a, a], 1); a[:, 256:, :3] = a[:1, 256:, :3]; a[:, 256:, 3] = (255 * .62 * (1 - np.clip(np.linspace(-.05, 1.06, 128), 0, 1)) ** 1.4)[:, None]
    for i in range(16): a[:, i * 16:i * 16 + 16, 3] = round(255 * ALFA.get(i, 1))
    m = a[:, :256].copy(); m[..., 3] = 66; p = m.copy(); p[..., 3] = (255 * .95 * (1 - np.clip(np.linspace(-.05, 1.06, 128), 0, 1)) ** 1.3)[:, None]
    for i, k in enumerate(PUNTOS): p[:, i * 16:i * 16 + 16, :3] = k
    a = np.concatenate([a, m, p], 1); hoja = Image.new('RGBA', (1024, 512)); hoja.paste(Image.fromarray(a), (0, 0))
    for i, (q, k) in enumerate(FIGURAS):          # abajo de los colores, los dibujitos de las particulas: 8 x 3 de 128 puntos, los mismos de icono()
        s = figura(q).resize((112, 112), Image.LANCZOS); k = np.array(k); y = np.linspace(1.12, .82, 128)[:, None, None]; d = np.zeros((128, 128, 4), np.uint8); d[..., :3] = np.clip(k * y, 0, 255); d[8:120, 8:120, 3] = np.asarray(s) * .9; hoja.paste(Image.fromarray(d), (i % 8 * 128, 128 + i // 8 * 128))
    return hoja


_AM, _NA, _RO, _CI, _VE, _VI, _BL, _CR, _RJ, _TU = (255, 205, 50), (255, 135, 35), (255, 75, 190), (50, 215, 255), (50, 235, 85), (170, 95, 255), (240, 245, 255), (255, 232, 165), (255, 60, 35), (45, 215, 185)
FIGURAS = [('nota', _CR), ('corcheas', _CR), ('estrella_llena', _AM), ('estrella', _AM), ('cara', _AM), ('labios', _RJ), ('mano', _CI), ('rulo', _BL), ('corazon', _RO), ('diana', _RO), ('aro', _CI), ('estrella_llena', _NA),
           ('estrella_llena', _VE), ('estrella', _VE), ('rulo', _VE), ('estrella_llena', _CI), ('corcheas', _VI), ('estrella', _VI), ('estrella_llena', _RO), ('nota', _BL), ('estrella_llena', _TU), ('rulo', _TU), ('nota', _TU), ('estrella', _NA)]


def montones(n, lugar, cuales, semilla, tam=(.1, .34), giro=28):
    """Muchos dibujitos (numeros de FIGURAS) sueltos: cada uno es un cuadradito con su dibujo en la textura, asi entran cientos."""
    r = random.Random(semilla); V, T, I = [], [], []
    for k in range(n):
        x, y, z = lugar(r); s = (tam[0] + (tam[1] - tam[0]) * r.random() ** 1.8) / 2 * 1.14; f = r.choice(cuales); g = math.radians(r.uniform(-giro, giro)); c, w = s * math.cos(g), s * math.sin(g); u, v = f % 8 / 8, .25 + f // 8 / 4
        V += [(x - c + w, y - w - c, z), (x + c + w, y + w - c, z), (x + c - w, y + w + c, z), (x - c - w, y - w + c, z)]; T += [(u + .003, v + .244), (u + .122, v + .244), (u + .122, v + .006), (u + .003, v + .006)]; I += [(4 * k, 4 * k + 1, 4 * k + 2), (4 * k, 4 * k + 2, 4 * k + 3)]
    return np.array(V, float), np.array(T) * 4, np.array(I)          # x 4: la hoja es de 4 x 4 paletas


def uv(col, v): return np.stack([np.full(len(v), (col + .5) / 16), .04 + .92 * np.clip(v, 0, 1)], 1)


def unir(*fs):
    fs = [f for f in fs if len(f[2])]; P, T, I, n = [], [], [], 0
    for p, t, i in fs: P.append(p); T.append(t); I.append(i + n); n += len(p)
    return np.concatenate(P), np.concatenate(T), np.concatenate(I)


def mover(f, d=(0, 0, 0), giro=(0, 0, 0), esc=1.0):
    P = f[0] * np.asarray(esc, float); gx, gy, gz = np.radians(giro); c, s = np.cos, np.sin
    R = np.array([[c(gy), 0, s(gy)], [0, 1, 0], [-s(gy), 0, c(gy)]]) @ np.array([[1, 0, 0], [0, c(gx), -s(gx)], [0, s(gx), c(gx)]]) @ np.array([[c(gz), -s(gz), 0], [s(gz), c(gz), 0], [0, 0, 1]])
    return P @ R.T + np.asarray(d, float), f[1], f[2]


def _area(p): return .5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


def _cruza(a, b, P, Q):
    """Si el segmento a-b corta alguno de los P-Q (tocarse en una punta no cuenta)."""
    x = lambda o, u, v: (u[..., 0] - o[..., 0]) * (v[..., 1] - o[..., 1]) - (u[..., 1] - o[..., 1]) * (v[..., 0] - o[..., 0])
    return bool(((x(a, b, P) * x(a, b, Q) < -1e-14) & (x(P, Q, a) * x(P, Q, b) < -1e-14)).any())


def triangular(conts):
    """(puntos, triangulos) de un contorno con agujeros: se unen los agujeros con puentes y se recortan orejas. Sin puntos nuevos, asi no quedan rendijas."""
    cs = [np.asarray(c, float) for c in conts if len(c) > 2]; cs = [c for c in cs if abs(_area(c)) > 1e-9]
    if not cs: return np.zeros((0, 2)), np.zeros((0, 3), int)
    cs = [c if (_area(c) > 0) == (k == 0) else c[::-1] for k, c in enumerate(cs)]; P = np.concatenate(cs); ini = np.cumsum([0] + [len(c) for c in cs]); anillo = list(range(len(cs[0])))
    falta = sorted(range(1, len(cs)), key=lambda k: -cs[k][:, 0].max())
    while falta:
        k = falta.pop(0); h = list(range(ini[k], ini[k + 1])); m = int(np.argmax(cs[k][:, 0])); h = h[m:] + h[:m]; a = P[h[0]]; R = np.array(anillo); orden = np.argsort(np.linalg.norm(P[R] - a, axis=1))
        A0 = np.concatenate([P[R]] + [cs[q] for q in [k] + falta]); B0 = np.concatenate([P[np.roll(R, -1)]] + [np.roll(cs[q], -1, 0) for q in [k] + falta])
        o = next((o for o in orden if not _cruza(a, P[R[o]], A0, B0)), orden[0]); anillo = anillo[:o + 1] + h + [h[0]] + anillo[o:]
    I = []; v = anillo; i = vueltas = 0
    while len(v) > 3:
        n = len(v); i %= n; a, b, c = P[v[i - 1]], P[v[i]], P[v[(i + 1) % n]]; z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]); oreja = z > 1e-12 or vueltas > n
        if oreja and z > 0 and vueltas <= n:
            Q = P[v]; d = lambda u, w: (w[0] - u[0]) * (Q[:, 1] - u[1]) - (w[1] - u[1]) * (Q[:, 0] - u[0]); den = (d(a, b) >= -1e-12) & (d(b, c) >= -1e-12) & (d(c, a) >= -1e-12); igual = (Q == a).all(1) | (Q == b).all(1) | (Q == c).all(1); oreja = not (den & ~igual).any()
        if abs(z) <= 1e-12 and vueltas <= n: oreja = True; z = 0
        if oreja:
            if z > 0: I.append((v[i - 1], v[i], v[(i + 1) % n]))
            v = v[:i] + v[i + 1:]; vueltas = 0; i += 1          # salteado: triangulos menos finitos
        else: i += 1; vueltas += 1
    I.append(tuple(v)); return P, np.array(I, int)


def de_mascara(m, alto, col, fondo=0.0, lado=None, finura=1.1, base=False, v=None):
    """Forma de una imagen en blanco y negro (blanco = lleno), de ese alto, centrada (o apoyada en y = 0); con fondo > 0, con volumen."""
    m = (np.asarray(m.convert('L') if isinstance(m, Image.Image) else m) > 127).astype(np.uint8); h, w = m.shape; e = alto / h
    cs, j = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE); fs = []
    if not cs: raise ValueError('mascara vacia')
    ap = [cv2.approxPolyDP(c, finura, True)[:, 0].astype(float) for c in cs]
    L = lambda c: np.stack([(c[:, 0] - w / 2) * e, (h - c[:, 1]) * e - (0 if base else alto / 2)], 1); y0 = 0 if base else -alto / 2
    tono = lambda y: 1 - (y - y0) / alto if v is None else np.full(len(y), v)
    for i in range(len(cs)):
        if j[0][i][3] >= 0 or len(ap[i]) < 3: continue
        grupo = [ap[i]]; k = j[0][i][2]
        while k >= 0:
            if len(ap[k]) >= 3: grupo.append(ap[k])
            k = j[0][k][0]
        grupo = [L(c) for c in grupo]; p, t = triangular(grupo)
        if not len(t): continue
        fs.append((np.c_[p, np.full(len(p), fondo / 2)], uv(col, tono(p[:, 1])), t))
        if fondo:
            for c in grupo:
                n = len(c); q = np.r_[np.c_[c, np.full(n, fondo / 2)], np.c_[c, np.full(n, -fondo / 2)]]; a = np.arange(n); b = (a + 1) % n
                fs.append((q, uv(lado if lado is not None else col, tono(q[:, 1])), np.r_[np.c_[a, b, a + n], np.c_[b, b + n, a + n]]))
            fs.append((np.c_[p, np.full(len(p), -fondo / 2)], uv(lado if lado is not None else col, tono(p[:, 1])), t))
    return unir(*fs)


def texto(t, alto, col=LETRA, lado=LADO, fondo=.18, fuente='georgiaz.ttf', grosor=9, rulo=True, finura=1.6, hippie=False):
    """Letras gordas y redondeadas con volumen; alto = el de una mayuscula, en metros."""
    f = ImageFont.truetype('C:/Windows/Fonts/' + fuente, 200); x0, y0, x1, y1 = f.getbbox(t, stroke_width=grosor); im = Image.new('L', (x1 - x0 + 60, y1 - y0 + 60)); d = ImageDraw.Draw(im)
    d.text((30 - x0, 30 - y0), t, 255, font=f, stroke_width=grosor, stroke_fill=255); a = cv2.GaussianBlur(np.asarray(im), (0, 0), 3.2); a = (a > 120).astype(np.uint8) * 255
    if hippie: a = letra_hippie(a)
    ys = np.nonzero(a.any(1))[0]; xs = np.nonzero(a.any(0))[0]; a = np.pad(a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1], 2); mayus = f.getbbox('H', stroke_width=grosor); return de_mascara(a, alto * a.shape[0] / (mayus[3] - mayus[1]), col, fondo * alto, lado, finura)


def letra_hippie(a):
    """Letras de cartel psicodelico de los 60: infladas y redondas, mas altas en el medio de la palabra y ondeando como una bandera."""
    a = cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))); a = (cv2.GaussianBlur(a, (0, 0), 4) > 120).astype(np.uint8) * 255
    H, W = a.shape; pad = H // 2; a = np.pad(a, ((pad, pad), (0, 0))); H2 = a.shape[0]; c = H2 / 2.0
    x = np.arange(W, dtype=np.float32); u = x / W
    alto = 1 + .45 * np.sin(np.pi * u) ** 1.5                      # crece hacia el medio de la palabra
    ola = .16 * H * np.sin(2 * np.pi * u * 1.6 + .6)               # la palabra ondea
    yy, xx = np.mgrid[0:H2, 0:W].astype(np.float32)
    my = c + (yy - c - ola[None, :]) / alto[None, :]
    b = cv2.remap(a, xx, my.astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
    return (cv2.GaussianBlur(b, (0, 0), 2.5) > 120).astype(np.uint8) * 255


def cinta(puntos, ancho, col, giro=0.0, suave=True, plano=False):
    """Banda que sigue esos puntos 3D; plano = acostada en el piso."""
    P = np.asarray(puntos, float)
    if suave and len(P) > 2:
        Q = np.r_[[2 * P[0] - P[1]], P, [2 * P[-1] - P[-2]]]; o = []
        for i in range(1, len(Q) - 2):
            for u in np.linspace(0, 1, 9)[:-1]: a, b, c, d = Q[i - 1:i + 3]; o.append(.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3))
        P = np.array(o + [P[-1]])
    t = np.gradient(P, axis=0); t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9; n = np.array([0, 1, 0]) if plano else np.array([0, 0, 1.0]); l = np.cross(n, t); m = np.linalg.norm(l, axis=1)[:, None]; l = np.where(m > 1e-3, l / (m + 1e-9), [1, 0, 0])
    if giro: g = np.radians(giro) * np.linspace(0, 1, len(P))[:, None]; l = l * np.cos(g) + n * np.sin(g)
    V = np.stack([P - l * ancho / 2, P + l * ancho / 2], 1).reshape(-1, 3); k = np.arange(len(P) - 1) * 2
    I = np.r_[np.c_[k, k + 1, k + 2], np.c_[k + 1, k + 3, k + 2]]; h = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]])[:, 1 if plano else 2] < 0; I[h] = I[h][:, ::-1]          # todas de cara al publico
    return V, uv(col, np.repeat(np.linspace(0, 1, len(P)), 2)), I


def trazo(puntos, ancho, col, afina=(.15, .15), v=None):
    """Pincelada: se afina en las puntas."""
    P, T, I = cinta(puntos, ancho, col); n = len(P) // 2; u = np.linspace(0, 1, n); k = np.interp(u, (0, .35, .65, 1), (afina[0], 1, 1, afina[1]))[:, None]; c = P.reshape(-1, 2, 3).mean(1); P = (c[:, None] + (P.reshape(-1, 2, 3) - c[:, None]) * k[:, None]).reshape(-1, 3)
    return P, T if v is None else uv(col, np.full(len(P), v)), I


def ovalo(cx, cy, rx, ry, z=0, desde=0, hasta=360, n=9): return [(cx + rx * math.cos(g), cy + ry * math.sin(g), z) for g in np.radians(np.linspace(desde, hasta, n))]


def camino(puntos, ancho, col, flecha=False):
    """Linea recta con esquinas (cada tramo se alarga medio ancho); opcional, punta de flecha."""
    P = np.asarray(puntos, float); fs = []
    for a, b in zip(P, P[1:]): d = (b - a) / np.linalg.norm(b - a); fs.append(cinta([a - d * ancho / 2, b + d * ancho / 2 * (0 if flecha and b is P[-1] else 1)], ancho, col, suave=False))
    if flecha:
        d = (P[-1] - P[-2]) / np.linalg.norm(P[-1] - P[-2]); l = np.cross([0, 0, 1.0], d); V = np.array([P[-1] - l * ancho * 1.9, P[-1] + l * ancho * 1.9, P[-1] + d * ancho * 3.2]); fs.append((V, uv(col, np.zeros(3)), np.array([[0, 1, 2]])))
    return unir(*fs)


def mancha(alto, col, semilla, gotas=26, z=0.0):
    """Salpicadura de pintura."""
    r = random.Random(semilla); S = 512; a = np.zeros((S, S), np.uint8); c = S / 2; pts = []
    for i in range(72):
        g = 2 * math.pi * i / 72; R = S * .22 * (1 + .25 * math.sin(3 * g + semilla) + .18 * math.sin(7 * g + 2 * semilla) + r.uniform(-.06, .06)); pts.append((c + R * math.cos(g), c + R * math.sin(g)))
    cv2.fillPoly(a, [np.array(pts, np.int32)], 255)
    for _ in range(gotas):
        g = r.uniform(0, 2 * math.pi); R = S * r.uniform(.26, .46); p = (int(c + R * math.cos(g)), int(c + R * math.sin(g))); cv2.line(a, (int(c), int(c)), p, 255, r.randint(2, 9)); cv2.circle(a, p, r.randint(4, 15), 255, -1)
    for _ in range(gotas): g = r.uniform(0, 2 * math.pi); R = S * r.uniform(.36, .48); cv2.circle(a, (int(c + R * math.cos(g)), int(c + R * math.sin(g))), r.randint(2, 7), 255, -1)
    f = de_mascara(a, alto, col, finura=1.8); return mover(f, (0, 0, z))


def humo(col, radio, semilla, n=5):
    """Nubes de color que se esfuman en el borde."""
    r = random.Random(semilla); fs = []
    for k in range(n):
        x, y, R = r.uniform(-1, 1) * radio, r.uniform(-.6, .6) * radio, radio * r.uniform(.55, 1.05); g = np.linspace(0, 2 * math.pi, 33)[:-1]; b = R * (1 + .14 * np.sin(3 * g + k) + .1 * np.sin(5 * g + 2 * k))
        V = np.r_[[(x, y, .05 * k)], np.c_[x + 1.25 * b * np.cos(g), y + b * np.sin(g), np.full(32, .05 * k)]]; a = np.arange(32); fs.append((V, uv(col + HUMO, np.r_[0, np.ones(32)]), np.c_[np.zeros(32, int), a + 1, (a + 1) % 32 + 1]))
    return unir(*fs)


def particulas(n, lugar, cols, semilla, tam=(.03, .12), suaves=.35):
    """Muchos puntitos sueltos: lugar(r) da donde va cada uno; los mas grandes son redondos y se esfuman, los chicos son cuadraditos girados."""
    r = random.Random(semilla); V, T, I = [], [], []; k = 0
    for _ in range(n):
        x, y, z = lugar(r); s = tam[0] + (tam[1] - tam[0]) * r.random() ** 2.2; col = r.choice(cols); g = r.uniform(0, 2)
        if r.random() < suaves:
            s *= 1.5; V += [(x, y, z)] + [(x + s * math.cos(g + a * math.pi / 3), y + s * math.sin(g + a * math.pi / 3), z) for a in range(6)]; T += [(col, r.uniform(0, .3))] + [(col, 1)] * 6; I += [(k, k + 1 + a, k + 1 + (a + 1) % 6) for a in range(6)]; k += 7
        else:
            s *= .7; V += [(x + s * math.cos(g + a * math.pi / 2), y + s * math.sin(g + a * math.pi / 2), z) for a in range(4)]; T += [(col, r.uniform(0, .5))] * 4; I += [(k, k + 1, k + 2), (k, k + 2, k + 3)]; k += 4
    T = np.array(T, float); return np.array(V, float), np.stack([(T[:, 0] + .5) / 16, .04 + .92 * T[:, 1]], 1), np.array(I)


def chorros(n, cols, semilla, dentro, largo, ancho):
    """Pinceladas cortas que salen disparadas del centro, esfumadas en las dos puntas."""
    r = random.Random(semilla); fs = []
    for i in range(n):
        g = 2 * math.pi * (i + r.random()) / n; a = r.uniform(*dentro); l = r.uniform(*largo); w = r.uniform(*ancho); u = np.array([math.cos(g), math.sin(g), 0]); v = np.array([-u[1], u[0], 0]) * w; z = np.array([0, 0, r.uniform(0, .3)])
        V = np.array([u * a, u * (a + l * .55) - v, u * (a + l * .55) + v, u * (a + l)]) + z; t = r.uniform(0, .35); fs.append((V, uv(r.choice(cols), np.array([.75, t, t, 1])), np.array([(0, 1, 2), (1, 3, 2)])))
    return unir(*fs)


def pared_pintura(ancho, alto):
    """La pintura del tramo de la guitarra, en dos partes (salen una atras de la otra): salpicaduras rotas de rosa y de amarillo, naranja y verde; entre medio se ve la sala."""
    r = np.random.default_rng(5); W, H = 1000, int(1000 * alto / ancho); x, y = np.meshgrid(np.linspace(0, 1, W), np.linspace(0, 1, H))
    def ruido(*sig):
        o = 0
        for s, k in sig: a = cv2.GaussianBlur(r.standard_normal((H, W)).astype(np.float32), (0, 0), s); o = o + k * a / a.std()
        return o
    roto = lambda: ruido((2.4, .5), (6, .55), (20, .6))          # borde de pintura tirada: puntitos, dedos y lenguas
    bola = lambda cx, cy, rx, ry: 1 - np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
    def capa(campo, col, v, z, chico=16):
        m = cv2.medianBlur((campo * 255).astype(np.uint8), 5); n, e, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4); m = np.where(st[e, 4] >= chico, m, 0).astype(np.uint8); n, e, st, _ = cv2.connectedComponentsWithStats(255 - m, connectivity=4); m = np.where((m == 0) & (st[e, 4] < chico * 1.6), 255, m).astype(np.uint8)
        return mover(de_mascara(np.pad(m, 1), alto, col, finura=1.0, v=v), (0, 0, z))
    a, b, f = bola(.22, .42, .42, .75), bola(.62, .36, .34, .6), bola(.93, .86, .4, .55)
    A = unir(capa((2.6 * a + .7 * roto() > .15) & (2.6 * bola(.1, .12, .13, .2) + .6 * roto() < .6), ROSA + MANCHA, .42, 0), capa(2.4 * bola(.27, .45, .2, .5) + .5 * roto() > .5, ROSA + MANCHA, .02, .012), capa((a + b > -.5) & (x < .56) & (ruido((2.6, .7), (9, .7)) + 1.5 * bola(.42, .6, .3, .5) - .5 * a > .95), LETRA + MANCHA, .35, .024), capa(1.8 * bola(.42, .52, .12, .24) + .6 * roto() > .75, BLANCO + MANCHA, .1, .036))
    B = unir(capa(2.5 * b + .75 * roto() > .2, AMARILLO + MANCHA, 1, .02), capa(2.6 * f + .3 * roto() > .2, ROJO + MANCHA, .6, .032), capa(2.2 * bola(.97, .06, .16, .28) + .6 * roto() > .4, VERDE + MANCHA, .85, .044), capa(2 * bola(.6, .34, .16, .3) + .6 * roto() > .6, AMARILLO + MANCHA, .6, .056), capa((b > -.6) & (x > .4) & (ruido((4, .6), (9, .7)) - .9 * b > 1.15), LETRA + MANCHA, .7, .068))
    return A, B


def figura(cual):
    S = 256; im = Image.new('L', (S, S)); d = ImageDraw.Draw(im); c = S / 2; estrella = lambda R, r0, g0=-90: [(c + (R if i % 2 == 0 else r0) * math.cos(math.radians(g0 + i * 36)), c + 6 + (R if i % 2 == 0 else r0) * math.sin(math.radians(g0 + i * 36))) for i in range(10)]
    if cual == 'nota': d.ellipse((46, 168, 126, 232), 255); d.rectangle((108, 28, 126, 204), 255); d.polygon([(108, 24), (126, 24), (206, 84), (196, 138), (170, 96), (126, 78)], 255)
    elif cual == 'corcheas': d.ellipse((22, 180, 96, 238), 255); d.ellipse((150, 160, 224, 218), 255); d.rectangle((80, 40, 96, 212), 255); d.rectangle((208, 20, 224, 192), 255); d.polygon([(80, 36), (224, 14), (224, 58), (80, 80)], 255)
    elif cual == 'cara': d.ellipse((12, 12, 244, 244), 255); d.ellipse((80, 72, 108, 122), 0); d.ellipse((148, 72, 176, 122), 0); d.chord((58, 78, 198, 212), 12, 168, 0); d.chord((66, 62, 190, 184), 8, 172, 255)
    elif cual == 'estrella': d.polygon(estrella(122, 50), 255); d.polygon(estrella(84, 35), 0)
    elif cual == 'estrella_llena': d.polygon(estrella(122, 50), 255)
    elif cual == 'aro': d.ellipse((10, 10, 246, 246), 255); d.ellipse((32, 32, 224, 224), 0)
    elif cual == 'diana': d.ellipse((6, 6, 250, 250), 255); d.ellipse((28, 28, 228, 228), 0); d.ellipse((62, 62, 194, 194), 255); d.ellipse((84, 84, 172, 172), 0); d.ellipse((108, 108, 148, 148), 255)
    elif cual == 'labios': d.polygon([(8, 120), (70, 70), (108, 62), (128, 78), (148, 62), (186, 70), (248, 120), (190, 178), (128, 198), (66, 178)], 255); d.polygon([(38, 120), (104, 104), (128, 112), (152, 104), (218, 120), (152, 136), (128, 140), (104, 136)], 0)
    elif cual == 'rulo':
        p = [(c + (14 + 13.5 * g) * math.cos(g), c + (14 + 13.5 * g) * math.sin(g)) for g in np.linspace(0, 7.4, 90)]; d.line(p, 255, 20, joint='curve')
    elif cual == 'mano':          # cuernos
        d.rounded_rectangle((78, 116, 178, 232), 26, 255); d.rounded_rectangle((78, 24, 104, 150), 13, 255); d.rounded_rectangle((152, 24, 178, 150), 13, 255); d.rounded_rectangle((50, 130, 100, 158), 13, 255)
    elif cual == 'corazon': d.polygon([(128, 236), (18, 112), (22, 62), (70, 30), (112, 44), (128, 76), (144, 44), (186, 30), (234, 62), (238, 112)], 255)
    return im


def icono(cual, alto, col=AMARILLO, fondo=0.0, lado=None): return de_mascara(figura(cual), alto, col, fondo, lado, 1.4)


def radial(R0, R1, n, cols, ancho=.5, curva=.5, punta=None):
    """Cintas que salen del centro y se abren, como alas de mariposa."""
    fs = []
    for i in range(n):
        g = 2 * math.pi * (i + .5) / n; c, s = math.cos(g), math.sin(g); lado = 1 if c > 0 else -1; q = []
        for u in np.linspace(0, 1, 5): r = R0 + (R1 - R0) * u; h = g + lado * curva * u * u * (1 if s > 0 else -1); q.append((1.35 * r * math.cos(h), r * math.sin(h), .02 * i))
        f = cinta(q, ancho, cols[i % len(cols)]); k = np.repeat(np.linspace(.15, 1, len(f[0]) // 2), 2)[:, None]; m = np.repeat(f[0].reshape(-1, 2, 3).mean(1), 2, 0); fs.append((m + (f[0] - m) * k, f[1], f[2]))
        if punta is not None: fs.append(mover(icono('estrella_llena', ancho * 2.1, punta), tuple(np.add(q[-1], (0, 0, .03)))))
    return unir(*fs)


def caja(x, y, z, w, h, p, col, v=.5):
    V = np.array([(x + a * w / 2, y + b * h, z + c * p / 2) for a in (-1, 1) for b in (0, 1) for c in (-1, 1)]); I = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return V, uv(col, np.where(V[:, 1] > y + h / 2, 0, 1.0)), I


def edificios(lado, semilla):
    """Rascacielos con ventanas prendidas, de un costado del publico."""
    r = random.Random(semilla); fs = []
    for i in range(4):
        w, h = r.uniform(2.4, 3.6), r.uniform(5.5, 10); x, z = lado * (i % 2) * 3.4, -i * 3.2; fs.append(caja(x, 0, z, w, h, 2.6, EDIFICIO))
        for a in range(5):
            for b in range(int(h / .75) - 1):
                if r.random() < .62:
                    for cara in (0, 1):
                        q = caja(x + (a - 2) * w / 5.6, .5 + b * .75, z + 1.32, w / 9, .42, .01, LUZ if r.random() < .8 else CREMA) if cara == 0 else caja(x - lado * (w / 2 + .01), .5 + b * .75, z + (a - 2) * .46, .01, .42, .26, LUZ)
                        fs.append((q[0], q[1], q[2][[10, 11]] if cara == 0 else q[2][:2] if lado > 0 else q[2][2:4]))
    return unir(*fs)


def avion(largo):
    """Jumbo visto de frente (la nariz a +Z): panza naranja, techo blanco, alas, cuatro turbinas y cola."""
    n, m = 22, 20; zs = np.linspace(-1, 1, n); V, T, I = [], [], []
    for i, z in enumerate(zs):
        r = .165 * (math.sqrt(max(0, 1 - ((z - .72) / .28) ** 2)) if z > .72 else 1 if z > -.35 else 1 - .85 * ((-.35 - z) / .65) ** 1.4); up = .09 * max(0, -.35 - z) / .65
        for j in range(m + 1): a = 2 * math.pi * j / m; V.append((r * math.cos(a), r * 1.08 * math.sin(a) + up + (.035 * math.exp(-((z - .6) / .18) ** 2) * max(0, math.sin(a))), z)); T.append(((BLANCO if math.sin(a) > -.12 else ROJO) + .5, .3 + .5 * (math.sin(a) < 0)))
    for i in range(n - 1):
        for j in range(m): k = i * (m + 1) + j; I += [(k, k + 1, k + m + 1), (k + 1, k + m + 2, k + m + 1)]
    V = np.array(V); T = np.array(T); T = np.stack([T[:, 0] / 16, T[:, 1]], 1); I = np.array(I); tri = np.floor(T[I][:, :, 0] * 16).astype(int); raro = tri.min(1) != tri.max(1)          # sin mezclar columnas de la paleta
    Vx, Tx = V[I[raro]].reshape(-1, 3), T[I[raro]].reshape(-1, 2); Tx[:, 0] = np.repeat((tri[raro].max(1) + .5) / 16, 3); cuerpo = unir((V, T, I[~raro]), (Vx, Tx, np.arange(len(Vx)).reshape(-1, 3))); fs = [cuerpo]
    def ala(p, g, col): p = np.array(p, float); q = np.r_[p + [0, g, 0], p - [0, g, 0]]; k = len(p); t = [(0, i, i + 1) for i in range(1, k - 1)]; b = [(i, (i + 1) % k, i + k) for i in range(k)] + [((i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)]; return q, uv(col, np.r_[np.zeros(k), np.ones(k)]), np.array(t + [tuple(x + k for x in y) for y in t] + b)
    for s in (-1, 1):
        fs.append(ala([(s * .12, -.06, .28), (s * .98, .03, -.22), (s * .98, .03, -.32), (s * .12, -.06, -.12)], .012, GRIS)); fs.append(ala([(s * .05, .1, -.8), (s * .4, .13, -.98), (s * .4, .13, -1.04), (s * .05, .1, -.96)], .008, GRIS))
        for x, z in ((.38, .2), (.66, .02)):
            c = [(s * x + .062 * math.cos(a), -.11 + .062 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)[:-1]]; q = np.r_[np.c_[c, np.full(12, z)], np.c_[c, np.full(12, z - .17)], [(s * x, -.11, z - .03)]]; a = np.arange(12); b = (a + 1) % 12
            fs.append((q, uv(CREMA, np.r_[np.zeros(12), np.ones(12), [1]]), np.r_[np.c_[a, b, a + 12], np.c_[b, b + 12, a + 12]])); d = np.r_[q[:12] * [1, 1, 1], q[24:]]; fs.append((d, uv(NEGRO, np.zeros(13)), np.c_[a, b, np.full(12, 12)]))
    p = np.array([(0, .16, -.72), (0, .5, -.98), (0, .5, -1.06), (0, .14, -1.0)]); fs.append((np.r_[p + [.008, 0, 0], p - [.008, 0, 0]], uv(ROJO, np.zeros(8)), np.array([(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)])))
    v = np.array([(-.1, .11, .93), (.1, .11, .93), (.08, .16, .86), (-.08, .16, .86)]); fs.append((v, uv(NEGRO, np.zeros(4)), np.array([(0, 1, 2), (0, 2, 3)])))
    return mover(unir(*fs), esc=largo / 2)


def publico(ancho, n, semilla, alto=1.75, filas=2, col=NEGRO):
    """Filas de gente en negro, con los brazos arriba."""
    r = random.Random(semilla); fs = []; moldes = []
    for k in range(6):
        im = Image.new('L', (200, 400)); d = ImageDraw.Draw(im); d.ellipse((74, 110, 126, 172), 255); d.rounded_rectangle((58, 176, 142, 400), 26, 255); d.rectangle((88, 160, 112, 190), 255)
        for s in (-1, 1):
            x = 100 + s * 34
            if (k >> (s > 0)) & 1 or k in (1, 4): c = (100 + s * r.randint(50, 70), r.randint(110, 140)); h = (100 + s * r.randint(26, 60), r.randint(14, 54))
            else: c = (100 + s * 62, 250); h = (100 + s * r.randint(40, 66), 320)
            d.line([(x, 196), c, h], 255, 24, joint='curve'); d.ellipse((h[0] - 15, h[1] - 18, h[0] + 15, h[1] + 14), 255)
        moldes.append(de_mascara(im, alto * 1.28, col, finura=2.2, base=True))
    for f in range(filas):
        for i in range(n): fs.append(mover(moldes[r.randrange(6)], ((i + .5 + r.uniform(-.3, .3)) / n * ancho - ancho / 2, r.uniform(-.12, .12), -f * .7), esc=(r.choice((-1, 1)) * r.uniform(.95, 1.15), r.uniform(.9, 1.08), 1)))
    return unir(*fs)


def gente(filas, z0, z1, base, semilla, ocho=False, ancho=.98, alto=2.5):
    """Carteles con la textura del publico del juego: 4 personas en fila, u 8 en dos filas."""
    r = random.Random(semilla); fs = []
    for k in range(filas):
        z = z0 + (z1 - z0) * k / (filas - 1); n = 50
        for i in range(n):
            x = (i - (n - 1) / 2 + .5 * (k % 2) + r.uniform(-.25, .25)) * .55; y = base + r.uniform(-.16, .12); w = ancho * r.uniform(.93, 1.08) / 2; q = r.randrange(8 if ocho else 4); u0, u1 = q % 4 * .25 + .008, q % 4 * .25 + .242; v0, v1 = (q // 4 * .5 + .008, q // 4 * .5 + .492) if ocho else (.01, .985)
            if r.random() < .5: u0, u1 = u1, u0
            fs.append((np.array([(x - w, y, z), (x + w, y, z), (x + w, y + alto, z), (x - w, y + alto, z)]), np.array([(u0, v1), (u1, v1), (u1, v0), (u0, v0)]), np.array([(0, 1, 2), (0, 2, 3)])))
    return unir(*fs)


def nube(f, n, caja_, semilla, esc=(.5, 1.1), giro=25):
    """Varias copias de una forma, repartidas en una caja (ancho, alto, fondo)."""
    r = random.Random(semilla); return unir(*[mover(f, [r.uniform(-.5, .5) * c for c in caja_], (0, r.uniform(-giro, giro), r.uniform(-giro, giro)), r.uniform(*esc)) for _ in range(n)])
