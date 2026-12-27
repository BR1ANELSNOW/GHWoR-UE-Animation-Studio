"""Clases de clip de World Tour -> WoR (R49, 13/11/2026). Reproduce lo que hacen los ports "GHWT Missing Exports".

El `performance` de una cancion de World Tour ya trae sus eventos de cuerpo (tipo BODY, 0x1de43a7): cada uno dice "toca el
clip <clase> entre el cuadro A y el B". La clase (rol -> .ska, camaras...) NO esta en el pak de la cancion: vive en un documento
QB global del juego (qb.pak, 0xe7a6db30, 793 clases). Los ports copian cada clase referenciada dentro del QB de la cancion, en
el formato de WoR, y dejan los eventos de WT tal cual. Asi la banda hace exactamente lo que hacia en World Tour.

Clase de WT:   {182f13ec: {rol: ska}, 805ee7da: {rol: nombre}, 130b39d7: {rol: constantes}, 94a0d895: [camaras], af75e3aa: n}
Clase de WoR:  {c5d6bef1: [evento por rol], 94a0d895: [camaras con indice], 65c1ecd3: []}
  evento: {a1dc81f9 rol, 3b8011e6 nombre ('guitarist_start'...), 98549ba4 ska, 289bdeeb inicio, 39e03f6d fin (cuadros, los del
           evento BODY que la usa), dd8d1e1f 1, dc908ab8/269fb7db y 55cc895e/d8611ec5/0d80e8bb constantes}
Verificado contra los 51 ports: 668 de 694 clases coinciden en contenido con una clase global; el nombre de rol es identico.
"""
import pathlib, struct, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / 'vendor'))          # copia del Studio (la original esta en tools/herramientas)
import qbfile
from qblib import key

# ids de campo
TIME, KIND, PARAMS = 0x906b67ba, 0xa6d2d890, 0x7031f10c
BODY, CLIPKEY, START, END, FLAG = 0x01de43a7, 0x52dfeb98, 0x289bdeeb, 0x39e03f6d, 0xdd8d1e1f
C_ROLEKEYS, C_ROLENAMES, C_CONSTS, C_CAMS = 0x182f13ec, 0x805ee7da, 0x130b39d7, 0x94a0d895
OUT_EVENTS, OUT_CAMS, OUT_EXTRA = 0xc5d6bef1, 0x94a0d895, 0x65c1ecd3
ROL_ID, ROL_NOMBRE, SKA_KEY = 0xa1dc81f9, 0x3b8011e6, 0x98549ba4
CAM_INDICE, CAM_NOMBRE, CAM_KEY = 0x53f1df98, 0xa1dc81f9, 0x98549ba4
K_A, K_B, K_C, K_D, K_E = 0xdc908ab8, 0x269fb7db, 0x55cc895e, 0xd8611ec5, 0x0d80e8bb
# roles de la banda y su nombre por defecto / constante por defecto (cuando la clase de WT no los trae)
ROLES = {0x3ac1877c: 'guitarist_start', 0x6e965b60: 'bassist_start', 0xc2a28080: 'vocalist_start', 0x4570735d: 'drummer_start'}
CONST_ROL = {'guitarist_start': 0xbdc53cf2, 'bassist_start': 0xfbf730f6, 'vocalist_start': 0xfbf730f6, 'drummer_start': 0xbdc53cf2}
CONST_ID = {0x3ac1877c: 0xbdc53cf2, 0x6e965b60: 0xbdc53cf2, 0xc2a28080: 0xfbf730f6}   # guitarra, bajo, voz (ports: 407 de 407 sin constantes propias)
CONST_2 = 0x0203b372                       # valor habitual del segundo grupo
TRAD = {0xd443a2bc: 0xd43297cf, 0xf649d637: 0x0203b372}      # constantes de WT -> WoR (observadas en los ports)
INIT = 0x0da14a2e                          # evento "inicializar rol" que los ports ponen al comienzo (tiempo 0)
DOC_GLOBAL = 0xe7a6db30

# tipos de item (codigo de tipo qbfile)
T_INT, T_KEY, T_STR, T_STRUCT, T_ARRAY = 65792, 68864, 66304, 68096, 68608


def _d(items): return {i: v for t, i, v in items}


def cargar_doc_global(raiz_wt):
    """Documento qb global de WT con las clases. raiz_wt: carpeta con pak/qb.pak.xen y pak/qb.pab.xen (360: DATA/compressed; PC: DATA)."""
    from chnk import unpack
    import rb3_pak, struct
    def entries(b):
        out = []
        for off in range(0, len(b) - 31, 32):
            e = list(struct.unpack_from('>8I', b, off))
            if e[0] in rb3_pak.END: return out, e
            out.append((off, e))
        return out, None
    r = pathlib.Path(raiz_wt)
    def leer(n):
        b = (r / 'pak' / n).read_bytes(); return unpack(b) if b[:4] == b'CHNK' else b
    pak, pab = leer('qb.pak.xen'), leer('qb.pab.xen')
    for off, e in entries(pak)[0]:
        if e[0] == key('.qb') and e[4] == DOC_GLOBAL: return pab[e[1]:e[1] + e[2]]
    raise ValueError('no esta el documento global de clases en ' + str(r))


def indice_clases(doc):
    """{id de clase: estructura (formato qbfile)} de todas las clases del documento global."""
    base = struct.unpack_from('>I', doc, 4)[0] - 8          # el documento esta relocado
    buf = bytes(base) + doc
    f = struct.pack('>I', DOC_GLOBAL); h = bytes.fromhex('00200a00')
    out = {}; i = doc.find(h)
    while i >= 0:
        if doc[i + 8:i + 12] == f:
            try: out[struct.unpack_from('>I', doc, i + 4)[0]] = qbfile.Reader(buf).value(qbfile.STRUCT, struct.unpack_from('>I', doc, i + 12)[0])
            except Exception: pass
        i = doc.find(h, i + 4)
    return out


def convertir_clase(cid, st, ventana):
    """Clase de WT (struct) -> clase de WoR (struct). ventana = (inicio, fin) en cuadros, del evento BODY que la usa."""
    c = _d(st[2])
    claves = _d(c[C_ROLEKEYS][2]) if C_ROLEKEYS in c else {}
    nombres = _d(c[C_ROLENAMES][2]) if C_ROLENAMES in c else {}
    consts = _d(c[C_CONSTS][2]) if C_CONSTS in c else {}
    camaras = c[C_CAMS][2] if C_CAMS in c else []
    cam_txt = ''.join(_d(x[2])[CAM_NOMBRE].decode(errors='replace') for x in camaras[:1]) if camaras else ''
    eventos = []
    for rol, ska in claves.items():
        rol &= 0xffffffff
        nom = nombres.get(rol)
        if not isinstance(nom, bytes):
            nom = (ROLES.get(rol) or 'guitarist_start').encode()      # el id del rol manda (3ac1877c guitarra, 6e965b60 bajo, ...)
            if rol not in ROLES:
                if 'SING' in cam_txt: nom = b'vocalist_start'
                elif 'BASS' in cam_txt: nom = b'bassist_start'
                elif 'GUIT' in cam_txt: nom = b'guitarist_start'
        k = _d(consts[rol][2]) if rol in consts and isinstance(consts[rol], tuple) else {}
        if rol == 0x4570735d: continue                 # los ports nunca ponen al baterista en una clase (verificado en los 51)
        base = CONST_ID.get(rol, 0xfbf730f6)           # la constante va por id de rol, no por el nombre del anclaje
        a = (k.get(K_A) or base) & 0xffffffff; b = (k.get(K_B) or a) & 0xffffffff
        cc, dd, ee = [TRAD.get((k.get(x) or CONST_2) & 0xffffffff, (k.get(x) or CONST_2) & 0xffffffff) for x in (K_C, K_D, K_E)]
        eventos.append(('struct', 256, [(T_KEY, ROL_ID, rol), (T_STR, ROL_NOMBRE, nom), (T_KEY, SKA_KEY, ska & 0xffffffff),
                                        (T_INT, START, ventana[0]), (T_INT, END, ventana[1]), (T_INT, FLAG, 1),
                                        (T_KEY, K_A, a), (T_KEY, K_B, b), (T_KEY, K_C, cc), (T_KEY, K_D, dd), (T_KEY, K_E, ee)], 0))
    cams = []
    for n, x in enumerate(camaras):
        cx = _d(x[2])
        cams.append(('struct', 256, [(T_INT, CAM_INDICE, n), (T_STR, CAM_NOMBRE, cx[CAM_NOMBRE]), (T_KEY, CAM_KEY, cx[CAM_KEY] & 0xffffffff)], 0))
    return ('struct', 256, [(T_ARRAY, OUT_EVENTS, ('array', T_STRUCT, eventos, None, 0)),
                            (T_ARRAY, OUT_CAMS, ('array', T_STRUCT, cams, None, 0)),
                            (T_ARRAY, OUT_EXTRA, ('array', 65536, [], 0, 0))], 0)


def claves_ska(clase_wor):
    return [_d(e[2])[SKA_KEY] & 0xffffffff for e in _d(clase_wor[2])[OUT_EVENTS][2]]


def eventos_body(perf_array):
    """[(indice, id de clase, inicio, fin)] de los eventos BODY de un array `performance`."""
    out = []
    for n, st in enumerate(perf_array[2]):
        x = _d(st[2])
        if (x.get(KIND, 0) & 0xffffffff) == BODY:
            p = _d(x[PARAMS][2]); out.append((n, p.get(CLIPKEY, 0) & 0xffffffff, p.get(START), p.get(END)))
    return out


def nuevo_id(sid, cid):
    return key('%s_playclip_%08x' % (sid, cid))


# ---------------------------------------------------------------------------------------------------------------
# Inyeccion en el pak de origen de WT
CACHE = None          # lo fija indice_global (datos_juego.cache)


def indice_global():
    import os, pickle
    import datos_juego
    CACHE = datos_juego.cache() / 'wt_clases_idx.pkl'
    if CACHE.is_file():
        try: return pickle.load(open(CACHE, 'rb'))
        except Exception: pass
    import datos_juego
    wt = datos_juego.carpeta('Guitar Hero World Tour')
    cand = [str(datos_juego.comprimidos(wt))] if wt else []
    idx, ult = None, None
    for raiz in cand:
        try: idx = indice_clases(cargar_doc_global(raiz)); break
        except Exception as ex: ult = ex
    if idx is None: raise ValueError('No se pudo leer la biblioteca de clases de WT: %r' % ult)
    pickle.dump(idx, open(CACHE, 'wb'), protocol=4)
    return idx
