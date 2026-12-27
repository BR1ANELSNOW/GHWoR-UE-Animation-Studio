"""Modelo de personaje de WoR/GH5 (Judy) para la vista previa: lee un .skin, calcula los pesos y deforma los vertices con el esqueleto."""
import pathlib, struct

import numpy as np

import core

AQUI = core.AQUI


def _u32(d, o): return struct.unpack_from('>I', d, o)[0]


def _normal(p):
    """Inverso de empaquetar_normal: 11 bits X, 11 bits Y, 10 bits Z con signo."""
    def sg(v, b): return v - (1 << b) if v >= (1 << (b - 1)) else v
    return (sg(p & 0x7FF, 11) / 1023.0, sg((p >> 11) & 0x7FF, 11) / 1023.0, sg((p >> 22) & 0x3FF, 10) / 511.0)


# El esqueleto de WoR esta en un marco con Y hacia arriba y el personaje mirando a +Z; para dibujar se pasa a Z arriba mirando a -X: (x, y, z) -> (-z, -x, y)
D = np.array([[0.0, 0, -1], [-1, 0, 0], [0, 1, 0]])


def mat_q(q):
    """Matriz de rotacion (convencion de columnas) de un cuaternion del esqueleto: es la transpuesta de core.quat_to_mat."""
    return core.quat_to_mat(q).T


def local(sk, b, q=None, t=None):
    """Matriz local de un hueso (la raiz lleva ademas el cambio de marco a Z arriba)."""
    m = np.eye(4); m[:3, :3] = mat_q(sk.rest_q[b] if q is None else q); m[:3, 3] = sk.rest_t[b] if t is None else t
    if sk.parent[b] < 0:
        r = np.eye(4); r[:3, :3] = D; m = r @ m
    return m


def rest_globales(sk):
    """Matrices globales (128,4,4) del esqueleto en reposo, ya en el marco de dibujo (Z arriba)."""
    g = [None] * sk.n
    def f(b):
        if g[b] is not None: return g[b]
        m = local(sk, b); p = sk.parent[b]; g[b] = m if p < 0 else f(p) @ m; return g[b]
    for b in range(sk.n): f(b)
    return np.array(g)


def leer_skin(d, sk):
    """Vertices del modelo (formato WoR): posicion, normal, UV, malla, hasta 3 huesos y sus pesos (inverso de la distancia al hueso en reposo)."""
    size = _u32(d, 132); esc = (128 + size + 127) // 128 * 128
    n = _u32(d, esc + 0x4c); tabla = _u32(d, esc + 0x80)
    R = rest_globales(sk); pos_h = R[:, :3, 3]
    P, N, UV, MID, BI, W, CARAS = [], [], [], [], [], [], []
    PESOS = []; COL = []
    base = 0
    for i in range(n):
        o = esc + tabla + i * 144
        nv = struct.unpack_from('>H', d, o + 0x7c)[0]; nf = struct.unpack_from('>H', d, o + 0x7a)[0]
        if not nv: continue
        pe = esc + _u32(d, o + 0x68); c = struct.unpack_from('>3I', d, pe + 20); q = pe + 32
        verts = []; bones = []; pesos = []
        for k, cnt in enumerate((1, 2, 3)):
            for _ in range(c[k]):
                nvg = _u32(d, q); hs = list(d[q + 4:q + 4 + cnt]); q += 16
                for _ in range(nvg):
                    x, y, z = struct.unpack_from('>3f', d, q); a, b = struct.unpack_from('>2H', d, q + 12)
                    # los dos u16 del byte 12 son los PESOS del grupo (w0, w1; el tercero es lo que falta); el uv va en un flujo aparte
                    if cnt == 1: pesos.append((1.0, 0.0, 0.0))
                    elif cnt == 2: pesos.append((a / 65535.0, 1.0 - a / 65535.0, 0.0))
                    else: pesos.append((a / 65535.0, b / 65535.0, max(0.0, 1.0 - (a + b) / 65535.0)))
                    verts.append((x, y, z, _normal(_u32(d, q + 16)), 0.0, 0.0)); bones.append(hs + [hs[0]] * (3 - cnt)); q += 32
        paso = d[o + 0x1c]; off_uv = esc + _u32(d, o + 0x18) + 32; off_c = esc + _u32(d, o + 0x30) + 32
        # UV: dos float16 al comienzo de un flujo aparte (registro de malla +0x18; paso en +0x1c: 4 o 8 bytes, en el 8 va un segundo juego)
        uvm = np.zeros((len(verts), 2), np.float32); colm = np.ones((len(verts), 3), np.float32)
        if paso >= 4:
            try:
                raw = np.frombuffer(d, dtype='>u2', count=len(verts) * (paso // 2), offset=off_uv).reshape(len(verts), paso // 2)
                c0 = 2 if paso >= 8 else 0
                if paso >= 8:                                  # color de vertice ARGB: tinte del pelo, la piel, etc.
                    cb = np.frombuffer(d, dtype=np.uint8, count=len(verts) * paso, offset=off_uv).reshape(len(verts), paso)
                    colm = cb[:, 1:4].astype(np.float32) / 255.0                     # paso 8: color de vertice (ARGB) primero y despues el UV (mallas de piel y cara)
                uvm = np.nan_to_num(raw[:, c0:c0 + 2].astype('>u2').view('>f2').astype(np.float32).reshape(-1, 2), nan=0.0, posinf=0.0, neginf=0.0)
            except Exception: pass
        for k, (x, y, z, nor, u, v) in enumerate(verts):
            P.append((x, y, z)); N.append(nor); UV.append((float(uvm[k, 0]), float(uvm[k, 1]))); MID.append(i); COL.append(colm[k])
        BI += bones; PESOS += pesos
        idx = np.frombuffer(d, dtype='>u2', count=nf, offset=off_c).astype(np.int64) + base
        CARAS.append(idx.reshape(-1, 3)); base += len(verts)
    P = np.array(P, dtype=np.float32); BI = np.array(BI, dtype=np.int32); N = np.array(N, dtype=np.float32)
    # el modelo es Y arriba; el esqueleto es Z arriba y mira hacia -X: (x, y, z) -> (-z, -x, y), una rotacion propia
    P = np.stack([-P[:, 2], -P[:, 0], P[:, 1]], 1); N = np.stack([-N[:, 2], -N[:, 0], N[:, 1]], 1)
    return dict(col=np.array(COL, dtype=np.float32).reshape(-1, 3), pos=P, nor=N, uv=np.array(UV, dtype=np.float32), mesh=np.array(MID, dtype=np.uint8), bones=BI.astype(np.uint8), caras=np.concatenate(CARAS).astype(np.int32), w=np.array(PESOS, dtype=np.float32))


class Maniqui:
    """Deformacion por huesos (skinning lineal) de los vertices de Judy. 'bind' son las matrices globales de la pose en la que esta modelada."""
    def __init__(self, datos, bind):
        self.d = datos; self.Binv = np.linalg.inv(bind)
        self.p = datos['pos'].astype(np.float64); self.n = datos['nor'].astype(np.float64); self.bi = datos['bones'].astype(np.int64)
        if 'w' in datos and len(datos['w']) == len(self.p):         # pesos guardados en el modelo
            w = datos['w'].astype(np.float64); self.w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
        else:                                                       # modelos viejos (judy_mesh.npz): pesos por distancia al hueso
            H = bind[:, :3, 3]
            dist = np.stack([np.linalg.norm(self.p - H[self.bi[:, j]], axis=1) for j in range(3)], axis=1) + 0.03
            w = 1.0 / dist ** 2
            for j in (1, 2): w[:, j] = np.where(self.bi[:, j] == self.bi[:, 0], 0.0, w[:, j])
            self.w = w / w.sum(1, keepdims=True)
        self.mesh = datos['mesh']

    def deformar(self, G):
        """G: (128,4,4) matrices globales de la pose. Devuelve (posiciones, normales) deformadas."""
        M = G @ self.Binv
        out = np.zeros_like(self.p); nrm = np.zeros_like(self.n)
        for j in range(3):
            m = M[self.bi[:, j]]; w = self.w[:, j:j + 1]
            out += w * (np.einsum('nij,nj->ni', m[:, :3, :3], self.p) + m[:, :3, 3])
            nrm += w * np.einsum('nij,nj->ni', m[:, :3, :3], self.n)
        return out, nrm
