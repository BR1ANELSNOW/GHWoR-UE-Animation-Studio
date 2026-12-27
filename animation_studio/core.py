"""Nucleo de GHWoR UE Animation Studio: esqueleto, lectura/escritura de .ska, evaluacion de poses y biblioteca."""
import math, os, pathlib, pickle, struct, sys

import numpy as np

AQUI = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import ska_wt2wor as S                              # lector/escritor de .ska (WT v0x68 comprimido y formato WoR)

FPS = 60.0
Q = 32767.0


# ---------------------------------------------------------------- esqueleto
class Skeleton:
    def __init__(self, data=None):
        if data is None: import datos_juego; data = datos_juego.esqueleto()
        no, po = struct.unpack_from('>2I', data, 16)
        keys = [struct.unpack_from('>I', data, no + 4 * i)[0] for i in range(128)]
        pk = [struct.unpack_from('>I', data, po + 4 * i)[0] for i in range(128)]
        self.keys = keys
        self.parent = [keys.index(p) if p in keys else -1 for p in pk]
        self.n = 128
        self.rest_t = np.array([struct.unpack_from('>3f', data, 0x80 + 16 * i) for i in range(128)], dtype=np.float64)    # traslacion local de reposo
        self.rest_q = np.array([struct.unpack_from('>4f', data, 0x880 + 16 * i) for i in range(128)], dtype=np.float64)   # rotacion local de reposo (x,y,z,w)
        self.names = {}
        self.children = [[] for _ in range(128)]
        for i, p in enumerate(self.parent):
            if p >= 0: self.children[p].append(i)
        self.names = load_names(keys)

    def name(self, i):
        return self.names.get(i) or 'hueso_%03d' % i


def load_names(keys):
    """Nombres de hueso conocidos (si hay un diccionario junto al programa)."""
    f = AQUI / 'data' / 'bone_names.txt'
    out = {}
    if f.is_file():
        try:
            from qblib import key
            tab = {key(l.strip()): l.strip() for l in f.read_text(encoding='utf8').splitlines() if l.strip()}
            for i, k in enumerate(keys):
                if k in tab: out[i] = tab[k]
        except Exception: pass
    return out


# ---------------------------------------------------------------- cuaterniones (x, y, z, w)
def mat_to_quat(m):
    """Matriz de rotacion en convencion de FILAS (v' = v @ m) -> cuaternion (x, y, z, w)."""
    r = np.array(m).T                                 # a convencion de columnas
    t = r[0, 0] + r[1, 1] + r[2, 2]
    if t > 0:
        s = math.sqrt(t + 1) * 2; w = s / 4; x = (r[2, 1] - r[1, 2]) / s; y = (r[0, 2] - r[2, 0]) / s; z = (r[1, 0] - r[0, 1]) / s
    elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
        s = math.sqrt(1 + r[0, 0] - r[1, 1] - r[2, 2]) * 2; w = (r[2, 1] - r[1, 2]) / s; x = s / 4; y = (r[0, 1] + r[1, 0]) / s; z = (r[0, 2] + r[2, 0]) / s
    elif r[1, 1] > r[2, 2]:
        s = math.sqrt(1 + r[1, 1] - r[0, 0] - r[2, 2]) * 2; w = (r[0, 2] - r[2, 0]) / s; x = (r[0, 1] + r[1, 0]) / s; y = s / 4; z = (r[1, 2] + r[2, 1]) / s
    else:
        s = math.sqrt(1 + r[2, 2] - r[0, 0] - r[1, 1]) * 2; w = (r[1, 0] - r[0, 1]) / s; x = (r[0, 2] + r[2, 0]) / s; y = (r[1, 2] + r[2, 1]) / s; z = s / 4
    q = np.array([x, y, z, w]); return q / np.linalg.norm(q)


def quat_to_mat(q):
    """(x, y, z, w) -> matriz 3x3 en convencion de FILAS."""
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def slerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0: b = -b; d = -d
    if d > 0.9995:
        r = a + (b - a) * t; return r / np.linalg.norm(r)
    th = math.acos(min(1, d)); s = math.sin(th)
    return (a * math.sin((1 - t) * th) + b * math.sin(t * th)) / s


def decode_q(v):
    x, y, z = (c / Q for c in v)
    w2 = 1 - x * x - y * y - z * z
    return np.array([x, y, z, math.sqrt(w2) if w2 > 0 else 0.0])


def encode_q(q):
    q = np.array(q, dtype=np.float64); q /= np.linalg.norm(q)
    if q[3] < 0: q = -q
    return tuple(int(round(max(-1, min(1, c)) * Q)) for c in q[:3])


def euler_to_quat(rx, ry, rz):
    """Grados (X, Y, Z) -> cuaternion; orden de aplicacion X, luego Y, luego Z."""
    def ax(a, i):
        h = math.radians(a) / 2; q = [0, 0, 0, math.cos(h)]; q[i] = math.sin(h); return np.array(q)
    return qmul(qmul(ax(rz, 2), ax(ry, 1)), ax(rx, 0))


def quat_to_euler(q):
    x, y, z, w = q
    sx = 2 * (w * x + y * z); cx = 1 - 2 * (x * x + y * y)
    sy = max(-1, min(1, 2 * (w * y - z * x)))
    sz = 2 * (w * z + x * y); cz = 1 - 2 * (y * y + z * z)
    return math.degrees(math.atan2(sx, cx)), math.degrees(math.asin(sy)), math.degrees(math.atan2(sz, cz))


# ---------------------------------------------------------------- animaciones
class Clip:
    """Animacion editable: claves de rotacion por hueso {hueso: {cuadro: (x,y,z,w)}} y de traslacion {hueso: {cuadro: (x,y,z)}}."""
    def __init__(self, nbones=128):
        self.rot = {}; self.trans = {}; self.frames = 60; self.nbones = nbones; self.key = 0; self.source = ''
        self.extra = None                              # datos del .ska original (claves personalizadas, mascara parcial)

    @classmethod
    def from_ska(cls, data):
        a = S.parse(data); c = cls(a.bones); c.frames = max(1, int(round(a.duration * FPS)))
        c.rot = {b: {t: decode_q(v) for t, v in ks.items()} for b, ks in a.quats.items()}
        c.trans = {b: {t: np.array(v) for t, v in ks.items()} for b, ks in a.trans.items()}
        c.extra = a
        for ks in list(c.rot.values()) + list(c.trans.values()):
            if ks and max(ks) + 1 > c.frames: c.frames = max(ks) + 1
        return c

    def sample_rot(self, bone, t, default):
        ks = self.rot.get(bone)
        if not ks: return default
        ts = sorted(ks)
        if t <= ts[0]: return ks[ts[0]]
        if t >= ts[-1]: return ks[ts[-1]]
        lo = max(x for x in ts if x <= t); hi = min(x for x in ts if x > t)
        return slerp(ks[lo], ks[hi], (t - lo) / (hi - lo))

    def sample_trans(self, bone, t, default):
        ks = self.trans.get(bone)
        if not ks: return default
        ts = sorted(ks)
        if t <= ts[0]: return ks[ts[0]]
        if t >= ts[-1]: return ks[ts[-1]]
        lo = max(x for x in ts if x <= t); hi = min(x for x in ts if x > t)
        return ks[lo] + (ks[hi] - ks[lo]) * ((t - lo) / (hi - lo))

    def pose(self, sk, t):
        """(posiciones globales (n,3), rotaciones locales (n,4)) del cuadro t."""
        pos = np.zeros((sk.n, 3)); g = [None] * sk.n; locq = np.zeros((sk.n, 4))
        for i in range(sk.n):
            q = self.sample_rot(i, t, sk.rest_q[i]); locq[i] = q
            tr = sk.rest_t[i] + self.sample_trans(i, t, np.zeros(3))      # las claves de traslacion son desplazamientos sobre el reposo
            m = np.eye(4); m[:3, :3] = quat_to_mat(q); m[:3, 3] = tr
            p = sk.parent[i]; g[i] = m if p < 0 else g[p] @ m
            pos[i] = g[i][:3, 3]
        return pos, locq

    def set_rot(self, bone, frame, q):
        self.rot.setdefault(bone, {})[int(frame)] = np.array(q, dtype=np.float64) / np.linalg.norm(q)

    def del_rot(self, bone, frame):
        if bone in self.rot: self.rot[bone].pop(int(frame), None)

    def to_ska(self, sk):
        """Escribe el clip en formato WoR (.ska, calidad completa)."""
        a = S.Ska() if self.extra is None else self.extra
        if self.extra is None:
            a.size = a.anim_off = a.null_off = a.bp_off = a.b_off = a.c_off = a.d_off = 0; a.partial_off = S.NO_OFF
            a.version = 0x68; a.flags = 0; a.unk = 0; a.floats = bytes(0x40); a.trans_changes = 0; a.ckeys = 0
            a.ckey_pos = S.NO_OFF; a.partial = None; a.ckey_raw = b''
        a.bones = sk.n; a.duration = self.frames / FPS
        a.quats = {b: {int(t): encode_q(q) for t, q in ks.items()} for b, ks in self.rot.items() if ks}
        a.trans = {b: {int(t): tuple(float(x) for x in v) for t, v in ks.items()} for b, ks in self.trans.items() if ks}
        a.quat_changes = sum(len(k) for k in a.quats.values())
        return S.write_wor(a, dedupe=False)


# ---------------------------------------------------------------- biblioteca
ORIGEN = 'E:' + chr(92) + 'JUEGOS' + chr(92) + 'GHWORMOD'


class Library:
    """Biblioteca de animaciones de todos los juegos: indice {clave: (juego, pak, modo, offset, tamano, fila)} generado por el conversor."""
    def __init__(self, root=None):
        import datos_juego
        self.idx = datos_juego.cargar('biblioteca.pkl') if root is None or str(root) == str(__import__('juego').raiz()) else None
        if self.idx is None:          # sin juegos reconocidos (o el viejo indice de desarrollo, si esta)
            f = AQUI / 'data' / 'ska_biblioteca.pkl'
            self.idx = pickle.load(open(f, 'rb')) if f.is_file() else {}
        self.root = root                      # carpeta que contiene las carpetas de cada juego (si cambio de equipo)
        self.cache = {}
        self._loops = None                    # loops: manda la version que carga WoR (anims_juego)
        self.games = {}
        for k, v in self.idx.items():
            self.games.setdefault(v[0], {}).setdefault(pathlib.Path(v[1]).name.replace('.pak.xen', ''), []).append(k)

    def path(self, ruta, nombre=None):
        import juego
        r = self.root or juego.raiz()
        if nombre and not ruta.startswith(ORIGEN) and not pathlib.PureWindowsPath(ruta).drive:          # indice armado en esta PC (datos_juego): relativo a la carpeta del juego
            import datos_juego
            d = datos_juego.juegos(r).get(nombre)
            if d is not None: return d.parent / ruta
        s = ruta[len(ORIGEN):].lstrip(chr(92)) if ruta.startswith(ORIGEN) else ruta
        if s.startswith(juego.NOMBRE): return juego.datos(r) / s[len(juego.NOMBRE) + 6:]          # ...\data\resto
        return pathlib.Path(r) / s

    def available(self):
        v = next(iter(self.idx.values()), None)
        return bool(v) and self.path(v[1], v[0]).exists()

    def _pak(self, p):
        if p not in self.cache:
            import chnk
            if len(self.cache) > 2: self.cache.pop(next(iter(self.cache)))
            b = p.read_bytes(); self.cache[p] = chnk.unpack(b) if b[:4] == b'CHNK' else b
        return self.cache[p]

    def del_juego(self, key):
        if self._loops is None:
            try:
                import anims_juego
                a = anims_juego.abrir(self.root)
                self._loops = (a, anims_juego.claves_de_loops() if a else ())
            except Exception: self._loops = (None, ())
        a, claves = self._loops
        try: return a.leer(key) if key in claves else a.importada(key) if a else None
        except Exception: return None

    VERSION_WT = 8                                                # subir si cambia ik_wt (invalida el cache de disco)

    CANCION = {}                                                  # animaciones que trae la cancion oficial abierta (oficiales.poner)

    def es_importada(self, key):
        """Loop de otro Guitar Hero que el launcher ya paso a WoR al importar sus canciones."""
        self.del_juego(key); a = self._loops[0]
        return bool(a) and any(key in x.filas for x in a.importadas)

    def es_de_wor(self, key):
        """La animacion es propia de Warriors of Rock (la trae el juego): sus objetivos de manos ya estan bien."""
        import mocap, animaciones_estudio
        if key in self.CANCION or key in mocap.lista() or key in animaciones_estudio.lista(): return True
        if self.del_juego(key) is not None: return True
        if key not in self.idx:
            try:
                import escenas_video
                if escenas_video.leer_ska(key): return False
            except Exception: pass
        return 'warriors of rock' in str(self.idx.get(key, ('Guitar Hero - Warriors of Rock',))[0]).lower()

    def como_en_wor(self, key, d):
        """Se ve como la exporta el Studio a WoR (ik_wt.a_wor: World Tour convertida y arreglada; Band Hero / GH5 con los objetivos de las
        manos en otro sistema, arreglados); cacheada en disco porque tarda."""
        if not d or key in self.CANCION or self.es_importada(key): return d
        car = pathlib.Path(os.environ.get('LOCALAPPDATA', str(pathlib.Path.home()))) / 'GHWoR UE Animation Studio' / 'cache_wt'
        de_wor = self.es_de_wor(key)
        p = car / ('%08x_v%d.ska' % (key & 0xffffffff, self.VERSION_WT))
        try:
            if p.is_file(): return p.read_bytes() or d                  # vacio = queda igual que la original
        except Exception: pass
        try:
            import ik_wt
            x = ik_wt.a_wor(d, de_wor, k=key)
        except Exception: return d
        try: car.mkdir(parents=True, exist_ok=True); p.write_bytes(b'' if x == d else x)
        except Exception: pass
        return x

    def read(self, key):
        if key in self.CANCION: return self.CANCION[key]
        d = self.del_juego(key)
        if d: return d
        if key not in self.idx:
            import mocap, animaciones_estudio
            d = mocap.leer(key) or animaciones_estudio.leer(key)          # los que importo el usuario, y las nuestras
            if d: return d
        if key not in self.idx:                                   # animaciones de Rock Band 3 (mod generado desde la copia del usuario)
            try:
                import rb3_anim
                d = rb3_anim.leer_clave(key)
                if d: return d
            except Exception: pass
            try:                                                  # las de las escenas de video (demo de Band Hero 2 del usuario)
                import escenas_video
                d = escenas_video.leer_ska(key)
                if d: return d
            except Exception: pass
        import chnk
        r = self.idx.get(key)
        if not r: return None
        j, ruta, modo, off, tam, o = r
        p = self.path(ruta, j)
        if modo == 'pab':
            pab = p.with_name(p.name.replace('.pak.', '.pab.'))
            with open(pab, 'rb') as f:
                f.seek(off); d = f.read(tam)
        else:
            b = self._pak(p); d = b[o + off:o + off + tam]
        return chnk.unpack(d) if d[:4] == b'CHNK' else d

    def clip(self, key):
        d = self.como_en_wor(key, self.read(key))
        c = Clip.from_ska(d); c.key = key; c.source = self.idx.get(key, ('Guitar Hero - Warriors of Rock',))[0]
        return c
