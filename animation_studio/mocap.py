"""Mocaps del usuario (.bvh, lo que exportan las herramientas de captura por video o con traje) pasados al esqueleto de WoR.

Cada uno queda como .ska en la carpeta 'mocaps' al lado del Studio, con su clave; el export lo mete adentro de la cancion como a las de World Tour.
Se copian el giro de cadera, columna, cabeza, brazos y piernas; los dedos quedan en reposo."""
import json, pathlib, re, sys

import numpy as np

import core, judy
from qblib import key

CARPETA = (pathlib.Path(sys.executable).parent if getattr(sys, 'frozen', False) else pathlib.Path(__file__).resolve().parent.parent) / 'mocaps'


def lista():
    """{clave: (nombre, segundos)}"""
    try: return {int(k, 16): tuple(v) for k, v in json.loads((CARPETA / 'mocaps.json').read_text(encoding='utf8')).items()}
    except (OSError, ValueError): return {}


def leer(k):
    """.ska de un mocap importado, o None."""
    p = CARPETA / ('%08x.ska' % (k & 0xffffffff))
    return p.read_bytes() if p.is_file() else None


def _bvh(texto):
    """(articulaciones [(nombre, padre, desplazamiento, canales)], cuadros (n, canales), segundos por cuadro)"""
    t = texto.split(); i = 0; J = []; pila = []; ult = None
    if not t or t[0].upper() != 'HIERARCHY': raise ValueError('No es un archivo BVH.')
    while t[i].upper() != 'MOTION':
        w = t[i].upper()
        if w in ('ROOT', 'JOINT'): J.append([t[i + 1], pila[-1] if pila else -1, np.zeros(3), []]); ult = len(J) - 1; i += 2
        elif w == 'END': J.append(['fin_de_' + J[pila[-1]][0], pila[-1], np.zeros(3), []]); ult = len(J) - 1; i += 2
        elif w == '{': pila.append(ult); i += 1
        elif w == '}': pila.pop(); i += 1
        elif w == 'OFFSET': J[pila[-1]][2] = np.array([float(x) for x in t[i + 1:i + 4]]); i += 4
        elif w == 'CHANNELS': n = int(t[i + 1]); J[pila[-1]][3] = [c.lower() for c in t[i + 2:i + 2 + n]]; i += 2 + n
        else: i += 1
    n = int(t[i + 2]); paso = float(t[i + 5]); nc = sum(len(j[3]) for j in J)
    datos = np.array(t[i + 6:i + 6 + n * nc], float)
    if n < 2 or not nc or datos.size != n * nc: raise ValueError('El BVH no tiene movimiento o está cortado.')
    return J, datos.reshape(n, nc), paso


def _giro(eje, a):
    c, s = np.cos(a), np.sin(a); i, j = {'x': (1, 2), 'y': (2, 0), 'z': (0, 1)}[eje]
    M = np.eye(3); M[i, i] = M[j, j] = c; M[j, i] = s; M[i, j] = -s; return M


def _mundo(J, fila):
    """Giros y posiciones en el mundo del BVH; fila None = reposo."""
    R, P = [], []; c = 0
    for nombre, padre, off, canales in J:
        L = np.eye(3); t = off.copy()
        for ch in canales:
            v = 0 if fila is None else fila[c]; c += 1
            if ch.endswith('rotation'): L = L @ _giro(ch[0], np.radians(v))
            elif fila is not None: t['xyz'.index(ch[0])] = v
        if padre < 0: R.append(L); P.append(t)
        else: R.append(R[padre] @ L); P.append(P[padre] + R[padre] @ t)
    return R, np.array(P)


def _lado(n):
    n = n.lower().split(':')[-1]
    for lado, largo, corto in (('L', 'left', 'l'), ('R', 'right', 'r')):
        if largo in n or re.match(corto + r'[_\.\- ]', n) or re.search(r'[_\.\- ]' + corto + '$', n) or re.match(corto.upper() + r'[A-Z]', n): return lado
    return ''


def _buscar(J):
    """{hueso de WoR: articulacion del BVH}. Se buscan cadera, cabeza, manos y pies por el nombre; el resto sale subiendo por los padres."""
    limpio = [re.sub(r'[^a-z]', '', j[0].lower().split(':')[-1]) for j in J]
    def uno(patron, lado=None, sin=()):
        for i, n in enumerate(limpio):
            if re.search(patron, n) and not n.startswith('findel') and not n.startswith('finde') and not any(x in n for x in sin) and (lado is None or _lado(J[i][0]) == lado): return i
        return None
    cadera = uno(r'hips?$|pelvis'); cadera = 0 if cadera is None else cadera; cabeza = uno(r'^head')
    out = {1: cadera}
    if cabeza is None: raise ValueError('No encuentro la cabeza en ese BVH (ninguna articulación se llama head).')
    cadena = []; p = J[cabeza][1]
    while p >= 0 and p != cadera: cadena.append(p); p = J[p][1]
    cadena.reverse()          # de la cadera hacia arriba: columna y cuello
    out[6] = cabeza
    if cadena:
        out[5] = cadena[-1]; col = cadena[:-1] or cadena
        for k, b in enumerate((2, 3, 4)): out[b] = col[min(len(col) - 1, k * len(col) // 3)]
    for lado, (mano, ante, brazo, clav, pie, rod, muslo, punta) in (('L', (10, 9, 8, 7, 17, 16, 15, 25)), ('R', (14, 13, 12, 11, 20, 19, 18, 26))):
        h = uno(r'hand|wrist', lado, ('thumb', 'index', 'middle', 'ring', 'pinky', 'finger')); f = uno(r'foot|ankle', lado)
        if h is None or f is None: raise ValueError('No encuentro la mano o el pie %s en ese BVH.' % ('izquierdo' if lado == 'L' else 'derecho'))
        out[mano] = h; out[ante] = J[h][1]; out[brazo] = J[out[ante]][1]; c = J[out[brazo]][1]
        if c not in cadena and c != cadera: out[clav] = c
        out[pie] = f; out[rod] = J[f][1]; out[muslo] = J[out[rod]][1]
        hijo = next((i for i, j in enumerate(J) if j[1] == f), None)
        if hijo is not None: out[punta] = hijo
    return out


def _entre(a, b):
    """Giro minimo que lleva la direccion a a la b."""
    a = a / (np.linalg.norm(a) or 1); b = b / (np.linalg.norm(b) or 1); v = np.cross(a, b); c = float(a @ b)
    if c < -0.9999: return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); return np.eye(3) + K + K @ K / (1 + c)


# hueso de WoR -> el que marca hacia donde apunta: en esos se iguala la postura de reposo (los BVH vienen en T, WoR con los brazos bajos)
PUNTA = {8: 9, 9: 10, 10: 9, 12: 13, 13: 14, 14: 13, 15: 16, 16: 17, 18: 19, 19: 20}


def convertir(texto):
    """(core.Clip de WoR, segundos)"""
    J, datos, paso = _bvh(texto); m = _buscar(J); sk = core.Skeleton(); G0 = judy.rest_globales(sk); _, P0 = _mundo(J, None)
    arriba = P0[m[6]] - P0[m[1]]; arriba /= np.linalg.norm(arriba); izq = P0[m[15]] - P0[m[18]]; izq -= arriba * (izq @ arriba); izq /= np.linalg.norm(izq)
    M = np.stack([-np.cross(izq, arriba), -izq, arriba])          # del BVH a WoR: mira a -X, izquierda -Y, arriba +Z
    A = {}
    for b, h in PUNTA.items():
        if b in (10, 14): A[b] = A[b - 1]; continue
        A[b] = _entre(G0[h][:3, 3] - G0[b][:3, 3], M @ (P0[m[h]] - P0[m[b]]))
    dur = (len(datos) - 1) * paso; n = max(2, int(round(dur * core.FPS)) + 1)
    cuadros = [_mundo(J, datos[min(len(datos) - 1, int(round(f / core.FPS / paso)))]) for f in range(n)]
    R1, _ = cuadros[0]; frente = M @ R1[m[1]] @ M.T @ np.array([-1.0, 0, 0]); rumbo = np.arctan2(-frente[1], -frente[0]); H = _giro('z', -rumbo)          # arranca mirando al publico
    pies = min((M @ P[m[b]])[2] for _, P in cuadros for b in (17, 20))
    pierna = abs((P0[m[1]] - P0[m[17]]) @ arriba); escala = (G0[1][2, 3] - G0[17][2, 3]) / pierna
    origen = H @ (M @ cuadros[0][1][m[1]])
    c = core.Clip(sk.n); c.frames = n; pies_wor = {93: (17, G0[93]), 94: (20, G0[94])}
    for f, (R, P) in enumerate(cuadros):
        nuevos = {}
        def glob(b):
            if b in nuevos: return nuevos[b]
            p = sk.parent[b]; return glob(p) @ judy.local(sk, b) if p >= 0 else judy.local(sk, b)
        for b in sorted(m):
            D = H @ M @ R[m[b]] @ M.T
            Gb = np.eye(4); Gb[:3, :3] = D @ A.get(b, np.eye(3)) @ G0[b][:3, :3]; Pg = glob(sk.parent[b])
            if b == 1:
                p = (H @ (M @ P[m[1]]) - origen) * escala
                Gb[:3, 3] = (G0[1][0, 3] + p[0], G0[1][1, 3] + p[1], G0[17][2, 3] + ((M @ P[m[1]])[2] - pies) * escala)
            else: Gb[:3, 3] = (Pg @ judy.local(sk, b))[:3, 3]
            nuevos[b] = Gb; L = np.linalg.inv(Pg) @ Gb
            c.set_rot(b, f, core.mat_to_quat(L[:3, :3]))
            if b == 1: c.trans.setdefault(1, {})[f] = L[:3, 3] - sk.rest_t[1]
        for b, (tobillo, rep) in pies_wor.items():          # blancos de los pies para el juego
            L = np.linalg.inv(judy.local(sk, 0)) @ nuevos[tobillo] @ np.linalg.inv(G0[tobillo]) @ rep
            c.set_rot(b, f, core.mat_to_quat(L[:3, :3])); c.trans.setdefault(b, {})[f] = L[:3, 3] - sk.rest_t[b]
    return c, dur


def importar(ruta):
    """Convierte el archivo y lo guarda. (clave, nombre, segundos)"""
    import escenas_video
    ruta = pathlib.Path(ruta); c, dur = convertir(ruta.read_text(encoding='utf8', errors='replace'))
    nombre = ruta.stem; k = key('studio_mocap_' + nombre.lower()) & 0xffffffff
    ska = escenas_video._manos_propias(c.to_ska(core.Skeleton()))          # los objetivos de las manos, en las manos
    CARPETA.mkdir(exist_ok=True); (CARPETA / ('%08x.ska' % k)).write_bytes(ska)
    d = {'%08x' % x: v for x, v in lista().items()}; d['%08x' % k] = [nombre, round(dur, 2)]
    (CARPETA / 'mocaps.json').write_text(json.dumps(d, ensure_ascii=False), encoding='utf8')
    return k, nombre, dur
