"""Lo que el Studio mide en las canciones de Warriors of Rock de la copia del usuario (lo arma datos_juego la primera vez y queda en su cache):

- loops: los pares de animaciones de banda (band_playloop) que usa cada musico, con cuantas veces aparecen.
- poses: poses de boca de las caras nativas, con la abertura entre los labios y el ancho medidos en el modelo de Judy.
- camaras: las animaciones de camara de la biblioteca, sin repetidas.
Nada de esto viaja en el Studio."""
import collections
import numpy as np
from qblib import key

SKA = key('.ska')


def _canciones():
    import datos_juego as DJ, rb3_pak
    d = DJ.carpeta(DJ.WOR)
    if d is None: return
    for p in sorted(DJ._songs(d.parent).glob('*_song.pak.xen')):
        try: yield p, rb3_pak.filas(DJ._leer_pak(p))
        except Exception: continue


def loops(avance):
    """{rol: [(loop A, loop B, veces)]} de guitarra, bajo y voz, en el orden en que aparecen."""
    import qbfile, rb3_pak as R
    hay = {rol: collections.OrderedDict() for rol in R.ROL.values()}; PAR, KROL, A, B = 0x7031f10c, 0xa1dc81f9, 0xaa721f56, 0xb58b7593
    for p, filas in _canciones():
        for e, x in filas:
            if e[0] != R.QB: continue
            try: _, secs = qbfile.read(x)
            except Exception: continue
            for s in secs:
                v = s[3]
                if not (isinstance(v, tuple) and v[0] == 'array' and v[2] and isinstance(v[2][0], tuple)): continue
                for ev in v[2]:
                    if not isinstance(ev, tuple) or ev[0] != 'struct': continue
                    c = {i: w for _, i, w in ev[2]}
                    if c.get(R.KIND) != key('band_playloop') or not isinstance(c.get(PAR), tuple): continue
                    q = {i: w for _, i, w in c[PAR][2]}; rol = q.get(KROL)
                    if rol in hay and q.get(A) is not None and q.get(B) is not None: hay[rol][q[A], q[B]] = hay[rol].get((q[A], q[B]), 0) + 1
    out = {rol: [(a, b, n) for (a, b), n in d.items()] for rol, d in hay.items()}
    avance('Loops de banda: %s' % ', '.join(str(len(l)) for l in out.values()))
    return out


BOCA = [63, 68, 69, 70, 71, 77, 78, 83, 84, 85, 86, 87, 88, 89, 90, 92]
CARA = list(range(63, 93))


def _medidor():
    import core, judy, personajes as P
    sk = core.Skeleton(); ch = P.cargar('Judy_1', sk); mq = ch['mq']; skc = ch['sk']; bind = ch['bind']; V0, _ = mq.deformar(bind)
    c68, c69, c70, c71 = (bind[b][:3, 3] for b in (68, 69, 70, 71)); centro = (c70 + c71) / 2; arriba = c71 - c70; arriba = arriba / np.linalg.norm(arriba)
    lado = c68 - c69; ancho = np.linalg.norm(lado); lado = lado / ancho; d = V0 - centro; h = d @ arriba; l = d @ lado
    cerca = (np.abs(l) < ancho * 0.25) & (np.abs(h) < 0.007); prof = d @ np.cross(lado, arriba)
    cerca &= prof > np.percentile(prof[cerca], 50)          # solo el borde de los labios, no el interior ni el menton
    sup = np.where(cerca & (h > 0.0005))[0]; inf = np.where(cerca & (h < -0.0005))[0]
    a = np.where(np.linalg.norm(V0 - c68, axis=1) < 0.006)[0]; b = np.where(np.linalg.norm(V0 - c69, axis=1) < 0.006)[0]

    import copy
    usa = np.unique(np.concatenate([sup, inf, a, b])); de = {v: i for i, v in enumerate(usa)}; sup, inf, a, b = (np.array([de[v] for v in x], int) for x in (sup, inf, a, b))
    mq = copy.copy(mq); mq.p, mq.n, mq.w, mq.bi = mq.p[usa], mq.n[usa], mq.w[usa], mq.bi[usa]          # solo los labios: el resto de la cara no se mide

    def medir(rot):
        G = bind.copy()
        for x in CARA:
            if x in rot: G[x] = G[skc.parent[x]] @ judy.local(skc, x, rot[x], skc.rest_t[x])
        V, _ = mq.deformar(G)
        return float((V[sup] @ arriba).mean() - (V[inf] @ arriba).mean()), float(np.linalg.norm(V[a].mean(0) - V[b].mean(0))) if len(a) and len(b) else 0.0
    return medir


def poses(avance):
    """dict(apertura, ancho, rot, gestos): una pose cada 6 cuadros de las caras de las canciones de WoR, hasta 12000."""
    import core, rb3_pak as R, ska_wt2wor as S
    import gestos_cara as GC
    medir = _medidor(); A, W, rot, gestos = [], [], [], []
    for p, filas in _canciones():
        for e, x in filas:
            if e[0] != SKA: continue
            try:
                q = set(S.parse(x).quats)
                if len(q) < 20 or not q <= set(CARA): continue
                c = core.Clip.from_ska(x)
            except Exception: continue
            n0 = len(A)
            for f in range(0, c.frames, 6):
                r = {b: c.sample_rot(b, f, np.array([0, 0, 0, 1.0])) for b in CARA if b in c.rot}
                if len(r) < 20: continue
                g, an = medir(r); A.append(g); W.append(an); rot.append({b: np.asarray(r[b], np.float32) for b in BOCA if b in r})
            if len(A) - n0 == len(range(0, c.frames, 6)) and c.frames >= 60:          # la cara entera: sus gestos, 20 por segundo, con lo que abre la boca
                f = np.arange(0, c.frames, 3)
                gestos.append((np.interp(f, np.arange(0, c.frames, 6), A[n0:]).astype(np.float32), np.array([[c.sample_rot(b, x, np.array([0, 0, 0, 1.0])) for b in GC.ALTA] for x in f], np.float16),
                               np.array([[c.sample_trans(b, x, np.zeros(3)) if b in c.trans else (0, 0, 0) for b in GC.ALTA] for x in f], np.float16)))
        if len(rot) > 12000: break
    avance('Poses de boca: %d, gestos de %d caras' % (len(rot), len(gestos)))
    return dict(apertura=np.array(A), ancho=np.array(W), rot=rot, gestos=gestos)


def camaras(avance):
    import core, camaras as CM
    l = CM.buscar_camaras(core.Library()); avance('Cámaras de animación: %d' % len(l)); return l
