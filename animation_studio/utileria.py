"""Instrumentos y accesorios de Warriors of Rock para la vista 3D: bateria, palillos, microfono, guitarra y bajo.

Se leen al vuelo del cas_pieces de la copia del juego del usuario; el Studio no los empaqueta ni los redistribuye.
Cada ficha del qb nombra su modelo con `mesh`: el archivo es esa clave extendida con '.skin' / '.tex'. Son mallas rigidas con el registro de 144
bytes de los escenarios y otro vertice: posicion en 4 medios flotantes (w = 1) y UV en los ultimos 4 bytes (u 8 antes del final si la malla
cierra con un par constante (0, 1)).

Una pieza es (malla, capas, tintes, montaje), como la deja mk_utileria.py:
  capas    el color se compone como en el juego: sobre la textura de la ranura de color del material, cada .img x su color, recortado por su alfa.
  montaje  las piezas chicas vienen en el origen; el punto sale del archivo de marcadores del cuerpo (malla + '.qb').
"""
import struct
import zlib

import numpy as np

import escenario as ES
import personajes
import texturas as TX


def con_extension(k, ext):
    """key(ruta + ext) a partir de key(ruta)."""
    return zlib.crc32(ext.lower().encode(), k ^ 0xFFFFFFFF) ^ 0xFFFFFFFF


def archivo(k, ext):
    return personajes._archivo_juego_clave(con_extension(k, ext))


def leer_rigida(b):
    """[dict(P, F, UV, material, centro)] de las mallas del modelo, en su marco (Y arriba)."""
    U = lambda o: struct.unpack_from('>I', b, o)[0]
    H = lambda o: struct.unpack_from('>H', b, o)[0]
    esc = (128 + U(132) + 127) // 128 * 128
    n, tabla = U(esc + 0x4c), U(esc + 0x80)
    out = []
    for i in range(n):
        o = esc + tabla + i * 144
        nv, ni, paso = H(o + 0x7c), H(o + 0x7a), b[o + 0x14]
        if not nv or ni < 3 or paso < 16 or paso % 4: continue
        v0, i0 = esc + U(o + 0x10) + 32, esc + U(o + 0x30) + 32
        if v0 + nv * paso > len(b) or i0 + ni * 2 > len(b): continue
        W = np.frombuffer(b, '>u2', nv * (paso // 2), v0).reshape(nv, paso // 2)
        if not (W[:, 3] == 0x3c00).all(): continue          # otro tipo de vertice
        mitad = lambda a: a.astype('>u2').view('>f2').astype(np.float32).reshape(a.shape)
        P = mitad(W[:, :3])
        j = paso // 2 - (4 if (W[:, -2] == 0).all() and (W[:, -1] == 0x3c00).all() else 2)
        UV = np.nan_to_num(mitad(W[:, j:j + 2]), nan=0.0, posinf=0.0, neginf=0.0)
        F = ES.trianguladas(np.frombuffer(b, '>u2', ni, i0).astype(np.int64), U(o + 0x64))
        if not len(F) or F.max() >= nv or not np.isfinite(P).all(): continue
        hueso = b[o + HUESO_DE_MALLA]
        if hueso >= 128: continue
        out.append(dict(P=P, F=F, UV=UV, hueso=hueso, material=U(o + 0x50), centro=np.array(struct.unpack_from('>4f', b, o))))
    return out


_CACHE = {}


def imagen(k):
    """RGBA de un calco .img: una sola textura, cabecera como la de los .tex y datos en 4096."""
    b = archivo(k, '.img')
    if not b: return None
    w = struct.unpack_from('>10I', b, 0)
    fm, bpp = (w[5] >> 8) & 0xff, (w[5] >> 16) & 0xff
    if fm == 2: fm = 1                              # DXT1 con alfa de un bit: se lee igual
    elif fm == 0 and bpp in TX.SIN_COMPRIMIR: fm = bpp
    if fm not in TX.COLOR: return None
    an, al = w[2] >> 16, w[2] & 0xffff
    if min(an, al) > 16: return TX.decodificar(b, an, al, fm, 4096)
    # con un lado de 16 o menos la 360 guarda hasta el nivel base en la cola de mips: corrido 16 pixeles por el lado corto
    if an > al: return TX.decodificar(b, an, al + 16, fm, 4096)[16:]
    return TX.decodificar(b, an + 16, al, fm, 4096)[:, 16:]


def componer(base, capas):
    """La textura final: base + capas (calco, color, opacidad, ubicacion), de abajo hacia arriba."""
    if base is None: base = np.full((256, 256, 4), 200, np.uint8)
    h, w = base.shape[:2]
    out = base[:, :, :3].astype(np.float32) / 255.0
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (u + 0.5) / w; v = (v + 0.5) / h
    for k, color, opacidad, donde in capas:
        im = imagen(k)
        if im is None: continue
        a, b = u, v; dentro = 1.0
        if donde:                                   # calco: centro desde el medio, tamano y giro
            x, y, ex, ey, rot = donde
            du, dv = u - (0.5 + x), v - (0.5 + y); c, s = np.cos(rot), np.sin(rot)
            a = (du * c + dv * s) / max(ex, 1e-3) + 0.5; b = (dv * c - du * s) / max(ey, 1e-3) + 0.5
            dentro = ((a >= 0) & (a < 1) & (b >= 0) & (b < 1))[:, :, None].astype(np.float32)
        ih, iw = im.shape[:2]
        s_ = im[np.clip((b * ih).astype(np.int32), 0, ih - 1), np.clip((a * iw).astype(np.int32), 0, iw - 1)].astype(np.float32) / 255.0
        rgb = s_[:, :, :3] * np.array(color, np.float32) if color else s_[:, :, :3]
        al = s_[:, :, 3:] * opacidad * dentro
        out = out * (1 - al) + rgb * al
    res = np.full((h, w, 4), 255, np.uint8)
    res[:, :, :3] = np.clip(out * 255 + 0.5, 0, 255)
    return res


_MARCAS = {}


def punto_de_montaje(cuerpo, grupo, juego, indice):
    """(giro 3x3, posicion) en el marco del modelo, o None."""
    if cuerpo not in _MARCAS:
        puntos = {}
        try:
            import camara_real
            import qbfile
            from qblib import key
            b = archivo(cuerpo, '.qb'); b = b[:struct.unpack_from('>I', b, 4)[0]]          # viene rellenado con ceros hasta el bloque
            for s in qbfile.read(b)[1]:
                if not (isinstance(s[3], tuple) and s[3][0] == 'array'): continue
                for st in s[3][2]:
                    if not (isinstance(st, tuple) and st[0] == 'struct'): continue
                    d = {i: x for t, i, x in st[2]}
                    g, j, n, p, q = d.get(0x007c7b68), d.get(key('set')), d.get(0x53265ba6), d.get(key('pos')), d.get(key('orientation'))
                    if None in (g, j, n, p): continue
                    j, n = (int(round(struct.unpack('>f', struct.pack('>I', x))[0])) if x > 0xffff else x for x in (j & 0xffffffff, n & 0xffffffff))          # enteros, o los bits de un float
                    puntos[(g & 0xffffffff, j, n)] = (camara_real.mat_q(tuple(q[1:4])) if q else np.eye(3), np.array(p[1:4], np.float32))
        except Exception:
            pass
        _MARCAS[cuerpo] = puntos
    return _MARCAS[cuerpo].get((grupo, juego, indice))


def pieza(spec):
    """dict(mallas, difusa {material: textura}, tex {textura: RGBA}) de un modelo del juego, o None."""
    if spec in _CACHE: return _CACHE[spec]
    k, capas, tintes, montaje = spec
    res = None
    try:
        b = archivo(k, '.skin')
        if b:
            res = dict(mallas=leer_rigida(b), difusa={}, tex={})
            t = archivo(k, '.tex')
            disp = {x: (t, v) for x, v in TX.entradas(t).items()} if t else {}
            gd, gt = personajes.texturas_globales()
            for mat, (tpl, tx) in ES.leer_materiales(b).items():
                for slot in (1, 0, 2, 3):
                    if slot >= len(tx): continue
                    c = disp.get(tx[slot]) or ((gd, gt[tx[slot]]) if slot and tx[slot] in gt else None)
                    if not c or c[1][2] not in TX.COLOR: continue
                    if tx[slot] not in res['tex']:
                        try: res['tex'][tx[slot]] = TX.decodificar(c[0], *c[1][:4])
                        except Exception: continue
                    res['difusa'][mat] = tx[slot]
                    break
            for mat, capa in capas:
                if any(m['material'] == mat for m in res['mallas']):
                    res['tex'][('compuesta', mat)] = componer(res['tex'].get(res['difusa'].get(mat)), capa)
                    res['difusa'][mat] = ('compuesta', mat)
            res['tinte'] = dict(tintes)
            if montaje:
                pm = punto_de_montaje(*montaje)
                if pm is None: res['mallas'] = []          # sin su punto quedaria tirada en el origen
                for m in res['mallas']:
                    m['P'] = (m['P'] @ pm[0].T + pm[1]).astype(np.float32)
            if not res['mallas']: res = None
    except Exception:
        res = None
    _CACHE[spec] = res
    return res


HUESO_DE_MALLA = 0x82          # byte del registro de malla: hueso al que va pegada
_TABLA = None
_REPOSO = {}


def piezas_de(personaje, letra):
    """Claves de los modelos que usa ese rockero en ese puesto (data/utileria.pkl, de mk_utileria.py)."""
    global _TABLA
    if _TABLA is None:
        import mk_utileria
        try: _TABLA = mk_utileria.construir()
        except Exception as ex:
            personajes._log('ERROR lectura de instrumentos: %s: %s' % (type(ex).__name__, ex))
            _TABLA = {'personajes': {}, 'defecto': {}}
    return _TABLA['personajes'].get(personaje, {}).get(letra) or _TABLA['defecto'].get(letra, [])


def reposo_inverso(bateria):
    """Inversa del reposo en que estan modelados: los palillos y la bateria, el esqueleto de baterista de Izzy; lo demas, el generico."""
    if bateria not in _REPOSO:
        import core
        import judy
        d = personajes._archivo_juego('skeletons' + chr(92) + 'GH_Drummer_Izzy_1.ske') if bateria else None
        _REPOSO[bateria] = np.linalg.inv(judy.rest_globales(core.Skeleton(d) if d else core.Skeleton()))
    return _REPOSO[bateria]


_ARMADAS = {}


def armar(k):
    """(posiciones (n,4), normales, uv, color, huesos, lotes) de una pieza, desplegada por triangulo y en el marco de dibujo; o None."""
    if k in _ARMADAS: return _ARMADAS[k]
    res = None
    p = pieza(k)
    if p:
        P_, N_, UV_, C_, H_, lotes, ini = [], [], [], [], [], [], 0
        for m in p['mallas']:
            P = np.stack([-m['P'][:, 2], -m['P'][:, 0], m['P'][:, 1]], 1).astype(np.float64)          # como los .skin: Y arriba -> Z arriba
            F = m['F']
            cara = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
            N = np.zeros((len(P), 3))
            for j in range(3): np.add.at(N, F[:, j], cara)
            N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
            f = F.ravel(); tx = p['difusa'].get(m['material'])
            P_.append(P[f]); N_.append(N[f]); UV_.append(m['UV'][f])
            col = np.array(p['tinte'].get(m['material'], (1.0, 1.0, 1.0)), np.float32) * (0.9 if tx else 0.35)
            C_.append(np.tile(col, (len(f), 1)))
            H_.append(np.full(len(f), m['hueso'], np.int64))
            lotes.append((ini, len(f), (k, tx) if tx else 0)); ini += len(f)
        P = np.concatenate(P_)
        res = (np.concatenate([P, np.ones((len(P), 1))], 1), np.concatenate(N_), np.concatenate(UV_), np.concatenate(C_), np.concatenate(H_), lotes)
    _ARMADAS[k] = res
    return res


def paleta(G, bateria):
    """Matriz de cada hueso para las piezas en la pose G."""
    M = G @ reposo_inverso(bateria)
    M[0] = np.eye(4)                    # hueso 0: lo que esta apoyado en el piso (fierros y cascos de la bateria)
    return M


def posar(claves, G, bateria):
    """(posiciones, normales, color, uv, lotes) de las piezas en la pose G (matrices globales del esqueleto), o None si el juego no las tiene."""
    partes = [a for a in (armar(k) for k in claves) if a]
    if not partes: return None
    M = paleta(G, bateria)
    V, N, UV, C, lotes, ini = [], [], [], [], [], 0
    for P, Nn, uv, col, hs, ls in partes:
        Mh = M[hs]
        V.append(np.einsum('nij,nj->ni', Mh[:, :3, :], P)); N.append(np.einsum('nij,nj->ni', Mh[:, :3, :3], Nn))
        UV.append(uv); C.append(col)
        lotes += [(ini + a, n, t) for a, n, t in ls]
        ini += len(P)
    return np.concatenate(V), np.concatenate(N), np.concatenate(C), np.concatenate(UV), lotes
