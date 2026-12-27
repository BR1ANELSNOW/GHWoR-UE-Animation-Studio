"""Fisica de tela de WoR (.clt) para la vista 3D: pelo, faldas, colgantes.

Como el motor del juego (sub_825B0EE8): particulas clavadas a huesos (clavos con 3 huesos y pesos), enlaces de largo fijo, gravedad (0,-8,0);
cada vertice de tela = suma(w * particula) + X, mezclado con su posicion de piel por Y (0 = toda tela). Solo traslada, no rota.
Formato: ver memoria fisicas-gh5-bh. Se lee el .clt de la copia del juego; nada se empaqueta.
"""
import struct

import numpy as np

GRAVEDAD = np.array([0.0, -8.0, 0.0])
AMORT = 0.82            # cuanto conserva la velocidad por paso (0.96 era un pelo lento y suelto)
FORMA = 0.12            # resorte hacia la forma pegada al cuerpo, por paso
ITER = 6                # pasadas de enlaces por paso
PASO = 1 / 60.0


def _zup(v):
    """Del espacio del modelo (Y arriba) al del esqueleto del Studio (Z arriba, mira a -X): (x, y, z) -> (-z, -x, y), como judy.leer_skin."""
    v = np.asarray(v, dtype=np.float64)
    return np.stack([-v[..., 2], -v[..., 0], v[..., 1]], -1)


def _ejes(v):
    """Factores por eje (sin signo) al mismo orden de ejes."""
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 2], v[..., 0], v[..., 1]], -1)


def _telas(c):
    """Inicios de cada tela del archivo (u32 [0] = cantidad; la siguiente arranca alineada a 1024 despues de la cola, cuyo tamano esta en cola+20)."""
    n = struct.unpack_from('>I', c, 0)[0]; ini = [0]
    for _ in range(max(0, n - 1)):
        try:
            h = struct.unpack_from('>24I', c, ini[-1]); t = ini[-1] + 16 + h[19]; tam = struct.unpack_from('>I', c, t + 20)[0]
            sig = (t + tam + 1023) // 1024 * 1024
            if sig + 96 > len(c) or sig <= ini[-1]: break
            ini.append(sig)
        except struct.error: break
    return ini


class Tela:
    def __init__(self, clt, skin, J, bind=None):
        U = lambda o: struct.unpack_from('>I', skin, o)[0]; H = lambda o: struct.unpack_from('>H', skin, o)[0]
        esc = (128 + U(132) + 127) // 128 * 128; n = U(esc + 0x4c); tabla = U(esc + 0x80)
        inicio = {}; base = 0; por_mat = {}
        for i in range(n):
            o = esc + tabla + i * 144; nv = H(o + 0x7c)
            if not nv: continue
            inicio[i] = base; por_mat.setdefault(U(o + 0x50), []).append(i); base += nv
        self.P0 = []; self.pins = []; self.links = []; vert = []; recs = []; off_p = 0; self.vol = []; self.cols = []; off_c = 0
        for t0 in _telas(clt):
          try:
            h = struct.unpack_from('>24I', clt, t0); s = t0 + 16
            npart, opart, nclavo, oclavo, nenl, oenl = h[9], h[10], h[11], h[12], h[13], h[14]
            P = np.array([struct.unpack_from('>3f', clt, s + opart + 96 * i) for i in range(npart)])
            ncol, ocol = h[15], h[16]
            for k in range(ncol):                                     # elipsoides de colision en el espacio de su hueso (traslacion en la ultima fila)
                o = s + ocol + 224 * k; m = np.array(struct.unpack_from('>16f', clt, o)).reshape(4, 4).T
                self.cols.append((m, np.array(struct.unpack_from('>3f', clt, o + 192)), struct.unpack_from('>I', clt, o + 208)[0]))
            for i in range(npart):
                v = struct.unpack_from('>i', clt, s + opart + 96 * i + 88)[0]; self.vol.append(off_c + v if 0 <= v < ncol else -1)
            off_c += ncol
            for i in range(nclavo):
                o = s + oclavo + 48 * i; idx = struct.unpack_from('>I', clt, o + 16)[0]
                w = struct.unpack_from('>3f', clt, o + 20); b = struct.unpack_from('>3H', clt, o + 32)
                pos = struct.unpack_from('>3f', clt, o)
                if idx < npart: self.pins.append((off_p + idx, pos, w, b))
            for i in range(nenl):
                a, b, L = struct.unpack_from('>IIf', clt, s + oenl + 16 * i)
                if a < npart and b < npart: self.links.append((off_p + a, off_p + b, L))
            t = s + h[19]; nm = struct.unpack_from('>I', clt, t + 4)[0]
            for k in range(nm):
                off, cnt, mat = struct.unpack_from('>3I', clt, t + 32 + 16 * k)
                mallas = por_mat.get(mat, [])
                if not mallas: continue
                m0 = inicio[mallas[0]]
                for j in range(cnt):
                    o = t + off + 64 * j
                    X = struct.unpack_from('>3f', clt, o); Y = struct.unpack_from('>3f', clt, o + 16)
                    vi, a, b, cc = struct.unpack_from('>4H', clt, o + 32); w = struct.unpack_from('>3f', clt, o + 40)
                    if a < npart and b < npart and cc < npart:
                        vert.append(m0 + vi); recs.append(((off_p + a, off_p + b, off_p + cc), w, X, Y))
            self.P0.append(P); off_p += npart
          except struct.error: continue          # una tela que no se puede leer se saltea
        self.P0 = _zup(np.concatenate(self.P0)) if self.P0 else np.zeros((0, 3))
        self.n = len(self.P0)
        self.pin_i = np.array([p[0] for p in self.pins], int); self.pin_pos = _zup(np.array([p[1] for p in self.pins])) if self.pins else np.zeros((0, 3))
        self.pin_w = np.array([p[2] for p in self.pins]); self.pin_b = np.array([p[3] for p in self.pins], int)
        self.libres = np.ones(self.n, bool); self.libres[self.pin_i] = False
        L = np.array(self.links) if self.links else np.zeros((0, 3))
        self.la, self.lb, self.ll = L[:, 0].astype(int), L[:, 1].astype(int), L[:, 2]
        self.vert = np.array(vert, int)
        self.ri = np.array([r[0] for r in recs], int); self.rw = np.array([r[1] for r in recs])
        self.rX = _zup(np.array([r[2] for r in recs])) if recs else np.zeros((0, 3)); self.rY = np.clip(_ejes(np.array([r[3] for r in recs])), 0, 1) if recs else np.zeros((0, 3))
        # cada particula libre arranca con los huesos de su clavo mas cercano (en reposo)
        if len(self.pin_i):
            d = np.linalg.norm(self.P0[:, None] - self.P0[self.pin_i][None], axis=2); self.cerca = np.argmin(d, 1)
        else: self.cerca = np.zeros(self.n, int)
        self.vol = np.array(self.vol, int) if len(self.vol) == self.n else -np.ones(self.n, int)
        self.bind = bind; self.umbral = np.ones(self.n)
        chatos = {k for k, (m, _, _) in enumerate(self.cols) if not np.isfinite(m).all() or abs(np.linalg.det(m[:3, :3])) < 1e-9}          # volumenes aplastados (Johnny, Lars): no tienen adentro ni afuera
        for i in np.flatnonzero(np.isin(self.vol, list(chatos))): self.vol[i] = -1
        self.chatos = chatos
        if bind is not None and self.cols:                            # cada particula sale de su elipsoide hasta su distancia de reposo
            for i in np.flatnonzero(self.vol >= 0):
                m, rad, b = self.cols[self.vol[i]]
                if b >= len(bind): self.vol[i] = -1; continue
                q = np.linalg.inv(bind[b] @ m) @ np.append(self.P0[i], 1.0); self.umbral[i] = min(1.0, 0.98 * float(np.linalg.norm(q[:3] / np.maximum(rad, 1e-4))))
        self.grado = np.maximum(np.bincount(np.concatenate([self.la, self.lb]), minlength=self.n), 1).astype(float) if len(self.la) else np.ones(self.n)
        self.x = None; self.xp = None; self.ok = self.n > 0 and len(self.vert) > 0

    def _mover(self, M, P, pins_k):
        """Puntos en reposo P llevados al mundo con los 3 huesos y pesos de los clavos pins_k."""
        out = np.zeros((len(P), 3))
        for j in range(3):
            Mb = M[self.pin_b[pins_k, j]]; out += self.pin_w[pins_k, j][:, None] * (np.einsum('nij,nj->ni', Mb[:, :3, :3], P) + Mb[:, :3, 3])
        return out

    def paso(self, M, dt):
        """Avanza la simulacion. M: (128, 4, 4) matrices del mundo por hueso (paleta: A @ G @ Binv)."""
        if not self.ok: return
        clavadas = self._mover(M, self.pin_pos, np.arange(len(self.pin_i)))
        if self.x is None or not np.isfinite(self.x).all() or dt <= 0 or dt > 0.5:
            self.x = self._mover(M, self.P0, self.cerca); self.x[self.pin_i] = clavadas; self.xp = self.x.copy(); return
        pasos = int(min(8, max(1, round(dt / PASO)))); h = dt / pasos
        vols = self._volumenes(M); forma = self._mover(M, self.P0, self.cerca)
        fa, fb = self.libres[self.la].astype(float), self.libres[self.lb].astype(float); tot = np.maximum(fa + fb, 1e-9); pa = (fa / tot)[:, None]; pb = (fb / tot)[:, None]
        for _ in range(pasos):
            v = (self.x - self.xp) * AMORT; self.xp = self.x.copy()
            self.x = self.x + v + GRAVEDAD * h * h
            self.x[self.libres] += (forma[self.libres] - self.x[self.libres]) * FORMA          # vuelve a su forma: reacciona rapido y no se desarma
            self.x[self.pin_i] = clavadas
            for _ in range(ITER):
                d = self.x[self.lb] - self.x[self.la]; L = np.sqrt((d * d).sum(1)) + 1e-9
                corr = d * ((L - self.ll) / L)[:, None]
                a = corr * pa; b = corr * pb          # bincount suma por particula varias veces mas rapido que np.add.at
                acc = np.stack([np.bincount(self.la, a[:, e], self.n) - np.bincount(self.lb, b[:, e], self.n) for e in range(3)], 1) if len(self.la) else np.zeros_like(self.x)
                self.x += acc / self.grado[:, None] * 0.9          # promedio por particula: sumar todas juntas se pasaba de largo y explotaba
                self.x[self.pin_i] = clavadas
            self._chocar(vols)

    def _volumenes(self, M):
        """[(indices, W, W inversa, radios)] de los elipsoides en el mundo para este cuadro (una sola vez por cuadro)."""
        if self.bind is None or not self.cols: return []
        if not hasattr(self, '_grupos'):                               # cada particula libre contra TODOS los volumenes del personaje
            self._grupos = []; libres = np.flatnonzero(self.libres)
            for k, (m, rad, b) in enumerate(self.cols):
                if b >= len(self.bind) or k in self.chatos: continue
                q = (np.c_[self.P0[libres], np.ones(len(libres))] @ np.linalg.inv(self.bind[b] @ m).T)[:, :3] / np.maximum(rad, 1e-4)
                umbral = np.minimum(1.0, 0.98 * np.linalg.norm(q, axis=1))          # la que en reposo ya esta adentro, solo no puede entrar mas
                self._grupos.append((k, libres, umbral))
        out = []
        for k, idx, umbral in self._grupos:
            m, rad, b = self.cols[k]; W = M[b] @ self.bind[b] @ m; out.append((idx, W, np.linalg.inv(W), rad, umbral))
        return out

    def _chocar(self, vols):
        """Las particulas libres que entraron a su elipsoide (cabeza, pecho, hombros) salen hasta su distancia de reposo."""
        for idx, W, Wi, rad, umbral in vols:
            q = (self.x[idx] @ Wi[:3, :3].T + Wi[:3, 3]) / np.maximum(rad, 1e-4)
            n = np.sqrt((q * q).sum(1)) + 1e-9; dentro = n < umbral
            if not dentro.any(): continue
            q2 = q[dentro] / n[dentro][:, None] * umbral[dentro][:, None]
            self.x[idx[dentro]] = (q2 * rad) @ W[:3, :3].T + W[:3, 3]

    def vertices(self, A3, piel):
        """(indices de vertice, posicion en el mundo): tela mezclada con la posicion de piel por eje (Y)."""
        C = (self.rw[:, :, None] * self.x[self.ri]).sum(1) + self.rX @ A3.T
        return self.vert, C + (self.rY.mean(1)[:, None]) * (piel - C)
