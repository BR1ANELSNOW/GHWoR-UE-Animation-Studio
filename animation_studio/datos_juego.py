r"""Lo que el Studio saca de los juegos de cada usuario, sin traerlo adentro: se arma una vez desde su copia y queda en su PC.

- Reconoce cada Guitar Hero por las canciones que trae (no por el nombre de la carpeta): Warriors of Rock (tambien dentro de Ultimate Edition,
  en assets\data), Guitar Hero 5, Band Hero, World Tour, Metallica, Van Halen y Smash Hits. Sirve cualquier carpeta que los contenga.
- Arma y guarda en %APPDATA%\GHWoR UE Animation Studio\datos_juego\<carpeta elegida>:
    biblioteca.pkl   clave de cada animacion (.ska) -> juego y archivo donde esta (ruta relativa a la carpeta de ese juego)
    momentos.pkl     los momentos de banda de las canciones (clips de varios musicos a la vez)
    luces.pkl        las notas de luces de las canciones de WoR, por tipo de seccion
    wt_clases_idx.pkl las clases de clips de World Tour
  y lee de la copia, cuando se piden, las plantillas: template.ska y face_template.ska (canciones de WoR) y el esqueleto.
Lo que el Studio trae en data\ son solo listas y numeros propios (nombres, reglas, la red de auto clips); ver LEEME_DATOS_DEL_JUEGO.md."""
import hashlib, json, os, pathlib, pickle, re, struct, sys, time

VERSION = 3          # subir si cambia como se arma algo (invalida lo guardado)
AQUI = pathlib.Path(getattr(sys, '_MEIPASS', None) or pathlib.Path(__file__).resolve().parent)

# nombre de cada juego (el mismo que usa el resto del Studio), en orden de preferencia si una animacion esta en varios, y canciones que solo trae el
JUEGOS = [('Guitar Hero World Tour', ('aboutagirl', 'aggro', 'americanwoman', 'antisocial')),
          ('Guitar Hero 5', ('allalongthewatchtower', 'alltheprettyfaces', 'americangirl', 'apunk')),
          ('Band Hero', ('abc', 'americanpie', 'amillionways', 'angelsofthesilences')),
          ('Guitar Hero - Metallica', ('aceofspades', 'albatross', 'allnightmarelong', 'amievil')),
          ('Guitar Hero - Smash Hits', ('backinthesaddle', 'barkatthemoon', 'barracuda', 'beastandtheharlot')),
          ('Guitar Hero - Van Halen', ('ainttalkinboutlove', 'andthecradlewillrock', 'atomicpunk', 'beautifulgirls')),
          ('Guitar Hero - Warriors of Rock', ('again', 'aqualung', 'batcountry', 'beencaughtstealing'))]
CORTO = {'Guitar Hero - Warriors of Rock': 'Warriors of Rock', 'Guitar Hero 5': 'Guitar Hero 5', 'Band Hero': 'Band Hero', 'Guitar Hero - Metallica': 'Metallica',
         'Guitar Hero - Van Halen': 'Van Halen', 'Guitar Hero - Smash Hits': 'Smash Hits', 'Guitar Hero World Tour': 'World Tour'}
WOR = 'Guitar Hero - Warriors of Rock'
# plantillas que se leen de WoR: (cancion, clave del archivo)
PLANTILLAS = {'template.ska': ('SuddenDeathGH6Career', 0x85f51d4d), 'face_template.ska': ('FreeRide', 0x3b478c79)}
_JUEGOS = {}
_MEM = {}


def raiz():
    import juego
    return juego.raiz()


def _songs(c):
    """La carpeta compressed\\songs de un juego (cualquier mayuscula)."""
    for d in ('data', 'DATA', 'assets/data', ''):
        b = c / d if d else c
        for x in ('compressed', 'COMPRESSED', 'Compressed'):
            for s in ('songs', 'SONGS', 'Songs'):
                if (b / x / s).is_dir(): return b / x / s
    return None


def juegos(carpeta=None):
    """{nombre del juego: su carpeta (la que tiene data)} de lo que hay en la carpeta elegida, buscando hasta 3 niveles."""
    r = pathlib.Path(carpeta or raiz() or '.'); k = str(r)
    if k in _JUEGOS: return _JUEGOS[k]
    hall = {}; vistos = set()
    def mirar(c, hondo):
        try: c = c.resolve()
        except OSError: return
        if c in vistos or len(hall) == len(JUEGOS): return
        vistos.add(c); s = _songs(c)
        if s is not None:
            try: hay = {p.name.lower() for p in s.iterdir()}
            except OSError: hay = set()
            for n, firma in JUEGOS:
                if n not in hall and sum(('%s_song.pak.xen' % f) in hay for f in firma) >= 2: hall[n] = s.parents[1]; return
        if hondo:
            try: subs = [x for x in c.iterdir() if x.is_dir() and not x.name.startswith(('.', '$'))]
            except OSError: return
            for x in subs: mirar(x, hondo - 1)
    if r.is_dir(): mirar(r, 3)
    _JUEGOS[k] = hall; return hall


def carpeta(nombre):
    """La carpeta data de ese juego en la copia del usuario, o None."""
    return juegos().get(nombre)


def comprimidos(data):
    return next((data / x for x in ('compressed', 'COMPRESSED', 'Compressed') if (data / x).is_dir()), data / 'compressed')


def cache():
    """Carpeta donde queda lo armado para la carpeta de juegos elegida."""
    base = pathlib.Path(os.environ.get('APPDATA', pathlib.Path.home())) / 'GHWoR UE Animation Studio' / 'datos_juego'
    import juego, fuentes_ue
    js = juegos()
    firma = json.dumps([sorted((n, str(p)) for n, p in js.items()), juego.mods(), [str(p) for p in fuentes_ue.carpetas_custom(raiz())]])
    d = base / hashlib.md5(firma.encode()).hexdigest()[:12]; d.mkdir(parents=True, exist_ok=True); return d


def _firma_importaciones():
    import juego, fuentes_ue
    return hashlib.sha256(json.dumps(fuentes_ue.firma(raiz(), juego.mods())).encode()).hexdigest()


def _anotar_importaciones():
    (cache() / 'importaciones.txt').write_text(_firma_importaciones(), encoding='utf8')


def importaciones_cambiaron():
    """True si el launcher importo o saco algo desde que se armo la biblioteca."""
    if not juegos() or not _vale(cache() / 'biblioteca.pkl'): return False
    f = cache() / 'importaciones.txt'
    return not f.is_file() or f.read_text(encoding='utf8') != _firma_importaciones()


def actualizar_importaciones(avance=lambda s: None):
    """Al abrir una cancion: vuelve a armar lo que depende de lo importado con el launcher, si cambio."""
    if not importaciones_cambiaron(): return
    import rb3_pak
    armar(avance, ['biblioteca.pkl', 'momentos.pkl', 'camaras.pkl']); rb3_pak._MOM = None


def aparte(nombre):
    """Un archivo que no sale de GHWoR UE y por eso no viaja en el Studio (los visemas de Rock Band 3): el de data en la copia de desarrollo o el que
    el usuario tenga en %APPDATA%\\GHWoR UE Animation Studio\\Rock Band 3. Si no esta, None (la boca usa las poses nativas de WoR)."""
    for d in (AQUI / 'data', pathlib.Path(os.environ.get('APPDATA', pathlib.Path.home())) / 'GHWoR UE Animation Studio' / 'Rock Band 3'):
        if (d / nombre).is_file(): return pickle.load(open(d / nombre, 'rb'))
    return None


def _leer_pak(p):
    import chnk
    b = p.read_bytes(); return chnk.unpack(b) if b[:4] == b'CHNK' else b


def _filas(b):
    import rb3_pak
    out = []
    for off in range(0, len(b) - 31, 32):
        e = list(struct.unpack_from('>8I', b, off))
        if e[0] in rb3_pak.END: break
        out.append((off, e))
    return out


# ---------------------------------------------------------------- lo que se arma
def _biblioteca(avance):
    from qblib import key
    SKA = key('.ska') & 0xffffffff; idx = {}
    for n, _ in JUEGOS:
        d = carpeta(n)
        if d is None: continue
        base = d.parent; c0 = len(idx)
        for p in sorted(d.rglob('*.pak.xen')):
            if p.stat().st_size < 4096: continue
            try: b = _leer_pak(p); rows = _filas(b)
            except Exception: continue
            skas = [(o, e) for o, e in rows if e[0] == SKA]
            if not skas: continue
            pab = p.with_name(p.name.replace('.pak.', '.pab.')); modo = 'pab' if (pab.exists() and max(e[1] + e[2] for o, e in skas) > len(b)) else 'pak'
            rel = str(p.relative_to(base))
            for o, e in skas: idx.setdefault(e[4], (n, rel, modo, e[1], e[2], o))
        avance('%s: %d animaciones' % (CORTO[n], len(idx) - c0))
    import juego, fuentes_ue
    before = len(idx)
    for p in fuentes_ue.paquetes(raiz(), juego.mods()):
        try:
            b = _leer_pak(p)
            skas = [(o, e) for o, e in _filas(b) if e[0] == SKA]
        except (OSError, ValueError, struct.error):
            continue
        if not skas: continue
        pab = p.with_name(p.name.replace('.pak.', '.pab.'))
        modo = 'pab' if pab.exists() and max(e[1]+e[2] for o,e in skas)>len(b) else 'pak'
        for o, e in skas:
            idx.setdefault(e[4], ('Ultimate Edition', str(p.absolute()), modo, e[1], e[2], o))
    avance('Ultimate Edition: %d animaciones adicionales' % (len(idx)-before))
    return idx


def _clases_canciones(avance):
    """{(juego, cancion en minusculas, id de clase): clase} de todas las clases de clip de las canciones de los juegos del usuario."""
    import qbfile, rb3_pak
    OUT_EV = 0xc5d6bef1; U = lambda v: v & 0xffffffff; out = {}
    for n in (WOR, 'Guitar Hero 5', 'Band Hero', 'Guitar Hero - Metallica', 'Guitar Hero - Van Halen', 'Guitar Hero - Smash Hits'):
        d = carpeta(n)
        if d is None: continue
        for p in sorted(_songs(d.parent).glob('*_song.pak.xen')):
            try: rows = rb3_pak.filas(_leer_pak(p))
            except Exception: continue
            c = p.name[:-13].lower()
            for qb in [x for e, x in rows if e[0] == rb3_pak.QB]:
                try: h, ss = qbfile.read(qb)
                except Exception: continue
                for tt, iid, fid, v, l in ss:
                    if isinstance(v, tuple) and v and v[0] == 'struct' and any(i == OUT_EV for _, i, _ in v[2]): out.setdefault((CORTO[n], c, U(iid)), v)
        avance('%s: clases de clip leídas' % CORTO[n])
    return out


def _roles_de(clase):
    """{letra del musico: animacion} de una clase de clip."""
    ROL, SKA, OUT_EV = 0xa1dc81f9, 0x98549ba4, 0xc5d6bef1; LETRA = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v', 0x4570735d: 'd'}; U = lambda v: v & 0xffffffff; out = {}
    ev = {i: v for _, i, v in clase[2]}.get(OUT_EV)
    for e in ev[2] if isinstance(ev, tuple) else ():
        c = {i: v for _, i, v in e[2]}
        if ROL in c and SKA in c and U(c[ROL]) in LETRA: out[LETRA[U(c[ROL])]] = U(c[SKA])
    return out


def _clases_importadas(avance):
    """({(id de clase, animaciones por musico): clase}, {id: clase de World Tour en su formato}) de las canciones importadas con el launcher de Ultimate Edition. Ahi cambian de nombre
    (Judith queda como adlc...), por eso se reconocen por lo que tienen adentro y no por la cancion."""
    import juego, fuentes_ue, qbfile, rb3_pak
    OUT_EV, WT_ROLES = 0xc5d6bef1, 0x182f13ec; out = {}; wt = {}
    for p in fuentes_ue.paquetes(raiz(), juego.mods()):
        if not p.name.lower().endswith('_song.pak.xen'): continue
        try: rows = rb3_pak.filas(_leer_pak(p))
        except Exception: continue
        for qb in [x for e, x in rows if e[0] == rb3_pak.QB]:
            try: _, ss = qbfile.read(qb)
            except Exception: continue
            for _, iid, _, v, _ in ss:
                if not (isinstance(v, tuple) and v and v[0] == 'struct'): continue
                campos = {i for _, i, _ in v[2]}
                if WT_ROLES in campos: wt.setdefault(iid & 0xffffffff, v)
                elif OUT_EV in campos: out.setdefault((iid & 0xffffffff, tuple(sorted(_roles_de(v).items()))), v)
    avance('Canciones importadas: %d clases de clip' % (len(out) + len(wt)))
    return out, wt


def _momentos(avance):
    """Los momentos de banda en el orden de siempre (data/momentos_receta.pkl: nombres, roles y ventanas, sin datos del juego); la clase de cada uno
    se lee de la copia del usuario. Los de un juego que no tiene quedan marcados 'falta' (no se ofrecen) para que los numeros no se corran."""
    try: receta = pickle.load(open(AQUI / 'data' / 'momentos_receta.pkl', 'rb'))
    except Exception: receta = None
    if receta is None: return _momentos_de_cero(avance)
    import core
    hay = core.Library().idx
    clases = _clases_canciones(avance); importadas, clases_wt = _clases_importadas(avance); wt = None; out = []; faltan = 0; VACIA = ('struct', 256, [], 0)
    for r in receta:
        c = clases.get((r['juego'], (r.get('cancion') or '').lower(), r['id'] & 0xffffffff))
        if c is None: c = importadas.get((r['id'] & 0xffffffff, tuple(sorted(r['roles'].items()))))
        if c is None and r['juego'] == 'World Tour':
            if wt is None:
                import clases_wt as WC
                wt = dict(clases_wt)          # las que el launcher metio en cada cancion importada de World Tour
                if carpeta('Guitar Hero World Tour') is not None: wt.update(WC.indice_global())
            st = wt.get(r['id'] & 0xffffffff)
            if st is not None:
                try: c = WC.convertir_clase(r['id'], st, (r['ini'], r['fin']))
                except Exception: c = None
        if c is not None and any(k not in hay for k in r['skas']): c = None          # le falta una animacion
        m = dict(r); m['clase'] = c if c is not None else VACIA
        if c is None: m['falta'] = True; faltan += 1
        out.append(m)
    avance('Momentos: %d (%d de juegos que no están en tu copia)' % (len(out), faltan))
    return out


def _momentos_de_cero(avance):
    import collections, qbfile, rb3_pak
    OUT_EV, OUT_CAMS = 0xc5d6bef1, 0x94a0d895; ROL, SKA = 0xa1dc81f9, 0x98549ba4
    BODY, CLIPKEY, START, END, KIND, PARAMS = 0x01de43a7, 0x52dfeb98, 0x289bdeeb, 0x39e03f6d, 0xa6d2d890, 0x7031f10c
    LETRA = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v', 0x4570735d: 'd'}; U = lambda v: v & 0xffffffff
    campos = lambda st: {i: v for t, i, v in st[2]} if isinstance(st, tuple) and st and st[0] == 'struct' else {}
    hallados = {}
    import juego as ubicacion, fuentes_ue
    sources = []
    for n in (WOR, 'Guitar Hero 5', 'Band Hero', 'Guitar Hero - Metallica', 'Guitar Hero - Van Halen', 'Guitar Hero - Smash Hits'):
        d = carpeta(n)
        if d is not None: sources.append((CORTO[n], sorted(_songs(d.parent).glob('*_song.pak.xen'))))
    imported = [p for p in fuentes_ue.paquetes(raiz(), ubicacion.mods()) if p.name.lower().endswith('_song.pak.xen')]
    sources.append(('Ultimate Edition', imported))
    for juego, songs in sources:
        for p in songs:
            try: rows = rb3_pak.filas(_leer_pak(p))
            except Exception: continue
            clases = {}; eventos = {}
            for qb in [x for e, x in rows if e[0] == rb3_pak.QB]:
                try: h, ss = qbfile.read(qb)
                except Exception: continue
                for t, iid, fid, v, l in ss:
                    dd = campos(v) if isinstance(v, tuple) and v and v[0] == 'struct' else {}
                    if OUT_EV in dd and isinstance(dd[OUT_EV], tuple): clases[U(iid)] = (v, dd)
                    elif isinstance(v, tuple) and v and v[0] == 'array' and v[2] and isinstance(v[2][0], tuple) and v[2][0][0] == 'struct':
                        for st in v[2]:
                            x = campos(st)
                            if U(x.get(KIND, 0)) == BODY and isinstance(x.get(PARAMS), tuple): pr = campos(x[PARAMS]); eventos.setdefault(U(pr.get(CLIPKEY, 0)), (pr.get(START), pr.get(END)))
            for cid, (v, dd) in clases.items():
                ev = [campos(e) for e in dd[OUT_EV][2]]; roles = {U(e[ROL]): U(e[SKA]) for e in ev if ROL in e and SKA in e}
                if len(roles) < 1 or (len(roles) < 2 and juego not in ('Guitar Hero 5', 'Band Hero')): continue
                cams = [U(campos(c)[SKA]) for c in dd.get(OUT_CAMS, ('array', 0, []))[2] if SKA in campos(c)]; ini, fin = eventos.get(cid, (None, None))
                if fin is None: fin = max([e.get(END, 0) or 0 for e in ev] + [0]); ini = 1
                sig = tuple(sorted(roles.items())) + ((int(ini or 1), int(fin or 0)) if len(roles) < 2 else ())
                if sig not in hallados: hallados[sig] = dict(id=cid, juego=juego, cancion=p.name[:-13], roles={LETRA[r]: k for r, k in roles.items() if r in LETRA}, clase=v, ini=int(ini or 1), fin=int(fin or 0), camaras=cams)
        avance('%s: %d momentos hasta ahora' % (juego, len(hallados)))
    out = list(hallados.values())
    try: out += _momentos_wt()
    except Exception as ex: avance('World Tour: sin momentos (%s)' % ex)
    return _nombrar_momentos(out)


def _momentos_wt():
    import clases_wt as WC, ska_wt2wor as SK, core
    if carpeta('Guitar Hero World Tour') is None: return []
    lib = core.Library(); LETRA = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v', 0x4570735d: 'd'}; out = []; vistos = set()
    for cid, st in WC.indice_global().items():
        c = WC._d(st[2]); claves = WC._d(c[WC.C_ROLEKEYS][2]) if WC.C_ROLEKEYS in c else {}
        roles = {r & 0xffffffff: k & 0xffffffff for r, k in claves.items() if (r & 0xffffffff) in LETRA and (r & 0xffffffff) != 0x4570735d}
        if len(roles) < 2 or any(k not in lib.idx for k in roles.values()): continue
        sig = tuple(sorted(roles.items()))
        if sig in vistos: continue
        vistos.add(sig)
        try: frames = max(int(SK.parse(lib.read(k)).duration * 60) for k in roles.values())
        except Exception: continue
        cams = [WC._d(x[2])[WC.CAM_KEY] & 0xffffffff for x in (c[WC.C_CAMS][2] if WC.C_CAMS in c else [])]
        out.append(dict(id=cid, juego='World Tour', cancion='', roles={LETRA[r]: k for r, k in roles.items()}, clase=WC.convertir_clase(cid, st, (1, frames)), ini=1, fin=frames, camaras=cams))
    return out


def _nombrar_momentos(lst):
    import collections, core
    lib = core.Library()
    try: nom = pickle.load(open(AQUI / 'data' / 'anim_nombres.pkl', 'rb'))
    except Exception: nom = {}
    def nombre(m):
        base = nom.get(next(iter(m['roles'].values())), '') or m['cancion'] or 'momento'
        t = re.sub(r'(?i)(^|_)(gsb|gs|gb|bs|sb|sg|bg)(?=_|\d)', '', base); t = re.sub(r'(?i)(^|_)(g|b|s|v|d)(?=_)', '', t)
        t = re.sub(r'(?i)_(g|b|s|v|d)$', '', t); t = re.sub(r'(?i)(?<=\d)(g|b|s)$', '', t)
        return re.sub(r'_+', ' ', t).strip().title() or base
    out = []
    for m in lst:
        skas = sorted(set(list(m['roles'].values()) + m['camaras']))
        if any(k not in lib.idx for k in skas): continue
        m['skas'] = skas; m['nombre'] = nombre(m); m['miembros'] = ''.join(sorted(m['roles'], key='gbvd'.index)); out.append(m)
    out.sort(key=lambda m: (-len(m['roles']), m['nombre'].lower(), m['juego']))
    vistos = collections.Counter(); total = collections.Counter(m['nombre'].lower() + m['juego'] for m in out)
    for m in out:
        k = m['nombre'].lower() + m['juego']; vistos[k] += 1
        if total[k] > 1: m['nombre'] += ' (%d)' % vistos[k]
    return out


def _luces(avance):
    import collections, rb3_pak as P, qbfile
    from qblib import key
    d = carpeta(WOR); lib = collections.defaultdict(list)
    if d is None: return {}
    def tipo(t):
        t = re.sub(r'[^a-z ]', ' ', t.lower().replace('_', ' ')).strip()
        for k in ('prechorus', 'pre chorus', 'chorus', 'verse', 'bridge', 'solo', 'intro', 'outro', 'breakdown', 'interlude', 'riff', 'break', 'jam'):
            if k in t: return k.replace(' ', '')
        return 'otro'
    for p in sorted(_songs(d.parent).glob('*_song.pak.xen')):
        try: rows = P.filas(_leer_pak(p))
        except Exception: continue
        note = next((x for e, x in rows if e[0] == P.NOTE), None)
        if note is None: continue
        ver, sid, count, magic = struct.unpack_from('>4I', note, 0); q = 0x1c; marks = None
        for _ in range(count):
            k, n, t, sz = struct.unpack_from('>4I', note, q)
            if k == key('guitarmarkers'): marks = [struct.unpack('>II', note[q + 16 + i * 8:q + 24 + i * 8]) for i in range(n)]
            q += 16 + n * sz
        qs = {}
        for e, x in rows:
            if e[0] == P.QS_LANG_EXT[0]:
                for m in re.finditer(r'([0-9a-f]{8}) "(.*?)"', x[2:].decode('utf-16-le', 'replace')): qs[int(m.group(1), 16)] = m.group(2)
        sec = []
        for e, x in rows:
            if e[0] != P.QB: continue
            try: h, secs = qbfile.read(x)
            except Exception: continue
            for s in secs:
                if isinstance(s[3], tuple) and s[3][0] == 'array' and s[3][1] == 65792 and len(s[3][2]) > 40 and len(s[3][2]) % 2 == 0:
                    vals = s[3][2][1::2]
                    if all((v >> 24) & 0xff == 0x64 for v in vals[:20]): sec = s[3][2]
        if not sec or not marks: continue
        ms = sorted(marks); pares = [(sec[i], sec[i + 1]) for i in range(0, len(sec), 2)]
        for n_, (t0, k) in enumerate(ms):
            t1 = ms[n_ + 1][0] if n_ + 1 < len(ms) else t0 + 30000; nom = qs.get(k, '').replace(chr(92) + 'u[m]', '')
            notas = [(t - t0, v) for t, v in pares if t0 <= t < t1]
            if notas: lib[tipo(nom)].append((t1 - t0, notas))
    avance('Luces: %d tramos' % sum(len(v) for v in lib.values()))
    return dict(lib)


def _banda(que):
    def f(avance):
        import datos_banda
        return getattr(datos_banda, que)(avance)
    return f


ARMAR = {'biblioteca.pkl': _biblioteca, 'luces.pkl': _luces, 'momentos.pkl': _momentos, 'loops.pkl': _banda('loops'), 'camaras.pkl': _banda('camaras'),
         'poses.pkl': _banda('poses')}          # en este orden: los momentos y las camaras usan la biblioteca


def falta():
    """Lo que todavia no esta armado para la carpeta elegida."""
    if not juegos(): return []
    return [n for n in ARMAR if not _vale(cache() / n)]


def _vale(f):
    if not f.is_file(): return False
    try: return json.loads(f.with_suffix('.json').read_text('utf8')).get('version') == VERSION
    except Exception: return False


def armar(avance=print, solo=None):
    """Arma lo que falta (o todo lo de solo). Tarda unos minutos la primera vez: recorre los juegos del usuario."""
    for n in (solo or falta()):
        t0 = time.time(); avance('Armando %s…' % n); v = ARMAR[n](avance); f = cache() / n
        tmp = f.with_suffix('.tmp'); pickle.dump(v, open(tmp, 'wb'), protocol=4); tmp.replace(f)
        f.with_suffix('.json').write_text(json.dumps(dict(version=VERSION, segundos=round(time.time() - t0, 1), juegos={k: str(p) for k, p in juegos().items()})), 'utf8')
        _MEM.pop(n, None)
        if n == 'biblioteca.pkl': _anotar_importaciones()


def cargar(nombre, defecto=None):
    """Lo armado (biblioteca.pkl, momentos.pkl, luces.pkl); si todavia no esta, lo arma ahi mismo."""
    if nombre in _MEM: return _MEM[nombre]
    if not juegos(): return defecto
    f = cache() / nombre
    if not _vale(f): armar(lambda s: None, [x for x in ARMAR if not _vale(cache() / x) and list(ARMAR).index(x) <= list(ARMAR).index(nombre)])
    try: v = pickle.load(open(f, 'rb'))
    except Exception: return defecto
    _MEM[nombre] = v; return v


def plantilla(nombre):
    """Bytes de template.ska / face_template.ska leidos de la copia de WoR del usuario."""
    if nombre in _MEM: return _MEM[nombre]
    d = carpeta(WOR)
    if d is None: raise FileNotFoundError('Para esto hace falta Guitar Hero: Warriors of Rock (elegí su carpeta al abrir el Studio).')
    import chnk
    cancion, k = PLANTILLAS[nombre]; p = next((x for x in _songs(d.parent).iterdir() if x.name.lower() == ('%s_song.pak.xen' % cancion).lower()), None)
    if p is None: raise FileNotFoundError('A tu copia de Warriors of Rock le falta %s_song.pak.xen' % cancion)
    import rb3_pak
    for e, x in rb3_pak.filas(_leer_pak(p)):
        if e[4] & 0xffffffff == k: v = chnk.unpack(x) if x[:4] == b'CHNK' else x; _MEM[nombre] = v; return v
    raise FileNotFoundError('No encontré %s en tu copia de Warriors of Rock' % nombre)


def archivo(nombre):
    """template.ska / face_template.ska: de la copia de WoR; si no hay juego reconocido, la de data (solo en la copia de desarrollo)."""
    try: return plantilla(nombre)
    except FileNotFoundError:
        raise


def con_viejo(nombre, viejo, defecto):
    """Lo armado de la copia del usuario; sin juegos reconocidos, el viejo archivo de data (si esta)."""
    v = cargar(nombre, None)
    if v is not None: return v
    f = AQUI / 'data' / viejo
    try: return pickle.load(open(f, 'rb'))
    except Exception: return defecto


ESQUELETO_MD5 = 'fbd3a0d87c0b2eeb94a09d03d9cd75ea'          # el esqueleto de musico que usa el Studio (global.pab de World Tour, Metallica, Smash Hits y Van Halen)


def esqueleto():
    """Bytes del esqueleto de musico, leidos de la copia del usuario. Si no esta ese, el de WoR (mismos huesos, otra pose de reposo)."""
    if 'esqueleto' in _MEM: return _MEM['esqueleto']
    import chnk
    for n in ('Guitar Hero World Tour', 'Guitar Hero - Metallica', 'Guitar Hero - Smash Hits', 'Guitar Hero - Van Halen'):
        d = carpeta(n)
        if d is None: continue
        z = next((x for x in comprimidos(d).iterdir() if x.name.lower() == 'zones'), None)
        f = next((x for x in z.iterdir() if x.name.lower() == 'global.pab.xen'), None) if z else None
        if f is None: continue
        b = f.read_bytes(); b = chnk.unpack(b) if b[:4] == b'CHNK' else b; cab = bytes.fromhex('00010030390000800000000000000000'); i = b.find(cab)
        while i >= 0:
            if hashlib.md5(b[i:i + 14592]).hexdigest() == ESQUELETO_MD5: _MEM['esqueleto'] = b[i:i + 14592]; return _MEM['esqueleto']
            i = b.find(cab, i + 1)
    d = carpeta(WOR)
    if d is not None:
        import rb3_pak
        pk = next((x for x in comprimidos(d).iterdir() if x.name.lower() == 'pak'), None)
        f = next((x for x in pk.iterdir() if x.name.lower() == 'global_skeletons.pak.xen'), None) if pk else None
        if f is not None:
            for e, x in rb3_pak.filas(_leer_pak(f)):
                if e[4] & 0xffffffff == 0xee0e52c8: _MEM['esqueleto'] = x; return x
    g = AQUI / 'data' / 'skeleton.ske'
    if g.is_file(): return g.read_bytes()
    raise FileNotFoundError('No encontré el esqueleto de los músicos en tus juegos (hace falta al menos Warriors of Rock).')


def esqueleto_wor():
    """Bytes del esqueleto de musico de Warriors of Rock (global_skeletons.pak, clave ee0e52c8): brazos mas cortos y pelvis mas alta que el
    de World Tour que usa el Studio. Lo usa el importador de Blender. None si no esta WoR."""
    if 'esqueleto_wor' in _MEM: return _MEM['esqueleto_wor']
    x = None
    try:
        import rb3_pak
        d = carpeta(WOR)
        pk = next((y for y in comprimidos(d).iterdir() if y.name.lower() == 'pak'), None) if d is not None else None
        f = next((y for y in pk.iterdir() if y.name.lower() == 'global_skeletons.pak.xen'), None) if pk else None
        if f is not None: x = next((b for e, b in rb3_pak.filas(_leer_pak(f)) if e[4] & 0xffffffff == 0xee0e52c8), None)
    except Exception: x = None
    _MEM['esqueleto_wor'] = x
    return x
