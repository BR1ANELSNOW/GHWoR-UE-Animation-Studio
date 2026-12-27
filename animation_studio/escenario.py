"""Geometria 3D de un escenario de WoR (filas .scn del pak de la zona) y su dibujo desde una camara real del juego.

Las mallas de escena usan el mismo contenedor que los .skin (cabecera de 128 bytes, tabla de 144 bytes por malla) pero con vertices estaticos de 36 bytes
(posicion float3 en el mundo, resto sin decodificar todavia) y triangulos de 16 bits. Todo en coordenadas del mundo del juego (Y arriba, la banda mira a +Z).
"""
import math, os, pathlib, struct

import numpy as np

import chnk, juego, rb3_pak
from qblib import key

ZONAS = juego.datos() / 'compressed' / 'ZONES'
SHADERS_JUEGO = os.environ.get('STUDIO_SHADERS_JUEGO', '1') == '1'      # vista 3D con los shaders de la MaterialLibrary del juego (shaders_juego.py)
_CACHE = {}
STATS = {}


def _carpetas_mods():
    r"""Carpetas con escenarios agregados: los mods de Mods\Venue y los que importo Ultimate Edition de otros Guitar Hero."""
    m = juego.mods()
    if not m: return []
    m = pathlib.Path(m); return sorted(m.glob('Venue/*/files/zones')) + sorted(m.glob('*/files/data/zones')) + sorted(m.glob('*/files/zones'))


def paks_zona(zona):
    """Todos los paquetes instalados de la zona: el del juego primero, despues los de los mods."""
    n = zona.lower() + '.pak.xen'
    return [x for c in [ZONAS] + _carpetas_mods() for x in c.glob('*.pak.xen') if x.name.lower() == n]


def _pak_zona(zona):
    p = next(iter(paks_zona(zona)), None)
    if p is None: raise FileNotFoundError(zona)
    return p


def fijar_raiz(raiz):
    """Cambia la copia del juego de la que se leen los escenarios."""
    return juego.fijar(raiz)


_ABIERTO = [None, b'']
def abrir_pak(p):
    """El paquete descomprimido; se guarda el ultimo porque para mostrar una sala se lee cuatro veces (malla, camaras, focos y luces)."""
    k = (str(p), p.stat().st_mtime_ns)
    if _ABIERTO[0] != k:
        b = p.read_bytes(); _ABIERTO[:] = [k, chnk.unpack(b) if b[:4] == b'CHNK' else b]
    return _ABIERTO[1]


def trianguladas(idx, tipo):
    """Indices -> triangulos segun el tipo de primitiva de la malla (campo 0x64 del registro): 4 lista, 5 abanico, 6 tira, 13 lista de cuadrilateros (carteles)."""
    if tipo == 13: return np.zeros((0, 3), np.int64)       # carteles (publico, humo, chispas): sus vertices llevan desplazamientos y no posiciones; sin decodificar todavia
    if tipo == 6 and len(idx) >= 3:
        a, b, c = idx[:-2], idx[1:-1], idx[2:]; par = (np.arange(len(a)) % 2 == 0)[:, None]
        t = np.where(par, np.stack([a, b, c], 1), np.stack([b, a, c], 1)); return t[(a != b) & (b != c) & (a != c)]
    if tipo == 5 and len(idx) >= 3: return np.stack([np.full(len(idx) - 2, idx[0]), idx[1:-1], idx[2:]], 1)
    return idx[:len(idx) // 3 * 3].reshape(-1, 3)


def leer_materiales(d):
    """{checksum del material: (plantilla, [checksums de textura])} del bloque de materiales de un .scn/.skin (cabecera en 128, bloques desde 144)."""
    U = lambda o: struct.unpack_from('>I', d, o)[0]; cnt = struct.unpack_from('>H', d, 130)[0]; p = 144; out = {}
    for _ in range(cnt):
        if p + 0x98 > len(d): break
        tam = U(p + 0x94)
        if tam < 0x98 or p + tam > len(d): break
        nt, ot = struct.unpack_from('>2I', d, p + 0x88)
        if nt < 16 and ot + 4 * nt <= tam: out[U(p)] = (U(p + 0x70), [U(p + ot + 4 * k) for k in range(nt)])
        p += tam
    return out


def params_materiales(d):
    """{checksum del material: float32 (n, 4)}: parametros del shader del juego (c0, c1... en orden de registro). Bloque de material: +0x7c offset, +0x80 cantidad."""
    U = lambda o: struct.unpack_from('>I', d, o)[0]; cnt = struct.unpack_from('>H', d, 130)[0]; p = 144; out = {}
    for _ in range(cnt):
        if p + 0x98 > len(d): break
        tam = U(p + 0x94)
        if tam < 0x98 or p + tam > len(d): break
        op, n = U(p + 0x7c), U(p + 0x80)
        if 0 < n <= 16 and op + 16 * n <= tam: out[U(p)] = np.frombuffer(d, '>f4', 4 * n, p + op).astype(np.float32).reshape(n, 4)
        p += tam
    return out


def uv_juego(d, o, v0, nv, paso, lm):
    """Las uv que ve cada texcoord del shader del juego (TC0..TC5) y el alfa del vertice. Ficha: +0x25 juegos de uv (2 bits c/u, 01 = dos float16),
    +0x24 != 0: un juego mas al final con la uv del mapa de luz; +0x28: un nibble por texcoord con el juego que usa (1 = el primero; 0 = sin mapa: todos
    el primero y el del mapa de luz -indice lm de la plantilla- el juego extra). Los juegos son los ultimos bytes del vertice."""
    fmt = d[o + 0x25]; ns = sum(1 for k in range(4) if (fmt >> (2 * k)) & 3); extra = 1 if d[o + 0x24] else 0
    tot = ns + extra
    if tot == 0 or any(((fmt >> (2 * k)) & 3) not in (0, 1) for k in range(4)) or paso - 4 * tot < 16: return None
    raw = np.frombuffer(d, dtype='>u2', count=nv * (paso // 2), offset=v0).reshape(nv, paso // 2)
    c0 = (paso - 4 * tot) // 2
    J = np.nan_to_num(raw[:, c0:c0 + 2 * tot].astype('>u2').view('>f2').astype(np.float32).reshape(nv, tot, 2), nan=0.0, posinf=0.0, neginf=0.0)
    W = struct.unpack_from('>I', d, o + 0x28)[0]; TC = np.zeros((nv, 12), np.float32)
    for k in range(6):
        j = (W >> (4 * k)) & 15
        if W == 0: j = (tot if (extra and k == lm) else 1)
        j = min(max(j, 1), tot) - 1
        TC[:, 2 * k:2 * k + 2] = J[:, j]
    return TC


def alfa_vertices(d, v0, nv, paso, o_ficha=None):
    """Alfa del color de vertice (byte 16 del vertice: ARGB despues de posicion y normal)."""
    if paso < 20: return np.ones(nv, np.float32)
    raw = np.frombuffer(d, np.uint8, nv * paso, v0).reshape(nv, paso)
    flags = (d[o_ficha + 0x27] if o_ficha is not None else 0x78)
    off = 16 if flags & 0x10 else 12                         # sin normal (cielos, 0x68): el color va pegado a la posicion
    return raw[:, off].astype(np.float32) / 255.0


def color_vertices(d, v0, nv, paso, off_uv):
    """Luz horneada del escenario: color ARGB por vertice (rgb 0-1). Esta en distinto byte segun el escenario y el tamano del vertice: se toma el bloque
    de 4 bytes (despues de la posicion y fuera del uv) cuyo alfa vale 255 en la mayoria de los vertices. Sin color: blanco."""
    raw = np.frombuffer(d, np.uint8, nv * paso, v0).reshape(nv, paso); mejor = None
    for off in range(12, paso - 3, 4):
        if off == off_uv: continue
        f = float((raw[:, off] == 255).mean())
        if f >= 0.6 and (mejor is None or f > mejor[0]): mejor = (f, off)
    if mejor is None: return np.ones((nv, 3), np.float32)
    return raw[:, mejor[1] + 1:mejor[1] + 4].astype(np.float32) / 255.0


def nodos_que_no_nacen(filas):
    """Nombres de los nodos del NodeArray de la sala (.qb/.nqb) que el juego NO crea al cargarla (sin la marca createdatstart): andamios, pantallas y
    objetos de momentos que despues prenden los guiones. Sin ellos la sala queda como arranca en el juego."""
    import qbfile
    NOM, CAS = key('name'), key('createdatstart'); out = set(); nacen = set()
    for e, d in filas:
        if e[0] not in (key('.qb'), key('.nqb')): continue
        try: ss = qbfile.read(d)[1]
        except Exception: continue
        for s in ss:
            v = s[3]
            if not (isinstance(v, tuple) and v[0] == 'array'): continue
            for n in v[2]:
                if not (isinstance(n, tuple) and n[0] == 'struct'): continue
                nm = next((x for t, i, x in n[2] if i == NOM), None)
                if nm is None: continue
                if any(i == 0 and x == CAS for t, i, x in n[2]): nacen.add(nm)
                else: out.add(nm)
    if os.environ.get('STUDIO_TODOS_LOS_NODOS') == '1': return set()          # para comparar: dibuja tambien lo que no nace
    return out - nacen


def nodos_level_object(filas, clases=None):
    """{nombre: (giro 3x3, posicion)} de los nodos LevelObject de la sala: sus mallas vienen en coordenadas propias y el juego las pone en 'pos' con
    'orientation' (cuaternion xyz). Las LevelGeometry ya estan en coordenadas de la sala."""
    import qbfile
    NOM, CLS, POS, ORI, LO = key('name'), key('class'), key('pos'), key('orientation'), key('LevelObject'); out = {}
    def vec(x):
        if isinstance(x, tuple) and len(x) >= 4: return np.array([float(v) for v in x[1:4]], float)
        return None
    for e, d in filas:
        if e[0] not in (key('.qb'), key('.nqb')): continue
        try: ss = qbfile.read(d)[1]
        except Exception: continue
        for s_ in ss:
            v = s_[3]
            if not (isinstance(v, tuple) and v[0] == 'array'): continue
            for n in v[2]:
                if not (isinstance(n, tuple) and n[0] == 'struct'): continue
                c = {i: x for t, i, x in n[2]}
                if (c.get(CLS) != LO if clases is None else (clases != 'todas' and c.get(CLS) not in clases)) or NOM not in c: continue
                p = vec(c.get(POS)); q = vec(c.get(ORI))
                if p is None: continue
                R = np.eye(3)
                if q is not None and np.abs(q).max() > 1e-6:
                    x, y, z = q; w = math.sqrt(max(0.0, 1 - x * x - y * y - z * z))
                    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
                out[c[NOM]] = (R, p)
    return out


def ubicar_mallas(d, lo):
    """{indice de malla: (giro, posicion)} de las mallas de la .scn que son de un LevelObject (tabla de objetos como en mallas_ocultas)."""
    if not lo: return {}
    try:
        U = lambda o: struct.unpack_from('>I', d, o)[0]
        esc = (128 + U(132) + 127) // 128 * 128
        n = U(esc + 0x6c); o_obj, o_geo = U(esc + 0x70), U(esc + 0x74); out = {}; g = 0
        for i in range(n):
            o = esc + o_obj + 96 * i
            if U(o + 8) & 0x20: continue
            ini, c = struct.unpack_from('>Ii', d, esc + o_geo + 96 * g + 72); g += 1
            if U(o + 4) in lo and 0 <= c < 4096:
                for m in range(ini, ini + c): out[m] = lo[U(o + 4)]
        return out
    except Exception: return {}


def copias_en_origen(P, F, M, MK):
    """Mallas repetidas (mismo material, misma cantidad de triangulos, mismo lugar) cuyo centro cae en el origen de la sala: piezas que el juego
    acomoda por script en otro lado. Dibujadas tal cual tapan al baterista y al centro del escenario."""
    orden = np.argsort(M, kind='stable'); Ms = M[orden]; cortes = np.flatnonzero(np.diff(Ms)) + 1
    grupos = {}
    for idx in np.split(orden, cortes):
        if not len(idx): continue
        c = P[F[idx]].reshape(-1, 3).mean(0)
        if abs(c[0]) > 0.4 or abs(c[2]) > 0.4: continue
        clave = (len(idx), int(MK[idx[0]]), tuple(np.round(c, 1)))
        grupos.setdefault(clave, []).append(int(M[idx[0]]))
    return {m for v in grupos.values() if len(v) >= 2 for m in v}


def mallas_ocultas(d, sin_nacer):
    """Indices de malla de una .scn que pertenecen a objetos de la escena cuyo nodo no nace al cargar la sala. Tabla de objetos: 96 bytes, nombre en +4,
    banderas en +8 (0x20: sin geometria); tabla de geometrias de 96 bytes con (primera malla, cantidad) en +72."""
    if not sin_nacer: return set()
    try:
        U = lambda o: struct.unpack_from('>I', d, o)[0]
        esc = (128 + U(132) + 127) // 128 * 128
        n = U(esc + 0x6c); o_obj, o_geo = U(esc + 0x70), U(esc + 0x74); out = set(); g = 0
        for i in range(n):
            o = esc + o_obj + 96 * i
            if U(o + 8) & 0x20: continue
            ini, c = struct.unpack_from('>Ii', d, esc + o_geo + 96 * g + 72); g += 1
            if U(o + 4) in sin_nacer and 0 <= c < 4096: out.update(range(ini, ini + c))
        return out
    except Exception: return set()


def leer_scn(d, desde_malla=0, ocultas=(), lm_de=None, extra=None, ubicar=None):
    """(vertices, triangulos, id de malla, uv por vertice, material por triangulo, materiales). UV = dos float16 (byte 28 en los vertices de 36 bytes; en los demas, los ultimos 4 bytes)."""
    U = lambda o: struct.unpack_from('>I', d, o)[0]; H = lambda o: struct.unpack_from('>H', d, o)[0]
    size = U(132); esc = (128 + size + 127) // 128 * 128
    n = U(esc + 0x4c); tabla = U(esc + 0x80); P = []; F = []; M = []; T = []; MK = []; C = []; base = 0
    try: mats = leer_materiales(d)
    except Exception: mats = {}
    for i in range(n):
        o = esc + tabla + i * 144; nv = H(o + 0x7c); nf = H(o + 0x7a)
        if not nv or nf < 3: continue
        if i in ocultas: STATS['sin_nacer'] = STATS.get('sin_nacer', 0) + 1; continue
        v0 = esc + U(o + 0x10) + 32; i0 = esc + U(o + 0x30) + 32
        # el paso entre vertices sale de la distancia entre el bloque de vertices y el de indices (36 en casi todo, otros en mallas con mas datos)
        paso = (i0 - v0 - 32) / float(nv)
        if paso != int(paso) or not 12 <= paso <= 96 or paso % 4: STATS['paso_raro'] = STATS.get('paso_raro', 0) + 1; continue
        paso = int(paso); STATS[paso] = STATS.get(paso, 0) + 1
        if v0 + nv * paso > len(d) or i0 + nf * 2 > len(d): continue
        V = np.frombuffer(d, dtype='>f4', count=nv * (paso // 4), offset=v0).reshape(nv, paso // 4)[:, :3].astype(np.float32)
        I = trianguladas(np.frombuffer(d, dtype='>u2', count=nf, offset=i0).astype(np.int64), U(o + 0x64))
        if not len(I): continue
        if I.max() >= nv or not np.isfinite(V).all() or np.abs(V).max() > 5000: continue
        # mallas con otro tipo de vertice (p. ej. publico o vegetacion) salen como triangulos largos y desordenados: se descartan por su forma
        # WoR/GH5: la ficha empieza con la esfera envolvente de la malla (centro, radio). Si los vertices caen adentro, la lectura es buena (cajas, edificios
        # de pocos poligonos y cielos tienen triangulos tan grandes como la malla y antes se tiraban por la forma); si no, se juzga por la forma.
        esf = np.array(struct.unpack_from('>4f', d, o), np.float32)
        if esf is not None and np.isfinite(esf).all() and esf[3] > 0:
            fuera = np.linalg.norm(V - esf[:3], axis=1) > esf[3] * 1.02 + 0.05
            if fuera.mean() > 0.02: STATS['descartadas'] = STATS.get('descartadas', 0) + 1; continue
        else:
            e1 = np.linalg.norm(V[I[:, 1]] - V[I[:, 0]], axis=1); rad = float(np.linalg.norm(V - V.mean(0), axis=1).max()) + 1e-6
            if len(I) > 4 and float(np.median(e1)) > 0.50 * rad: STATS['descartadas'] = STATS.get('descartadas', 0) + 1; continue
        if ubicar and i in ubicar: R_, t_ = ubicar[i]; V = (V.astype(np.float64) @ R_.T + t_).astype(np.float32)          # LevelObject: a su lugar en la sala
        # UV = dos float16: en los vertices de 36 bytes empiezan en el byte 28 (hay un segundo juego de uv en el 32); en los demas pasos (20, 24, 28, 32, 40, 44, 48)
        # son los ultimos 4 bytes del vertice. Medido por la constancia de la densidad de texel en 8 pasos y mas de 800 mallas; los de paso 16 son carteles sin uv.
        if paso >= 20:
            c = (28 if paso == 36 else paso - 4) // 2
            raw = np.frombuffer(d, dtype='>u2', count=nv * (paso // 2), offset=v0).reshape(nv, paso // 2)
            uv = raw[:, c:c + 2].astype('>u2').view('>f2').astype(np.float32).reshape(nv, 2)
            uv = np.nan_to_num(uv, nan=0.0, posinf=0.0, neginf=0.0)
        else: uv = np.zeros((nv, 2), np.float32)
        if extra is not None:                                   # shaders del juego: uv por texcoord y alfa del vertice
            try: tcj = uv_juego(d, o, v0, nv, paso, lm_de(mats.get(U(o + 0x50), (0,))[0]) if lm_de else 5)
            except Exception: tcj = None
            if tcj is None: tcj = np.tile(uv, (1, 6))
            extra.setdefault('TC', []).append(tcj); extra.setdefault('A', []).append(alfa_vertices(d, v0, nv, paso, o))
        C.append(color_vertices(d, v0, nv, paso, (28 if paso == 36 else paso - 4) if paso >= 20 else -1))
        P.append(V); F.append(I + base); M.append(np.full(len(I), desde_malla + i, np.int32)); T.append(uv); MK.append(np.full(len(I), U(o + 0x50) if paso >= 20 else 0, np.uint32)); base += nv
    if not P: return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64), np.zeros(0, np.int32), np.zeros((0, 2), np.float32), np.zeros(0, np.uint32), mats, np.zeros((0, 3), np.float32)
    return np.concatenate(P), np.concatenate(F), np.concatenate(M), np.concatenate(T), np.concatenate(MK), mats, np.concatenate(C)


def cargar(zona):
    """(vertices, triangulos, id de malla por triangulo) de todo el escenario."""
    if zona in _CACHE: return _CACHE[zona]
    p = _pak_zona(zona)
    b = abrir_pak(p)
    P = []; F = []; M = []; base = 0; filas = rb3_pak.filas(b); sn = nodos_que_no_nacen(filas); lo = nodos_level_object(filas) if os.environ.get('STUDIO_UBICAR', '1') == '1' else {}
    for e, d in [r for r in filas if r[0][0] == key('.scn')]:
        try: p_, f_, m_ = leer_scn(d, 1000 * len(P), mallas_ocultas(d, sn), ubicar=ubicar_mallas(d, lo))[:3]
        except Exception: continue
        if not len(p_): continue
        P.append(p_); F.append(f_ + base); M.append(m_); base += len(p_)
    _CACHE[zona] = (np.concatenate(P), np.concatenate(F), np.concatenate(M)); return _CACHE[zona]


def cargar_completo(zona, texturas=True):
    """dict: P (vertices), F (triangulos), M (malla), UV, MK (material por triangulo), mats, tex {checksum: RGBA uint8}, difusa {material: textura de color}."""
    clave = (zona, 'completo', texturas)
    if clave in _CACHE: return _CACHE[clave]
    p = _pak_zona(zona)
    b = abrir_pak(p); filas = rb3_pak.filas(b); P = []; F = []; M = []; T = []; MK = []; mats = {}; base = 0
    C = []; sn = nodos_que_no_nacen(filas); lo = nodos_level_object(filas) if os.environ.get('STUDIO_UBICAR', '1') == '1' else {}
    SJ = None
    if texturas and SHADERS_JUEGO:
        try:
            import shaders_juego as SJ; SJ.biblioteca()
        except Exception as ex: SJ = None; STATS['shaders_juego'] = repr(ex)
    lm_cache = {}

    def lm_de(tpl):
        if tpl not in lm_cache:
            m = SJ.biblioteca().material(tpl) if SJ else None
            lm_cache[tpl] = SJ.lm_indice(m[1]) if m else 5
        return lm_cache[tpl]
    TCs = []; As = []; params = {}
    for e, d in [r for r in filas if r[0][0] == key('.scn')]:
        ex_ = {} if SJ else None
        try: p_, f_, m_, t_, k_, ms, c_ = leer_scn(d, 1000 * len(P), mallas_ocultas(d, sn), lm_de if SJ else None, ex_, ubicar_mallas(d, lo))
        except Exception: continue
        if not len(p_): continue
        P.append(p_); F.append(f_ + base); M.append(m_); T.append(t_); MK.append(k_); C.append(c_); mats.update(ms); base += len(p_)
        if SJ:
            TCs.append(np.concatenate(ex_['TC'])); As.append(np.concatenate(ex_['A']))
            try: params.update(params_materiales(d))
            except Exception: pass
    res = dict(P=np.concatenate(P), F=np.concatenate(F), M=np.concatenate(M), UV=np.concatenate(T), MK=np.concatenate(MK), C=np.concatenate(C), mats=mats, tex={}, difusa={}, especular={}, normales={})
    try:                                                                  # copias exactas apiladas en el centro de la sala: objetos que el juego ubica por script (no van ahi)
        sobra = copias_en_origen(res['P'], res['F'], res['M'], res['MK']) if os.environ.get('STUDIO_COPIAS', '1') == '1' else set()
        if sobra:
            q = ~np.isin(res['M'], list(sobra)); res['F'] = res['F'][q]; res['M'] = res['M'][q]; res['MK'] = res['MK'][q]
    except Exception: pass
    res['juego'] = {}
    if SJ and TCs: res['TC'] = np.concatenate(TCs); res['A'] = np.concatenate(As)
    if texturas:
        import texturas as TX
        disp = {}
        for e, dt in [r for r in filas if r[0][0] == key('.tex')]:
            for k, v in TX.entradas(dt).items(): disp[k] = (dt, v)
        # texturas compartidas por todos los modelos (sombreado, especular, mascaras): viven en compressed\PAK\global_model_tex.pak.xen
        try:
            gb = (pathlib.Path(ZONAS).parent / 'PAK' / 'global_model_tex.pak.xen').read_bytes(); gb = chnk.unpack(gb) if gb[:4] == b'CHNK' else gb
            for e, dt in [r for r in rb3_pak.filas(gb) if r[0][0] == key('.tex')]:
                for k, v in TX.entradas(dt).items(): disp.setdefault(k, (dt, v))
        except Exception: pass
        lisas = {}

        def lisa(k):
            """Textura chica de un solo color (los blancos de relleno de 32x32 que el motor usa en la ranura del mapa de luz o del video)."""
            if k not in lisas:
                dt, (w, h, fm, off, ln) = disp[k]; lisas[k] = False
                if w * h <= 64 * 64:
                    try: im = TX.decodificar(dt, w, h, fm, off); lisas[k] = bool(np.ptp(im[..., :3].reshape(-1, 3), axis=0).max() <= 4)
                    except Exception: pass
            return lisas[k]
        res['solo_video'] = set()
        for mk, (tpl, tx) in mats.items():
            # difusa: slot 1 primero, luego 0, 2, 3 (solo DXT1/DXT5). Un blanco liso de relleno solo vale si no hay otra textura de color en el material.
            cand = [tx[s] for s in (1, 0, 2, 3) if s < len(tx) and tx[s] in disp and disp[tx[s]][1][2] in TX.COLOR]
            buenas = [k for k in cand if not lisa(k)]
            if buenas or cand: res['difusa'][mk] = (buenas or cand)[0]
            if cand and not buenas: res['solo_video'].add(mk)
            if mk not in res['difusa']:
                # sin color comprimido: textura de un canal (cielos y degradados). Solo en superficies enormes (cupulas de cielo, a mas de 40 m del centro):
                # en las chicas (la cupula del escenario de Egypt) salen negras, asi que ahi se deja el color liso.
                for slot in (1, 0, 2, 3):
                    if slot < len(tx) and tx[slot] in disp and disp[tx[slot]][1][2] == 0 and disp[tx[slot]][1][0] >= 64:
                        tri = res['F'][res['MK'] == mk]
                        if len(tri) and float(np.abs(res['P'][tri.ravel()]).max()) > 40.0: res['difusa'][mk] = tx[slot]
                        break
            # especular: slot 2 (DXT1/DXT5)
            if 2 < len(tx) and tx[2] in disp and disp[tx[2]][1][2] in (1, 5):
                res['especular'][mk] = tx[2]
            # normales: slot 0 (ATI2 formato 6)
            if 0 < len(tx) and tx[0] in disp and disp[tx[0]][1][2] == 6:
                res['normales'][mk] = tx[0]
        # shaders del juego: plantilla conocida en la MaterialLibrary -> todas sus texturas (en orden de sampler) y sus parametros
        if SJ:
            lib = SJ.biblioteca()
            for mk, (tpl, tx) in mats.items():
                m = lib.material(tpl)
                if m is None: continue
                ns = 1 + max([ri for n_, rs, ri, rc in m[0].ctab if rs == 3] or [-1])
                ks = [tx[s] if s < len(tx) and tx[s] in disp else 0 for s in range(min(ns, 8))]
                res['juego'][mk] = (tpl, ks, params.get(mk, np.zeros((0, 4), np.float32)))
        # decodificar todas las texturas unicas (difusa, especular, normales)
        todas = set(res['difusa'].values()) | set(res['especular'].values()) | set(res['normales'].values())
        todas |= {k for tpl, ks, pa in res['juego'].values() for k in ks if k}
        for k in todas:
            dt, (w, h, fm, off, ln) = disp[k]
            try:
                img = TX.decodificar(dt, w, h, fm, off)
                res['tex'][k] = img
            except Exception: pass
    # Superficies que en el juego muestran una textura dinamica (pantallas de video / tarjetas de luz): su textura estatica es el blanco de 32x32 compartido
    # (d729d3b1). Sin esa textura dinamica salen como un cuadrado gris liso en medio del escenario, asi que no se dibujan.
    # (Solo si el material no trae otra textura de color: en muchos la ranura 1 es ese blanco y el color real esta en la 0.)
    res['ocultas'] = {mk for mk, t in res['difusa'].items() if t == 0xd729d3b1 and mk in res.get('solo_video', ())}
    # Esferas de ~30 m con la plantilla 2fbf581b y una textura negra (Egypt, Modular): no son parte del escenario del juego, se leen de mas al portar la zona.
    res['ocultas'] |= {mk for mk, (tpl, tx) in mats.items() if tpl == 0x2fbf581b}
    # Planos de resplandor (los mismos que tapaban The Forum): vienen en el origen y el juego los pone aparte como destello; aca tapaban al baterista.
    res['ocultas'] |= {mk for mk, (tpl, tx) in mats.items() if tpl in (0x9893d156, 0x379bed00)}
    _CACHE[clave] = res; return res


def luces_zona(zona):
    """Focos del escenario: nodos de clase a0e52802 del qb de la zona (posicion, giro, alcance y angulos del cono). [dict(pos, dir, rango, ang, ang_int)]."""
    clave = (zona, 'luces')
    if clave in _CACHE: return _CACHE[clave]
    import mk_camaras_juego as MK
    MK.ZONAS = ZONAS
    S = MK.secciones_zona(zona); focos = []
    def walk(v):
        if isinstance(v, tuple) and v and v[0] == 'array':
            for x in v[2]: walk(x)
        elif isinstance(v, tuple) and v and v[0] == 'struct':
            d = MK.campos(v)
            if isinstance(d.get(key('class')), int) and MK.U(d[key('class')]) == 0xa0e52802 and key('pos') in d and key('orientation') in d:
                focos.append(dict(pos=MK.vec(d[key('pos')]), q=MK.vec(d[key('orientation')]), rango=MK.num(d.get(0x152e5a8e, 20)), ang=MK.num(d.get(0x7b9ea9f2, 30)), ang_int=MK.num(d.get(0xb74c7cec, 10))))
            for t, i, x in v[2]:
                if isinstance(x, tuple): walk(x)
    for v in S.values(): walk(v)
    focos = [x for x in focos if x['pos'][1] >= 3.0]        # los de a ras del piso (giro nulo) son otra cosa; los que cuelgan de las estructuras apuntan hacia abajo
    if focos:
        import camara_real as CR
        for x in focos: x['dir'] = -CR.mat_q(x['q'])[:, 1]       # el cono sale por el eje -Y del nodo (en los datos ese eje apunta al escenario: y medio -0,64)
    _CACHE[clave] = focos; return focos


def estados_luz(zona):
    """Estados de luz del .snp de la zona: {'colores': {nombre: (r,g,b)}, 'ambientes': {hash: (r,g,b) medio de los focos}}.
    Bloque = hash en +0x10, items en +0x20; 1520 bytes = color forzado (RGB en las palabras 3-5 del item 0); 18496 bytes = ambiente (RGB de cada foco en +0x5c de su registro de 144 bytes)."""
    clave = (zona, 'snp')
    if clave in _CACHE: return _CACHE[clave]
    import struct
    out = {'colores': {}, 'ambientes': {}}
    try:
        p = _pak_zona(zona); b = abrir_pak(p)
        d = [x for e, x in rb3_pak.filas(b) if e[0] == key('.snp')][0]; n = struct.unpack_from('>I', d, 4)[0]; base = 0x104
        rel = [0] + [struct.unpack_from('>I', d, 24 + 4 * i)[0] for i in range(n)]; U = lambda o: struct.unpack_from('>I', d, o)[0]; Fl = lambda o: struct.unpack_from('>f', d, o)[0]
        nombres = {0x073df0ab: 'azul', 0x8f090763: 'verde', 0xfaa0b3e9: 'magenta', 0x26bd8866: 'apagado', 0x574aeda0: 'naranja', 0xa00a2e3e: 'violeta', 0xf7608aaa: 'rojo', 0x1d5c24e6: 'blanco', 0x9a8bb047: 'amarillo'}
        for i, r in enumerate(rel):
            a = base + r; e = base + (rel[i + 1] if i + 1 < len(rel) else len(d) - base); h = U(a + 0x10)
            if e - a == 1520 and h in nombres: out['colores'][nombres[h]] = tuple(max(0.0, min(1.0, Fl(a + U(a + 0x20) + 12 + 4 * k))) for k in range(3))
            elif e - a == 18496:
                cols = []
                for k in range(U(a + 0x14)):
                    o = a + U(a + 0x20 + 4 * k); nx = a + U(a + 0x20 + 4 * (k + 1)) if k + 1 < U(a + 0x14) else e
                    if nx - o == 144 and U(o + 0x4c) == 0x1010000: cols.append([Fl(o + 0x5c + 4 * j) for j in range(3)])
                if cols: out['ambientes'][h] = tuple(float(max(0.0, min(1.0, sum(c[j] for c in cols) / len(cols)))) for j in range(3))
    except Exception: pass
    _CACHE[clave] = out; return out


def rasterizar(P, F, M, vista, W, H, fondo=(20, 18, 30), ids=False):
    """Imagen RGB (H, W, 3) del escenario visto desde `vista` (camara_real.Vista), con buffer de profundidad. Sombreado plano, un color por malla."""
    X, Y, Z = vista.proyectar(P); ok = (Z[F] > 0.15).all(1); tri = F[ok]; mid = M[ok]
    x0 = (X[tri] - vista.rect.left()).astype(np.float64); y0 = (Y[tri] - vista.rect.top()).astype(np.float64); z0 = Z[tri].astype(np.float64)
    fin = np.isfinite(x0).all(1) & np.isfinite(y0).all(1)
    N = np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]]); N /= (np.linalg.norm(N, axis=1, keepdims=True) + 1e-9)
    luz = 0.35 + 0.65 * np.abs(N @ np.array([0.35, 0.8, 0.3])); tint = np.random.RandomState(7).randint(110, 255, (4096, 3)); col = (tint[(mid // 7) % 4096] * luz[:, None]).astype(np.uint8)
    area = (x0[:, 1] - x0[:, 0]) * (y0[:, 2] - y0[:, 0]) - (x0[:, 2] - x0[:, 0]) * (y0[:, 1] - y0[:, 0])
    vis = fin & (np.abs(area) > 1e-3) & (x0.max(1) > 0) & (x0.min(1) < W) & (y0.max(1) > 0) & (y0.min(1) < H)
    x0, y0, z0, area, col, mid = x0[vis], y0[vis], z0[vis], area[vis], col[vis], mid[vis]
    mnx = np.clip(np.floor(x0.min(1)), 0, W - 1).astype(np.int64); mxx = np.clip(np.ceil(x0.max(1)), 0, W - 1).astype(np.int64)
    mny = np.clip(np.floor(y0.min(1)), 0, H - 1).astype(np.int64); mxy = np.clip(np.ceil(y0.max(1)), 0, H - 1).astype(np.int64)
    ancho = np.maximum(mxx - mnx, mxy - mny) + 1
    zb = np.full(H * W, np.inf); cb = np.zeros((H * W, 3), np.uint8); cb[:] = fondo; ib = np.full(H * W, -1, np.int64)
    cand_i = []; cand_z = []; cand_t = []
    def emitir(idx_tri, gx, gy):
        """Pixeles (gx, gy) de cada triangulo idx_tri (matrices n x k): los que caen dentro, con su profundidad."""
        xa, xb, xc = (x0[idx_tri, j][:, None] for j in range(3)); ya, yb, yc = (y0[idx_tri, j][:, None] for j in range(3)); ar = area[idx_tri][:, None]
        px = gx + 0.5; py = gy + 0.5
        w0 = ((xb - px) * (yc - py) - (xc - px) * (yb - py)) / ar; w1 = ((xc - px) * (ya - py) - (xa - px) * (yc - py)) / ar; w2 = 1 - w0 - w1
        m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (gx >= 0) & (gx < W) & (gy >= 0) & (gy < H)
        zz = 1.0 / (w0 / z0[idx_tri, 0][:, None] + w1 / z0[idx_tri, 1][:, None] + w2 / z0[idx_tri, 2][:, None]); k = np.nonzero(m)
        cand_i.append((gy[k] * W + gx[k]).astype(np.int64)); cand_z.append(zz[k]); cand_t.append(idx_tri[k[0]])
    for lado in (4, 8, 16, 32):                                                   # triangulos chicos: todos a la vez por clases de tamano
        sel = np.nonzero((ancho <= lado) & (ancho > lado // 2 if lado > 4 else ancho >= 1))[0]
        if not len(sel): continue
        for a in range(0, len(sel), 20000):
            s = sel[a:a + 20000]; ox, oy = np.meshgrid(np.arange(lado), np.arange(lado)); emitir(s, mnx[s][:, None] + ox.ravel()[None, :], mny[s][:, None] + oy.ravel()[None, :])
    for t in np.nonzero(ancho > 32)[0]:                                           # los grandes (pisos, paredes): uno por uno
        gx, gy = np.meshgrid(np.arange(mnx[t], mxx[t] + 1), np.arange(mny[t], mxy[t] + 1)); emitir(np.array([t]), gx.reshape(1, -1), gy.reshape(1, -1))
    if cand_i:
        I = np.concatenate(cand_i); Zc = np.concatenate(cand_z); T = np.concatenate(cand_t)
        np.minimum.at(zb, I, Zc); gana = Zc <= zb[I] + 1e-9; cb[I[gana]] = col[T[gana]]; ib[I[gana]] = mid[T[gana]]
    return (cb.reshape(H, W, 3), ib.reshape(H, W)) if ids else cb.reshape(H, W, 3)


def _caja(c, s):
    """Caja (8 vertices, 12 triangulos) centrada en c con medio tamano s."""
    x, y, z = s; v = np.array([[sx * x, sy * y, sz * z] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], np.float32) + c
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], np.int64)
    return v, f


def _cilindro(a, b, r0, r1, lados=8):
    """Cilindro (sin tapas) de a a b con radio r0 abajo y r1 arriba."""
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32); d = b - a; d /= (np.linalg.norm(d) + 1e-9)
    u = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0]); u /= np.linalg.norm(u); w = np.cross(d, u)
    ang = np.linspace(0, 2 * math.pi, lados, endpoint=False); anillo = np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * w
    v = np.concatenate([a + anillo * r0, b + anillo * r1]).astype(np.float32)
    f = [];
    for k in range(lados):
        k2 = (k + 1) % lados; f += [[k, k2, lados + k2], [k, lados + k2, lados + k]]
    return v, np.array(f, np.int64)


def _esfera(c, r, lados=8, pisos=5):
    v = []; f = []
    for i in range(pisos + 1):
        t = math.pi * i / pisos
        for k in range(lados):
            p_ = 2 * math.pi * k / lados; v.append([c[0] + r[0] * math.sin(t) * math.cos(p_), c[1] + r[1] * math.cos(t), c[2] + r[2] * math.sin(t) * math.sin(p_)])
    for i in range(pisos):
        for k in range(lados):
            a = i * lados + k; b = i * lados + (k + 1) % lados; f += [[a, b, b + lados], [a, b + lados, a + lados]]
    return np.array(v, np.float32), np.array(f, np.int64)


def _persona(alto, ropa, piel, rnd):
    """Figura simple de una persona de pie en el origen, mirando a -Z: piernas, torso, brazos y cabeza redondeados. (P, F, color por vertice)"""
    e = alto / 1.75; partes = []
    def poner(vf, col): partes.append((vf[0] * e, vf[1], col))
    pierna = ropa * 0.55
    for x in (-0.09, 0.09): poner(_cilindro((x, 0, 0), (x * 1.1, 0.86, 0), 0.06, 0.085), pierna)
    poner(_cilindro((0, 0.84, 0), (0, 1.42, 0), 0.17, 0.2), ropa)
    poner(_cilindro((0, 1.42, 0), (0, 1.5, 0), 0.2, 0.06), ropa)
    arriba = rnd.rand() < 0.35                                         # algunos con el brazo arriba, como en el juego
    poner(_cilindro((-0.23, 1.4, 0), (-0.27, 0.86, 0.02), 0.05, 0.04), ropa)
    poner(_cilindro((0.23, 1.4, 0), (0.3, 2.0, -0.1) if arriba else (0.27, 0.86, 0.02), 0.05, 0.04), ropa)
    poner(_esfera((0, 1.62, -0.01), (0.095, 0.12, 0.105)), piel)
    P, F, C = [], [], []; n = 0
    for v, f, col in partes: P.append(v); F.append(f + n); C.append(np.repeat(np.array(col, np.float32)[None], len(v), 0)); n += len(v)
    return np.concatenate(P), np.concatenate(F), np.concatenate(C)


def publico(zona, centro=None):
    """(P, F, color por vertice) del publico: una figura en cada sombra redonda del piso (decals sin material, uno por persona) mirando al escenario.
    Los modelos de verdad (.skin del pak de la zona) usan otro formato que todavia no se lee: es una aproximacion para los planos abiertos."""
    clave = (zona, 'publico')
    if clave in _CACHE: return _CACHE[clave]
    r = cargar_completo(zona, texturas=False); m = r['MK'] == 0
    if centro is None: centro = np.zeros(3)
    rnd = np.random.RandomState(abs(hash(zona)) % (2 ** 31)); P, F, C = [], [], []; n = 0
    ropa = np.array([[0.12, 0.12, 0.14], [0.22, 0.2, 0.18], [0.08, 0.09, 0.16], [0.3, 0.08, 0.08], [0.16, 0.22, 0.28], [0.35, 0.34, 0.32], [0.1, 0.18, 0.1]], np.float32) * 0.6          # el publico del juego es una masa oscura
    piel = np.array([[0.85, 0.66, 0.52], [0.7, 0.5, 0.38], [0.5, 0.34, 0.24], [0.92, 0.76, 0.64]], np.float32) * 0.7
    for mid in np.unique(r['M'][m]):
        lugar = r['P'][r['F'][(r['M'] == mid) & m]].reshape(-1, 3).mean(0)
        p, f, c = _persona(rnd.uniform(1.6, 1.88), ropa[rnd.randint(len(ropa))] * rnd.uniform(0.8, 1.2), piel[rnd.randint(len(piel))], rnd)
        d = np.array(centro, float) - lugar; ang = math.atan2(-d[0], -d[2]) + rnd.uniform(-0.25, 0.25)            # de frente al escenario
        ca, sa = math.cos(ang), math.sin(ang); R = np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]], np.float32)
        P.append(p @ R.T + lugar.astype(np.float32)); F.append(f + n); C.append(c); n += len(p)
    res = (np.concatenate(P), np.concatenate(F), np.concatenate(C)) if P else (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64), np.zeros((0, 3), np.float32))
    _CACHE[clave] = res; return res
