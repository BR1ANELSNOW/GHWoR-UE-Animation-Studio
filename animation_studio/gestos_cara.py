"""Gestos de la cara (ojos, parpados, cejas y mejillas) para el lipsync de los custom: Clone Hero, Rock Band, Stage Tour y charts nuevos.

El lipsync de esas canciones solo dice que hace la boca. Los gestos salen de los cantantes de Warriors of Rock de la copia del usuario
(datos_banda.poses los guarda junto a las bocas): para cada tramo de la cancion se busca el pedazo de cara nativa donde la boca se abre y se cierra
de la forma mas parecida, y de ahi se copian los giros y desplazamientos de la parte de arriba de la cara. Asi un grito trae la cara de un grito y un silencio, la de una pausa.
La boca no se toca."""
import numpy as np

ALTA = (64, 65, 66, 67, 72, 73, 74, 75, 76, 79, 80, 81, 82)          # ojos, parpados, cejas y mejillas
POR_SEG = 20           # poses por segundo de la biblioteca (cada 3 cuadros)
TRAMO = 60             # 3 s: lo que dura cada pedazo que se copia
MEZCLA = 8             # 0,4 s de paso entre un pedazo y el siguiente
MANDIBULA = 63
PROPIOS = (72, 73, 74, 75, 76, 79, 80)          # cejas y mejillas: lo que ya trae el lipsync de Rock Band se suma (los parpados no: cerrarian dos veces)
TOPE = 0.017           # m: lo mas que se corre una ceja en las caras del juego


def _signo(q):
    """Cuaterniones seguidos con el mismo signo (q y -q son el mismo giro)."""
    s = np.where((q[1:] * q[:-1]).sum(-1) < 0, -1.0, 1.0)
    q = q.copy(); q[1:] *= np.cumprod(s, axis=0)[..., None]
    return q


def _abertura(clips):
    """[(ms, cuanto abre la mandibula en grados, POR_SEG por segundo)] de los .ska de cara ya armados."""
    import core
    out = []
    for ms, d in clips:
        c = core.Clip.from_ska(d); n = max(1, c.frames // 3)
        q = np.array([c.sample_rot(MANDIBULA, 3 * f, np.array([0, 0, 0, 1.0])) for f in range(n)])
        out.append((ms, q / np.linalg.norm(q, axis=1, keepdims=True)))
    todo = np.concatenate([q for _, q in out]); base = todo[np.argmax(np.abs(todo @ todo[0]))]
    return [(ms, np.degrees(2 * np.arccos(np.clip(np.abs(q @ base), 0, 1)))) for ms, q in out]


def _elegir(e, G, usados, previa, rnd):
    """(clip, desde) del pedazo de la biblioteca mas parecido a la abertura e (0-1), que siga bien de la pose previa."""
    n = len(e); mejor = None
    for i, g in enumerate(G):
        v = g['ventanas'].get(n)
        if v is None:
            t = np.arange(0, len(g['a']) - n + 1, 10)
            v = g['ventanas'][n] = (t, np.stack([g['a'][x:x + n] for x in t]) if len(t) else None)
        t, A = v
        if A is None: continue
        c = np.abs(A - e).mean(1) + 0.6 * np.abs(A.mean(1) - e.mean())
        if previa is not None: c = c + 0.5 * (1 - np.abs((g['rot'][t] * previa).sum(-1))).mean(1) * 20
        c = c + rnd.random(len(t)) * 0.04 + np.array([0.12 * usados.get((i, x // TRAMO), 0) for x in t])
        k = int(np.argmin(c))
        if mejor is None or c[k] < mejor[0]: mejor = (float(c[k]), i, int(t[k]))
    return mejor and mejor[1:]


_G = {}


def biblioteca():
    import datos_juego
    d = datos_juego.cargar('poses.pkl', None)
    if not d or not d.get('gestos'): return None
    if _G.get('de') is not d:
        todo = np.concatenate([a for a, _, _ in d['gestos']]); a0, a1 = np.percentile(todo, 5), np.percentile(todo, 97)
        _G['clips'] = [dict(a=np.clip((a - a0) / max(a1 - a0, 1e-6), 0, 1), rot=_signo(r.astype(np.float32)), des=t.astype(np.float32), ventanas={}) for a, r, t in d['gestos']]; _G['de'] = d
    return _G['clips']


def poner(clips, semilla=5):
    """Los mismos [(ms, .ska)] con los gestos agregados; sin biblioteca (falta el juego), sin cambios."""
    import core, ska_wt2wor as S
    G = biblioteca()
    if not G or not clips: return clips
    rnd = np.random.default_rng(semilla + len(clips)); ab = _abertura(clips); tope = max(np.percentile(np.concatenate([a for _, a in ab]), 95), 2.0)
    usados = {}; previa = previa_d = None; out = []
    for (ms, d), (_, a) in zip(clips, ab):
        e = np.clip(a / tope, 0, 1); n = len(e); R = np.zeros((n, len(ALTA), 4), np.float32); D = np.zeros((n, len(ALTA), 3), np.float32); hecho = 0
        while hecho < n:
            largo = min(TRAMO, n - hecho)
            if n - hecho - largo < 10: largo = n - hecho          # la cola corta va con el pedazo anterior
            r = _elegir(e[hecho:hecho + largo], G, usados, previa, rnd)
            if r is None: break
            i, t = r; usados[i, t // TRAMO] = usados.get((i, t // TRAMO), 0) + 1; q = G[i]['rot'][t:t + largo].copy(); x = G[i]['des'][t:t + largo].copy()
            if previa is not None:
                m = min(MEZCLA, largo); q *= np.where((q[0] * previa).sum(-1) < 0, -1.0, 1.0)[None, :, None]
                w = (np.arange(1, m + 1) / (m + 1.0)); w = (w * w * (3 - 2 * w))[:, None, None]; q[:m] = previa * (1 - w) + q[:m] * w; x[:m] = previa_d * (1 - w) + x[:m] * w
            R[hecho:hecho + largo] = q; D[hecho:hecho + largo] = x; previa = q[-1]; previa_d = x[-1]; hecho += largo
        if hecho < n: out.append((ms, d)); continue
        R /= np.linalg.norm(R, axis=2, keepdims=True); k = S.parse(d); c = core.Clip.from_ska(d)
        for j, b in enumerate(ALTA):
            k.quats[b] = {3 * f: core.encode_q(R[f, j]) for f in range(n)}
            x = D[:, j] + (np.array([c.sample_trans(b, 3 * f, np.zeros(3)) for f in range(n)]) if b in PROPIOS and b in c.trans else 0)
            k.trans[b] = {3 * f: tuple(float(v) for v in np.clip(x[f], -TOPE, TOPE)) for f in range(n)}
        k.quat_changes = sum(len(x) for x in k.quats.values()); out.append((ms, S.write_wor(k, dedupe=True, tol=6, ttol=0.0004)))
    return out
