"""Animaciones de World Tour en WoR (guitarrista y bajista). Dos arreglos, los dos en el .ska ya convertido:

1. Guitarra al alcance de los brazos (acercar_guitarra): el juego (cadena Guitar, cfecb22c) lleva la mano del traste al 114 (mastil) y la del
   rasgueo al 115 (cuerpo) por IK. En muchas de World Tour la guitarra (112 y sus hijos) queda mas lejos de lo que miden los brazos de WoR
   (hombro 8/12 + 0,25 + 0,33 m): el brazo se estira derecho y se deforma (Purple Haze, Stranglehold, b_underthestage01...). Se corre la
   guitarra, cuadro por cuadro y lo justo, hasta que las dos manos lleguen con un margen. Las nativas de WoR/GH5 ya llegan: no se tocan.
2. Objetivos 126/127: vienen en otro sistema y quedan a ~3 m (el juego tira las manos ahi en los momentos con cadena slave). En las de WoR
   el 126 va pegado al mastil (114) y el 127 al punto de rasgueo (115) con una relacion fija (data/ik_manos_wor.pkl, medida en
   guit_tara_4horsemen_120). Se reescriben asi, despues de correr la guitarra."""
import pathlib, pickle, sys
import numpy as np

AQUI = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).resolve().parent))
_K = None
CADENA = {114: (112, 113, 114), 115: (112, 115), 125: (122, 123, 124, 125)}
HOMBROS = {8: (1, 2, 3, 4, 7, 8), 12: (1, 2, 3, 4, 11, 12)}
MARGEN = 0.03                    # m que le sobran al brazo estirado al llegar al blanco (las nativas llegan con >= 0,05 casi siempre)


def _cadena_hasta(sk, b):
    c = []
    while b != -1: c.append(b); b = sk.parent[b]
    return c[::-1]


def _globales(sk, c, f, huesos, judy, extra=None):
    """Matrices globales de los huesos pedidos en el cuadro f (extra = {hueso: traslacion local que pisa la del clip})."""
    G = {}
    for fin in huesos:
        for b in _cadena_hasta(sk, fin):
            if b in G: continue
            t = extra[b] if extra and b in extra else sk.rest_t[b] + c.sample_trans(b, f, np.zeros(3))
            L = judy.local(sk, b, c.sample_rot(b, f, sk.rest_q[b]), t)
            p = sk.parent[b]; G[b] = L if p == -1 else G[p] @ L
    return G


# Distancia hombro -> punto de agarre con la que tocan las nativas de WoR (medido en 112 animaciones; el brazo mide 0,577 m): traste en el medio del
# mastil, traste en la punta, rasgueo. Las de World Tour cuelgan la guitarra de 3 a 8 cm mas lejos y, aunque llegue, el brazo se ve estirado.
COMODO = ((8, 114, 0.181, 0.48), (8, 114, 0.426, 0.545), (12, 115, 0.0, 0.455))
COMODO_MAX = 0.10                # m: lo maximo que se arrima la guitarra por comodidad (por alcance, lo que haga falta)
FRENTE_MIN = 0.17                # m: la guitarra no se mete en el cuerpo (en las nativas queda a 0,15 o mas por delante de los hombros)


def acercar_guitarra(c, sk, paso=2, margen=MARGEN, comodo=False, sueltas=(False, False)):
    """Corre la guitarra (traslacion del 112) para que 114 y 115 queden al alcance de los hombros; comodo = ademas, a la distancia de las nativas.
    sueltas = (izquierda, derecha) manos que la animacion saca de la guitarra: no tiran. Devuelve cuantos cuadros toco."""
    import judy
    if all(sueltas): return 0
    alcance = float(np.linalg.norm(sk.rest_t[9]) + np.linalg.norm(sk.rest_t[10])) - margen
    duros = [(h, b, 0.0, alcance) for h, b, s in ((8, 114, sueltas[0]), (12, 115, sueltas[1])) if not s]
    blandos = [x for x in COMODO if not sueltas[0 if x[0] == 8 else 1]] if comodo else []
    cuadros = sorted(set(range(0, c.frames, paso)) | {c.frames - 1}); nuevo = {}; tocados = 0
    for f in cuadros:
        G = _globales(sk, c, f, (1, 8, 12, 114, 115), judy); mastil = G[112][:3, :3] @ np.array([1.0, 0, 0])
        def tirar(s, limites, vueltas):
            for _ in range(vueltas):                         # las dos manos tiran a la vez: unas vueltas hasta que las dos lleguen
                listo = True
                for hombro, blanco, corrido, lim in limites:
                    v = G[blanco][:3, 3] + mastil * corrido + s - G[hombro][:3, 3]; d = float(np.linalg.norm(v))
                    if d > lim + 1e-4: s = s - v / d * (d - lim); listo = False
                if listo: break
            return s
        s = np.zeros(3)
        if blandos:
            s = tirar(s, blandos, 8)
            h8, h12 = G[8][:3, 3], G[12][:3, 3]; x = h12 - h8; x /= np.linalg.norm(x); medio = (h8 + h12) / 2
            arriba = medio - G[1][:3, 3]; arriba -= x * (arriba @ x); arriba /= np.linalg.norm(arriba); z = np.cross(x, arriba)      # -z = adelante
            d0 = float((medio - G[112][:3, 3]) @ z); d1 = d0 - float(s @ z); piso = min(d0, FRENTE_MIN)
            if d1 < piso: s = s - z * (piso - d1)
            n = float(np.linalg.norm(s)); s = s * (COMODO_MAX * np.tanh(n / COMODO_MAX) / n) if n > 1e-9 else s                       # tope suave: sin saltos
        s = tirar(s, duros, 6)
        t112 = c.sample_trans(112, f, np.zeros(3))
        if np.linalg.norm(s) > 1e-4:
            R0 = G[0][:3, :3]                                # el 112 cuelga de la raiz: el corrimiento pasa al marco de la raiz
            t112 = t112 + np.linalg.solve(R0, s); tocados += 1
        nuevo[f] = np.array(t112, dtype=float)
    if tocados: c.trans[112] = nuevo
    return tocados


def manos_sueltas(c, sk, k, paso=30):
    """(izquierda, derecha): manos que la animacion original saca de la guitarra (aplaudir, senalar, levantar el puno). El clip del juego las manda a
    126/127 (cadena slave) y ahi la animacion trae la mano de verdad: no se pisan."""
    import judy
    if k is None: return False, False
    try: import rb3_pak; pide = rb3_pak.manos_de_clip(k)
    except Exception: return False, False
    if not any(pide): return False, False
    d = []
    for f in range(0, max(1, c.frames), paso):
        G = _globales(sk, c, f, (10, 14, 126, 127), judy)
        d.append([np.linalg.norm(G[126][:3, 3] - G[10][:3, 3]), np.linalg.norm(G[127][:3, 3] - G[14][:3, 3])])
    d = np.mean(d, axis=0)
    return tuple(bool(p and x < 0.1) for p, x in zip(pide, d))


_ROLES = None


def rol_de(k):
    """'v' si el Studio la ofrece solo para cantante, 'gb' si es de guitarrista o bajista, None si no esta en ninguna lista."""
    global _ROLES
    if _ROLES is None:
        _ROLES = {}
        try:
            import rb3_pak
            CANT = 0xc2a28080
            for fuente in (rb3_pak.pool_loops(), rb3_pak.pool_wt()):
                for rol, lista in fuente.items():
                    for x in lista:
                        for kk in (x[:2] if len(x) > 2 and isinstance(x[1], int) else x[:1]):
                            _ROLES.setdefault(kk, set()).add('v' if rol == CANT else 'gb')
            for m in rb3_pak.momentos():
                for letra, kk in (m.get('roles') or {}).items():
                    if letra in 'gbv': _ROLES.setdefault(kk, set()).add('v' if letra == 'v' else 'gb')
        except Exception: pass
    r = _ROLES.get(k)
    if not r: return None
    return 'gb' if 'gb' in r else 'v'


def es_de_guitarra(c, sk, paso=60, k=None):
    """Animacion de guitarrista o bajista: la guitarra (112) cuelga cerca de la pelvis (0,2-0,4 m). En las de cantante el 112 queda a 0,6-2 m
    y sus 126/127 son las manos del microfono y del pie: esas no se tocan."""
    import judy
    if 112 not in c.rot and 112 not in c.trans: return False
    r = rol_de(k) if k is not None else None
    if r: return r == 'gb'
    ds = [np.linalg.norm(G[112][:3, 3] - G[1][:3, 3]) for G in (_globales(sk, c, f, (1, 112), judy) for f in range(0, max(1, c.frames), paso))]
    return float(np.mean(ds)) < 0.55


LIMITE_OBJETIVOS = 0.35          # m: en las de WoR el 126 queda a 0,23 del mastil (114) siempre; Band Hero / GH5 los traen a 0,4-2,6 m


def objetivos_fuera(ska, paso=30, k=None):
    """True si es de guitarra/bajo y sus objetivos 126/127 estan en otro sistema (lejos del mastil y del rasgueo), como en Band Hero y GH5."""
    try:
        import core, judy
        sk = core.Skeleton(); c = core.Clip.from_ska(ska)
        if not es_de_guitarra(c, sk, k=k): return False
        if not (c.rot.get(126) or c.trans.get(126)): return False
        ds = []
        for f in range(0, max(1, c.frames), paso):
            G = _globales(sk, c, f, (114, 115, 126, 127), judy)
            ds.append(max(np.linalg.norm(G[126][:3, 3] - G[114][:3, 3]) - 0.23, np.linalg.norm(G[127][:3, 3] - G[115][:3, 3])))
        return float(np.mean(ds)) > LIMITE_OBJETIVOS - 0.23
    except Exception:
        return False


MANOS_BATERISTA = 0xf541fe08          # escenas_video: baterista sin instrumento, ya trae los objetivos en sus manos
ESTIRADO_MAX = 0.06              # m: las nativas de WoR piden hasta 0,05 mas que el brazo y se ven bien; de ahi para arriba se deforma


def brazo_estirado(ska, paso=10, k=None):
    """True si en algun cuadro la guitarra queda mas lejos de lo que el juego puede estirar el brazo sin que se note (g_ivy_4horse_120_s1n1_03 de Band Hero)."""
    try:
        import core, judy
        sk = core.Skeleton(); c = core.Clip.from_ska(ska)
        if not es_de_guitarra(c, sk, k=k): return False
        izq, der = manos_sueltas(c, sk, k); largo = float(np.linalg.norm(sk.rest_t[9]) + np.linalg.norm(sk.rest_t[10])) + ESTIRADO_MAX
        for f in range(0, max(1, c.frames), paso):
            G = _globales(sk, c, f, (8, 12, 114, 115), judy)
            if not izq and np.linalg.norm(G[8][:3, 3] - G[114][:3, 3]) > largo: return True
            if not der and np.linalg.norm(G[12][:3, 3] - G[115][:3, 3]) > largo: return True
    except Exception: pass
    return False


def a_wor(d, de_wor, tol=3, k=None):
    """.ska tal como debe llegar al juego: las de World Tour se convierten y arreglan; las de otros juegos (Band Hero, GH5...) se arreglan si
    traen los objetivos de las manos en otro sistema. Las propias de WoR tambien: algunas (Bohemian Rhapsody...) los traen fuera y el juego
    estira la mano del musico hacia ahi cuando el Studio las usa en un momento o una toma."""
    import ska_wt2wor as S
    if not d or k is not None and k & 0xffffffff == MANOS_BATERISTA: return d
    if S.is_wt(d): return arreglar(S.write_wor(S.parse(d), dedupe=True, tol=tol), k=k, comodo=True)
    if de_wor and k is not None:
        try:
            import rb3_pak
            if all(rb3_pak.manos_de_clip(k)): return d                   # nativa que suelta el instrumento (FaceSing2Cams): ya esta como la usa el juego
        except Exception: pass
    if objetivos_fuera(d, k=k) or (not de_wor and brazo_estirado(d, k=k)): return arreglar(d, k=k)
    return d


def arreglar(ska, paso=2, k=None, comodo=False):
    """.ska de WoR (ya convertido desde World Tour): guitarra al alcance de los brazos y 126/127 en las manos; si algo falla devuelve el original."""
    global _K
    try:
        import core, judy
        if _K is None: _K = pickle.load(open(AQUI / 'data' / 'ik_manos_wor.pkl', 'rb'))
        sk = core.Skeleton(); c = core.Clip.from_ska(ska)
        if not es_de_guitarra(c, sk, k=k): return ska                                      # cantante (o sin guitarra): sus manos van al microfono
        sueltas = manos_sueltas(c, sk, k)
        acercar_guitarra(c, sk, paso, comodo=comodo, sueltas=sueltas)
        if all(sueltas): return ska
        raiz = judy.local(sk, 0); rot = {126: {}, 127: {}}; tra = {126: {}, 127: {}}
        for f in sorted(set(range(0, c.frames, paso)) | {c.frames - 1}):
            G = {}
            for fin, cad in CADENA.items():
                m = raiz
                for b in cad:
                    m = m @ judy.local(sk, b, c.sample_rot(b, f, sk.rest_q[b]), sk.rest_t[b] + c.sample_trans(b, f, np.zeros(3))); G[b] = m
            for b, base, K in ((126, 114, _K['k126']), (127, 115, _K['k127'])):
                if sueltas[b - 126]: continue
                L = np.linalg.inv(G[125]) @ (G[base] @ K)
                rot[b][f] = core.mat_to_quat(L[:3, :3]); tra[b][f] = L[:3, 3] - sk.rest_t[b]
        for b in (126, 127):
            if sueltas[b - 126]: continue
            c.rot[b] = {f: np.array(q) / np.linalg.norm(q) for f, q in rot[b].items()}; c.trans[b] = tra[b]
        return c.to_ska(sk)
    except Exception:
        return ska
