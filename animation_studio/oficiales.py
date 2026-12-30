"""Canciones oficiales de Warriors of Rock: se leen de la copia del juego de cada usuario y se muestran con la performance que traen.

No hay nada del juego en el Studio: el chart, las camaras, los clips, los loops, las caras y las luces salen del pak de la cancion cada vez que se abre.
Lo que la cancion trae y no se toca vuelve a salir byte por byte (eventos, clases, animaciones, secciones sin nombre). Se exporta un paquete para
GHWoR: Ultimate Edition con la performance nueva encima de la original: el audio no se toca ni se copia, suena el de la copia de cada uno.

Los clips cuentan START/END a 30 por segundo y el .ska va a 60: en el catalogo quedan en cuadros de .ska (el doble).
"""
import carpeta_propia
import collections, copy, json, pathlib, struct, sys, threading

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import chnk, qbfile, rb3_chart, rb3_pak, camaras as CM
from mod_abierto import nombres_secciones, campos_de, SKA, LOOP, CARA
from qblib import key

U = lambda v: v & 0xffffffff
PARAMS, ROL, ANIM, HOMBRE, MUJER, DESDE, RAPIDEZ = 0x7031f10c, 0xa1dc81f9, 0x98549ba4, 0xaa721f56, 0xb58b7593, 0x3f52d9c3, 0xdd8d1e1f
LETRA = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v', 0x4570735d: 'd'}
PAQUETE = 'studio-canciones-oficiales'
JUEGO = 'Guitar Hero - Warriors of Rock'


def plano(b): return chnk.unpack(b) if b[:4] == b'CHNK' else b


def datos_juego(raiz):
    import juego
    return juego.datos(raiz)


def pak_de(raiz, sid):
    n = sid.lower() + '_song.pak.xen'
    f = next((f for f in (datos_juego(raiz) / 'compressed' / 'SONGS').iterdir() if f.name.lower() == n), None)
    return f or original_importada(sid)


_LISTA = {}
def listar(raiz):
    """[{id, titulo, artista, anio, genero, duracion}] de las canciones del disco, leidas de la lista del juego y sus textos."""
    raiz = str(raiz)
    if raiz in _LISTA: return _LISTA[raiz]
    d = datos_juego(raiz) / 'compressed'
    import juego
    a, b = juego.leer_pak('qb.pak.xen', d.parent), juego.leer_pak('qb.pab.xen', d.parent); base = struct.unpack_from('>I', a, 4)[0]; off = 0; props = None
    while struct.unpack_from('>I', a, off)[0] not in rb3_pak.END:
        e = struct.unpack_from('>8I', a, off); off += 32
        if 0x0b761ea7 not in e[3:6]: continue
        props = next((v for t, i, f, v, l in qbfile.read(b[e[1] - base:][:e[2]])[1] if U(i) == 0x150a123b), None); break
    if not props: raise ValueError('No encontré la lista de canciones en %s' % d)
    textos = {}
    for f in (d / 'PAK' / 'qs.pak.xen', datos_juego(raiz) / 'pak' / 'qs.pak.xen'):
        if not f.is_file(): continue
        x = plano(f.read_bytes())
        for e, dat in rb3_pak.filas(x):
            for ln in dat[2:].decode('utf-16-le', errors='replace').splitlines():
                if len(ln) > 10 and ln[8:10] == ' "':
                    try: textos[int(ln[:8], 16)] = ln[10:].rstrip('"').replace('\\L', '')
                    except ValueError: pass
        if textos: break
    hay = {f.name.lower()[:-len('_song.pak.xen')] for f in (d / 'SONGS').glob('*_song.pak.xen')}; out = []
    for t, i, v in props[2]:
        c = {U(q): w for _, q, w in v[2]}; n = c.get(0xa1dc81f9, b''); n = (n.rstrip(b'\0').decode('latin1') if isinstance(n, bytes) else '').lower()
        if n not in hay: continue
        out.append(dict(id=n, titulo=textos.get(U(c.get(0xd4c98794, 0)), n), artista=textos.get(U(c.get(0xfea66978, 0)), ''), anio=c.get(0x447d8cc8, ''), duracion=c.get(0x79a07f3f, 0)))
    _LISTA[raiz] = sorted(out, key=lambda x: (x['titulo'].lower(), x['artista'].lower())); return _LISTA[raiz]


# ---------------------------------------------------------------- las que importo Ultimate Edition de otros Guitar Hero
# Su launcher las deja en <contenido descargable>/imported-songs-<juego>: b<sid>_song.pak.xen y el audio a<sid>_*.fsb.xen, con la lista en cdl<N>_text.
# La version editada va en el lugar del pak (el juego lo lee de ahi) y la original queda en userdata/studio-originales, con la firma de lo que se puso:
# si el pak ya no es ese, el launcher volvio a importar el juego y el original es el que esta.
PREFIJO = 'imported-songs-'
DE_JUEGO = {'gh5': 'Guitar Hero 5', 'bh': 'Band Hero', 'ghm': 'GH Metallica', 'ghwt': 'GH World Tour', 'ghvh': 'GH Van Halen', 'ghsh': 'GH Smash Hits', 'gh3': 'Guitar Hero III', 'gha': 'GH Aerosmith'}


def _ajustes():
    import juego
    try: return json.loads(juego.AJUSTES.read_text(encoding='utf8'))
    except Exception: return {}


def carpetas_importadas():
    import ue_export
    j = ue_export.juego_instalado(_ajustes()); d = ue_export.carpeta_dlc(j) if j else None
    return sorted(x for x in d.glob(PREFIJO + '*') if x.is_dir()) if d and d.is_dir() else []


def pak_importada(sid):
    """El pak de esa cancion que esta usando el juego, o None si no es una importada."""
    n = 'b%s_song.pak.xen' % sid.lower()
    return next((c / n for c in carpetas_importadas() if (c / n).is_file()), None)


def de_importada(f):
    """El nombre de la cancion si f es el pak de una importada (o su original guardado); si no, None."""
    f = pathlib.Path(f); n = f.name.lower()
    return n[1:-len('_song.pak.xen')] if n.startswith('b') and n.endswith('_song.pak.xen') and f.parent.name.lower().startswith(PREFIJO) else None


def _guardada(f): return f.parents[4] / 'studio-originales' / f.parent.name / f.name          # userdata/0000000000000000/41560883/00000002/<carpeta>/<pak>
def _firma(f):
    import hashlib
    return hashlib.md5(pathlib.Path(f).read_bytes()).hexdigest()


def _editada(f):
    g = _guardada(f); s = g.with_suffix('.md5')
    return g.is_file() and s.is_file() and f.is_file() and s.read_text().strip() == _firma(f)


def original_importada(sid):
    f = pak_importada(sid)
    return None if f is None else _guardada(f) if _editada(f) else f


CARA = 0x7166b360
_JUEGOS_LOOPS = {}
VELOCIDAD = ((87, 0xcaf88e22), (110, 0x12e4443d), (9999, 0xda99b63b))          # loops a 75, 100 y 120


def juegos_de_loops(raiz, quiero):
    """{clave del juego de loops: {velocidad: animacion}}: globales del qb del juego mas los que agrega el launcher (loops.txt)."""
    if not _JUEGOS_LOOPS:
        for c in carpetas_importadas():
            f = c / 'loops.txt'
            for ln in f.read_text(encoding='utf8', errors='replace').splitlines() if f.is_file() else ():
                a, _, b = ln.partition('=')
                if ln.startswith('# ') or not b.strip() or '.' not in a: continue          # sin punto: una lista de precarga, no un juego de loops
                p = [x.strip() for x in a.strip().split('.')]; h = lambda x: int(x[1:], 16) if len(x) == 9 and x[0] == '#' else U(key(x))
                _JUEGOS_LOOPS.setdefault(h(p[0]), {}).setdefault(h(p[-1]), h(b.split()[0]))
        _JUEGOS_LOOPS[0] = {}
    falta = {q for q in quiero if q and q not in _JUEGOS_LOOPS}
    if falta:
        import juego
        P = datos_juego(raiz); pak, pab = (juego.leer_pak(n, P) for n in ('qb.pak.xen', 'qb.pab.xen')); o = 0
        while falta and o + 32 <= len(pak):
            e = struct.unpack_from('>8I', pak, o)
            if e[0] in (0x2cb3ef3b, 0xb524565f): break
            for b in (o + e[1] - len(pak), o + e[1], e[1]):
                d = pab[b:b + e[2]] if 0 <= b < len(pab) else b''
                if len(d) == e[2] >= 8 and struct.unpack_from('>I', d, 4)[0] == len(d): break
            else: d = b''
            o += 32
            if not any(struct.pack('>I', q) in d for q in falta): continue
            for t, i, f, v, l in qbfile.read(d)[1]:
                if U(i) in falta and isinstance(v, tuple) and v[0] == 'struct':
                    r = {}; pila = [v]
                    while pila:
                        for a, k, x in reversed(pila.pop(0)[2] or []):
                            if isinstance(x, tuple) and x[0] == 'struct': pila.append(x)
                            elif isinstance(x, tuple) and x[0] == 'array' and x[2]: r.setdefault(U(k), U(x[2][0]))
                    _JUEGOS_LOOPS[U(i)] = r; falta.discard(U(i))
        for q in falta: _JUEGOS_LOOPS[q] = {}
    return _JUEGOS_LOOPS


def loops_de_fondo(raiz, sid, cola, bpm):
    """{rol: [0, rol, hombre, mujer]} para ver en el editor: sin loops propios, el juego mueve a cada musico con el juego de loops de la cancion (cola del .perf:
    4 listas, guitarra, bajo, voz, otro y bateria; la de mujer es car_female_anim_struct_<sid>). No se exporta."""
    n = len(cola) // 4; w = struct.unpack('>%dI' % n, cola[:n * 4]); claves = {}
    for sexo, pref in ((2, 'car_male_anim_struct_'), (3, 'car_female_anim_struct_')):
        k = U(key(pref + sid)); i = next((i for i in range(0, n - 22, 30) if w[i] == k), None)
        if i is not None:
            for j, l in enumerate('gbv'): claves[l, sexo] = w[i + 3 + j * 6 + 1]
    J = juegos_de_loops(raiz, set(claves.values())); vel = next(k for tope, k in VELOCIDAD if bpm < tope); out = {}
    for l in 'gbv':
        a = {s: (J.get(claves.get((l, s), 0)) or {}) for s in (2, 3)}; a = {s: x.get(vel) or next(iter(x.values()), 0) for s, x in a.items()}
        if a[2] or a[3]: r = next(k for k, v in LETRA.items() if v == l); out[r] = [0, r, a[2] or a[3], a[3] or a[2]]
    return out


_LISTA_IMP = {}
def listar_importadas():
    """Lo mismo que listar, mas 'de' (el juego del que vienen); lo lee de la lista que escribio el launcher al importarlas."""
    out = []
    for c in carpetas_importadas():
        t = next(c.glob('cdl*_text.pak.xen'), None)
        if t is None: continue
        k = (str(t), t.stat().st_mtime_ns)
        if k not in _LISTA_IMP:
            textos = {}; props = []; L = []; de = DE_JUEGO.get(c.name[len(PREFIJO):].lower(), c.name[len(PREFIJO):].upper())
            for e, d in rb3_pak.filas(plano(t.read_bytes())):
                if e[0] == rb3_pak.QB: props += [x[2] for _, i, f, v, l in qbfile.read(d)[1] if isinstance(v, tuple) and v[0] == 'struct' for x in v[2] if isinstance(x[2], tuple) and x[2][0] == 'struct']
                elif e[0] in rb3_pak.QS_LANG_EXT and len(d) > 12:
                    for ln in d[2:].decode('utf-16-le', errors='replace').splitlines():
                        if len(ln) > 10 and ln[8:10] == ' "':
                            try: textos.setdefault(int(ln[:8], 16), ln[10:].rstrip('"').replace('\\L', ''))
                            except ValueError: pass
            for p in props:
                q = campos_de(p); q = {U(i): v for i, v in q.items()}; n = q.get(0xa1dc81f9, b''); n = (n.rstrip(b'\0').decode('latin1') if isinstance(n, bytes) else '').lower()
                if n: L.append(dict(id=n, titulo=textos.get(U(q.get(0xd4c98794, 0)), n), artista=textos.get(U(q.get(0xfea66978, 0)), ''), anio=q.get(0x447d8cc8, ''), duracion=q.get(0x79a07f3f, 0), de=de))
            _LISTA_IMP[k] = L
        out += [x for x in _LISTA_IMP[k] if (c / ('b%s_song.pak.xen' % x['id'])).is_file()]
    return sorted(out, key=lambda x: (x['titulo'].lower(), x['artista'].lower()))


def audio_importada(sid, destino):
    """La mezcla de una importada para escucharla en el editor: el launcher cerro su audio con el nombre del archivo, no hace falta nada mas."""
    import rb3_audio
    f = pak_importada(sid)
    if f is not None: rb3_audio.mezcla_de_fsb(f.parent, destino, 'a%s_' % sid.lower())


# ---------------------------------------------------------------- leer la performance
def flotante(v):
    """La rapidez viene como float (sus bits) o, en algunas canciones, como entero chico."""
    v = v if not isinstance(v, int) or 0 < v < 1000 else struct.unpack('>f', struct.pack('>I', U(v)))[0]
    return float(v) if v and .05 < v < 20 else 1.0


def camaras_de(perf):
    q = 0x1c; out = []
    for _ in range(2):
        k, n, t = struct.unpack_from('>3I', perf, q); q += 12; out.append([struct.unpack_from('>IHB', perf, q + i * 7) for i in range(n)]); q += n * 7
    return out[0], out[1], perf[q:]


def entrada(st, clase, nombre, cams, largo_evento):
    """Ficha de catalogo de un clip de la cancion (la misma forma que las de rb3_pak.momentos)."""
    p = campos_de(campos_de(st)[PARAMS]); tf = flotante(p.get(RAPIDEZ, 1))
    ini, fin = p.get(CM.START, 0), p.get(CM.END, 0); roles = {}; dura = {}; skas = []
    d = campos_de(clase)
    for e in d.get(rb3_pak.CHARACTERS, ('array', 0, []))[2] or []:
        c = campos_de(e); l = LETRA.get(U(c.get(ROL, 0)))
        if l and ANIM in c:
            roles[l] = U(c[ANIM]); skas.append(U(c[ANIM])); dura[l] = int((c.get(rb3_pak.ENDFRAME, fin) - c.get(rb3_pak.STARTFRAME, ini)) / 30 / tf * 1000)
    camaras = [campos_de(c).get(ANIM, 0) for _, c in rb3_pak.camaras_de_clase(clase)]
    for k in camaras:
        if k: skas.append(U(k))
    return dict(juego='De la canción', cancion='', roles=roles, clase=clase, ini=ini * 2, fin=fin * 2, tf=tf, camaras=[U(k) for k in camaras], skas=list(dict.fromkeys(skas)), nombre=nombre,
                miembros=len(roles), dura_roles=dura, principal=largo_evento, evento=st, entradas=cams)


def leer(raiz, sid, temp, archivo=None):
    """(info, plan, sid) de una cancion oficial, para el editor. archivo: otro pak de esa misma cancion (el original guardado)."""
    raiz = str(raiz); sid = sid.lower(); f = archivo or pak_de(raiz, sid)
    if f is None: raise ValueError('La canción «%s» no está en la copia del juego (%s).' % (sid, raiz))
    imp = de_importada(f); ficha = next((x for x in (listar_importadas() if imp else listar(raiz)) if x['id'] == sid), dict(id=sid, titulo=sid, artista='', anio='', duracion=0))
    rows = rb3_pak.filas(plano(f.read_bytes())); skas = {U(e[4]): d for e, d in rows if e[0] == SKA}
    note = next((d for e, d in rows if e[0] == rb3_pak.NOTE), None); perf = next((d for e, d in rows if e[0] == rb3_pak.PERF), None)
    if note is None or perf is None: raise ValueError('Esa canción no trae performance.')
    nombres = nombres_secciones(); tipos = {v: k for k, v in rb3_chart.TIPOS.items()}; q = 28; secs = []
    for _ in range(struct.unpack_from('>I', note, 8)[0]):
        k, n, t, sz = struct.unpack_from('>4I', note, q); q += 16; secs.append((nombres.get(k, k), tipos.get(t, t), sz, [note[q + i * sz:q + (i + 1) * sz] for i in range(n)])); q += n * sz
    qs = {}
    for ln in next((d for e, d in rows if e[0] in rb3_pak.QS_LANG_EXT), b'')[2:].decode('utf-16-le', errors='replace').splitlines():
        if len(ln) > 10 and ln[8:10] == ' "': qs[int(ln[:8], 16)] = ln[10:].rstrip('"').replace('\\L', '')
    est = {'drums_notes': [], 'anim_notes': []}; luces = []; clases = {}; eventos = []; facial = []
    for e, d in rows:
        if e[0] != rb3_pak.QB: continue
        for t, iid, fid, v, l in qbfile.read(d)[1]:
            if isinstance(v, tuple) and v[0] == 'struct': clases[U(iid)] = v; continue
            if not (isinstance(v, tuple) and v[0] == 'array' and v[2]): continue
            for n in ('drums_notes', 'anim_notes', 'lightshow_notes'):
                if U(iid) == U(key(sid + '_' + n)):
                    x = [U(a) for a in v[2]]; x = [x[i:i + 2] for i in range(0, len(x) - 1, 2)]
                    if n == 'lightshow_notes': luces = x
                    else: est[n] = [tuple(a) for a in x]
            if U(iid) == U(key(sid + '_scriptevents')): eventos = v[2]
            if U(iid) == U(key(sid + '_facial')): facial = v[2]
    cortes, cam_mom, cola = camaras_de(perf); loops = []; desde = {}; base = []; momentos = []; fichas = []; vistos = {}
    anims = rb3_pak.nombres_anim(); cuerpos = []
    for st in eventos:
        d = campos_de(st); kind = U(d.get(rb3_pak.KIND, 0)); p = campos_de(d.get(PARAMS)); t0 = d.get(rb3_pak.TIME, 0)
        if kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in clases: cuerpos.append((int(t0), st, p))
        elif kind == LOOP and {ROL, HOMBRE, MUJER} <= set(p) and U(p[ROL]) in rb3_pak.ROL_DE_LETRA.values():
            x = [int(t0), U(p[ROL]), U(p[HOMBRE]), U(p[MUJER])]; loops.append(x); desde.setdefault(tuple(x[1:]), []).append((x[0], st))
        else: base.append(st)
    cuerpos.sort(key=lambda x: x[0]); con = [(t, i, set(rb3_pak.notas_de_clase(clases[U(p[CM.CLIPKEY])]))) for i, (t, st, p) in enumerate(cuerpos)]; con = [x for x in con if x[2]]
    suyas = collections.defaultdict(list); sueltas = []
    for c in (x for x in cam_mom if 3 <= x[2] <= 6 or 94 <= x[2] <= 99):                                  # cada camara de momento es del ultimo clip que empezo y tiene esa toma; si ninguno la tiene, del ultimo con camaras
        ya = [x for x in con if x[0] <= c[0] + 20]; j = next((i for t, i, ns in reversed(ya) if c[2] in ns and c[0] < t + 60000), ya[-1][1] if ya else None)
        if j is None: sueltas.append(c)
        else: suyas[j].append((c[0] - cuerpos[j][0], c[1], c[2]))
    n0 = len(catalogo_fijo()); cuenta = collections.Counter()
    for i, (t, st, p) in enumerate(cuerpos):
        cl = clases[U(p[CM.CLIPKEY])]; tf = flotante(p.get(RAPIDEZ, 1)); ms = max(1, int((p.get(CM.END, 0) - p.get(CM.START, 0)) / 30 / tf * 1000))
        firma = (repr(sorted(p.items(), key=str)), tuple(suyas[i]))
        if firma not in vistos:
            e = entrada(st, cl, '', suyas[i], ms); k = next(iter(e['skas']), U(p[CM.CLIPKEY])); n = anims.get(k) or ''
            e['nombre'] = n.rsplit('_', 1)[0] if n and len(e['roles']) > 1 else n or 'Clip %d' % (len(fichas) + 1); cuenta[e['nombre']] += 1
            if cuenta[e['nombre']] > 1: e['nombre'] += ' (%d)' % cuenta[e['nombre']]
            vistos[firma] = len(fichas); fichas.append(e)
        momentos.append([t, ms, n0 + vistos[firma]])
    # cortes que el juego no llega a mostrar (los tapa un clip): no van a la linea de tiempo
    import linea_juego
    E = linea_juego.elegidos(cortes, cam_mom); visibles = []          # las notas que no son de un clip son tomas comunes de la sala, con prioridad: van con los cortes
    for i, (t, l, n, m) in enumerate(E):
        if m and (3 <= n <= 6 or 94 <= n <= 99): continue
        visibles.append([t, min(l, max(1, E[i + 1][0] - t)) if i + 1 < len(E) else l, n])
    face = []; coros = {}
    facial = list(facial) + [s for s in eventos if U(campos_de(s).get(rb3_pak.KIND, 0)) == CARA]          # World Tour y Metallica las llevan con los demas eventos
    for st in sorted(facial, key=lambda s: campos_de(s).get(0x906b67ba, 0)):
        d = campos_de(st); p = campos_de(next((v for t, i, v in st[2] if isinstance(v, tuple) and v[0] == 'struct'), None)); k = U(p.get(ANIM, 0)); l = LETRA.get(U(p.get(ROL, 0)))
        if k in skas and l: (face if l == 'v' else coros.setdefault(l, {'face': [], 'mic': []})['face']).append((d.get(0x906b67ba, 0), skas[k]))
    beats = [struct.unpack('>I', x)[0] for nm, tn, sz, its in secs if nm == 'fretbar' for x in its]
    fin = max([int(ficha['duracion'] or 0) * 1000] + beats[-1:] + [c[0] + c[1] for c in cortes if c[1] < 60000]); est['duracion_ms'] = fin
    of = dict(id=sid, raiz=raiz, importada=bool(imp), fichas=fichas, skas=skas, perf=perf, cortes=cortes, cam_mom=cam_mom, sueltas=sueltas, loops=desde, eventos=eventos, luces=copy.deepcopy(luces),
              precarga={x for x in struct.unpack('>%dI' % (len(cola) // 4), cola[:len(cola) // 4 * 4])})
    plan = dict(camaras_v=rb3_pak.CAMARAS_V, sid=sid, secs=secs, qs=qs, est=est, luces=luces, ska_extra=[], cam_propias=[], momentos=momentos, cortes=visibles, loops=loops, face=face, coros=coros, base=base, mom_recortes=[], escenas=[],
                fondos={}, perf_t=perf, div=480, mapa=[(0, 500000)], face_ver=21, oficial=of, root=raiz)
    of['firma_camaras'] = firma_camaras(plan); of['secs'] = repr(secs)
    difs = sorted(b2 - a for a, b2 in zip(beats, beats[1:]) if b2 > a); temp = pathlib.Path(temp); temp.mkdir(parents=True, exist_ok=True)
    info = dict(id=sid, nombre=ficha['titulo'], artista=ficha['artista'], anio=ficha['anio'], genero='rock', album='', longitud_ms=fin, canales={}, div=480, tempos=[(0, 500000)], pistas=[], venue=[],
                mid=str(temp / 'sin_original.mid'), mogg='', milo='', dta=[], bpm=round(60000.0 / difs[len(difs) // 2], 2) if difs else 120, oficial=sid)
    of['fondo'] = loops_de_fondo(raiz, sid, cola, info['bpm']) if imp else {}
    poner(plan); return info, plan, sid


def firma_camaras(plan): return repr((sorted(map(list, plan['cortes'])), sorted(list(m[:3]) for m in plan['momentos']), [(c[0], c[1]) for c in plan.get('cam_propias', [])], plan.get('mom_recortes') or []))


def catalogo_fijo():
    """El catalogo sin los clips de la cancion abierta."""
    c = rb3_pak.momentos(); n = next((i for i, m in enumerate(c) if m.get('evento')), len(c)); return c[:n]


def poner(plan):
    """Deja en el catalogo y en la biblioteca los clips y animaciones de la cancion abierta (o ninguno)."""
    import core
    of = (plan or {}).get('oficial') or {}; c = rb3_pak.momentos(); del c[len(catalogo_fijo()):]; c.extend(of.get('fichas', ())); core.Library.CANCION = of.get('skas', {})


def desde_de(of, x):
    """Corrimiento (ms) con que la cancion larga ese loop."""
    l = of['loops'].get(tuple(x[1:4])) or ()
    st = next((s for t, s in l if t == x[0]), l[0][1] if l else None)
    v = campos_de(campos_de(st)[PARAMS]).get(DESDE, 0) if st else 0
    return v if isinstance(v, int) and 0 <= v < 60000 else 0


# ---------------------------------------------------------------- armar el pak
def con_tiempo(st, t): return ('struct', st[1], [(a, i, int(t) if i == rb3_pak.TIME else v) for a, i, v in st[2]], st[3])


def evento_loop(of, x):
    l = of['loops'].get(tuple(x[1:4])) or ()
    if l: return con_tiempo(next((s for t, s in l if t == x[0]), l[0][1]), x[0])
    return ('struct', 256, [(65792, rb3_pak.TIME, int(x[0])), (68864, rb3_pak.KIND, LOOP), (68096, PARAMS, ('struct', 256, [(68864, ROL, x[1]), (68864, HOMBRE, x[2]), (68864, MUJER, x[3]), (65792, DESDE, 0)], 0))], 0)


def perf_con(perf, cortes, momentos_cam):
    """El .perf de la cancion con otras camaras; cabecera y listas de precarga quedan igual."""
    out = bytearray(perf[:0x1c]); q = 0x1c
    for lst in (cortes, momentos_cam):
        k, n, t = struct.unpack_from('>3I', perf, q); q += 12 + n * 7; out += struct.pack('>3I', k, len(lst), t) + b''.join(struct.pack('>IHB', int(a), min(65535, int(l)), nt) for a, l, nt in lst)
    return bytes(out) + perf[q:]


def armar(plan, clases, nuevos, filas_nuevas, cams, tramos_escena, est):
    """Bytes del pak: el original con lo que cambio. clases, nuevos y filas_nuevas son lo agregado por el usuario (rb3_pak._construir);
    en tramos_escena mandan los clips de las escenas de video, los de la cancion no salen."""
    of = plan['oficial']; sid = of['id']; mc = rb3_pak.momentos(); S = key(sid)
    crudo = plano(pak_de(of['raiz'], sid).read_bytes()); rows = rb3_pak.filas(crudo); est['pak_original'] = len(crudo)
    hora = lambda st: campos_de(st).get(rb3_pak.TIME, 0)
    quiero = [st for st in nuevos if not any(st is b for b in plan['base'])] + list(plan['base']) + [evento_loop(of, x) for x in plan['loops']]
    for m in plan['momentos']:
        if 0 <= m[2] < len(mc) and mc[m[2]].get('evento') and not any(a <= m[0] < z for a, z in tramos_escena): quiero.append(con_tiempo(mc[m[2]]['evento'], m[0]))
    falta = collections.defaultdict(list)
    for st in quiero: falta[repr(st)].append(st)
    evs = [falta[repr(st)].pop() for st in of['eventos'] if falta.get(repr(st))]          # los que siguen igual, en su orden
    evs = sorted(evs + [st for l in falta.values() for st in l], key=hora)
    dentro = set(of['skas']) | {U(e[4]) for e, d in filas_nuevas}; filas_nuevas = list(filas_nuevas); lib = None
    for k in sorted({U(k) for x in plan['loops'] if tuple(x[1:4]) not in of['loops'] for k in x[2:4]} - of['precarga'] - dentro):          # loop agregado: viaja en la cancion, la lista de precarga no lo tiene
        lib = lib or rb3_pak.biblioteca(plan); ska = rb3_pak.ska_de_biblioteca(lib, k)
        if ska is None: raise ValueError('Falta en la biblioteca la animación %s.' % (rb3_pak.nombres_anim().get(k) or '%08x' % k))
        filas_nuevas.append(([SKA, 0, 0, S, k, k, 0, 0], ska))
    nuevo_perf = perf_con(of['perf'], *cams); luces = sorted(map(list, plan['luces'])); s32 = lambda v: v - (1 << 32) if v >= (1 << 31) else v; out = []; fila_skas = False
    donde = [(n, j) for n, (e, d) in enumerate(rows) if e[0] == rb3_pak.QB for j, x in enumerate(qbfile.read(d)[1]) if U(x[1]) == U(key(sid + '_scriptevents'))]
    donde = next((w for w in donde if qbfile.read(rows[w[0]][1])[1][w[1]][3][2]), donde[-1] if donde else None)
    for n, (e, d) in enumerate(rows):
        if e[0] == rb3_pak.QB:
            cab, ss = qbfile.read(d); cambio = False; ss2 = []
            for j, (t, i, f, v, l) in enumerate(ss):
                if (n, j) == donde:
                    for c in clases: ss2.append((c[0], c[1], f, c[3], False)); cambio = True
                    if evs != list(v[2] or []): v = (v[0], 68096 if evs else 65536, evs) + tuple(v[3:]); cambio = True
                elif U(i) == U(key(sid + '_lightshow_notes')) and luces != sorted(map(list, of['luces'])): v = ('array', 65792, [s32(int(x)) for a in luces for x in a], None, 0); cambio = True
                ss2.append((t, i, f, v, l))
            if cambio: d = qbfile.write(cab, ss2)
        elif e[0] == rb3_pak.PERF: d = nuevo_perf
        elif e[0] == rb3_pak.NOTE and repr(plan['secs']) != of['secs']: d = rb3_chart.a_note(plan['secs'], sid)
        if e[0] == SKA and not fila_skas: fila_skas = True; out += [(x, y) for x, y in filas_nuevas if U(x[4]) not in of['skas']]
        out.append((e, d))
    if not fila_skas: out[2:2] = list(filas_nuevas)
    return rb3_pak.standalone(out)


# ---------------------------------------------------------------- el paquete para Ultimate Edition (carpeta Mods del juego)
MOD_TOML = '''format = 1
id = "%s"
name = "Canciones oficiales (Studio)"
version = "1"
author = "GHWoR UE Animation Studio"
description = "Performances of the disc's own songs, edited from this player's copy."
description_es = "Performances de las canciones del disco, editadas desde tu copia del juego."
title_id = "41560883"
''' % PAQUETE


def carpeta_mods_ue(ajustes):
    """La carpeta Mods que usa la instalacion de Ultimate Edition (Carpetas del launcher), o None."""
    import ue_export
    j = ue_export.juego_instalado(ajustes)
    if not j: return None
    u = pathlib.Path(j) / 'userdata'; f = u / 'folders.txt'
    if f.is_file():
        for ln in f.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            if ln.strip().lower().startswith('mods=') and ln.split('=', 1)[1].strip(): return pathlib.Path(ln.split('=', 1)[1].strip())
    return u / 'Mods'


def escribir(f, dat):
    f = pathlib.Path(f); f.parent.mkdir(parents=True, exist_ok=True); t = f.with_name(f.name + '.tmp'); t.write_bytes(dat); t.replace(f)


def editadas(mods, que='_song'): return sorted(f.name[:-len(que + '.pak.xen')] for f in (pathlib.Path(mods) / PAQUETE / 'files' / 'data' / 'songs').glob('*%s.pak.xen' % que))


def tiene_version(mods, sid):
    """En el juego esta la version editada de esa cancion."""
    f = pak_importada(sid)
    return _editada(f) if f is not None else bool(mods) and sid in editadas(mods)


def actualizar_paquete(mods, raiz):
    """El indice de archivos comprimidos sin las canciones editadas (asi el juego lee las del paquete), y el paquete prendido. Sin canciones, apagado."""
    mods = pathlib.Path(mods); p = mods / PAQUETE; ids = editadas(mods); escenas = editadas(mods, '_scene'); lista = mods / 'enabled.txt'
    lineas = lista.read_text(encoding='utf-8-sig').splitlines() if lista.is_file() else ["# The mod packs on (the launcher's Mods > Packs): a folder of this one a line, in load order, a later one's file winning. Read by the game when it starts."]
    otras = [x for x in lineas if x.strip() != PAQUETE]; toc = p / 'files' / 'data' / 'compressed' / 'compress.toc.xen'
    if ids:
        base = next((f for f in (mods / x.strip() / 'files' / 'data' / 'compressed' / 'compress.toc.xen' for x in reversed(otras) if x.strip() and not x.startswith('#')) if f.is_file()), datos_juego(raiz) / 'compressed' / 'compress.toc.xen')
        b = bytearray(base.read_bytes()); n, h = struct.unpack_from('>II', b, 4); fuera = {U(key('songs\\%s_song.pak.xen' % s)) for s in ids}
        for i in range(n):
            if struct.unpack_from('>I', b, h + i * 20)[0] in fuera: struct.pack_into('>I', b, h + i * 20, 0)
        escribir(toc, bytes(b))
    elif toc.is_file(): toc.unlink()
    if ids or escenas: escribir(p / 'mod.toml', MOD_TOML.encode('utf8')); otras.append(PAQUETE)          # de las importadas, aca van solo las escenas de video
    if otras != lineas: escribir(lista, ('\n'.join(otras) + '\n').encode('utf8'))


def exportar(info, plan, mods):
    """Deja la performance editada en el paquete de la carpeta Mods. Devuelve (carpeta del paquete, estadisticas)."""
    sid = plan['oficial']['id']; mods = pathlib.Path(mods); pak, est, _ = rb3_pak.construir(info, None, sid, plan); escena = est.pop('_escena', None)
    if est.get('pak_excedido'): raise ValueError('La canción queda en %.1f MB y el juego no la puede cargar: sacá clips o escenas.' % (len(pak) / 1e6))
    d = mods / PAQUETE / 'files' / 'data' / 'songs'; f = d / ('%s_scene.pak.xen' % sid); donde = mods / PAQUETE
    if plan['oficial'].get('importada'):
        v = pak_importada(sid)
        if v is None: raise ValueError('Ultimate Edition ya no tiene esta canción importada.')
        if not _editada(v): escribir(_guardada(v), v.read_bytes())          # antes de pisarla
        escribir(_guardada(v).with_suffix('.md5'), __import__('hashlib').md5(pak).hexdigest().encode()); escribir(v, pak); donde = v
    else: escribir(d / ('%s_song.pak.xen' % sid), pak)
    if escena: escribir(f, escena)
    elif f.is_file(): f.unlink()
    if escena and est.get('efectos'):
        import efectos_escena
        est['efectos_autorizados'] = efectos_escena.autorizar(sid) is not None
    actualizar_paquete(mods, plan['oficial']['raiz']); guardar_edicion(plan); return donde, est


def quitar(mods, sid, raiz):
    """La cancion vuelve a ser la del disco (o la que importo el launcher)."""
    d = pathlib.Path(mods) / PAQUETE / 'files' / 'data' / 'songs'; hubo = False; v = pak_importada(sid)
    if v is not None and _editada(v):
        g = _guardada(v); escribir(v, g.read_bytes()); g.unlink(); g.with_suffix('.md5').unlink(); hubo = True
    for n in ('_song', '_scene'):
        f = d / ('%s%s.pak.xen' % (sid, n))
        if f.is_file(): f.unlink(); hubo = True
    if hubo: actualizar_paquete(mods, raiz)
    return hubo


# ---------------------------------------------------------------- lo editado, para seguir otro dia (queda en la PC del usuario)
GUARDA = ('cortes', 'loops', 'luces', 'secs', 'ska_extra', 'cam_propias', 'momentos', 'escenas', 'fondos', 'mom_recortes', 'efectos', 'tomas_escena', 'dibujos', 'camaras_v')


def archivo_edicion(sid):
    import os
    return carpeta_propia.DATOS / 'oficiales' / ('%s.pkl' % sid)


def guardar_edicion(plan):
    import pickle
    escribir(archivo_edicion(plan['oficial']['id']), pickle.dumps({'n0': len(catalogo_fijo()), 'plan': {k: plan.get(k) for k in GUARDA}}, protocol=4))


def _de_antes(plan):
    """El plan de la cancion sobre la que se edito, si el launcher la volvio a importar despues (Ultimate Edition 2.5 lo ofrece al apretar Jugar) y
    ahora es otra; None si sigue siendo la misma."""
    of = plan['oficial']; v = pak_importada(of['id']) if of.get('importada') else None
    if v is None or not _guardada(v).is_file() or _editada(v) or _firma(_guardada(v)) == _firma(v): return None
    import tempfile
    try:
        with tempfile.TemporaryDirectory(dir=carpeta_propia.DATOS) as t: return leer(of['raiz'], of['id'], t, _guardada(v))[1]
    finally: poner(plan)


def pasar_edicion(plan, mio, vieja, cerca=60):
    """Pasa lo editado (mio) de la cancion vieja a la que se acaba de importar (plan): lo que el usuario no toco queda como viene en la nueva, lo que saco
    se saca y lo que puso se pone. Los clips se buscan en la nueva por su lugar en la cancion o sus animaciones, porque su numero y su nombre cambian."""
    n0 = len(catalogo_fijo()); vf, nf = vieja['oficial']['fichas'], plan['oficial']['fichas']; perdidos = 0
    def quien(x, fichas): return ''.join(sorted(fichas[x[2] - n0]['roles'])) if x[2] >= n0 else x[2]
    def clip_nuevo(i):
        for m in vieja['momentos']:
            if m[2] == i:
                j = next((x[2] for x in plan['momentos'] if abs(x[0] - m[0]) <= cerca and quien(x, nf) == quien(m, vf)), None)
                if j is not None: return j
        a = vf[i - n0]
        return next((n0 + j for j, b in enumerate(nf) if b['roles'] == a['roles'] and (b['ini'], b['fin']) == (a['ini'], a['fin'])), None)
    def cambios(k):
        a, b = [list(x) for x in vieja.get(k) or []], [list(x) for x in mio.get(k) or []]
        return [x for x in a if x not in b], [x for x in b if x not in a]
    suelta = {'momentos': lambda x, fs: quien(x, fs), 'loops': lambda x, fs: x[1], 'cortes': lambda x, fs: x[2], 'luces': lambda x, fs: 0}
    for k, que in suelta.items():
        if mio.get(k) is None: continue
        saco, puso = cambios(k); quedan = [list(x) for x in plan[k]]
        for x in saco:
            j = min((i for i, y in enumerate(quedan) if abs(y[0] - x[0]) <= cerca and que(y, nf) == que(x, vf)), key=lambda i: abs(quedan[i][0] - x[0]), default=None)
            if j is not None: del quedan[j]
        for x in puso:
            if k == 'momentos' and x[2] >= n0:
                j = clip_nuevo(x[2]) if x[2] - n0 < len(vf) else None
                if j is None: perdidos += 1; continue
                x = x[:2] + [j] + x[3:]
            quedan.append(x)
        mio[k] = sorted(quedan, key=lambda x: x[0])
    if repr(mio.get('secs')) == vieja['oficial']['secs']: mio['secs'] = None          # el chart no se toco: el de la nueva
    if perdidos: plan['clips_sin_lugar'] = perdidos


def seguir_edicion(plan):
    """Pone en el plan lo que se exporto la ultima vez. False si no hay."""
    import pickle
    f = archivo_edicion(plan['oficial']['id'])
    if not f.is_file(): return False
    d = pickle.loads(f.read_bytes()); corre = len(catalogo_fijo()) - d['n0']          # el catalogo pudo crecer con otra version del Studio
    for m in d['plan'].get('momentos') or []:
        if m[2] >= d['n0']: m[2] += corre
    m = dict(plan, camaras_v=d['plan'].get('camaras_v'), **{k: v for k, v in d['plan'].items() if v is not None and k != 'camaras_v'}); rb3_pak.actualizar_plan(m); d['plan'].update(cortes=m['cortes'], camaras_v=m['camaras_v'])
    vieja = _de_antes(plan)
    if vieja is not None: pasar_edicion(plan, d['plan'], vieja)
    for k, v in d['plan'].items():
        if v is not None: plan[k] = v
    return True
