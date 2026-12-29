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


# Que toma da el juego cuando la sala no tiene la pedida. En las salas de WoR: la primera del grupo, o el grupo default_<grupo>. En las importadas de
# otros Guitar Hero, Ultimate Edition busca la toma propia mas parecida (tablas de su imported_camera_request).
GRUPO_CERCANO = {'cameras_g_across_stage': ('cameras_guitarist', 'guitarist_stage'), 'cameras_s_across_stage': ('cameras_singer', 'singer_stage'),
                 'cameras_verts_front': ('cameras', 'longshot'), 'cameras_no_flyby': ('cameras', 'longshot'), 'cameras_verts_rear': ('cameras', 'generic_stage_shot')}
NOMBRE_CERCANO = {K('guitar_face_pan'): ('cameras_guitarist', 'guitarist_closeup'), K('solo_vocal'): ('cameras_singer', 'singer_closeup'),
                  K('solo_bass'): ('cameras_bassist', 'bassist_closeup'), K('bassist_stage'): ('cameras_bassist', 'bassist_closeup')}
TIPO_CERCANO = {K(a): K(b) for a, b in (('guitarist_vert', 'guitarist_stage'), ('singer_vert', 'singer_stage'), ('bassist_vert', 'bassist_stage'), ('drummer_vert', 'drummer_stage'),
                ('drummer_motion', 'drummer_stage'), ('d_across_stage_s', 'drummer_stage'), ('d_across_stage_g', 'drummer_stage'), ('guitarist_stage', 'guitarist_closeup'),
                ('singer_stage', 'singer_closeup'), ('bassist_stage', 'bassist_closeup'), ('drummer_stage', 'drummer_closeup'))}
MOCAP = {K('%s_mocap0%d' % (m, n)): m for m in ('guitarist', 'singer', 'bassist', 'drummer') for n in (1, 2)}
_GENERICAS = None


def genericas():
    """{checksum de default_cameras...: tomas} del qb del juego: las de los grupos que una sala no trae."""
    global _GENERICAS
    if _GENERICAS is None:
        import juego
        d = juego.datos() / 'pak'; doc = next(q for fn, q in files(str(d / 'qb.pak.xen'), str(d / 'qb.pab.xen')) if fn == 0xce6492e4)
        _GENERICAS = {U(x[1]): [toma(y) for y in x[3][2]] for x in qbfile.read(doc)[1] if isinstance(x[3], tuple) and x[3] and x[3][0] == 'array' and x[3][2]
                      and isinstance(x[3][2][0], tuple) and x[3][2][0][0] == 'struct'}
    return _GENERICAS


def pedir(grupo_de, prefijo, tipo, nombre, importada, propias):
    """(tomas, grupo) que muestra el juego para un pedido de camara. grupo_de(prefijo) -> [(nombre, tipo, toma)] de la sala o None.
    importada: sala de otro Guitar Hero; propias: ese juego usa ahi las camaras del loop de cada musico (GH5 y Band Hero)."""
    pre = prefijo.lower()
    if nombre == K('solo_vocal'): pre, tipo, nombre = 'cameras_singer', K('singer_closeup'), None          # cantante sin guitarra
    if not importada:
        g = grupo_de(pre) or genericas().get(K('default_' + pre)) or []
        t = [x for x in g if (nombre is not None and x[0] == nombre) or (tipo is not None and x[1] == tipo)] or g[:1]
        return [x[2] for x in t if x[2]], pre
    if pre == 'cameras_moments':
        g = [x for x in grupo_de(pre) or [] if x[0] == nombre] or [x for x in genericas().get(K('default_' + pre), []) if x[0] == nombre]
        return [x[2] for x in g if x[2]], pre
    if nombre in MOCAP and not propias:                                                      # al azar entre su primer plano y su toma de escenario
        m = MOCAP[nombre]; out = []
        for q in ('closeup', 'stage'): out += pedir(grupo_de, 'cameras_' + m, K('%s_%s' % (m, q)), None, True, True)[0]
        return out, 'cameras_' + m
    g = grupo_de(pre)
    if not g:
        pre, tipo = GRUPO_CERCANO.get(pre, ('cameras', None)); tipo = K(tipo) if tipo else None; nombre = None; g = grupo_de(pre) or []
    if nombre is not None and not any(x[0] == nombre for x in g):
        if any(x[1] == nombre for x in g): tipo, nombre = nombre, None
        else:
            pre, t_ = NOMBRE_CERCANO.get(nombre, (pre, None)); tipo = K(t_) if t_ else None; nombre = None; g = grupo_de(pre) or []
    for _ in range(4):
        if tipo is None or any(x[1] == tipo for x in g): break
        x = next((x for x in g if x[0] == tipo), None)
        if x:
            if x[1]: tipo = x[1]
            else: nombre, tipo = tipo, None
            break
        tipo = TIPO_CERCANO.get(tipo)
    t = [x for x in g if (nombre is not None and x[0] == nombre) or (tipo is not None and x[1] == tipo) or (nombre is None and tipo is None)]
    return [x[2] for x in t if x[2]], pre


def datos_zona(ZONA, tabla, carpeta=None, importada=False, propias=False):
    """{'escenario', 'actores', 'giros', 'notas'} de una zona. tabla = notas de camara del juego; importada y propias: ver pedir()."""
    S = secciones_zona(ZONA, carpeta); z = ZONA.lower(); notas = {}; leidos = {}

    def grupo_de(pre):
        if pre not in leidos:
            arr = S.get(K(z + '_' + pre)); leidos[pre] = [toma(x) for x in arr[2]] if arr and arr[0] == 'array' else None
        return leidos[pre]
    for st in tabla:
        d = campos(st); p = campos(d.get(PARAMS)); n = d.get(NOTA)
        if GRUPO not in p: continue
        g = p[GRUPO]; g = g.decode('latin1') if isinstance(g, bytes) else g; g = g.strip(chr(0))
        if g.lower() == 'cameras_debug_face': continue
        quiero_n = U(p[NAME]) if isinstance(p.get(NAME), int) else None; quiero_t = U(p[TYPE]) if isinstance(p.get(TYPE), int) else None
        tomas, gr = pedir(grupo_de, g, quiero_t, quiero_n, importada, propias)
        if tomas: notas[n] = [dict(t, grupo=gr) for t in tomas]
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
