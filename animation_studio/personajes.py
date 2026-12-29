"""Personajes de Warriors of Rock para la vista 3D del Studio, leidos de la copia del juego del usuario y de sus mods.

El Studio no trae ninguno. La lista sale del propio juego: el qb 15be7b86 tiene una ficha por atuendo (malla, esqueleto, esqueleto de baterista, cuerpo
de hombre o de mujer) y el qb 348e7ed8 una por personaje (nombre y atuendo con el que arranca). Los mods de Mods/Characters traen las mismas fichas
en su qb.delta y sus archivos en cas_pieces.pak/.pab. Los que importa Ultimate Edition de otros Guitar Hero vienen en cas_imported_<juego>.pak/.pab, con su ficha en un .txt. Los materiales dicen que textura es el color (ranura 1) y el .tex trae las imagenes (texturas.py).
"""
import pathlib, pickle, re, struct, zlib, datetime

import numpy as np

import chnk, judy, juego, texturas as TX, escenario as ES
from qblib import key

BS = chr(92)
_CACHE = {}
_INDICE = {}
_FICHAS = None
_ERRORES = []
MODS = None                      # carpeta Mods (si se conoce)
FICHA_ATUENDOS, TABLA_ATUENDOS, FICHA_BANDA, TABLA_BANDA = 0x15be7b86, 0x67dcc463, 0x348e7ed8, 0x8573b2e0
ID, MALLA, ESQUELETO, ESQ_BATERIA, CUERPO, MUJER = 0x4bb2084e, 0x1e90c5a9, 0x3ba2961d, 0xabea9fcf, 0, 0xc833c263
NOMBRE_ATUENDO, NOMBRE_BANDA, ASPECTO, PIEZA_CUERPO = 2012518408, 1855619665, 1431076207, 0x67dcc463
# los nombres internos de los rockeros: dan una clave legible y siempre igual a cada atuendo
FAMILIAS = ('Judy', 'Johnny', 'Pandora', 'Axel', 'Lars', 'Casey', 'Izzy', 'Eddie', 'Clive', 'NewMale', 'Arthas', 'Minotaur', 'Demigod', 'FrankenRocker')


def datos_juego():
    """Carpeta 'data' del juego."""
    return juego.datos()


def olvidar():
    global _FICHAS, _GLOB, _PROPIOS
    _CACHE.clear(); _INDICE.clear(); _ERRORES.clear(); _FICHAS = None; _GLOB = None; _PROPIOS = None


def ruta_log():
    return juego.AJUSTES.parent / 'personajes.log'


def _log(mensaje):
    try:
        ruta = ruta_log(); ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open('a', encoding='utf8') as archivo:
            archivo.write('%s %s\n' % (datetime.datetime.now().isoformat(timespec='seconds'), mensaje))
    except OSError:
        pass


def actualizar():
    """Vuelve a mirar los mods (al abrir una cancion): lo importado con el Studio abierto aparece sin reiniciarlo."""
    global _FICHAS
    _FICHAS = None
    for c in [c for c in _INDICE if isinstance(c, tuple)]: del _INDICE[c]
    for k in [k for k, v in _CACHE.items() if v is None]: del _CACHE[k]


def carpeta_mods():
    return juego.mods()


def con_extension(k, ext):
    """key(ruta + ext) a partir de key(ruta)."""
    return zlib.crc32(ext.lower().encode(), k ^ 0xFFFFFFFF) ^ 0xFFFFFFFF


def _filas(b):
    out = []; off = 0
    while off + 32 <= len(b):
        e = struct.unpack_from('>8I', b, off)
        if e[0] in (0x2cb3ef3b, 0xb524565f): break
        out.append(e); off += 32
    return out


def _abrir(raw): return chnk.unpack(raw) if raw[:4] == b'CHNK' else raw


def _archivo_juego(nombre):
    """Bytes (descomprimidos) de un archivo del archivo cas_pieces del juego, o None."""
    return _archivo_juego_clave(key(nombre))


def _cas():
    dato = datos_juego()
    indice = ('cas_juego', str(dato))
    if indice not in _INDICE:
        try: _INDICE[indice] = {e[4]: e for e in _filas((dato / 'pak' / 'archive' / 'cas_pieces.pak.xen').read_bytes())}
        except Exception as ex:
            _INDICE[indice] = {}; _log('ERROR índice cas_pieces %s: %s: %s' % (dato, type(ex).__name__, ex))
    return _INDICE[indice]


def _archivo_juego_clave(k):
    """Lo mismo, por la clave del archivo."""
    dato = datos_juego()
    e = _cas().get(k)
    if not e: return None
    with open(dato / 'pak' / 'archive' / 'cas_pieces.pab.xen', 'rb') as f: f.seek(e[1]); return _abrir(f.read(e[2]))


def _cas_mod(carpeta):
    c = ('mod', str(carpeta))
    if c not in _INDICE:
        try: _INDICE[c] = {e[4]: e for e in pickle.load(open(pathlib.Path(carpeta) / 'cas_pieces.pak', 'rb'))}
        except Exception as ex:
            _INDICE[c] = {}; _log('ERROR índice del mod %s: %s: %s' % (carpeta, type(ex).__name__, ex))
    return _INDICE[c]


def _importado(txt):
    """(filas, .pab) del paquete de personajes que importo Ultimate Edition; txt: su lista de fichas."""
    c = ('ue', str(txt)); p = pathlib.Path(txt)
    if c not in _INDICE:
        try: _INDICE[c] = {e[4]: e for e in _filas(_abrir(p.with_name(p.stem + '.pak.xen').read_bytes()))}
        except Exception as ex:
            _INDICE[c] = {}; _log('ERROR paquete importado %s: %s: %s' % (p, type(ex).__name__, ex))
    return _INDICE[c], p.with_name(p.stem + '.pab.xen')


def _archivo(ficha, k, ext):
    """Bytes de un archivo de la ficha: del mod que la trae o, si ahi no esta, del juego."""
    if not k: return None
    if ext == '.clt' and 'tela' in ficha: k = ficha['tela']          # puede llamarse distinto que la malla
    k = con_extension(k, ext) if k else 0; m = ficha.get('mod')
    if ficha.get('importado'):
        filas, pab = _importado(ficha['importado']); e = filas.get(k)
        if not e: return _archivo_juego_clave(k)
        with open(pab, 'rb') as f: f.seek(e[1]); return _abrir(f.read(e[2]))
    e = _cas_mod(m).get(k) if m else None
    if not e: return _archivo_juego_clave(k)
    with open(pathlib.Path(m) / 'cas_pieces.pab', 'rb') as f: f.seek(e[1]); return _abrir(f.read(e[2]))


# ---------------------------------------------------------------- la lista
U = lambda v: v & 0xffffffff if isinstance(v, int) else v
def _campos(st): return {U(i): v for t, i, v in st[2]} if isinstance(st, tuple) and st and st[0] == 'struct' else {}


def _nombre(t): return re.sub(r'^\\L', '', (t or '').strip('"')).strip()


def _textos():
    import rb3_pak
    out = {}
    for ln in (ln for e, d in rb3_pak.filas(_abrir((datos_juego() / 'pak' / 'qs.pak.xen').read_bytes())) for ln in d[2:].decode('utf-16-le', 'replace').splitlines()):
        if len(ln) > 10 and ln[8:10] == ' "':
            try: out[int(ln[:8], 16)] = _nombre(ln[9:])
            except ValueError: pass
    return out


def _ficha(d, **mas):
    return dict(malla=U(d.get(MALLA)), esq=U(d.get(ESQUELETO)), bat=U(d.get(ESQ_BATERIA)), mujer=U(d.get(CUERPO)) == MUJER, **mas)


def _del_juego():
    """{clave: ficha} de los rockeros del juego, con su nombre oficial."""
    import qbfile
    from qblib import files
    origen = datos_juego()
    d = origen / 'pak'; qb = {fn: q for fn, q in files(str(d / 'qb.pak.xen'), str(d / 'qb.pab.xen')) if fn in (FICHA_ATUENDOS, FICHA_BANDA)}
    tabla = lambda f, t: next(s[3][2] for s in qbfile.read(qb[f])[1] if U(s[1]) == t)
    try: textos = _textos()
    except Exception as ex:
        _log('ERROR nombres de personajes: %s: %s' % (type(ex).__name__, ex)); textos = {}
    nombres = {}
    for x in tabla(FICHA_BANDA, TABLA_BANDA):
        b = _campos(x); at = U(_campos(_campos(b.get(ASPECTO)).get(PIEZA_CUERPO)).get(ID))
        if at: nombres.setdefault(at, textos.get(U(b.get(NOMBRE_BANDA)), ''))
    raiz = 'models%sGH_Rockers%s' % (BS, BS); internos = {}
    for f in FAMILIAS:
        for n in [f] + ['%s_%d' % (f, i) for i in range(1, 9)]:
            for g in ('', '_Ghost'): internos[key(raiz + f + BS + n + g)] = n + g
    filas = [_campos(x) for x in tabla(FICHA_ATUENDOS, TABLA_ATUENDOS)]; casas = {}; out = {}
    for d_ in filas:
        n = internos.get(U(d_.get(MALLA))); t = nombres.get(U(d_.get(ID)))
        if n and t and '_Ghost' not in n: casas.setdefault(n.split('_')[0], t)
    for d_ in filas:
        m = U(d_.get(MALLA)); n = internos.get(m); t = nombres.get(U(d_.get(ID)), '')
        if not m or con_extension(m, '.skin') not in _cas() or 'Cut' in t: continue
        if not t and n: t = '%s %s' % (casas.get(n.split('_')[0], n.split('_')[0]), n.split('_')[1] if '_' in n else '')
        if not t: t = n or 'Personaje %08x' % m
        out.setdefault(n or '%08x' % m, _ficha(d_, nombre=t.strip()))
    return out


def _de_mods():
    """Los de los mods prendidos de Mods/Characters, con el nombre que les puso el mod."""
    m = MODS or carpeta_mods(); out = {}
    if not m: return out
    for q in sorted((pathlib.Path(m) / 'Characters').glob('**/qb.delta')):
        c = q.parent
        if any(x.startswith('_') for x in c.relative_to(m).parts) or not (c / 'cas_pieces.pak').is_file(): continue
        ini = c / 'mod.ini'
        if ini.is_file() and re.search(r'^\s*enabled\s*=\s*0', ini.read_text(encoding='utf-8-sig', errors='replace'), re.I | re.M): continue
        try:
            textos = pickle.load(open(c / 'qs.delta', 'rb')).get('', {}) if (c / 'qs.delta').is_file() else {}
            for op in pickle.load(open(q, 'rb')):
                if op[0] != 'upsert_elem' or op[1:3] != (FICHA_ATUENDOS, TABLA_ATUENDOS): continue
                d = _campos(op[4]); k = U(d.get(MALLA))
                if k and con_extension(k, '.skin') in _cas_mod(c): out['mod_%08x' % k] = _ficha(d, nombre=_nombre(textos.get(U(d.get(NOMBRE_ATUENDO)))) or c.name, mod=str(c))
        except Exception as ex:
            _log('ERROR fichas del mod %s: %s: %s' % (c, type(ex).__name__, ex)); continue
    return out


def _de_ultimate():
    """Los que importo el launcher de Ultimate Edition (Mods/imported-<juego>): de otros Guitar Hero."""
    m = MODS or carpeta_mods(); out = {}
    if not m: return out
    try:
        mujeres = tuple(f['nombre'].lower() for f in _del_juego_guardado().values() if f['mujer'])
    except Exception:
        # Los personajes importados también deben aparecer si faltan fichas del juego base.
        mujeres = ()
    for t in sorted(pathlib.Path(m).rglob('cas_imported_*.txt')):
        filas, pab = _importado(t)
        if not filas or not pab.is_file(): continue
        for b in re.split(r'^\[', t.read_text(encoding='utf-8-sig', errors='replace'), flags=re.M):
            if not b.startswith('character]'): continue
            d = dict(x.split('=', 1) for x in b.splitlines()[1:] if '=' in x); malla = key(d['mesh']) if d.get('mesh') else 0
            if not d.get('id') or con_extension(malla, '.skin') not in filas: continue
            out['ue_' + d['id']] = dict(malla=malla, esq=key(d['body_skeleton']) if d.get('body_skeleton') else 0, bat=key(d['body_skeleton2']) if d.get('body_skeleton2') else 0,
                                        mujer=any(n.startswith(d.get('like', '-')[len('GH_Rocker_'):].replace('_', ' ').lower() or '-') for n in mujeres), nombre=d.get('name') or d['id'], mod=str(t), importado=str(t), tela=key(d['cloth']) if d.get('cloth') else 0)
    return out


_PROPIOS = None
def _del_juego_guardado():
    """Lo mismo que _del_juego, leido una sola vez."""
    global _PROPIOS
    if _PROPIOS is None: _PROPIOS = _del_juego()
    return _PROPIOS


def fichas():
    global _FICHAS
    if _FICHAS is None:
        out = {}; _ERRORES.clear()
        _log('Buscando personajes: juego=%s, datos=%s, mods=%s' % (juego.raiz(), datos_juego(), MODS or carpeta_mods()))
        for f in (_del_juego_guardado, _de_mods, _de_ultimate):
            nombre = getattr(f, '__name__', 'personajes')
            try:
                encontrados = f(); out.update(encontrados); _log('%s: %d personajes' % (nombre, len(encontrados)))
            except Exception as ex:
                error = '%s: %s: %s' % (nombre, type(ex).__name__, ex); _ERRORES.append(error); _log('ERROR ' + error)
        _log('Total: %d personajes' % len(out))
        _FICHAS = out
    return _FICHAS


def ficha(clave): return fichas().get(clave)


def es_mujer(clave):
    """El juego elige los loops de mujer o de hombre segun el personaje."""
    f = ficha(clave)
    return bool(f and f['mujer'])


def disponibles():
    """[(clave, nombre)] de los personajes del juego y, abajo, los de los mods."""
    return [(k, f['nombre']) for k, f in sorted(fichas().items(), key=lambda x: ('mod' in x[1], x[1]['nombre'].lower()))]


def errores_lectura():
    """Errores de la última lectura; evita ocultar por qué falta una biblioteca."""
    fichas()
    return list(_ERRORES)


def por_defecto(letra):
    """Con quien arranca cada musico."""
    F = fichas()
    if letra == 'v':
        k = next((k for k, f in F.items() if 'gwen' in f['nombre'].lower()), None)
        if k: return k
    k = {'g': 'Johnny_1', 'b': 'Pandora_1', 'v': 'Judy_1', 'd': 'Lars_1'}[letra]
    return k if k in F else next(iter(F), None)


def esqueleto_bateria(clave):
    """Bytes del esqueleto de baterista del personaje; si no trae, el de Izzy."""
    f = ficha(clave)
    return (_archivo(f, f['bat'], '.ske') if f else None) or _archivo_juego('skeletons' + BS + 'GH_Drummer_Izzy_1.ske')


def judy_dist(J, sk):
    H = judy.rest_globales(sk)[:, :3, 3]; return float(np.median(np.linalg.norm(J['pos'] - H[J['bones'][:, 0]], axis=1)))


_GLOB = None
def texturas_globales():
    """(datos, entradas) del .tex de global_model_tex.pak: la piel y los ojos compartidos de los rockeros."""
    global _GLOB
    if _GLOB is None:
        _GLOB = (b'', {})
        try:
            for p in datos_juego().rglob('global_model_tex.pak.xen'):
                raw = p.read_bytes(); b = chnk.unpack(raw) if raw[:4] == b'CHNK' else raw; i = b.find(bytes.fromhex('facecaa7'))
                if i >= 0: _GLOB = (b[i:], TX.entradas(b[i:])); break
        except Exception: pass
    return _GLOB


PLANTILLA_PELO = 0x6f3f03f3


def colores_pelo(d):
    """{material: rgb} de los materiales de pelo del .skin: el color principal va en los floats 22-24 del bloque del material."""
    U = lambda o: struct.unpack_from('>I', d, o)[0]; cnt = struct.unpack_from('>H', d, 130)[0]; p = 144; out = {}
    for _ in range(cnt):
        if p + 0x98 > len(d): break
        tam = U(p + 0x94)
        if tam < 0x98 or p + tam > len(d): break
        if U(p + 0x70) == PLANTILLA_PELO and tam >= 0x98 + 26 * 4:
            c = np.array(struct.unpack_from('>3f', d, p + 0x98 + 22 * 4), np.float32)
            if c.max() > 1e-3: out[U(p)] = np.clip(c * 1.8, 0, 1)
        p += tam
    return out


def _esqueleto(f, sk):
    """El que nombra su ficha: cada personaje trae el suyo (otras proporciones, manos y pelo)."""
    import core
    b = _archivo(f, f['esq'], '.ske')
    return core.Skeleton(b) if b else sk


def alfa_de_recorte(img):
    """RGBA uint8 con el alfa como lo usa el juego en los personajes: si la textura tiene muchos huecos (pelo, pestanas, flecos) el alfa es un recorte
    (0 o 255); si casi no tiene, el alfa es una mascara del material (brillo, color) y la pieza es opaca. Asi no se transparentan ojos ni ropa."""
    if img is None or img.ndim != 3 or img.shape[2] < 4: return img
    a = img[..., 3]; huecos = float((a < 25).mean())
    img = img.copy()
    img[..., 3] = np.where(a >= 128, 255, 0).astype(np.uint8) if huecos > 0.12 else 255
    return img


def colores_material(skin, J, mesh_tex, n, esc, tabla, U):
    """El color de cada pieza como en el juego: m_psPass0MaterialColor (c0) de los SkinShader multiplica la textura; en las piezas sin textura,
    el color de la pieza. El pelo ya trae su color (colores_pelo)."""
    import escenario as ES, shaders_juego as SJ
    mats = ES.leer_materiales(skin); P = ES.params_materiales(skin); lib = SJ.biblioteca()
    if 'col' not in J: return
    for i in range(n):
        o = esc + tabla + i * 144; mk = U(o + 0x50); tpl = mats.get(mk, (0, []))[0]
        nom = lib.plantillas.get(tpl, '') or ''; sel = J['mesh'] == i
        if nom.startswith('Hair'): continue
        if i in mesh_tex: J['col'][sel] = 1.0                               # la textura manda; el color del material la tine
        if not nom.startswith('SkinShader') or mk not in P or not len(P[mk]): continue
        c = np.clip(np.asarray(P[mk][0][:3], np.float32), 0.0, 2.0)
        if i in mesh_tex: J['col'][sel] = c
        else: J['col'][sel] = J['col'][sel] * c


def cargar(clave, sk):
    """dict(J, mq, bind, mesh_tex {malla: textura}, tex {textura: RGBA}) del personaje; None si no se puede leer."""
    if clave in _CACHE: return _CACHE[clave]
    fi = ficha(clave); skin = _archivo(fi, fi['malla'], '.skin') if fi else None
    if skin is None: _CACHE[clave] = None; return None
    tex = _archivo(fi, fi['malla'], '.tex')
    J = judy.leer_skin(skin, sk); sk_c = _esqueleto(fi, sk); bind = judy.rest_globales(sk_c); mq = judy.Maniqui(J, bind)
    U = lambda o: struct.unpack_from('>I', skin, o)[0]; H = lambda o: struct.unpack_from('>H', skin, o)[0]
    esc = (128 + U(132) + 127) // 128 * 128; n = U(esc + 0x4c); tabla = U(esc + 0x80); mats = ES.leer_materiales(skin); disp = TX.entradas(tex) if tex else {}
    mesh_tex = {}; im = {}
    for i in range(n):
        o = esc + tabla + i * 144
        if not H(o + 0x7c): continue
        tx = mats.get(U(o + 0x50), (0, []))[1]
        for slot in (1, 0, 2, 3):                                              # color primero; las normales (ATI2) se saltean
            if slot < len(tx) and tx[slot] in disp and disp[tx[slot]][2] in TX.COLOR: mesh_tex[i] = tx[slot]; break
            gt = texturas_globales()[1]                                       # piel compartida (global_model_tex), no viene en el .tex del rockero
            if slot and slot < len(tx) and tx[slot] not in disp and tx[slot] in gt and gt[tx[slot]][2] in TX.COLOR: mesh_tex[i] = tx[slot]; break
    for k in set(mesh_tex.values()):
        gd, gt = texturas_globales(); src, w, h, fm, off = (tex, *disp[k][:4]) if k in disp else (gd, *gt[k][:4])
        try: im[k] = alfa_de_recorte(TX.decodificar(src, w, h, fm, off))       # el alfa solo sirve de recorte (pelo, pestanas); en lo demas es otra mascara
        except Exception: pass
    try:                                                                       # pelo: textura gris teñida con el color del material (plantilla 6f3f03f3)
        tint = colores_pelo(skin)
        if tint and 'col' in J:
            for i in range(n):
                o = esc + tabla + i * 144
                c = tint.get(U(o + 0x50))
                if c is not None: J['col'][J['mesh'] == i] = c
    except Exception: pass
    juego_ = {}; import shaders_juego as SJ
    try:                                                                       # shaders del juego: plantilla, texturas por ranura y parametros de cada material
        P_ = ES.params_materiales(skin); gd, gt = texturas_globales()
        for i in range(n):
            tk = mesh_tex.get(i)
            if not tk or tk in juego_ or tk not in im: continue
            mk = U(esc + tabla + i * 144 + 0x50); tpl, tx = mats.get(mk, (0, []))
            ks = []
            for k in list(tx)[:8]:
                if k and k not in im:
                    try:
                        src, w, h, fm, off = (tex, *disp[k][:4]) if k in disp else (gd, *gt[k][:4])
                        im[k] = TX.decodificar(src, w, h, fm, off)
                    except Exception: pass
                ks.append(k if k in im else 0)
            juego_[tk] = (tpl, ks, SJ.params_en_registro(tpl, P_.get(mk, np.zeros((0, 4), np.float32))))
    except Exception: pass
    res = dict(J=J, mq=mq, bind=bind, sk=sk_c, mesh_tex=mesh_tex, tex=im, nombre=fi['nombre'], juego=juego_)
    F = J['caras']; mesh_f = J['mesh'][F[:, 0]]; clave_f = np.array([mesh_tex.get(int(m), 0) if mesh_tex.get(int(m), 0) in im else 0 for m in mesh_f], dtype=np.uint64)
    orden = np.argsort(clave_f, kind='stable'); res['F'] = F[orden]; cf = clave_f[orden]; lotes = []; ini = 0
    while ini < len(cf):
        fin = ini
        while fin < len(cf) and cf[fin] == cf[ini]: fin += 1
        lotes.append((ini * 3, (fin - ini) * 3, int(cf[ini]))); ini = fin
    res['lotes'] = lotes; _CACHE[clave] = res; return res


def archivos_tela(clave):
    """(.clt, .skin) del personaje para la fisica de tela de la vista 3D, o (None, None)."""
    f = ficha(clave)
    return (_archivo(f, f['malla'], '.clt'), _archivo(f, f['malla'], '.skin')) if f else (None, None)
