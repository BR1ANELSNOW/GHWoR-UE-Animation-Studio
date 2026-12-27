"""Gestos para cantar: el cuerpo es el de una actuacion del propio juego (se lee de la copia de cada uno al usarlo; aca solo estan la clave y el segundo) y el
brazo libre, el izquierdo, hace el gesto. La derecha sigue con el microfono, como en el original. Sin ruido: cada gesto va, llega y se queda."""
import numpy as np
import core, judy
SK = core.Skeleton(); BPM = 95.; FPS = 60; PULSOS = 8
V = lambda *a: np.array(a, float)
uno = lambda v: np.asarray(v, float) / (np.linalg.norm(v) + 1e-12)
G0 = []
for _b in range(SK.n): _l = judy.local(SK, _b); G0.append(_l if SK.parent[_b] < 0 else G0[SK.parent[_b]] @ _l)
G0 = np.stack(G0); P0 = G0[:, :3, 3]

# de donde sale el cuerpo de cada gesto: (animacion del juego, segundo, velocidad)
CUERPO = {'senalar': (0x6d2e7a0b, 34.0, .92), 'no': (0xf6872ffe, 33.8, .92), 'corazon': (0x53c77274, 9.2, 1.08), 'infierno': (0x48e2f1fc, 12.6, .92), 'basta': (0x8e442353, 16.6, 1.),
          'pagar': (0xc7965e78, 33.4, .92), 'vamos': (0xa54b43a7, 39.6, .92)}

# dedos: grados de las falanges de indice, medio, anular y menique, y del pulgar
MANO = {'abierta': ([(2, 5, 3), (4, 7, 4), (7, 9, 5), (10, 12, 7)], (-4, 2, 2)), 'puno': ([(72, 88, 55)] * 4, (38, 36, 30)), 'dedo': ([(0, 4, 2), (70, 86, 54), (74, 88, 56), (74, 90, 56)], (34, 34, 28)),
        'palma': ([(5, 8, 5)] * 4, (6, 6, 6)), 'floja': ([(14, 20, 12), (18, 24, 14), (22, 28, 16), (26, 30, 18)], (8, 12, 10))}
F = lambda m: np.concatenate([np.ravel(MANO[m][0]), MANO[m][1]]).astype(float)
# posturas del brazo: mano respecto del hombro (adelante, afuera, arriba), adonde apuntan los dedos, adonde el pulgar, forma
PO = {'apunta': ((.50, .02, .03), (1, -.05, .05), (0, -.7, .7), 'dedo'), 'carga': ((.31, .12, .02), (1, -.10, .30), (0, -.6, .8), 'dedo'),
      'dedo': ((.36, .23, .12), (.12, 0, 1), (.1, -1, 0), 'dedo'), 'dedo_a': ((.36, .30, .10), (.10, .42, 1), (.1, -1, .4), 'dedo'), 'dedo_b': ((.36, .16, .10), (.10, -.42, 1), (.1, -1, -.4), 'dedo'),
      'pecho': ((.215, -.09, -.19), (.10, -1, .22), (.0, .2, 1), 'palma'), 'pecho_b': ((.195, -.09, -.20), (.10, -1, .18), (.0, .2, 1), 'palma'), 'ofrece': ((.40, .24, -.20), (.9, .45, .12), (.1, .9, .35), 'abierta'),
      'abajo': ((.26, .13, -.47), (.42, 0, -1), (.8, -.4, .3), 'dedo'), 'abajo_c': ((.27, .16, -.36), (.62, .05, -.8), (.7, -.4, .5), 'dedo'), 'llama': ((.33, .15, -.36), (.8, .1, .55), (.0, .9, .3), 'abierta'), 'llama_b': ((.30, .25, .20), (.25, .12, 1), (-.1, 1, .1), 'abierta'),
      'corta': ((.34, -.20, -.10), (.55, -.85, .05), (.75, .5, .1), 'palma'), 'cortado': ((.30, .40, -.20), (.60, .80, -.05), (.8, -.55, .1), 'palma'),
      'puno': ((.33, .06, .03), (.55, -.10, .85), (.0, -1, .1), 'puno'), 'puno_c': ((.24, .12, .13), (.10, -.08, 1), (.0, -1, .1), 'puno'),
      'arriba': ((.10, .11, .50), (.05, 0, 1), (.1, -1, 0), 'puno'), 'arriba_c': ((.15, .19, .30), (.15, .05, 1), (.1, -1, 0), 'puno')}
# (pulso en que llega, cuanto tarda en llegar, postura)
GUION = {'senalar': [(1, .9, 'carga'), (1.5, .38, 'apunta'), (3.1, .8, 'carga'), (3.5, .36, 'apunta'), (5.15, .9, 'carga'), (5.5, .34, 'apunta')],
         'no': [(1, .9, 'dedo'), (1.5, .45, 'dedo_a'), (2, .5, 'dedo_b'), (2.5, .5, 'dedo_a'), (3, .5, 'dedo_b'), (3.5, .5, 'dedo'), (5, .45, 'dedo_a'), (5.5, .5, 'dedo_b'), (6, .5, 'dedo_a'), (6.5, .5, 'dedo')],
         'corazon': [(1.2, 1.1, 'pecho'), (2, .25, 'pecho_b'), (2.5, .5, 'pecho'), (3, .25, 'pecho_b'), (3.5, .5, 'pecho'), (5.4, 1.4, 'ofrece')],
         'infierno': [(1, .9, 'abajo_c'), (1.4, .35, 'abajo'), (2, .5, 'abajo_c'), (2.4, .35, 'abajo'), (4.2, 1., 'llama'), (6.5, 2.1, 'llama_b')],
         'basta': [(1.2, 1., 'corta'), (2, .55, 'cortado'), (4.6, 1.3, 'corta'), (5.4, .5, 'cortado')],
         'pagar': [(1.1, 1., 'puno_c'), (1.5, .32, 'puno'), (2.2, .6, 'puno_c'), (2.5, .28, 'puno'), (4.1, 1., 'puno_c'), (4.5, .3, 'puno'), (5.2, .6, 'puno_c'), (5.5, .28, 'puno')],
         'vamos': [(1.1, 1., 'arriba_c'), (1.5, .34, 'arriba'), (2.2, .55, 'arriba_c'), (2.5, .32, 'arriba'), (3.2, .55, 'arriba_c'), (3.5, .32, 'arriba'), (5.2, .9, 'arriba_c'), (5.5, .32, 'arriba'), (6.2, .55, 'arriba_c'), (6.5, .32, 'arriba')]}
VERSION = 1         # subir si cambia como se arman (invalida los guardados)
SALE = 1.1          # pulsos que tarda el brazo en volver a lo que hacia


def suave(u): u = np.clip(u, 0, 1); return u ** 3 * (10 - 15 * u + 6 * u * u)          # sale y llega quieto


def girar(eje, a):
    e = uno(eje); K = np.array([[0, -e[2], e[1]], [e[2], 0, -e[0]], [-e[1], e[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def marco(a, b): a = uno(a); c = uno(np.cross(a, b)); return np.stack([a, np.cross(c, a), c], 1)


def gauss(A, s):
    A = np.asarray(A, float); r = int(3 * s + 1); k = np.exp(-.5 * (np.arange(-r, r + 1) / s) ** 2); k /= k.sum(); B = A.reshape(len(A), -1); B = np.concatenate([np.repeat(B[:1], r, 0), B, np.repeat(B[-1:], r, 0)])
    return np.stack([np.convolve(B[:, j], k, 'valid') for j in range(B.shape[1])], 1).reshape(A.shape)


def mezcla(Ra, Rb, u): return core.quat_to_mat(core.slerp(core.mat_to_quat(Ra), core.mat_to_quat(Rb), float(u)))[:3, :3].T


def cuerpo(d, t0, vel=1., pulsos=PULSOS):
    """Las matrices (cuadros, 128, 4, 4) del tramo, con brazos y piernas resueltos como en el juego, y centrado en el lugar del cantante."""
    import editor_ui
    c = core.Clip.from_ska(d); m = editor_ui.Marioneta(SK, c); n = int(round(pulsos * 60 / BPM * FPS)); G = np.stack([m.matrices(min(t0 * 60 + f * vel, c.frames - 1)) for f in range(n + 1)])
    p = G[:, 1, :2, 3].mean(0); G[:, :, :2, 3] -= p; G[:, 0] = np.eye(4) @ G0[0]; return G


def guion(cual, t):
    """(posicion, dedos, pulgar, grados) en el pulso t, y cuanto manda el gesto."""
    g = GUION[cual]; va = suave((t - (g[0][0] - g[0][1])) / g[0][1]) * (1 - suave((t - (PULSOS - .15 - SALE)) / SALE)); x = [np.array(v, float) for v in PO[g[0][2]][:3]] + [F(PO[g[0][2]][3])]
    for b, dura, n in g[1:]: u = suave((t - b + dura) / dura); q = [np.array(v, float) for v in PO[n][:3]] + [F(PO[n][3])]; x = [a + (b_ - a) * u for a, b_ in zip(x, q)]
    return x, va


def brazo(G, cual):
    """Pone el gesto en el brazo izquierdo de las matrices G (cuadros, 128, 4, 4)."""
    n = len(G); L = G[:, 8, :3, 3] - G[:, 12, :3, 3]; h = gauss(np.unwrap(np.arctan2(L[:, 0], -L[:, 1])), 7); hom = gauss(G[:, 8, :3, 3], 2.5); l1, l2 = (np.linalg.norm(SK.rest_t[b]) for b in (9, 10)); out = G.copy(); datos = {}
    hijos = [b for b in range(SK.n) if 10 in _padres(b)]; med = uno(P0[39] - P0[10])
    for f in range(n):
        t = f / FPS * BPM / 60; (p, ded, pul, gr), va = guion(cual, t)
        if va <= 0: continue
        Q = girar(V(0, 0, 1), h[f]); w = lambda v: Q @ V(-v[0], -v[1], v[2]); ded, pul = uno(w(ded)), uno(w(pul)); X = out[f]; tr = G[f, 4, :3, :3] @ G0[4, :3, :3].T
        # el hombro acompana: sube con la mano y se adelanta con ella
        C = girar(tr @ V(1, 0, 0), -va * (.30 * np.clip(p[2] / .5, -.15, 1))) @ girar(V(0, 0, 1), -va * .22 * np.clip((p[0] - .2) / .3, -.5, 1)); cla = G[f, 7, :3, 3]; X[7, :3, :3] = C @ G[f, 7, :3, :3]; a = cla + C @ (G[f, 8, :3, 3] - cla)
        m = G[f, 10, :3, 3] * (1 - va) + (hom[f] + w(p)) * va; d = m - a; D = np.linalg.norm(d); D2 = min(D, (l1 + l2) * .985); m = a + d / D * D2; u = d / D
        polo0 = G[f, 9, :3, 3] - (G[f, 8, :3, 3] + G[f, 10, :3, 3]) / 2; polo = uno(polo0) * (1 - va) + uno(w((-.25, .75, -.75))) * va; polo = uno(polo - u * (polo @ u)); s = (l1 * l1 - l2 * l2 + D2 * D2) / (2 * D2); k = a + u * s + polo * np.sqrt(max(0, l1 * l1 - s * s))
        for b, o, q, v in ((8, a, k, G[f, 9, :3, 3] - G[f, 8, :3, 3]), (9, k, m, G[f, 10, :3, 3] - G[f, 9, :3, 3])):
            e0, e1 = uno(v), uno(q - o); x = np.cross(e0, e1); R = girar(x, np.arctan2(np.linalg.norm(x), e0 @ e1)) if np.linalg.norm(x) > 1e-7 else np.eye(3)
            X[b, :3, :3] = R @ G[f, b, :3, :3]; X[b, :3, 3] = o
        ante = uno(m - k); ang = np.arccos(np.clip(ante @ ded, -1, 1))
        if ang > .7: q = girar(np.cross(ded, ante), ang - .7 - .45 * np.tanh((ang - .7) / .45)); ded, pul = q @ ded, q @ pul
        mano = marco(ded, pul) @ marco(med, V(-1, 0, 0)).T @ G0[10, :3, :3]; datos[f] = (va, gr, m, ante, G[f, 9, :3, :3].T @ G[f, 10, :3, :3], X[9, :3, :3].T @ mano)
    # la muneca va de lo que hacia al gesto sin cambiar de lado a mitad de camino
    fs = sorted(datos); qa, qb = (_seguidos([core.mat_to_quat(datos[f][i]) for f in fs]) for i in (4, 5)); qb = qb * (np.sign((qa * qb).sum() ) or 1.); qa, qb = gauss(qa, 2), gauss(qb, 3)
    for f, q0, q1 in zip(fs, qa, qb):
        va, gr, m, ante = datos[f][:4]; X = out[f]; Rm = X[9, :3, :3] @ core.quat_to_mat(uno(q0 * (1 - va) + q1 * va))[:3, :3].T; X[10, :3, :3], X[10, :3, 3] = Rm, m
        # el antebrazo gira una parte de lo que gira la mano
        g = _giro(Rm @ (X[9, :3, :3] @ G0[9, :3, :3].T @ G0[10, :3, :3]).T, ante); g = np.clip(g, -1.5, 1.5) if abs(g) < 2.2 else np.sign(g) * 1.5 * (np.pi - abs(g)) / (np.pi - 2.2); X[9, :3, :3] = girar(ante, .5 * g * va) @ X[9, :3, :3]
        M = Rm @ G0[10, :3, :3].T; palma = np.cross(M @ med, M @ (marco(med, V(-1, 0, 0))[:, 1])); palma = palma if palma @ (M @ _PALMA) > 0 else -palma; eje = np.cross(M @ med, palma); R = {}
        for j in range(4):
            ac = 0
            for i in range(3): ac += gr[3 * j + i]; R[33 + 6 * j + i] = girar(eje, np.radians(ac)) @ M @ G0[33 + 6 * j + i, :3, :3]
        lado = np.cross(palma, M @ med); c = np.clip(gr[12] / 36, 0, 1)          # el pulgar se cierra por encima de los dedos
        for i, v in enumerate(((.75, .60, .25), (.35, .75, -.55), (.0, .45, -.90))):
            r = uno(M @ uno(P0[58 + min(i, 1)] - P0[57 + min(i, 1)])); q = uno(r * (1 - c) + uno(v[0] * (M @ med) + v[1] * palma + v[2] * lado) * c); x = np.cross(r, q); a_ = np.arctan2(np.linalg.norm(x), r @ q)
            R[57 + i] = (girar(x, a_) if a_ > 1e-5 else np.eye(3)) @ M @ G0[57 + i, :3, :3]
        for b in hijos:
            pa = SK.parent[b]; X[b, :3, 3] = X[pa, :3, 3] + X[pa, :3, :3] @ SK.rest_t[b]; suyo = X[pa, :3, :3] @ G[f, pa, :3, :3].T @ G[f, b, :3, :3]; X[b, :3, :3] = mezcla(suyo, R[b], va) if b in R else suyo
        for b in (21, 23, 27):
            pa = SK.parent[b]; X[b] = X[pa] @ np.linalg.inv(G[f, pa]) @ G[f, b]
    return out


def _giro(rel, eje): e1 = uno(np.cross(eje, V(.13, .21, .97))); return np.arctan2(np.cross(e1, rel @ e1) @ eje, e1 @ (rel @ e1))


def _seguidos(Q):
    Q = np.array(Q, float)
    for i in range(1, len(Q)):
        if Q[i] @ Q[i - 1] < 0: Q[i] = -Q[i]
    return Q


def _padres(b):
    r = []
    while SK.parent[b] >= 0: b = SK.parent[b]; r.append(b)
    return r


_PALMA = marco(P0[39] - P0[10], V(-1, 0, 0))[:, 2]


def a_ska(G, base, paso=2):
    """Las matrices a un .ska; base: cualquiera de data/estudio, del que se usa la estructura."""
    import escenas_video
    c = core.Clip.from_ska(base); n = len(G) - 1; viejos = set(c.rot) | set(c.trans); c.frames = n; c.rot, c.trans = {}, {}
    for b in viejos: c.rot[b] = {0: SK.rest_q[b].copy()}; c.trans[b] = {0: np.zeros(3)}
    for f in sorted(set(range(0, n, paso)) | {n}):
        for b in list(range(1, 95)) + [122, 123, 124, 125]:
            L = np.linalg.inv(G[f, SK.parent[b]]) @ G[f, b]; q = np.array(core.mat_to_quat(L[:3, :3])); r = c.rot.setdefault(b, {}); u = r[max(r)] if f and r else None; r[f] = -q if u is not None and float(u @ q) < 0 else q
            if b in (1, 93, 94, 122, 123, 124, 125): c.trans.setdefault(b, {})[f] = L[:3, 3] - SK.rest_t[b]
    for k in (c.rot, c.trans):
        for b, r in k.items():
            v = np.array(list(r.values()))
            if len(v) > 1 and np.ptp(v, 0).max() < 2e-4: k[b] = {0: v[0]}
    return escenas_video._manos_propias(c.to_ska(SK))


def hacer(cual, base, lib=None):
    """.ska del gesto, hecho con la copia del juego que tenga cada uno; None si no se la encuentra."""
    k, t0, vel = CUERPO[cual]; d = (lib or core.Library()).del_juego(k)
    return None if d is None else a_ska(brazo(cuerpo(d, t0, vel), cual), base)
