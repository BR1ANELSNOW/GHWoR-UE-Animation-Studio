"""Lee como esta definida cada camara del juego en un escenario y donde se para cada musico.

De la tabla de notas de camara (qb ce6492e4 / 78e0a256) sale, por nota, el grupo del escenario ('cameras_guitarist'...) y el tipo o nombre.
De ese grupo, en el qb del escenario, salen las tomas: posicion, giro (cuaternion), campo visual, a quien esta atada, a quien mira y, si la
toma se mueve, el punto final. Tambien las marcas donde se para cada musico (nodos trg_waypoint_<rol>_start).
datos_zona(): {'escenario', 'actores': {rol: (x, y, z)}, 'giros', 'notas': {nota: [toma, ...]}}; toma = dict(a, b, giro_orbita, movida_por_animacion, grupo).
"""
import os, pathlib, struct, sys
AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import chnk, qbfile, rb3_pak
from qblib import key, files

ZONAS = None          # carpeta por defecto de los paquetes; la pone escenario.luces_zona
K = lambda s: key(s)
NOTA, PARAMS, GRUPO, NAME, TYPE = 0x26a3e1b2, 0x7031f10c, 0x6c4e7971, K('name'), K('type')
ATADA, HUESO_ATADA, POS, GIRO, FOV, MIRA, HUESO_MIRA, INI, FIN, ORBITA = 0xd126cdf6, 0x1c724d65, K('pos'), 0x748ca262, K('fov'), 0x26205db6, 0x0ff66d91, 0x3fb0ccc9, 0xa6b99d73, 0x383c7014
MUNDO = 0xc588eebc
ROLES = {K('guitarist'): 'g', K('bassist'): 'b', K('vocalist'): 'v', K('drummer'): 'd'}
U = lambda v: v & 0xffffffff


def secciones_zona(z, carpeta=None):
    p = next(x for x in pathlib.Path(carpeta or ZONAS).glob('*.pak.xen') if x.name.lower() == z.lower() + '.pak.xen')
    import escenario
    b = escenario.abrir_pak(p)
    pab = p.with_name(p.name.replace('.pak.', '.pab.')); c = b''
    if pab.is_file(): c = pab.read_bytes(); c = chnk.unpack(c) if c[:4] == b'CHNK' else c
    d = b + c; off = 0; out = {}
    while off < len(b) - 31:
        e = struct.unpack_from('>8I', b, off)
        if e[0] in rb3_pak.END: break
        try:
            h, secs = qbfile.read(d[off + e[1]:off + e[1] + e[2]])
            for t, iid, fid, v, l in secs: out[iid] = v
        except Exception: pass
        off += 32
    return out


def campos(st): return {i: v for t, i, v in st[2]} if isinstance(st, tuple) and st and st[0] == 'struct' else {}
def vec(v): return tuple(float(x) for x in v[1:]) if isinstance(v, (tuple, list)) and len(v) >= 3 else None


def num(v):
    """Los reales del qb llegan como entero con los bits del float."""
    return struct.unpack('>f', struct.pack('>I', v & 0xffffffff))[0] if isinstance(v, int) and abs(v) > 100000 else float(v)


def punto(d):
    """Un extremo de la toma: (atada a, hueso, pos, giro, fov, mira a, hueso)."""
    if POS not in d: return None
    at = U(d.get(ATADA, MUNDO))
    return dict(atada=ROLES.get(at, 'mundo' if at == MUNDO else 'otro'), hueso=bool(d.get(HUESO_ATADA)), pos=vec(d[POS]), giro=vec(d.get(GIRO)) or (0.0, 0.0, 0.0),
                fov=num(d.get(FOV, 60)), dist=num(d.get(0xa6672775, 0)), mira=ROLES.get(U(d.get(MIRA, 0)) if isinstance(d.get(MIRA), int) else 0),
                mira_hueso={K('bone_head'): 'cabeza', K('bone_neck'): 'cuello'}.get(U(d.get(HUESO_MIRA, 0)) if isinstance(d.get(HUESO_MIRA), int) else 0, 'pecho'),
                desp=tuple(float(q) for q in d[0x51caf9f7][1:3]) if isinstance(d.get(0x51caf9f7), (tuple, list)) else None)


def toma(st):
    d = campos(st); p = campos(d.get(PARAMS)); todo = dict(d); todo.update(p)
    nombre = U(todo.get(NAME, 0)) if isinstance(todo.get(NAME), int) else 0; tipo = U(todo.get(TYPE, 0)) if isinstance(todo.get(TYPE), int) else 0
    if INI in p: a = punto(campos(p[INI])); b = punto(campos(p.get(FIN, p[INI])))
    else: a = punto(todo); b = None
    if a is None: return nombre, tipo, None
    orb = todo.get(ORBITA); orb = (orb - (1 << 32) if isinstance(orb, int) and orb >= (1 << 31) else orb) if orb is not None else 0
    t = dict(a=a, b=b, giro_orbita=float(orb or 0), movida_por_animacion=(a['atada'] == 'otro' and not any(a['pos'])))
    ctrl = U(d[0xd2bf3d04]) if isinstance(d.get(0xd2bf3d04), int) else 0
    if ctrl == 0x7d5ad5f2 and 0xd1beade5 in p and INI in p:                     # curva por tres puntos: el final es el tercero
        c = punto(campos(p[0xd1beade5]))
        if c and b: t.update(b=c, medio=b)
    elif ctrl == 0x3e0a07cb and 0x50a75e43 in p:                               # vaiven: va de a hasta b en 'dura' s, sumando amp * seno
        t['onda'] = dict(amp=vec(p[0x50a75e43]), dura=num(p[0x4f1e7ba2]), vueltas=num(p[0x364f8b3d]))
    return nombre, tipo, t


def datos_zona(ZONA, tabla, carpeta=None):
    """{'escenario', 'actores', 'giros', 'notas'} de una zona (lo que guarda data/camaras_<zona>.pkl). tabla = notas de camara del juego."""
    S = secciones_zona(ZONA, carpeta); z = ZONA.lower(); notas = {}
    for st in tabla:
        d = campos(st); p = campos(d.get(PARAMS)); n = d.get(NOTA)
        if GRUPO not in p: continue
        g = p[GRUPO]; g = g.decode('latin1') if isinstance(g, bytes) else g; g = g.strip(chr(0))
        arr = S.get(K(z + '_' + g.lower()))
        if not arr or arr[0] != 'array': continue
        quiero_n = U(p[NAME]) if isinstance(p.get(NAME), int) else None; quiero_t = U(p[TYPE]) if isinstance(p.get(TYPE), int) else None
        tomas = []
        for x in arr[2]:
            nombre, tipo, t = toma(x)
            if t is None: continue
            if (quiero_n is not None and nombre == quiero_n) or (quiero_t is not None and tipo == quiero_t) or (quiero_n is None and quiero_t is None):
                t['grupo'] = g; tomas.append(t)
        if tomas: notas[n] = tomas
    # las 40 y 41 quedan como las deja el mod 'World Tour - animaciones y camaras': primeros planos de guitarrista y bajista
    arr = S.get(K(z + '_cameras_closeups'))
    if arr:
        for n, quiero in ((40, 0xe0bc5f0c), (41, 0x7bd3431d)):
            for x in arr[2]:
                nombre, tipo, t = toma(x)
                if t and nombre == quiero: t['grupo'] = 'cameras_closeups'; notas[n] = [t]
    actores = {}; giros = {}
    def walk(v):
        if isinstance(v, tuple) and v and v[0] == 'struct':
            d = campos(v)
            for r in ('guitarist', 'bassist', 'vocalist', 'drummer'):
                if isinstance(d.get(NAME), int) and U(d[NAME]) == K('%s_trg_waypoint_%s_start' % (z, r)) and POS in d: actores[r[0]] = vec(d[POS])
            for r, g in (('g', 'GUIT01'), ('b', 'BASS01'), ('v', 'SING01')):          # nodo al que se ancla la camara de un clip: trae el giro de la sala
                if isinstance(d.get(NAME), int) and U(d[NAME]) in (K('TRG_Geo_Camera_Performance_' + g), K('%s_TRG_Geo_Camera_Performance_%s' % (z, g))) and 0xc97f3aa9 in d:
                    giros[r] = vec(d[0xc97f3aa9])
            for t, i, val in v[2]: walk(val)
        elif isinstance(v, tuple) and v and v[0] == 'array':
            for x in v[2]: walk(x)
    for v_ in S.values(): walk(v_)
    return dict(escenario=ZONA, actores=actores, giros=giros, notas=notas)
