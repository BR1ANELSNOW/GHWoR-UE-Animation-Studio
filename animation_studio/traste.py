"""La mano del traste como la mueve WoR: cada anim_note elige una de las 14 poses diferencia gh_rocker_male_fret_[bass_]NN_d, que corre el
punto de la mano (113) por el mastil. Se funde en 0,2 s (d70e8d50). Sin notas el juego la deja en la 8 (guitarra) o la 7 (bajo).
Los dedos y el giro de la muneca (114): el motor elige una de 90 poses segun el acorde, con nombres que no estan en los scripts; aca va
siempre la mas central de las 90, asi que la mano agarra el mastil pero NO muestra el acorde exacto.
Las poses se leen de perm_anims de la copia del juego; no se empaquetan.
"""
import bisect
import pathlib
import struct

import numpy as np

import anims_juego
import core
from qblib import key

FUNDIDO = 200.0
MANO = 0x866f4fa0               # pose absoluta de dedos izquierdos + 114
HUESOS_MANO = (33, 34, 35, 39, 40, 41, 45, 46, 47, 51, 52, 53, 57, 58, 59, 114)
PRIMERA = {'g': (127, 'gh_rocker_male_fret_%02d_d', 8), 'b': (103, 'gh_rocker_male_fret_bass_%02d_d', 7)}


class Traste:
    def __init__(self, root=None):
        import chnk
        import juego
        d = juego.datos(root) / 'compressed' / 'PAK'
        raw = (d / 'perm_anims.pak.xen').read_bytes()
        raw = chnk.unpack(raw) if raw[:4] == b'CHNK' else raw
        p = d / 'perm_anims.pab.xen'; pab = p.read_bytes() if p.is_file() else None
        if pab and pab[:4] == b'CHNK': pab = chnk.unpack(pab)
        indice = anims_juego._indice(raw); fila = {k: i * 32 for i, k in enumerate(indice)}
        self.poses = {}
        def archivo(k):
            e = indice[k]
            if pab is None: b = raw[fila[k] + e[1]:][:e[2]]
            elif e[1] + e[2] <= len(pab): b = pab[e[1]:e[1] + e[2]]
            else: b = pab[e[1] + fila[k] - len(raw):][:e[2]]
            return chnk.unpack(b) if b[:4] == b'CHNK' else b
        c = core.Clip.from_ska(archivo(MANO))
        self.mano = [(i, np.array(c.sample_rot(i, 0, np.array([0, 0, 0, 1.0]))), np.array(c.sample_trans(i, 0, np.zeros(3)))) for i in HUESOS_MANO if c.rot.get(i)]
        for letra, (_, nombre, _) in PRIMERA.items():
            for n in range(1, 15):
                b = archivo(key(nombre % n))
                po, = struct.unpack_from('>I', b, 0x18); qp, tp = struct.unpack_from('>2I', b, 0x78)
                m = struct.unpack_from('>4I', b, po + 4)
                hs = np.array([i for i in range(128) if m[i // 32] >> (i % 32) & 1])
                Q = np.zeros((128, 4)); Q[:, 3] = 1.0; T = np.zeros((128, 3))
                Q[hs] = np.frombuffer(b, '>f4', 512, qp).reshape(128, 4)[hs]
                T[hs] = np.frombuffer(b, '>f4', 512, tp).reshape(128, 4)[hs, :3]
                Q[Q[:, 3] < 0] *= -1
                self.poses[letra, n] = hs, Q[hs], T[hs]
        self.firma = None

    def poner_notas(self, notas):
        firma = (id(notas), len(notas))
        if firma == self.firma: return
        self.firma = firma; self.cambios = {}
        for letra, (n0, _, _) in PRIMERA.items():
            c = sorted((t, max(1, min(14, n0 - ((v >> 16) & 0xff)))) for t, v in notas if n0 - 18 <= ((v >> 16) & 0xff) <= n0)
            self.cambios[letra] = [x[0] for x in c], [x[1] for x in c]

    def en(self, letra, ms):
        """(huesos, giros, traslaciones) de la diferencia en ese instante y la pose de la mano."""
        ts, ps = self.cambios[letra]; ini = PRIMERA[letra][2]
        i = bisect.bisect_right(ts, ms) - 1
        hs, q, t = self.poses[letra, ps[i] if i >= 0 else ini]
        if i >= 0 and ms - ts[i] < FUNDIDO:
            _, q0, t0 = self.poses[letra, ps[i - 1] if i else ini]
            f = (ms - ts[i]) / FUNDIDO
            q = q0 * (1 - f) + q * f; q /= np.linalg.norm(q, axis=1, keepdims=True); t = t0 * (1 - f) + t * f
        return hs, q, t, self.mano
