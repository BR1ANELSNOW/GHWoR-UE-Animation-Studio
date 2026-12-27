"""Escenas de video: tramos de la cancion que cambian la sala por otro lugar, como los videos de la demo de Band Hero 2 (Radio Song).

plan['escenas'] = [[inicio ms, largo ms, tipo, {'img': nombre del fondo, 'quien': letras que se ven, 'letra': musico del solo}], ...]
  fondo         una imagen de 360 grados en lugar de la sala; las camaras y animaciones son las que ya tiene la cancion en ese tramo. Largo libre.
  solo          un musico solo, sentado, y la camara le da la vuelta, con un fondo de 360
  flotar        la banda flota adentro de la esfera de colores (hypersphere); flotar_largo, la version de cuatro tomas
  cubo          un musico en cada cara del cubo, con un fondo de 360
plan['fondos'] = {nombre: png} los que agrego el usuario; los nuestros estan en data/fondos.

Al exportar salen eventos y clips en el pak de la cancion y <id>_scene.pak.xen al lado, que carga GHWoR: Ultimate Edition (su
docs/technical/song-scenes.md). Todo lo del juego (esfera, cubo, clips y animaciones) se lee de la copia de la demo del usuario: nada viaja
con el Studio."""
import copy, io, math, pathlib, struct

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
import chnk, qbfile, rb3_pak, efectos_video as EF
from qblib import key

U = lambda v: v & 0xffffffff
K = lambda n: U(key(n))
C = lambda st: {U(i): v for t, i, v in st[2]}
EV, CAMS, CMD, ANIM, ROLK, NODO, TF = 0xc5d6bef1, 0x94a0d895, 0x65c1ecd3, 0x98549ba4, 0xa1dc81f9, 0x3b8011e6, 0xdd8d1e1f
PAR, INI, FIN, CLIP, BODY, RANURA = 0x7031f10c, 0x289bdeeb, 0x39e03f6d, 0x52dfeb98, 0x01de43a7, 0x53f1df98
TIME, KIND = rb3_pak.TIME, rb3_pak.KIND
ROL = {'g': key('guitarist'), 'b': key('bassist'), 'v': key('vocalist'), 'd': key('drummer')}
LETRA = {U(v): k for k, v in ROL.items()}
# sacarle a un musico lo que tiene en las manos / el pie de microfono (band_hidemic), y devolverselos
MANOS_FUERA, MANOS, MIC_FUERA, MIC = 0x3b948900, 0xbf51bd3c, 0x44ddb52d, 0x679800b9
DEVUELVE = {MANOS_FUERA: MANOS, MIC_FUERA: MIC}

NOMBRES = {'fondo': 'Fondo 360°', 'solo': 'Solo: la cámara le da la vuelta', 'flotar': 'Hypersphere: la banda flota',
           'flotar_largo': 'Hypersphere: la banda flota, cuatro tomas', 'cubo': 'Cubo: un músico en cada cara'}
LARGO = {'fondo': 8000, 'solo': 7923, 'flotar': 7900, 'flotar_largo': 13100, 'cubo': 6734}
CON_CLIPS = ('solo', 'flotar', 'flotar_largo', 'cubo')
CON_FONDO = ('fondo', 'solo', 'cubo')
CON_EFECTO = ('flotar', 'flotar_largo', 'cubo')          # los que muestran el visualizador (efectos_video.py)
TRAMOS = {'flotar': (70067, 77967), 'flotar_largo': (43500, 56600), 'cubo': (63333, 70067), 'solo': (83400, 91323)}   # en la cancion de la demo
DEFECTO = {'fondo': 'Atardecer sobre las nubes', 'solo': 'Atardecer sobre las nubes', 'cubo': 'Bosque de noche'}
BATERISTA, SOLO, CAM_CERCA, ORBITA = 0x4d9f7f29, 0x72d9c1ad, 0xf02f3042, K('studio_escena_orbita')


# ---------------------------------------------------------------- la demo del usuario
RAIZ = None          # carpeta 'data' elegida a mano
_CARPETA = None
_CAT = None
PIEZAS = ('ZONES/Z_TestRH.pak.xen', 'SONGS/BH2_RadioSong_song.pak.xen')


def es_demo(d): return all((pathlib.Path(d) / 'compressed' / x).is_file() for x in PIEZAS)


def carpeta_demo():
    """La carpeta data de la demo de Band Hero 2 / Guitar Hero 6; None si no esta."""
    global _CARPETA
    if _CARPETA is None:
        cand = [pathlib.Path(RAIZ)] if RAIZ else []
        for letra in 'EDCFGH':
            b = pathlib.Path(letra + ':/JUEGOS')
            cand += [b / 'Guitar Hero 6 PC' / 'Guitar Hero 6' / 'data', b / 'Guitar Hero 6' / 'data']
        _CARPETA = next((c for c in cand if es_demo(c)), None)
    return _CARPETA


def elegir_demo(d):
    """El usuario senala la carpeta (sirve la de la demo o su data). True si es."""
    global RAIZ, _CARPETA, _CAT
    d = pathlib.Path(d)
    for c in (d, d / 'data', d / 'Guitar Hero 6' / 'data'):
        if es_demo(c): RAIZ = str(c); _CARPETA = c; _CAT = None; return True
    return False


def _leer(sub):
    d = carpeta_demo()
    if d is None:
        raise ValueError('Las escenas de video usan la esfera y el cubo de la demo de Band Hero 2, y no encuentro esa carpeta.')
    return chnk.unpack((d / 'compressed' / sub).read_bytes())


def poner(st, campo, valor): st[2][:] = [(t, i, valor if U(i) == campo else v) for t, i, v in st[2]]


def lista(arr, items):
    """La misma lista qb con otros elementos."""
    return (arr[0], arr[1] if items else 65536, items) + tuple(arr[3:])


def _orden(t, guion, nombre):
    g = guion if isinstance(guion, int) else key(guion)
    return ('struct', 256, [(65792, TIME, int(t)), (68864, KIND, g), (68096, PAR, ('struct', 256, [(68864, key('name'), nombre)], 0))], 0)


def _efecto(t, clave):
    return ('struct', 256, [(65792, TIME, int(t)), (68864, KIND, K('imported_song_scene_effect')), (68096, PAR, ('struct', 256, [(68864, K('effect'), clave)], 0))], 0)


def orbita(base, ini=639 / 30, fin=818 / 30, radio=2.3, alto=1.45, mira=1.15):
    """Camara que da una vuelta alrededor del musico entre los segundos ini y fin del clip."""
    import camaras as CM
    m = []; C0 = np.array([-0.07, 0, 0])
    for t in np.linspace(0, 1, 49):
        a = 2 * np.pi * t; p = C0 + np.array([radio * np.sin(a), alto, radio * np.cos(a)])
        f = C0 + np.array([0, mira, 0]) - p; f /= np.linalg.norm(f); r = np.cross([0, 1.0, 0], f); r /= np.linalg.norm(r)
        m.append((ini + (fin - ini) * t, p, np.stack([r, np.cross(f, r), f], 1), 55.0))
    return CM.fijar_toma(base, [(0.0,) + m[0][1:]] + m, fin + .6)


SLAVE, IKS, MANOS_BATERISTA = 0xfbf730f6, (0xdc908ab8, 0x269fb7db), K('studio_escena_manos_baterista')          # cadena de manos con los objetivos (126/127) de la animacion


def _manos_propias(ska):
    """La misma animacion con los objetivos de las manos puestos en las manos, como en las que estan bien."""
    import core, ik_wt, judy
    sk = core.Skeleton(); c = core.Clip.from_ska(ska); rot, tra = {126: {}, 127: {}}, {126: {}, 127: {}}
    for f in sorted(set(range(0, c.frames, 2)) | {c.frames - 1}):
        G = ik_wt._globales(sk, c, f, (10, 14, 125), judy)
        for b, m in ((126, 10), (127, 14)):
            L = np.linalg.inv(G[125]) @ G[m]; q = np.array(core.mat_to_quat(L[:3, :3])); rot[b][f] = q / np.linalg.norm(q); tra[b][f] = L[:3, 3] - sk.rest_t[b]
    for b in (126, 127): c.rot[b], c.trans[b] = rot[b], tra[b]
    return c.to_ska(sk)


def _manos_lejos(ska):
    import core, ik_wt, judy
    sk = core.Skeleton(); c = core.Clip.from_ska(ska); G = [ik_wt._globales(sk, c, f, (10, 14, 126, 127), judy) for f in range(0, c.frames, 60)]
    return max(np.linalg.norm(g[a][:3, 3] - g[b][:3, 3]) for g in G for a, b in ((10, 126), (14, 127))) > 1


def arreglar_baterista(clases, skas):
    """La demo le estira los brazos flotando: en dos tomas le manda las manos a una guitarra que no tiene y en otra a objetivos que estan a 4 m."""
    for cl in clases.values():
        for e in (C(cl).get(EV) or (0, 0, []))[2] or []:
            d = C(e); k = U(d.get(ANIM, 0))
            if U(d.get(ROLK, 0)) != U(ROL['d']) or k not in skas: continue
            for i in IKS: poner(e, i, key('slave'))
            if _manos_lejos(skas[k]): skas[MANOS_BATERISTA] = _manos_propias(skas[k]); poner(e, ANIM, MANOS_BATERISTA)


def sin_guia(clase, ini):
    """Orden adentro del clip, apenas arranca: que los brazos del baterista sigan solo la animacion (cadena 'fk' del juego). Si entra con la guia de la
    bateria prendida, los brazos se le estiran hasta donde estaba. El final del clip (end_moment_anim) se la devuelve."""
    if not any(U(C(e).get(ROLK, 0)) == U(ROL['d']) for e in de(clase, EV)): return
    t = (ini * 1000 + 15) // 30
    nuevas = [('struct', 256, [(65792, TIME, t + m), (68864, KIND, 0xcfecb22c), (68096, PAR, ('struct', 256, [(68864, K('name'), ROL['d']), (68864, K('chain'), K('fk'))], 0))], 0) for m in (104, 404)]
    for o in nuevas: t2 = C(o)[TIME]; poner(o, TIME, t2 + int(t2 % 100 in (34, 66)))
    arr = ('array', 68096, list(de(clase, CMD)) + nuevas, None, 0)
    if CMD in C(clase): poner(clase, CMD, arr)
    else: clase[2].append((next(t for t, i, _ in clase[2] if U(i) == EV), CMD, arr))


def _tf(v):
    """Velocidad del clip: entera (1) o decimal guardada como entero."""
    return struct.unpack('>f', struct.pack('>I', U(v)))[0] if isinstance(v, int) and v > 100 else float(v or 1)


def catalogo():
    """({tipo: [dict(t, clase, ini, fin, tf, ms)]}, {clave: .ska}) de la cancion de la demo, con lo que hubo que arreglarle
    (tools/herramientas/reparar_radiosong.py cuenta cada cosa)."""
    global _CAT
    if _CAT is not None: return _CAT
    filas = rb3_pak.filas(_leer(PIEZAS[1])); skas = {U(e[4]): d for e, d in filas if e[0] == key('.ska')}; clases = {}; eventos = []
    for e, d in filas:
        if e[0] != rb3_pak.QB: continue
        for t, i, f, v, l in qbfile.read(d)[1]:
            if isinstance(v, tuple) and v[0] == 'struct': clases[U(i)] = v
            elif U(i) == K('bh2_radiosong_scriptevents') and v[2]: eventos = v[2]
    for cl in clases.values(): cl[2][:] = [x for x in cl[2] if U(x[1]) != 0xb7ef8bfc]          # el desafio que pedia la demo para mostrar el clip
    arreglar_baterista(clases, skas)
    # cubo: la animacion del baterista no existe en ningun juego. Baila con la del cantante, en un clip suyo; el original queda solo con la camara
    bat = copy.deepcopy(C(clases[BATERISTA])[EV][2][0]); clases[BATERISTA][2][:] = [x for x in clases[BATERISTA][2] if U(x[1]) != EV]
    molde = next(c for c in clases.values() if EV in C(c) and C(c)[EV][2] and C(C(c)[EV][2][0]).get(NODO) == b'vocalist_cube')
    for campo, v in ((ANIM, C(C(molde)[EV][2][0])[ANIM]), (TF, 1), (INI, 300), (FIN, 502)): poner(bat, campo, v)
    nuevo_ = copy.deepcopy(molde); poner(nuevo_, EV, lista(C(molde)[EV], [bat])); poner(nuevo_, CMD, ('array', 65536, [], None, 0)); clases[1] = nuevo_
    # solo: queda el cantante, con la camara que da la vuelta (la demo no le habia puesto ninguna)
    cl = clases[SOLO]; poner(cl, EV, lista(C(cl)[EV], [x for x in C(cl)[EV][2] if U(C(x)[ROLK]) == U(ROL['v'])])); poner(cl, CMD, ('array', 65536, [], None, 0))
    poner(C(cl)[CAMS][2][0], ANIM, ORBITA); skas[ORBITA] = orbita(skas[CAM_CERCA])
    cat = {}; fuera = (K('scene_swap'), MIC, MANOS)
    for tipo, (a, z) in TRAMOS.items():
        cat[tipo] = []
        for e in eventos:
            t = C(e)[TIME]
            if not a <= t < z or PAR not in C(e): continue
            p = C(C(e)[PAR]); cid0 = U(p.get(CLIP, 0))
            if cid0 not in clases or (tipo == 'solo' and cid0 != SOLO): continue
            for cid in ([cid0, 1] if cid0 == BATERISTA else [cid0]):
                ini, fin, tf = (300, 502, 1.0) if cid == 1 else (p[INI], p[FIN], _tf(p.get(TF, 1))); clase = copy.deepcopy(clases[cid])
                q = C(clase).get(CMD)
                if q and q[2]:          # los cambios de escena y las devoluciones van aparte, como eventos: asi el bloque sirve cortado o seguido de otro
                    lst = [o for o in q[2] if U(C(o)[KIND]) not in fuera]; lo, hi = (ini * 1000 + 15) // 30 + 3, (fin * 1000 + 15) // 30 - 3
                    for o in lst:       # una orden un instante antes del primer cuadro no corre; y el juego redondea las que terminan en 34 y 66
                        t2 = min(max(C(o)[TIME], lo), hi); poner(o, TIME, t2 + int(t2 % 100 in (34, 66)))
                    poner(clase, CMD, lista(q, lst))
                sin_guia(clase, ini)
                cat[tipo].append(dict(t=t - a, clase=clase, ini=ini, fin=fin, tf=tf, ms=(fin - ini) / 30 / tf * 1000))
    _CAT = (cat, skas); return _CAT


def leer_ska(k):
    """Animacion de la demo (None si no es de ella)."""
    if carpeta_demo() is None: return None
    return catalogo()[1].get(U(k))


def con_letra(clase, letra):
    """El solo, para otro musico."""
    c = copy.deepcopy(clase)
    for e in C(c)[EV][2]: poner(e, ROLK, ROL[letra])
    return c


def clips(b):
    """Los clips de ese bloque."""
    if b[2] not in CON_CLIPS or carpeta_demo() is None: return []
    lst = catalogo()[0][b[2]]; l = b[3].get('letra') or 'v'
    return [dict(x, clase=con_letra(x['clase'], l)) for x in lst] if b[2] == 'solo' and l != 'v' else lst


def de(clase, campo): return (C(clase).get(campo) or (0, 0, []))[2] or []


def claves_ska(b): return {U(C(e)[ANIM]) for x in clips(b) for e in de(x['clase'], EV) + de(x['clase'], CAMS)}


# ---------------------------------------------------------------- el plan
def nuevo(tipo, t, letra='v', img=None): return [int(t), LARGO[tipo], tipo, dict(img=img or DEFECTO.get(tipo), quien='gbvd', letra=letra)]


def ventanas(plan, dur=None):
    """[(inicio, fin, bloque)] en orden y sin pisarse: cada uno llega hasta donde empieza el siguiente."""
    lst = sorted(plan.get('escenas') or [], key=lambda b: b[0]); out = []
    for i, b in enumerate(lst):
        fin = min([b[0] + b[1]] + [x[0] for x in lst[i + 1:i + 2]] + ([dur - 200] if dur else []))
        if fin - b[0] >= 100: out.append((int(b[0]), int(fin), b))
    return out


def en(plan, t): return next((v for v in ventanas(plan) if v[0] <= t < v[1]), None)


def visibles(b):
    if b[2] == 'solo': return b[3].get('letra') or 'v'
    return (b[3].get('quien') or 'gbvd') if b[2] == 'fondo' else 'gbvd'


def entradas(v):
    """Camaras de momento del .perf de esa ventana: [(inicio, largo, nota)]."""
    a, z, b = v; out = []
    for x in clips(b):
        cams = de(x['clase'], CAMS)
        if cams: out.append((a + x['t'], rb3_pak.nota_de_ranura(C(cams[0]).get(RANURA, 0))))
    return [(t, min([z] + [o[0] for o in out[i + 1:i + 2]]) - t, n) for i, (t, n) in enumerate(out) if t < z]


def capas(plan, cortes, mom):
    """Las camaras del .perf con las de las escenas en sus tramos. Los fondos no traen: siguen las de la cancion."""
    vs = [v for v in ventanas(plan) if v[2][2] in CON_CLIPS]
    if not vs: return cortes, mom
    def afuera(lst):
        lst = [tuple(c) for c in lst]
        for a, z, _ in vs:
            out = []
            for c in lst:
                ini, fin = c[0], c[0] + c[1]
                if fin <= a or ini >= z: out.append(c); continue
                if ini < a: out.append((ini, a - ini) + c[2:])
                if fin > z: out.append((z, fin - z) + c[2:])
            lst = out
        return lst
    return sorted(afuera(cortes)), sorted(afuera(mom) + [e for v in vs for e in entradas(v)])


# ---------------------------------------------------------------- lo que se ve en un instante (vista previa)
def musico(b, rel, letra):
    """(animacion, cuadro a 60 por segundo, marca, clase del clip) de ese musico a los rel ms del bloque, o None."""
    for x in reversed(clips(b)):
        if not x['t'] <= rel < x['t'] + x['ms'] + 50: continue
        for e in de(x['clase'], EV):
            d = C(e)
            if LETRA.get(U(d[ROLK])) == letra:
                return U(d[ANIM]), 2 * min(x['fin'], x['ini'] + (rel - x['t']) * .03 * x['tf']), d[NODO].rstrip(b'\0').decode().lower(), x['clase']
    return None


def camara(b, rel):
    """(.ska de la camara, cuadro a 60 por segundo) o None."""
    for x in reversed(clips(b)):
        cams = de(x['clase'], CAMS)
        if cams and x['t'] <= rel: return catalogo()[1][U(C(cams[0])[ANIM])], 2 * min(x['fin'], x['ini'] + (rel - x['t']) * .03 * x['tf'])
    return None


def manos_libres(b, letra): return b[2] in CON_CLIPS and not (b[2] == 'cubo' and letra in 'gb')


CERO = (0, 0, 3)          # donde estaba el cantante cuando se filmo la camara del cubo
CENTRO = (-0.0031, -1.2585, 2.9985)
ESFERA = (0.39338, 2.58286, 3.49426)
CARAS = {'guitarist_cube': ((1.25707, -1.25986, 3.21934), (.707107, .707107, 0)), 'drummer_cube': ((0, -1.49776, 4.25751), (0, .707107, .707107)),
         'bassist_cube': ((-1.26221, -1.11312, 2.9999), (.5, -.5, .5)), 'vocalist_cube': ((0, 0, 3), (0, 0, 0))}


# ---------------------------------------------------------------- los fondos
def fondos(plan): return sorted(p.stem for p in (AQUI / 'data' / 'fondos').glob('*.png')) + sorted(plan.get('fondos') or {})


def imagen(plan, nombre):
    from PIL import Image
    d = (plan.get('fondos') or {}).get(nombre); p = AQUI / 'data' / 'fondos' / ('%s.png' % nombre)
    if d is None and not p.is_file(): raise ValueError('Falta la imagen del fondo «%s».' % nombre)
    im = Image.open(io.BytesIO(d) if d else p).convert('RGB')
    return im if im.size == (2048, 1024) else im.resize((2048, 1024), Image.LANCZOS)


def cerrar_360(im):
    """Que la imagen rodee sin marcas: une el borde izquierdo con el derecho y suaviza los polos, donde toda una fila cae en un punto."""
    from PIL import Image
    a = np.asarray(im.convert('RGB').resize((2048, 1024), Image.LANCZOS), np.float32); h, w = a.shape[:2]
    suave = lambda x, n: np.stack([np.convolve(np.pad(x[:, c], n, 'edge'), np.hanning(2 * n + 1) / n, 'valid') for c in range(3)], 1)
    dif = suave(a[:, :4].mean(1) - a[:, -4:].mean(1), 12)[:, None]; n = 160; r = (.5 + .5 * np.cos(np.pi * np.arange(n) / n))[None, :, None]
    a = a.copy(); a[:, :n] -= dif * r / 2; a[:, -n:] += dif * r[:, ::-1] / 2                  # la diferencia de color, repartida
    m = 24; k = (.5 - .5 * np.arange(m) / m)[None, :, None]; izq, der = a[:, :m].copy(), a[:, -m:][:, ::-1].copy()
    a[:, :m] = izq * (1 - k) + der * k; a[:, -m:] = (der * (1 - k) + izq * k)[:, ::-1]          # y el dibujo, fundido en unos pocos puntos
    F = np.fft.rfft(a, axis=1); f = np.arange(F.shape[1])
    for y in range(h):
        e = min(y, h - 1 - y) + .5; s = .35 / math.sin(math.pi * e / h)                          # ancho en puntos que se juntan en uno
        if e < h * .16: F[y] *= np.exp(-2 * (np.pi * f * s / w) ** 2)[:, None]
    return Image.fromarray(np.clip(np.fft.irfft(F, w, axis=1), 0, 255).astype('uint8'))


def agregar_imagen(plan, ruta):
    """Suma una imagen a los fondos de la cancion. (nombre, es de 360). Una foto comun se completa con su espejo: no se nota la union."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(ruta)).convert('RGB'); w, h = im.size; es360 = abs(w / h - 2) < .06
    if not es360:
        l = min(w, h); x, y = (w - l) // 2, (h - l) // 2; lado = im.crop((x, y, x + l, y + l)).resize((1024, 1024), Image.LANCZOS)
        im = Image.new('RGB', (2048, 1024)); im.paste(lado, (0, 0)); im.paste(ImageOps.mirror(lado), (1024, 0))
    im = cerrar_360(im); b = io.BytesIO(); im.save(b, 'PNG'); dat = b.getvalue()
    base = ''.join(c for c in pathlib.Path(ruta).stem if c.isalnum() or c in ' _-')[:40].strip() or 'fondo'; n = base; i = 2; ya = plan.setdefault('fondos', {})
    while n in fondos(plan) and ya.get(n) != dat: n = '%s %d' % (base, i); i += 1
    ya[n] = dat; return n, es360


_COLORES = None


def colores(efecto=None):
    """Lo que el Studio muestra en las paredes de la esfera y del cubo: en el juego es el visualizador, que se mueve con la musica.
    Con un efecto elegido, del color del propio o del principal del juego."""
    if efecto:
        from PIL import Image, ImageOps
        color = EF.color(efecto)
        if color: return ImageOps.colorize(colores().convert('L'), (0, 0, 0), (255, 255, 255), color).convert('RGB')
    global _COLORES
    if _COLORES is None:
        from PIL import Image
        y, x = np.mgrid[0:256, 0:512]; a = 2 * np.pi * x / 512; b = np.pi * y / 256
        v = (.5 + .5 * np.sin(3 * a + 2 * np.sin(2 * b)) * np.sin(2 * b + np.cos(2 * a)))[..., None]
        w = np.clip(np.sin(b) * (.5 + .5 * np.cos(2 * a + 3 * np.cos(b))) - .55, 0, 1)[..., None] * 1.6
        c = np.array([110, 70, 245.]) * (1 - v) + np.array([240, 80, 240.]) * v
        _COLORES = Image.fromarray(np.clip(c * (1 - w) + 255 * w, 0, 255).astype('uint8'))
    return _COLORES


def esfera(parada, radio=25.0, F=24, G=48):
    """(posiciones, uv, triangulos) de una esfera vista de adentro; arriba = +Z, o +Y si va parada."""
    P, T, I = [], [], []
    for i in range(F + 1):
        for j in range(G + 1):
            e, h = math.pi / 2 - math.pi * i / F, 2 * math.pi * j / G
            x, y, z = radio * math.cos(e) * math.cos(h), radio * math.cos(e) * math.sin(h), radio * math.sin(e)
            P.append((x, z, -y) if parada else (x, y, z)); T.append((j / G, i / F))
    for i in range(F):
        for j in range(G): k = i * (G + 1) + j; I += [k, k + 1, k + G + 1, k + 1, k + G + 2, k + G + 1]
    return np.array(P), np.array(T), np.array(I)


# ---------------------------------------------------------------- <id>_scene.pak.xen (tools/herramientas/mk_sala_cancion.py, para cualquier cancion)
OBJETOS = (0x755feab1, 0xec56bb0b, 0x848080a8)          # cubo, fondo del cubo, esfera
LUGARES = {0x31b298c0: 'vocalist', 0x3fa9b783: 'guitarist', 0x3d0d53f6: 'bassist', 0xda25f96b: 'drummer'}
MAT, SEC, VISTA, INDICE, COL = 0x50, 0xb60, 0xd5ff9375, 0xa7dea591, 0x8a20e0f8
CUB, VIS, SOLA = 0xbbdbde53, 0x2df1c267, 0x78cf6466          # las tres vistas del juego para escenas
ESFERAS = {'flotar', 'flotar_largo'}


def repartir(vs):
    """{('cubo' o 'fondo', imagen): (nombre de scene_swap, vista, malla)}: cada fondo ocupa una de las tres vistas."""
    tipos = {b[2] for _, _, b in vs}; out = {}; cubos = {b[3]['img'] for _, _, b in vs if b[2] == 'cubo'}
    otros = list(dict.fromkeys(b[3]['img'] for _, _, b in vs if b[2] in ('fondo', 'solo')))
    if len(cubos) > 1: raise ValueError('Los bloques del cubo de una canción comparten el fondo: elegí la misma imagen en todos.')
    libres = [(0xe6711f44, SOLA, 9)]
    if not cubos: libres.append((K('cube'), CUB, 12))
    if not tipos & ESFERAS: libres.append((K('hypersphere'), VIS, 8))
    if len(otros) > len(libres):
        raise ValueError('Esta canción usa %d fondos distintos y entran %d%s. Repetí alguna imagen.' % (len(otros), len(libres), ' junto con la esfera o el cubo' if len(libres) < 3 else ''))
    for im in cubos: out['cubo', im] = (K('cube'), CUB, 12)
    for im, l in zip(otros, libres): out['fondo', im] = l
    return out


def _malla_esfera(a, esc, o, malla, textura, usados, parada, R=25.0):
    """La malla pasa a ser una esfera con esa imagen; su material, una copia del de la esfera en el lugar de uno que ya no se usa (mismo tamano)."""
    W = lambda p: struct.unpack_from('>I', a, p)[0]; P = lambda p, v: struct.pack_into('>I', a, p, v); p = 144; lugar = {}
    for _ in range(struct.unpack_from('>H', a, 130)[0]): lugar[W(p)] = (p, W(p + 0x94)); p += W(p + 0x94)
    q, n = lugar[usados[0]]; libre = next(k for k, (z, t) in lugar.items() if t == n and k not in usados); z = lugar[libre][0]
    a[z + 8:z + n] = a[q + 8:q + n]; P(z + W(q + 0x8c), textura); pos, uv, tri = esfera(parada, R); V = bytearray(32)
    for v, t in zip(pos, uv): V += struct.pack('>3f', *v) + bytes.fromhex('7fc00000ffffffff') + struct.pack('>2e', *t)
    I = bytearray(32) + struct.pack('>%dH' % len(tri), *map(int, tri))
    V += bytes(-len(V) % 32); I += bytes(-len(I) % 32); donde = W(esc + 0x78); largo = -(-(len(V) + len(I)) // 4096) * 4096
    a[esc + donde:esc + donde] = bytes(V + I).ljust(largo, b'\0')
    for c in (0x3c, 0x78): P(esc + c, W(esc + c) + largo)
    m = o(malla); a[m:m + 144] = a[o(11):o(11) + 144]; struct.pack_into('>4f', a, m, 0, 0, 0, R)
    for c, v in ((0x10, donde), (0x14, 0x18000000 | len(pos)), (0x30, donde + len(V)), (0x3c, len(tri) * 2), (MAT, libre), (0x78, len(tri)), (0x7c, len(pos) << 16)): P(m + c, v)
    s = esc + W(esc + 28 * 4) + malla * 96; h = esc + W(esc + 29 * 4) + malla * 96
    if malla != 12: P(s + 4, textura)                                # su nombre, el que pide el nodo
    struct.pack_into('>4f', a, s + 64, 0, 0, 0, R); struct.pack_into('>3f', a, h + 16, *[-R] * 3); struct.pack_into('>3f', a, h + 32, *[R] * 3)
    return libre


def _scn(d, esferas):
    """La escena de Z_TestRH sin el escenario: quedan el cubo (malla 10), la esfera (11) y las esferas de fondo [(malla, textura, parada)]."""
    import escenario
    a = bytearray(d); esc = 0xc00; W = lambda o: struct.unpack_from('>I', a, o)[0]; P = lambda o, v: struct.pack_into('>I', a, o, v)
    if W(esc + 0x4c) != 13 or W(esc + 0x80) != SEC: raise ValueError('La sala de prueba de la demo (Z_TestRH) no es la que conozco.')
    o = lambda i: esc + SEC + i * 144; desde = W(o(0) + 0x10); corte = (W(o(10) + 0x10) - desde) // 4096 * 4096
    for i in (10, 11, 12):
        for c in (0x10, 0x30, 0x34):
            if W(o(i) + c) != 0xffffffff: P(o(i) + c, W(o(i) + c) - corte)
    P(o(10) + MAT, W(o(11) + MAT))
    for i in range(10): a[o(i):o(i) + 144] = a[o(10):o(10) + 144]
    for c in (0x3c, 0x78): P(esc + c, W(esc + c) - corte)
    mats = escenario.leer_materiales(bytes(d)); usan = {W(o(i) + MAT) for i in (10, 11, 12)}; piso = mats[W(o(10) + MAT)][1][0]
    quiero = {t for m in usan for t in mats[m][1]}; otras = {t for m, (_, tx) in mats.items() if m not in usan for t in tx} - quiero
    for p in range(0x80, esc, 4):
        if W(p) in otras: P(p, piso)                                  # los materiales de las que se van, con la textura del cubo
    del a[esc + desde:esc + desde + corte]
    # el cubo venia pegado al mundo: se centra en su lugar; y con el material de la esfera, que pide vertices sin la segunda coordenada
    m = o(10); v = esc + W(m + 0x10) + 32; n = W(m + 0x14) & 0xffff
    for i in range(n):
        x = a[v + i * 28:v + i * 28 + 24]; struct.pack_into('>3f', x, 0, *(p - c for p, c in zip(struct.unpack_from('>3f', x, 0), CENTRO)))
        a[v + i * 24:v + i * 24 + 24] = x
    a[v + n * 24:v + n * 28] = bytes(n * 4)
    for c, x in ((0x14, 0x18000000 | n), (0x24, 0x10078), (0x48, 0x40), (MAT, W(o(11) + MAT))): P(m + c, x)
    struct.pack_into('>4f', a, m, 0, 0, 0, 2.19); s = esc + W(esc + 28 * 4) + 10 * 96; h = esc + W(esc + 29 * 4) + 10 * 96
    struct.pack_into('>4f', a, s + 64, 0, 0, 0, 2.19); struct.pack_into('>3f', a, h + 16, *[-1.26] * 3); struct.pack_into('>3f', a, h + 32, *[1.26] * 3)
    usados = [W(o(11) + MAT), W(o(12) + MAT)]
    for malla, tx, parada in esferas: usados.append(_malla_esfera(a, esc, o, malla, tx, usados, parada))
    return bytes(a), set(mats[W(o(11) + MAT)][1])


def _dxt1(im):
    """(ancho, alto, DXT1 teselado como lo lee la placa de la consola)"""
    import texturas
    w, h = im.size; b = io.BytesIO(); im.save(b, 'DDS', pixel_format='DXT1'); bw, bh = w // 4, h // 4
    blk = np.frombuffer(b.getvalue(), np.uint8, bw * bh * 8, 128).reshape(bh, bw, 4, 2)[..., ::-1].reshape(bh, bw, 8); ys, xs = np.mgrid[0:bh, 0:bw]
    out = np.zeros((bw * bh, 8), np.uint8); out[texturas._tiled(xs, ys, bw, 3)] = blk; return w, h, out.tobytes()


def _tex(d, quiero, nuevas):
    """.tex con las texturas pedidas y las nuevas {clave: imagen}. Cada fila apunta (+28) a su ficha de 52 bytes para la placa: sin ella se ve negra."""
    W = lambda b, p: struct.unpack_from('>I', b, p)[0]; ini = W(d, 8); n0 = struct.unpack_from('>H', d, 6)[0]
    filas = [bytearray(d[ini + i * 40:ini + i * 40 + 40]) for i in range(n0)]; filas = [f for f in filas if W(f, 4) in quiero]
    fichas = [bytearray(d[W(f, 28):W(f, 28) + 52]) for f in filas]
    for clave, im in nuevas.items():
        w, h, dat = _dxt1(im); f = bytearray(filas[0]); struct.pack_into('>5I', f, 4, clave, w << 16 | h, 0x10000 | w, h << 16 | 1, 0x01040100)
        struct.pack_into('>2I', f, 32, len(dat), len(d)); d = d + dat; filas.append(f); g = bytearray(fichas[0])
        for c, v in ((28, 0x80000002 | w // 32 << 22), (36, w - 1 | h - 1 << 13), (44, 0)): struct.pack_into('>I', g, c, v)
        fichas.append(g)
    out = bytearray(d[:ini]); struct.pack_into('>H', out, 6, len(filas)); datos = bytearray()
    for i, f in enumerate(filas):
        mip, n, o = W(f, 24), W(f, 32), W(f, 36); p = 4096 + len(datos)
        for c, v in ((24, p + (n if f[20] == 1 else mip - o)), (28, ini + 40 * len(filas) + 52 * i), (36, p)): struct.pack_into('>I', f, c, v)
        datos += d[o:o + n]; datos += bytes(-len(datos) % 4096)
    out += b''.join(filas) + b''.join(fichas); struct.pack_into('>I', out, 12, len(out)); return bytes(out + b'\xef' * (4096 - len(out)) + datos)


def _empaquetar(filas, alin, fin=None):
    """Como rb3_pak.standalone, con la alineacion de cada dato en el original (texturas a 4096) y su fila final."""
    n = len(filas); cab = ((n + 1) * 32 + 4095) // 4096 * 4096; datos = bytearray(); head = bytearray(cab)
    for j, ((e, d), a) in enumerate(zip(filas + ([fin] if fin else []), alin + [32])):
        while (cab + len(datos)) % a: datos.append(0)
        e = list(e); e[1] = cab + len(datos) - j * 32; e[2] = len(d); struct.pack_into('>8I', head, j * 32, *e); datos.extend(d)
    if not fin: struct.pack_into('>8I', head, n * 32, 0x2cb3ef3b, 0, 0, 0, 0, 0, 0, 0)
    return bytes(head + datos)


def pak(sid, plan, vs):
    b = _leer(PIEZAS[0]); z0 = K('z_testrh'); zona = sid + '_scene'; z1 = key(zona); todas = rb3_pak.filas(b); fl = [(e, d) for e, d in todas if U(e[5]) == z0]
    uno = lambda t: next((e, d) for e, d in fl if U(e[0]) == U(t))
    (es, scn), (et, tex), (eq, nqb), (ei, _), (ec, col) = uno(key('.scn')), uno(key('.tex')), uno(key('.nqb')), uno(INDICE), uno(COL)
    tipos = {b_[2] for _, _, b_ in vs}; esferas = []; nuevas = {}; mis = []
    for i, ((clase, im), (_, vista, malla)) in enumerate(repartir(vs).items()):
        tx = K('%s_fondo_%d' % (sid, i)); esferas.append((malla, tx, clase != 'cubo')); nuevas[tx] = imagen(plan, im)
        mis.append((OBJETOS[1] if malla == 12 else tx, vista, CENTRO if clase == 'cubo' else (0, 1.2, 3)))
    scn, quiero = _scn(scn, esferas); tex = _tex(tex, quiero, nuevas); h, ss = qbfile.read(nqb); NOM, POS = K('name'), K('pos'); nom = lambda n: U(C(n)[NOM])
    todos = {nom(n): n for n in next(s for s in ss if U(s[1]) == K('z_testrh_nodearray'))[3][2]}; nodos = []
    def suelto(nombre, vista, pos):
        n = copy.deepcopy(todos[OBJETOS[1]]); d = C(n)
        for campo, v in ((NOM, nombre), (POS, (d[POS][0],) + tuple(pos)), (VISTA, lista(d[VISTA], [vista]))): poner(n, campo, v)
        return n
    if 'cubo' in tipos:
        nodos.append(suelto(OBJETOS[0], CUB, CENTRO))
        for k, quien in LUGARES.items(): n = copy.deepcopy(todos[k]); poner(n, NOM, key('%s_trg_waypoint_%s_cube' % (zona, quien))); nodos.append(n)
    if tipos & ESFERAS: nodos.append(copy.deepcopy(todos[OBJETOS[2]]))
    nodos += [suelto(*x) for x in mis]
    for n in nodos: v = C(n)[POS]; poner(n, POS, (v[0],) + tuple(p - c for p, c in zip(v[1:], CERO)))          # desde el cantante: el juego les suma el lugar de la sala
    nombres = [nom(n) for n in nodos]; orden = sorted(range(len(nodos)), key=lambda j: nombres[j]); doc = lambda ext: key('songs\\%s%s' % (zona, ext)); secs = []
    cambia = {'z_testrh_nodearray': nodos, 'z_testrh_nodearray_sortednames': [nombres[j] for j in orden], 'z_testrh_nodearray_sortedindices': orden}
    for s in ss:
        n = next(a for a in cambia if K(a) == U(s[1])); secs.append((s[0], key(n.replace('z_testrh', zona)), doc('.nqb'), ('array', s[3][1], cambia[n]) + tuple(s[3][3:])) + tuple(s[4:]))
    nqb = qbfile.write(h, secs); idx = struct.pack('>5I', K(zona + '_nodearray'), 1, U(z1), 0, len(nodos)) + struct.pack('>%dH' % len(nodos), *range(len(nodos)))
    def fila(e, ext, padre): e = list(e); e[3] = e[5] = z1; e[4] = doc(ext); e[6] = padre; return e
    out = [(fila(ei, '.idx', 0), idx), (fila(et, '.tex', 0), tex), (fila(es, '.scn', doc('.tex')), scn), (fila(ec, '.col', doc('.scn')), col), (fila(eq, '.nqb', doc('.scn')), nqb)]
    n = len(todas); fe = list(struct.unpack_from('>8I', b, n * 32)); fo = n * 32 + fe[1]
    return _empaquetar(out, [32, 4096, 4096, 32, 32], (fe, b[fo:fo + fe[2]]) if fe[2] else None)


# ---------------------------------------------------------------- exportar: clips, eventos y animaciones en el pak de la cancion
def exportar(sid, plan, dur):
    """(clases [(clave, struct)], eventos, claves de animaciones, bytes del pak de escena, tramos con clips)"""
    vs = ventanas(plan, dur)
    if not vs: return [], [], set(), None, []
    rep = repartir(vs); clases, evs, skas = [], [], set()
    elegidos = any(b[3].get('efecto') for _, _, b in vs if b[2] in CON_EFECTO)
    for e in dict.fromkeys(b[3].get('efecto') for _, _, b in vs if b[2] in CON_EFECTO):
        if EF.partir(e)[1]: clases.append((EF.clave(sid, e), EF.propio(e)))
    for i, (a, z, b) in enumerate(vs):
        sigue = i + 1 < len(vs) and vs[i + 1][0] - z < 50; dev = []; ocultos = [l for l in 'gbvd' if l not in visibles(b)]
        destino = rep['cubo' if b[2] == 'cubo' else 'fondo', b[3]['img']][0] if b[2] in CON_FONDO else K('hypersphere')
        evs.append(_orden(a, 'scene_swap', destino)); evs += [_orden(a, 'band_hide', ROL[l]) for l in ocultos]
        if elegidos and b[2] in CON_EFECTO: evs.append(_efecto(a, EF.clave(sid, b[3].get('efecto'))))
        if b[2] == 'solo':
            l = b[3].get('letra') or 'v'; evs.append(_orden(a, MANOS_FUERA, ROL[l])); dev.append((MANOS, ROL[l]))
        if b[2] in ('cubo', 'flotar', 'flotar_largo') and 'd' not in ocultos:
            # Los palillos quedaban estirados hasta la bateria, que no esta: los clips no los sacan, o los devuelve el que termina justo ahi
            evs += [_orden(a + m, MANOS_FUERA, ROL['d']) for m in (0, 50) if a + m < z]; dev.append((MANOS, ROL['d']))
        for j, x in enumerate(clips(b)):
            if a + x['t'] >= z: continue
            cid = key('%s_escena_%d_%d' % (sid, i, j)); clases.append((cid, x['clase']))
            p = [(68864, CLIP, cid), (65792, INI, x['ini']), (65792, FIN, x['fin'])] + ([(66048, TF, struct.unpack('>I', struct.pack('>f', x['tf']))[0])] if x['tf'] != 1 else [])
            evs.append(('struct', 256, [(65792, TIME, int(a + x['t'])), (68864, KIND, BODY), (68096, PAR, ('struct', 256, p, 0))], 0))
            for o in de(x['clase'], CMD):          # lo que el clip le saca a cada musico se le devuelve al terminar el bloque
                q = DEVUELVE.get(U(C(o)[KIND]))
                if q: dev.append((q, C(C(o)[PAR])[K('name')]))
        skas |= claves_ska(b)
        if not sigue: evs.append(_orden(z, 'scene_swap', key('main')))
        evs += [_orden(z, q, r) for q, r in dict.fromkeys(dev)] + [_orden(z, 'band_unhide', ROL[l]) for l in ocultos]
    return clases, evs, skas, pak(sid, plan, vs), [(a, z) for a, z, b in vs if b[2] in CON_CLIPS]


# ---------------------------------------------------------------- guardar con el custom y volver a abrirlo
def a_texto(plan):
    return ' | '.join('%d;%d;%s;%s;%s;%s' % (b[0], b[1], b[2], b[3].get('img') or '', b[3].get('quien') or '', b[3].get('letra') or '') + (';' + b[3]['efecto'] if b[3].get('efecto') else '')
                      for b in plan.get('escenas') or [])


def de_texto(txt):
    out = []
    for x in str(txt or '').split('|'):
        p = x.strip().split(';')
        if len(p) in (6, 7) and p[2] in NOMBRES: out.append([int(p[0]), int(p[1]), p[2], dict(img=p[3] or None, quien=p[4] or 'gbvd', letra=p[5] or 'v', **({'efecto': p[6]} if len(p) == 7 else {}))])
    return out


def guardar(plan, carpeta):
    """Las imagenes propias que se usan, al lado del custom."""
    d = pathlib.Path(carpeta) / 'Escenas'; usa = {b[3].get('img') for b in plan.get('escenas') or []}
    for n, dat in (plan.get('fondos') or {}).items():
        if n in usa: d.mkdir(exist_ok=True); (d / ('%s.png' % n)).write_bytes(dat)


def abrir(carpeta): return {p.stem: p.read_bytes() for p in sorted((pathlib.Path(carpeta) / 'Escenas').glob('*.png'))}


def es_nuestro(st, sid, bordes):
    """Evento que puso el export por las escenas (en los bordes de sus tramos): al reabrir el custom se vuelve a armar, no se guarda."""
    d = C(st); k = U(d.get(KIND, 0))
    if k == MANOS_FUERA and d.get(TIME, 0) - 50 in bordes: return True
    if k in (K('imported_song_scene_effect'), K('scene_swap'), K('band_hide'), K('band_unhide'), MIC_FUERA, MIC, MANOS_FUERA, MANOS): return d.get(TIME, 0) in bordes
    if k != BODY or not isinstance(d.get(PAR), tuple): return False
    c = U(C(d[PAR]).get(CLIP, 0)); return any(c == K('%s_escena_%d_%d' % (sid, i, j)) for i in range(60) for j in range(12))
