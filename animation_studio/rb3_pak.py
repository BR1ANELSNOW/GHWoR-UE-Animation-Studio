"""Arma el pak de cancion de WoR (a<id>_song.pak.xen) a partir de una cancion de Rock Band 3 ya leida (rb3, rb3_chart).

Filas: qb de la cancion (secciones vacias), qb de eventos de banda (loops nativos de WoR copiados de una cancion nativa),
5 textos, el .note (chart) y el .perf (camaras generadas desde el VENUE; el resto copiado de la plantilla).
La plantilla es una cancion NATIVA de WoR (FreeRide_song.pak.xen de la carpeta del juego): asi los loops de banda existen seguro.
"""
import copy, os, pathlib, struct, sys

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import qbfile, chnk, rb3, rb3_chart
from qblib import key

BS = chr(92)
QB, NOTE, PERF = key('.qb'), key('.note'), key('.perf')
QS_LANG_EXT = [0x4ef04440, 0x71dc4bcc, 0x1f27f236, 0xc039ac89, 0x2df62899]
SONG_QB = ['anim_notes', 'anim', 'drums_notes', 'scripts', 'cameras_notes', 'cameras', 'crowd_notes', 'crowd', 'lightshow_notes', 'lightshow', 'performance', 'facial', 'scriptevents']
END = {0x2cb3ef3b, 0xb524565f}
KIND, TIME = 0xa6d2d890, 0x906b67ba
KEEP_KINDS = {0x0da14a2e, 0x679800b9, 0x51348e2c} | {key('band_changefacialanims'), key('band_playloop')}
# notas de camara de WoR (tabla del juego): 8-11 guitarrista, 13-16 cantante, 18-21 bajista, 23-26 baterista, 28-31 escenario, 43 publico, 75 orbita
CORTE = {'directed_all': [28, 29, 30], 'directed_all_cam': [28, 29], 'directed_all_lt': [28], 'directed_all_yeah': [43], 'directed_all_far': [28, 30],
         'directed_vocals': [13, 14, 15], 'directed_vocals_cam': [13, 14], 'directed_vocals_np': [13], 'directed_crowd': [43], 'directed_crowd_g': [43], 'directed_crowd_b': [43],
         'directed_guitar': [8, 9, 10], 'directed_guitar_cam': [8, 9], 'directed_guitar_np': [8], 'directed_guitar_cls': [11], 'directed_guitar_cam_pr': [8, 9], 'directed_guitar_cam_pt': [8],
         'directed_bass': [18, 19, 20], 'directed_bass_cam': [18, 19], 'directed_bass_np': [18], 'directed_bre': [28], 'directed_brej': [28],
         'directed_drums': [23, 24, 25], 'directed_drums_pnt': [23], 'directed_drums_np': [23], 'directed_drums_lt': [24], 'directed_drums_kd': [26],
         'directed_duo_guitar': [8, 20], 'directed_duo_bass': [18, 10], 'directed_duo_drums': [23, 13], 'directed_duo_gb': [8, 18], 'directed_stagedive': [43], 'directed_crowdsurf': [43]}
COOP = {'coop_all_behind': 31, 'coop_all_far': 28, 'coop_all_near': 30, 'coop_front_behind': 31, 'coop_front_near': 30, 'coop_d_behind': 26, 'coop_d_near': 25,
        'coop_v_behind': 16, 'coop_v_near': 15, 'coop_b_behind': 21, 'coop_b_near': 20, 'coop_g_behind': 11, 'coop_g_near': 10, 'coop_d_closeup_hand': 35,
        'coop_d_closeup_head': 23, 'coop_v_closeup': 13, 'coop_b_closeup_hand': 36, 'coop_b_closeup_head': 18, 'coop_g_closeup_hand': 33, 'coop_g_closeup_head': 8,
        'coop_dv_near': 25, 'coop_bd_near': 21, 'coop_dg_near': 10, 'coop_bv_behind': 21, 'coop_bv_near': 15, 'coop_gv_behind': 11, 'coop_gv_near': 15,
        'coop_kv_behind': 16, 'coop_kv_near': 15, 'coop_bg_behind': 11, 'coop_bg_near': 20, 'coop_bk_behind': 21, 'coop_bk_near': 20, 'coop_gk_behind': 11, 'coop_gk_near': 10,
        'coop_dv_behind': 25, 'coop_bd_behind': 21, 'coop_dg_behind': 10, 'coop_d_near_head': 23, 'coop_g_near_head': 8, 'coop_v_near_head': 13, 'coop_b_near_head': 18}
CICLO = [75, 13, 8, 28, 18, 23, 29, 14, 9, 43, 19, 24, 30, 75]


def dir_plantilla(game_root):
    import juego
    d = juego.datos(game_root)
    p = next((x for x in (d / 'compressed' / 'songs').glob('*') if x.name.lower() == 'freeride_song.pak.xen'), None) if d.is_dir() else None
    if p is not None: return p
    raise FileNotFoundError('No encuentro FreeRide_song.pak.xen (plantilla nativa de WoR) en ' + str(game_root))


def filas(b):
    out = []; off = 0
    while off < len(b) - 31:
        e = list(struct.unpack_from('>8I', b, off))
        if e[0] in END: break
        out.append((e, b[off + e[1]:off + e[1] + e[2]])); off += 32
    return out


def standalone(rows):
    head = bytearray(((len(rows) + 1) * 32 + 4095) // 4096 * 4096); pay = bytearray()
    for j, (e, d) in enumerate(rows):
        while len(pay) % 32: pay.append(0)
        e = list(e); o = j * 32; e[1] = len(head) + len(pay) - o; e[2] = len(d); struct.pack_into('>8I', head, o, *e); pay.extend(d)
    struct.pack_into('>8I', head, len(rows) * 32, 0x2cb3ef3b, 0, 0, 0, 0, 0, 0, 0)
    return bytes(head + pay)


def camaras(venue, mapa, div, duracion_ms):
    """Cortes de camara [(inicio_ms, largo_ms, nota)]. Primero los cortes normales [coop_*] del VENUE (tabla de Onyx), luego los dirigidos
    [do_directed_cut ...]; los huecos largos se rellenan rotando tomas (el generador de venue de Onyx hace algo parecido)."""
    cuts = []
    for tick, pista, txt in venue:
        t = txt.strip('[]').split(); ms = int(round(rb3.ticks_a_ms(tick, div, mapa)))
        if len(t) == 1 and t[0].lower() in COOP: cuts.append((ms, [COOP[t[0].lower()]]))
        elif len(t) >= 2 and t[0] == 'do_directed_cut' and t[1] in CORTE: cuts.append((ms, CORTE[t[1]]))
    cuts.sort(); out = []; n = 0
    tiempos = [c[0] for c in cuts] + [duracion_ms]
    t = 0; k = 0
    while t < duracion_ms:
        while k < len(cuts) and cuts[k][0] < t: k += 1
        if k < len(cuts) and cuts[k][0] <= t + 300: nota = cuts[k][1][n % len(cuts[k][1])]; k += 1
        else: nota = CICLO[n % len(CICLO)]
        sig = next((c for c in tiempos if c > t + 300), duracion_ms)
        largo = min(sig - t, 6000 if nota in (28, 30, 31, 75) else 8000)
        if largo < 800: largo = 800
        out.append((t, min(largo, 65535), nota)); t += largo; n += 1
    return out


_EXTRAS = None
PERF_BASES = [0x878200ca, 0xadebe97f, 0x3b398ffd, 0xd822c342]      # estructuras de animaciones: hombre, mujer y sus dos variantes de carrera
ACTOR = {0x3ac1877c: 0, 0x6e965b60: 1, 0xc2a28080: 2}      # indice de actor en el .perf: guitarrista, bajista, cantante


def extras_loop():
    """{clave de loop: [claves de sus camaras _c01.._c03 que existen en WoR]} (data/loop_extras.pkl)."""
    global _EXTRAS
    if _EXTRAS is None:
        import pickle
        try: _EXTRAS = pickle.load(open(AQUI / 'data' / 'loop_extras.pkl', 'rb'))
        except Exception: _EXTRAS = {}
    return _EXTRAS


def preparar_loops(loops):
    """El .perf trae, por actor, la lista de loops que el juego PRE-CARGA (50 palabras: cada loop seguido de sus camaras _c01.._c03). Un loop que no
    esta en esa lista no se carga y el musico queda rigido con los brazos estirados. Devuelve (loops que caben, {rol: {'A': [...], 'B': [...]}})."""
    ajenas = claves_wt()                                    # no estan en el archivo de animaciones del juego: en la lista de precarga lo hacen caer; van en el pak
    ex = extras_loop(); res = []; listas = {}; usados = {}; cambiados = 0
    for x in sorted(loops, key=lambda q: q[0]):
        t, r, a, b = x[:4]; L = listas.setdefault(r, {'A': [], 'B': []}); U = usados.setdefault(r, {'A': set(), 'B': set(), 'pares': []})
        wa = L['A'] + ([] if a in U['A'] or a in ajenas else [a] + ex.get(a, [])); wb = L['B'] + ([] if b in U['B'] or b in ajenas else [b] + ex.get(b, []))
        if len(wa) <= 50 and len(wb) <= 50:
            L['A'], L['B'] = wa, wb; U['A'].add(a); U['B'].add(b)
            if (a, b) not in U['pares']: U['pares'].append((a, b))
            res.append(list(x))
        else:                                              # ya no cabe otro loop distinto: se repite uno de los que si estan
            a2, b2 = U['pares'][len(res) % len(U['pares'])]; y = list(x); y[2], y[3] = a2, b2; res.append(y); cambiados += 1
    return res, listas, cambiados


def perf_nuevo(plantilla_perf, sid, cortes, listas=None, momentos_cam=()):
    q = 0x1c
    k, n, t = struct.unpack_from('>3I', plantilla_perf, q); q += 12 + n * 7            # autocutcameras
    k2, n2, t2 = struct.unpack_from('>3I', plantilla_perf, q); fin_momentos = q + 12 + n2 * 7
    head = struct.pack('>7I', 0x40a001a3, key(sid), 6, 0x424056ad, 0, 0, 0)
    auto = struct.pack('>3I', k, len(cortes), t) + b''.join(struct.pack('>IHB', a, l, nt) for a, l, nt in cortes)
    momentos = struct.pack('>3I', k2, len(momentos_cam), t2) + b''.join(struct.pack('>IHB', a, min(l, 65535), nt) for a, l, nt in sorted(momentos_cam))
    cola = plantilla_perf[fin_momentos:]
    if listas is not None and len(cola) == 4 * 1012:         # 4 secciones (A, B, A, A) de 12 bytes de cabecera + 5 actores de 50 palabras
        nueva = bytearray(cola)
        import zlib
        for sec in range(4):
            lado = 'B' if sec == 1 else 'A'
            # El juego busca cada lista por nombre: clave = CRC(<estructura de animaciones> + "_" + <nombre de la cancion>). Con la clave de FreeRide
            # no la encuentra, usa las animaciones genericas y los loops pedidos por la cancion no se cargan (musicos rigidos).
            clave = (zlib.crc32(('_' + sid).lower().encode(), PERF_BASES[sec] ^ 0xFFFFFFFF) ^ 0xFFFFFFFF) & 0xFFFFFFFF
            struct.pack_into('>I', nueva, sec * 1012, clave)
            for rol, ai in ACTOR.items():
                pal = (listas.get(rol, {}).get(lado, []) + [0] * 50)[:50]
                struct.pack_into('>50I', nueva, sec * 1012 + 12 + ai * 200, *pal)
        cola = bytes(nueva)
    return head + auto + momentos + cola


def eventos_banda(plantilla_qb2, sid):
    """Eventos de banda iniciales (loops nativos + caras) copiados de la plantilla."""
    h, secs = qbfile.read(plantilla_qb2); ev = None
    for s in secs:
        if s[0] == 0x200c00: ev = s
    items = [st for st in ev[3][2] if dict((i, v) for t_, i, v in st[2]).get(TIME, 0) <= 3300 and (dict((i, v) for t_, i, v in st[2]).get(KIND, 0) & 0xffffffff) in KEEP_KINDS]
    return items


ROL = {'guitarrista': 0x3ac1877c, 'bajista': 0x6e965b60, 'cantante': 0xc2a28080}


def pool_loops():
    import datos_juego
    v = datos_juego.cargar('loops.pkl', None)          # los que usan las canciones de WoR de la copia del usuario
    if not v or not all(v.values()): raise FileNotFoundError('No encontré los loops de banda en tu copia de Warriors of Rock.')
    return v


_MOM = None
def momentos():
    """Catalogo de momentos de banda (data/momentos.pkl, de mk_momentos.py): clips de varios musicos a la vez."""
    global _MOM
    if _MOM is None:
        import pickle
        import datos_juego; _MOM = datos_juego.con_viejo('momentos.pkl', 'momentos.pkl', [])
        import animaciones_estudio; _MOM = list(_MOM) + animaciones_estudio.fichas()          # al final: los numeros de los demas no cambian
        for m in _MOM: m.setdefault('notas_de_antes', notas_de_clase(m['clase'])); m['clase'] = con_ranuras(m['clase'], m.get('roles') or ())
    return _MOM


SLAVE = 0xfbf730f6                              # cadena de IK con objetivos propios de la animacion (126/127)
CAMPOS_MANOS = (0xdc908ab8, 0x269fb7db, 0x55cc895e, 0xd8611ec5, 0x0d80e8bb)          # ik_targetl, ik_targetr, strum, fret, chord
MANOS_EN_GUITARRA = (0xbdc53cf2, 0xbdc53cf2, 0x0203b372, 0x0203b372, 0x0203b372)
_MANOS = None


def campos_de_clip(k):
    """Valores de CAMPOS_MANOS con los que el juego original reproduce esa animacion de guitarrista o bajista en un clip; None si no esta en ninguno."""
    global _MANOS
    if _MANOS is None:
        _MANOS = {}
        for m in momentos():
            for t, i, x in (m.get('clase') or (0, 0, ()))[2]:
                if i != 0xc5d6bef1: continue
                for ev in x[2] or ():
                    d = {j: v for _, j, v in ev[2]}
                    if d.get(0xa1dc81f9, 0) & 0xffffffff not in (ROL_DE_LETRA['g'], ROL_DE_LETRA['b']): continue
                    if all(j in d for j in CAMPOS_MANOS): _MANOS.setdefault(d.get(0x98549ba4, 0) & 0xffffffff, tuple(d[j] & 0xffffffff for j in CAMPOS_MANOS))
    return _MANOS.get(k & 0xffffffff)


def manos_de_clip(k):
    """(izquierda, derecha): manos que el juego original saca de la guitarra en esa animacion (aplausos, punos en alto)."""
    c = campos_de_clip(k); return (c[0] == SLAVE, c[1] == SLAVE) if c else (False, False)


_WT = None
def pool_wt():
    """Animaciones de World Tour que WoR no trae: {rol: [(clave, nombre, origen, segundos, bytes)]} (data/pool_wt.pkl). Van DENTRO de la cancion."""
    global _WT
    if _WT is None:
        import pickle
        try: _WT = pickle.load(open(AQUI / 'data' / 'pool_wt.pkl', 'rb'))
        except Exception: _WT = {}
    return _WT


_RB3 = None


# Las animaciones de cuerpo de Rock Band 3 todavia se ven mal en el juego: apagadas en el Studio (no se ofrecen ni se asignan solas).
# GHWOR_RB3_ANIM=1 las vuelve a prender. Las canciones viejas que ya las usan se siguen detectando (claves_wt / aviso del mod apagado).
RB3_ANIM = os.environ.get('GHWOR_RB3_ANIM') == '1'


def pool_rb3():
    """Animaciones de Rock Band 3 que el Studio ofrece: vacio mientras RB3_ANIM este apagado."""
    return _pool_rb3_todo() if RB3_ANIM else {}


def _pool_rb3_todo():
    """Animaciones de Rock Band 3 del mod 'Rock Band 3 - animaciones' (mk_mod_rb3.py): {letra: [(clave, nombre, origen, segundos, bytes)]}."""
    global _RB3
    if _RB3 is None:
        import pickle
        try: _RB3 = __import__('datos_juego').aparte('pool_rb3.pkl') or {}
        except Exception: _RB3 = {}
    return _RB3


def mod_rb3_prendido():
    """True si el mod de animaciones de Rock Band 3 existe y esta prendido (sin el, una cancion que las usa hace caer el juego)."""
    try:
        import rb3_anim, re
        idx = rb3_anim._indice()
        if not idx: return False
        ini = next(iter(idx.values()))[0].parent / 'mod.ini'
        return re.search(r'(?mi)^\s*enabled\s*=\s*1', ini.read_text(encoding='utf8')) is not None
    except Exception: return False


def claves_wt():
    """Animaciones que WoR no trae (World Tour, Rock Band 3 y los mocaps del usuario): viajan dentro del pak de la cancion y nunca en las listas de precarga del .perf."""
    import mocap, animaciones_estudio
    return set(mocap.lista()) | set(animaciones_estudio.lista()) | {x[0] for l in pool_wt().values() for x in l} | {x[0] for l in _pool_rb3_todo().values() for x in l}


def ska_de_biblioteca(lib, k, tol=3):
    """.ska en formato WoR de una animacion de la biblioteca de juegos (las de World Tour se convierten)."""
    import ska_wt2wor as SK
    d = lib.read(k)
    if d is None: return None
    import mocap, animaciones_estudio
    if k in mocap.lista() or k in animaciones_estudio.lista(): return d                                  # ya sale armada para WoR
    import ik_wt
    de_wor = lib.es_de_wor(k) if hasattr(lib, 'es_de_wor') else not SK.is_wt(d)
    if tol == 3 and hasattr(lib, 'como_en_wor'): return lib.como_en_wor(k, d)        # la misma que muestra el Studio (cacheada)
    return ik_wt.a_wor(d, de_wor, tol, k=k)          # World Tour, Band Hero, GH5: guitarra al alcance y 126/127 en las manos (si no, el juego estira los brazos)


MIC_ON, MIC_OFF = 0x679800b9, 0x44ddb52d          # band_showmic / band_hidemic (los usan las originales para coros)
MIC_ANTES, MIC_DESPUES, MIC_PAUSA = 1500, 1200, 6000          # ms: se prende antes de la frase, se apaga despues y solo en pausas largas


def plan_coros(est):
    """{letra: {'face': [(ms, .ska)], 'mic': [(ms, 1 prendido / 0 apagado)]}} de las armonias que traiga la cancion."""
    import rb3_face
    plantilla = __import__('datos_juego').archivo('face_template.ska'); out = {}
    for letra, c in (est.get('coros') or {}).items():
        if not c.get('notas'): continue
        face = rb3_face.generar(plantilla, [tuple(x) for x in c['notas']], [tuple(x) for x in c['letras']])
        mic = []; fin = None
        for a, z in sorted(c['frases']):
            if fin is None: mic.append((max(0, a - MIC_ANTES), 1))
            elif a - fin > MIC_PAUSA: mic += [(fin + MIC_DESPUES, 0), (max(fin + MIC_DESPUES + 1, a - MIC_ANTES), 1)]
            fin = z if fin is None else max(fin, z)
        if fin is not None: mic.append((fin + MIC_DESPUES, 0))
        out[letra] = dict(face=face, mic=mic)
    return out


def loops_y_cara(sid, S, secs, est, cara=True):
    """Plan de banda: [(ms, rol, loopA, loopB)] con un cambio de loop por seccion (loops nativos de WoR) y los tramos de lipsync [(ms, .ska)]."""
    import random, struct as st_, rb3_face
    pool = pool_loops(); rnd = random.Random(S); loops = []
    marcas = [st_.unpack('>I', x[:4])[0] for n, tn, sz, its in secs if n == 'guitarmarkers' for x in its]
    t_fin = est['duracion_ms']; tiempos = []; t = 0
    for m in sorted(marcas):
        if m - t >= 12000 or not tiempos: tiempos.append(m); t = m
    t = (tiempos[-1] if tiempos else 0)
    while t + 28000 < t_fin: t += rnd.randint(22000, 30000); tiempos.append(t)
    tiempos = sorted(set(x for x in tiempos if 4000 < x < t_fin - 5000)); previo = {}
    for t in tiempos:
        for r in ROL.values():
            opciones = [x for x in pool.get(r, []) if x[:2] != previo.get(r)] or pool.get(r, [])
            if not opciones: continue
            a, b_, n = rnd.choices(opciones, weights=[1 + x[2] for x in opciones])[0]; previo[r] = (a, b_); loops.append((t, r, a, b_))
    notas = [st_.unpack('>IHB', x) for n, tn, sz, its in secs if n == 'vocals' for x in its]
    letras = [(st_.unpack('>I', x[:4])[0], x[4:].decode('utf-16-be').strip(chr(0))) for n, tn, sz, its in secs if n == 'vocallyrics' for x in its]
    face = rb3_face.generar(__import__('datos_juego').archivo('face_template.ska'), notas, letras) if (notas and cara) else []
    return loops, face


def tipo_seccion(t):
    import re
    t = re.sub(r'[^a-z ]', ' ', t.lower().replace('_', ' ')).strip()
    for k in ('prechorus', 'pre chorus', 'chorus', 'verse', 'bridge', 'solo', 'intro', 'outro', 'breakdown', 'interlude', 'riff', 'break', 'jam'):
        if k in t: return k.replace(' ', '')
    return 'otro'


def generar_luces(secs, qs, est, S):
    """Luces para la cancion: por cada seccion se copia el patron de una seccion nativa de WoR del mismo tipo y duracion parecida."""
    import pickle, random, struct as st_
    import datos_juego; lib = datos_juego.con_viejo('luces.pkl', 'luces_lib.pkl', {}); rnd = random.Random(S + 1)
    marcas = sorted((st_.unpack('>II', x) for n, tn, sz, its in secs if n == 'guitarmarkers' for x in its))
    if not marcas or marcas[0][0] > 3000: marcas = [(0, 0)] + marcas
    out = []
    for i, (t0, k) in enumerate(marcas):
        t1 = marcas[i + 1][0] if i + 1 < len(marcas) else est['duracion_ms']
        tipo = 'intro' if k == 0 else tipo_seccion(qs.get(k, '').replace(chr(92) + 'u[m]', ''))
        cand = lib.get(tipo) or lib.get('verse', [])
        if not cand: continue
        cand = sorted(cand, key=lambda x: abs(x[0] - (t1 - t0)))[:8]; dur, notas = rnd.choice(cand)
        for rel, v in notas:
            if t0 + rel < t1: out.append([t0 + rel, v])
    return out



# ---- Clips de camara: animacion de cuerpo + camara juntas (como las clases nativas: eventos por rol + camaras 'TRG_Geo_Camera_Performance_<ROL>01').
# El juego dispara la camara de un clip con una entrada de camara de momento en el .perf (notas 3 = cantante, 4 = guitarrista, 5 = bajista).
# Que camaras usa cada uno, como en Metallica: cantante o banda Moment01-03, guitarrista 04-06, bajista 07-09. Asi dos clips de musicos distintos pueden
# correr a la vez y la fila de camaras elige a cual mirar.
RANURA_DE = {'v': 0, 'g': 3, 'b': 6}


def ranuras_de(roles, n):
    """Las ranuras de las n camaras de un clip de esos musicos. La cuarta (hay clips de banda que la tienen) va a la ultima libre."""
    roles = list(roles); a = RANURA_DE.get(roles[0], 0) if len(roles) == 1 else 0; out = list(range(a, a + min(3, n)))
    return out + [i for i in (8, 7, 6, 5, 4, 3, 2, 1, 0) if i not in out][:n - len(out)]


def con_ranuras(clase, roles):
    """Copia de la clase con sus camaras en las ranuras de esos musicos."""
    from camaras import CAM_INDICE, T_INT
    lista = next((x[2] for t, i, x in clase[2] if i == 0x94a0d895), None)
    if not lista: return clase
    nuevas = [(c[0], c[1], [(T_INT, CAM_INDICE, r)] + [x for x in c[2] if x[1] != CAM_INDICE]) + tuple(c[3:]) for c, r in zip(lista, ranuras_de(roles, len(lista)))]
    return (clase[0], clase[1], [(t, i, (x[0], x[1], nuevas) + tuple(x[3:])) if i == 0x94a0d895 else (t, i, x) for t, i, x in clase[2]]) + tuple(clase[3:])


def nota_de_letra(letra): return nota_de_ranura(RANURA_DE.get(letra, 0))


def nota_de_ranura(i):
    """Nota del .perf que muestra la camara de indice i del clip activo. La nota elige la ranura, no al musico (89,7 % de 1638 clips originales)."""
    return 3 + i if i < 4 else 90 + i
NOMBRE_CAM = {'v': b'TRG_Geo_Camera_Performance_SING01', 'g': b'TRG_Geo_Camera_Performance_GUIT01', 'b': b'TRG_Geo_Camera_Performance_BASS01'}
ROL_DE_LETRA = {'g': 0x3ac1877c, 'b': 0x6e965b60, 'v': 0xc2a28080}
NOMBRE_ROL = {'g': b'guitarist_start', 'b': b'bassist_start', 'v': b'vocalist_start'}
CONST_ROL = {'g': 0xbdc53cf2, 'b': 0xbdc53cf2, 'v': 0xfbf730f6}
_NOMBRES = None


def notas_voz(info):
    """[(inicio_ms, duracion_ms, tono)] de las notas de voz (la letra) del chart de la cancion."""
    import struct as st_
    try:
        div, pistas = rb3.midi(info['mid']); secs, qs, est = rb3_chart.convertir(div, pistas)
        return [st_.unpack('>IHB', x) for n, tn, sz, its in secs if n == 'vocals' for x in its]
    except Exception: return None


def camara_fuera(ska):
    """True si la camara de clip (anclada al musico) se va a mas de 6 m, baja del piso o sube a mas de 5 m en algun momento."""
    try:
        import core, camara_real as CR, numpy as np
        c = core.Clip.from_ska(ska)
        for f in range(0, max(1, c.frames), 10):
            cam = CR.camara_de_clip(c, f, (0.0, 0.0, 0.0))
            if cam is None: return False
            C = np.array(cam[0], float)
            if np.linalg.norm(C[[0, 2]]) > 6.0 or C[1] < 0.03 or C[1] > 5.0: return True
    except Exception: return False
    return False


def preparar_cara(info):
    """Fija en rb3_face el audio de la voz (volumen y frecuencias), el milo y la letra de la cancion."""
    import rb3_face
    rb3_face.MILO = info.get('milo') or None; rb3_face.VOZ = rb3_face.envolvente_voz(info)
    rb3_face.FORM = rb3_face.formantes_voz(info) if rb3_face.VOZ is not None else None; rb3_face.NOTAS = None if info.get('voz_lipsync') else notas_voz(info)          # con audio de lipsync propio manda el audio, no la letra
    rb3_face.SINTETICO = bool(info.get('lipsync_rb3')) and not rb3_face.MILO
    rb3_face.LS_EXTERNO = None
    if info.get('lipsync_stagetour'):
        try: rb3_face.LS_EXTERNO = rb3_face.lipsync_stagetour(info['lipsync_stagetour'], info.get('longitud_ms'))
        except Exception: rb3_face.LS_EXTERNO = None
    return rb3_face


def nombres_anim():
    global _NOMBRES
    if _NOMBRES is None:
        import pickle
        try: _NOMBRES = pickle.load(open(AQUI / 'data' / 'anim_nombres.pkl', 'rb'))
        except Exception: _NOMBRES = {}
    return _NOMBRES


def biblioteca(plan):
    if '_lib' not in plan:
        import core
        plan['_lib'] = core.Library(plan.get('root'))
    return plan['_lib']


_SEGURAS = None
def camaras_seguras():
    """{letra: [(clave de camara, nombre, duracion s, metricas)]}: camaras de clip que se quedan cerca del musico (data/camaras_seguras.pkl, de seleccionar_camaras.py)."""
    global _SEGURAS
    if _SEGURAS is None:
        import pickle
        try: _SEGURAS = pickle.load(open(AQUI / 'data' / 'camaras_seguras.pkl', 'rb'))
        except Exception: _SEGURAS = {}
    return _SEGURAS


def clip_de_camara(plan, base, letra_forzada=None):
    """Para una camara de animacion '<animacion>_c0N' de la biblioteca, la animacion de cuerpo que la acompana: dict(letra, anim, frames) o None
    (si no existe la animacion hermana, o es de varios musicos: esas van como momentos de banda)."""
    import re
    n = nombres_anim().get(base)
    m = re.match(r'(?i)^(.+)_c0\d$', n or '')
    if not m: return None
    anim = m.group(1); k = key(anim); lib = biblioteca(plan)
    if k not in lib.idx: return None
    pre = anim.lower().split('_')[0]
    letra = {'guit': 'g', 'g': 'g', 'sing': 'v', 's': 'v', 'b': 'b', 'bass': 'b'}.get(pre)
    if letra_forzada in ('g', 'b') and letra in ('g', 'b'): letra = letra_forzada       # el bajista usa las animaciones 'guit_' (y las camaras que las acompanan)
    if letra is None: return None
    try:
        import ska_wt2wor as SK
        frames = int(SK.parse(lib.read(k)).duration * 60)
    except Exception: return None
    return dict(letra=letra, anim=k, frames=max(2, frames))


def clip_para_propia(plan, cp):
    """Camara propia sin animacion de cuerpo: el juego solo acepta camaras que pertenecen a un clip (camara TRG_Geo_Camera_Performance_<ROL>01 + evento de cuerpo +
    nota en el .perf); con una camara suelta ('CAM_PROPIA', clase sin eventos) se queda cargando. Se la convierte en clip con el loop que el musico ya tiene en ese instante."""
    try:
        import nombres_es, ska_wt2wor as SK
        p = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
        letra = p.get('letra') or {'Cantante': 'v', 'Guitarrista': 'g', 'Bajista': 'b'}.get(nombres_es.objetivo(nombres_anim().get(p.get('base')) or cp[2]) or '', 'v')
        if letra not in ROL_DE_LETRA: letra = 'v'
        rol = ROL_DE_LETRA[letra]; lib = biblioteca(plan)
        wt = claves_wt(); ls = sorted((x for x in plan['loops'] if x[1] == rol and x[2] not in wt), key=lambda x: x[0]); a = None     # las de World Tour no pueden ir dentro del pak
        for x in ls:
            if x[0] <= cp[0]: a = x[2]
        if a is None and ls: a = ls[0][2]
        if a is None or not lib.available(): return None
        frames = int(SK.parse(lib.read(a)).duration * 60)
        return dict(letra=letra, anim=a, frames=max(2, frames))
    except Exception:
        return None


LETRA_DE_NOTA = {**{n: 'g' for n in range(8, 12)}, **{n: 'v' for n in range(13, 17)}}      # notas de camara cercanas: 8-11 guitarrista, 13-16 cantante


def fijar_cortes(plan, paso=0.25):
    """Fuerza lo del Studio: cada corte de camara por NOTA (cercano al guitarrista o al cantante) lo elige el juego entre varias tomas; el Studio solo
    muestra una. Se lo reemplaza por una camara propia con la toma exacta que muestra el Studio (la misma variante y el mismo recorrido, muestreados
    cada `paso` s), que el juego no puede reinterpretar. Quedan como estan los que no se pueden fijar: tomas lejanas, del escenario, del publico o en
    orbita, las que siguen una animacion y las que el juego descartaria por salirse del mapa (camara_fuera).
    Devuelve (plan nuevo, cuantos se fijaron)."""
    try:
        import numpy as np, camaras as CM, camara_real as CR
        D = CR.datos(); lib = biblioteca(plan)
        if not D or not lib.available(): return plan, 0
        base = None
        for k, *_ in CM.lista_camaras(lib)[:40]:
            try:
                d = lib.read(k)
                import ska_wt2wor as _S
                if d is not None and _S.parse(d).bones >= 2: base = d; break
            except Exception: continue
        if base is None: return plan, 0
        resto, nuevas = [], []
        for c in sorted(plan['cortes'], key=lambda c: c[0]):
            t0, l, n = c[0], c[1], c[2]; letra = LETRA_DE_NOTA.get(n)
            if letra is None or l < 600 or letra not in D['actores']: resto.append(c); continue
            var = int(t0 // 1000); largo = l / 1000.0; marca = np.array(D['actores'][letra], dtype=float); ms = []
            ok = True
            for s in list(np.arange(0.0, largo, paso)) + [largo]:
                cam = CR.camara(n, s / largo, var, None)
                if cam is None: ok = False; break
                C, R, fov = cam; ms.append((float(s), np.array(C, dtype=float) - marca, np.array(R, dtype=float), float(fov)))
            if not ok: resto.append(c); continue
            ska = CM.fijar_toma(base, ms, largo)
            if camara_fuera(ska): resto.append(c); continue
            nuevas.append([t0, l, 'toma fija (nota %d)' % n, ska, {'letra': letra, 'fijada': True, 'corte_original': tuple(c)}])
        if not nuevas: return plan, 0
        p2 = dict(plan); p2['cortes'] = resto; p2['cam_propias'] = list(plan.get('cam_propias', [])) + nuevas
        return p2, len(nuevas)
    except Exception:
        return plan, 0


def desde_de(cp):
    """Milisegundos de la animacion que un clip de camara se saltea al empezar (arranca por la mitad)."""
    return max(0, int((cp[4].get('desde') or 0) if len(cp) > 4 and isinstance(cp[4], dict) else 0))


def camaras_de_cp(cp):
    """Las camaras del clip, cada una con forma de bloque: la suya y las otras de la misma animacion (c01 = Moment01, c02 = Moment02...)."""
    p = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
    out = [cp]
    for x in (p.get('tomas') or [])[:2]: out.append([cp[0], cp[1], cp[2], x.get('ska'), {**{k: p[k] for k in ('clip', 'letra', 'desde') if k in p}, **{k: v for k, v in x.items() if k != 'ska'}}])
    return out


def camara_para_exportar(plan, cp):
    """La animacion de camara tal como viaja: si el clip arranca por la mitad, la camara tambien."""
    p = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}; d = desde_de(cp)
    if not d: return _camara_entera(plan, cp)
    import camaras as CM
    if p.get('base') is None: return CM.cortar(CM.reparar(cp[3]), max(0, d - int(p.get('cam_desde') or 0)) / 1000.0)          # la de un pak reabierto ya venia cortada
    return CM.cortar(_camara_entera(plan, [cp[0], cp[1] + d] + list(cp[2:])), d / 1000.0)


def _camara_entera(plan, cp):
    """La animacion de camara que viaja en el pak. Si el bloque usa solo un tramo de una camara larga (camaras de cancion entera de otros juegos),
    se rehace desde la original recortada al largo del bloque: sin la bandera de tiempos largos y mucho mas chica."""
    try:
        import camaras as CM, struct as _s
        p = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
        base = p.get('base'); largo = cp[1] / 1000.0
        if base is None: return CM.reparar(cp[3])
        lib = biblioteca(plan); data = lib.read(base) if lib.available() else None
        if data is None: return CM.reparar(cp[3])
        largo_ok = _s.unpack_from('>f', data, 0x28)[0] <= largo + 1.0          # siempre se rehace: proyectos viejos traen bytes con banderas mal puestas
        return CM.ajustar(data, (p.get('dx', 0.0), p.get('dy', 0.0), p.get('dz', 0.0)), (p.get('rx', 0.0), p.get('ry', 0.0), p.get('rz', 0.0)), p.get('fov', 1.0), espejo=p.get('espejo', False), hasta=largo if p.get('clip') else None if largo_ok else largo + 0.25)
    except Exception:
        return cp[3]


_TOMAS = {}
def _clave_toma(plan, cp):
    par = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
    return (id(cp[3]), cp[0], cp[1], cp[2], repr({k: [(id(x.get('ska')), {q: w for q, w in x.items() if q != 'ska'}) for x in v] if k == 'tomas' else v for k, v in par.items() if k != 'clip_ska'}), hash(tuple(tuple(x[:4]) for x in plan['loops'])))


def toma_de(plan, cp):
    """(cuerpo, ska, cuadros, motivo) de un clip de camara, tal como se exporta. Guardado: se pide en cada cuadro."""
    ck = _clave_toma(plan, cp)
    if ck not in _TOMAS:
        if len(_TOMAS) >= 512: _TOMAS.clear()
        cl = cuerpo_de_toma(plan, cp); suyas = camaras_de_cp(cp); r = [toma_exportable(plan, c, cl) for c in suyas]; skas = [(j, x[0]) for j, x in enumerate(r) if x[0] is not None]
        _TOMAS[ck] = (cl, skas[0][1] if skas else None, r[0][1], None if skas else r[0][2], skas, [c[3] for c in suyas])      # se guardan los .ska para que sus id no se reusen
    return _TOMAS[ck][:4]


def skas_de(plan, cp):
    """[(numero de camara dentro del clip, ska)] de las que se pueden llevar al juego."""
    toma_de(plan, cp); return _TOMAS[_clave_toma(plan, cp)][4]


def ska_de_nota(plan, cp, nota):
    """La camara de ese clip que elige la nota."""
    cl = toma_de(plan, cp)[0]; return next((s for j, s in skas_de(plan, cp) if cl and nota_de_ranura(RANURA_DE[cl['letra']] + j) == nota), None)


def tomas_de_clips(plan):
    """[(inicio, largo, nota, indice en cam_propias)] de los clips que llevan camara al juego: una entrada por camara, cada una con el largo del clip."""
    out = []
    for i, cp in enumerate(plan.get('cam_propias', [])):
        cl, ska, frames, _ = toma_de(plan, cp)
        for j, _s in skas_de(plan, cp) if ska is not None else (): out.append((int(cp[0]), min(int(cp[1]), max(1, frames * 1000 // 60)), nota_de_ranura(RANURA_DE[cl['letra']] + j), i))
    return out


def reparto_de_clips(propias):
    """[(inicio, largo, nota, indice del clip, numero de toma, total)]: el largo de cada clip repartido entre sus camaras, como en los momentos."""
    de = {}; out = []
    for e in propias: de.setdefault(e[3], []).append(e)
    for i, l in de.items(): out += [e + (i, j, len(l)) for j, e in enumerate(entradas_camara(l[0][0], l[0][1], [x[2] for x in l]) if len(l) > 1 else [tuple(l[0][:3])])]
    return out


def cuerpo_de_toma(plan, cp):
    params = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
    return (params.get('clip') or clip_de_camara(plan, params.get('base'), params.get('letra'))
            or clip_para_propia(plan, cp))


def toma_exportable(plan, cp, cuerpo):
    """SKA, cuadros y motivo de descarte compartidos por la vista y el exportador."""
    if cuerpo is None:
        return None, 0, 'cam_sin_cuerpo_omitidas'
    frames = max(2, min(cuerpo['frames'] - desde_de(cp) * 60 // 1000, max(2, -int(-cp[1] * 60 // 1000))))      # hacia arriba: si no, el clip termina un cuadro antes que su bloque
    if cp[3] is None:
        return None, frames, None
    ska = camara_para_exportar(plan, cp)
    if camara_fuera(ska):
        return None, frames, 'cam_fuera_omitidas'
    return ska, frames, None


def clase_clip(sid, i, clip, k_cams, frames_cam):
    """(id de clase, clase en formato WoR, ventana en cuadros): un evento de cuerpo para el musico + sus camaras [(numero, clave)]."""
    from camaras import T_INT, T_KEY, T_STR, T_STRUCT, T_ARRAY, OUT_EVENTS, OUT_CAMS, OUT_EXTRA, CAM_INDICE, CAM_NOMBRE, CAM_KEY
    letra = clip['letra']; fin = max(2, min(clip['frames'], frames_cam)); cid = key('%s_clipcam_%d' % (sid, i)); c = CONST_ROL[letra]
    ma = ((campos_de_clip(clip['anim'])) if letra in 'gb' else None) or (c, c, 0x0203b372, 0x0203b372, 0x0203b372)          # las que sueltan el instrumento (aplausos) van con sus propias manos
    ev = ('struct', 256, [(T_KEY, 0xa1dc81f9, ROL_DE_LETRA[letra]), (T_STR, 0x3b8011e6, NOMBRE_ROL[letra]), (T_KEY, 0x98549ba4, clip['anim']),
                          (T_INT, 0x289bdeeb, 1), (T_INT, 0x39e03f6d, fin), (T_INT, 0xdd8d1e1f, 1),
                          *[(T_KEY, j, v) for j, v in zip(CAMPOS_MANOS, ma)]], 0)
    cams = [('struct', 256, [(T_INT, CAM_INDICE, RANURA_DE[letra] + j), (T_STR, CAM_NOMBRE, NOMBRE_CAM[letra]), (T_KEY, CAM_KEY, k)], 0) for j, k in k_cams]
    clase = ('struct', 256, [(T_ARRAY, OUT_EVENTS, ('array', T_STRUCT, [ev], None, 0)), (T_ARRAY, OUT_CAMS, ('array', T_STRUCT, cams, None, 0)), (T_ARRAY, OUT_EXTRA, ('array', 65536, [], 0, 0))], 0)
    return cid, clase, fin


# listas de camaras de una clase y la ranura de la primera: las de World Tour, Metallica y Van Halen no numeran sus camaras y vale el lugar en la lista
LISTAS_CAMARAS = ((0x94a0d895, 0), (0x66197d08, 0), (0x663138fa, 3), (0xfd5e24eb, 6), (0x51be2e55, 9))          # cameras, vocalist_, bassist_, guitarist_, secondary_cameras


def camaras_de_clase(clase):
    """[(nota, camara)] de una clase, en orden."""
    from camaras import CAM_INDICE
    out = []
    try:
        d = {i: v for t, i, v in clase[2]}
        for lista, desde in LISTAS_CAMARAS:
            for j, cam in enumerate(d[lista][2] or [] if lista in d else []):
                r = {i: v for t, i, v in cam[2]}.get(CAM_INDICE, desde + j)
                if r < 10: out.append((nota_de_ranura(r), cam))
    except Exception: pass
    return out


def notas_de_clase(clase):
    """Notas de camara de una clase, en orden: salen de la ranura de cada camara."""
    return [n for n, _ in camaras_de_clase(clase)]


MARCA_DE_EVENTO = {b'guitarist_start': 'g', b'bassist_start': 'b', b'vocalist_start': 'v', b'drummer_start': 'd'}


def marca_de_rol(clase, letra):
    """La marca donde el juego para a ese musico durante un clip: la que nombra su evento (3b8011e6). En muchos momentos es la de otro musico."""
    try:
        from camaras import OUT_EVENTS
        for ev in {i: v for t, i, v in clase[2]}[OUT_EVENTS][2]:
            d = {i: v for t, i, v in ev[2]}
            if ROL_DE_LETRA.get(letra, 0x4570735d if letra == 'd' else None) == d.get(0xa1dc81f9, 0) & 0xffffffff:
                return MARCA_DE_EVENTO.get(d.get(0x3b8011e6, b'').rstrip(b'\0').lower(), letra)
    except Exception: pass
    return letra


def entradas_camara(t0, largo, notas):
    """Reparte la duracion del clip entre sus camaras: [(inicio, largo, nota)]."""
    if not notas: return []
    paso = max(300, int(largo) // len(notas)); return [(int(t0) + j * paso, paso, nt) for j, nt in enumerate(notas)]


def entradas_de(mm):
    """Camaras de un momento de la linea: las que trae la cancion oficial, o el reparto de siempre."""
    m = momentos()[mm[2]]
    if 'entradas' in m: return [(int(mm[0]) + a, l, n) for a, l, n in m['entradas']]
    return entradas_camara(mm[0], tramo_momento(mm), notas_de_clase(m['clase']))


HUECO_MINIMO = 50          # ms


def cortes_de_respaldo(cortes, duracion_ms):
    """Cubre huecos del PERF con la toma general frontal (nota WoR 30)."""
    fin = 0
    respaldo = []
    for inicio, largo, *_ in sorted(cortes):
        if inicio - fin > HUECO_MINIMO:             # un hueco de un par de cuadros seria un destello de la toma general
            respaldo.append((fin, inicio - fin, 30))
        fin = max(fin, inicio + largo)
    if fin < duracion_ms:
        respaldo.append((fin, duracion_ms - fin, 30))
    # La duración del PERF es un entero de 16 bits por corte.
    return [(a + offset, min(65535, l - offset), n)
            for a, l, n in respaldo for offset in range(0, l, 65535)]


def tapar_con_cortes(entradas, plan, minimo=300):
    """Las camaras de un momento solo van donde el usuario no puso una camara suya (corte o camara propia): la que pone el usuario tapa la del momento."""
    tapas = sorted((int(c[0]), int(c[0]) + int(c[1])) for c in list(plan.get('cortes', [])) + list(plan.get('cam_propias', [])))
    out = []
    for e in entradas:
        a, l, n = e[:3]; resto = e[3:]; trozos = [(int(a), int(a) + int(l))]
        for t0, t1 in tapas:
            nuevos = []
            for x0, x1 in trozos:
                if t1 <= x0 or t0 >= x1: nuevos.append((x0, x1)); continue
                if t0 > x0: nuevos.append((x0, t0))
                if t1 < x1: nuevos.append((t1, x1))
            trozos = nuevos
        out += [(x0, x1 - x0, n) + tuple(resto) for x0, x1 in trozos if x1 - x0 >= minimo]
    return out


def tramo_momento(mm):
    """Milisegundos en que el momento manda: su parte en conjunto (la camara mas larga, sin cortar al musico que menos dura).
    Un musico con animacion mas larga sigue despues, pero eso ya no tapa las camaras del usuario."""
    mc = momentos(); m = mc[mm[2]] if 0 <= mm[2] < len(mc) else {}
    if False and len(mm) > 3:                                         # (24-11: recorte de momentos desactivado, el momento va entero)
        tope = max((m.get('dura_roles') or {}).values() or [int(mm[1])]) - int(mm[3])
        return max(1, min(int(mm[1]), int(tope)))
    return max(1, min(int(mm[1]), int(m.get('principal') or mm[1] + desde_mom(mm)) - desde_mom(mm)))


def desde_mom(mm):
    """Milisegundos del momento que se saltean al empezar."""
    return max(0, int(mm[3])) if len(mm) > 3 else 0


STARTFRAME, ENDFRAME, CHARACTERS, COMMANDS, CTIME = 0x289bdeeb, 0x39e03f6d, 0xc5d6bef1, 0x65c1ecd3, 0x906b67ba


def recortar_clase(clase, desde, largo):
    """Clase de clip para un pedazo (desde, largo en ms) de la animacion: el juego hace cada musico desde SU startframe hasta
    SU endframe (los START/END del evento BODY no alcanzan: con solo eso el musico arrancaba igual en el cuadro 0).
    Los comandos del clip (esconder/mostrar instrumento, microfono) se corren al inicio del pedazo."""
    import copy
    s0 = int(round(desde * 60 / 1000.0)); s1 = s0 + max(1, int(round(largo * 60 / 1000.0)))
    c = copy.deepcopy(clase); items = []
    for t_, i, v in c[2]:
        if i == CHARACTERS and isinstance(v, tuple):
            for e in v[2]:
                fin = next((x for tt, ii, x in e[2] if ii == ENDFRAME), s1)
                e[2][:] = [(tt, ii, s0 if ii == STARTFRAME else (min(s1, fin) if ii == ENDFRAME else x)) for tt, ii, x in e[2]]
        elif i == COMMANDS and isinstance(v, tuple):
            for e in v[2]:
                e[2][:] = [(tt, ii, max(0, min(int(x) - int(desde), int(largo))) if ii == CTIME else x) for tt, ii, x in e[2]]
        items.append((t_, i, v))
    return (c[0], c[1], items) + tuple(c[3:])


def clase_pedazo(rol, anim, desde, largo):
    """Clase de clip de un solo musico (copiada de un momento del catalogo con ese rol) que hace la animacion anim."""
    import copy
    for m in momentos():
        roles_ = next((v for t_, i, v in m['clase'][2] if i == 0xc5d6bef1), None)
        for e in (roles_[2] if roles_ else []):
            d = {i: v for t_, i, v in e[2]}
            if d.get(0xa1dc81f9) == rol:
                e2 = copy.deepcopy(e); items = []
                for t_, i, v in e2[2]:
                    if i == 0x98549ba4: v = anim
                    elif i == 970997613: v = int(round((desde + largo) * 60 / 1000.0))
                    elif i == STARTFRAME: v = int(round(desde * 60 / 1000.0))
                    elif i == 0x3b8011e6:          # startnode: el de SU lugar (los momentos traen 'vocalist_start' para todos y el bajista quedaba atras del cantante)
                        v = {0x3ac1877c: b'guitarist_start', 0x6e965b60: b'bassist_start', 0xc2a28080: b'vocalist_start'}.get(rol, v)
                    elif i in CAMPOS_MANOS and rol != ROL_DE_LETRA['v']:          # las manos de ESTA animacion, no las del momento que se copia
                        v = (campos_de_clip(anim) or MANOS_EN_GUITARRA)[CAMPOS_MANOS.index(i)]
                    items.append((t_, i, v))
                hay = {i for _, i, _v in items}
                if rol != ROL_DE_LETRA['v'] and not hay & set(CAMPOS_MANOS):          # clases que no traen las manos aca, y sin ellas no rasguea ni marca los trastes
                    items += [(68864, i, v) for i, v in zip(CAMPOS_MANOS, campos_de_clip(anim) or MANOS_EN_GUITARRA)]
                return ('struct', 256, [(68608, 0xc5d6bef1, ('array', 68096, [('struct', 256, items, 0)], None, 0)), (68608, 2493569173, ('array', 65536, [], 0, 0)),
                                        (68608, 1707207891, ('array', 65536, [], 0, 0))], 0)
    raise ValueError('no hay un momento de catalogo con ese musico para copiar su clase')


def dura_anim(plan, k):
    """Milisegundos de una vuelta de la animacion k (su archivo); 0 si no se encuentra."""
    cache = plan.setdefault('_duran', {})
    if k not in cache:
        try:
            import core; lib = core.Library(plan.get('root')); cache[k] = int(round(struct.unpack_from('>f', lib.read(k), 0x28)[0] * 1000))
        except Exception: cache[k] = 0
    return cache[k]


def primera_de_rol(plan, rol):
    """Instante de la animacion de fondo de ese musico: la primera que no es un pedazo (se repite cuando no suena otra)."""
    return min((int(x[0]) for x in plan['loops'] if x[1] == rol and not pedazo(x)), default=None)


def una_pasada(plan):
    """Regla 24-11: cada animacion que pone el usuario se hace UNA vez, lo que dura (o hasta la siguiente de ese musico); no se repite
    por la linea de tiempo. Salen como pedazos [t, rol, a, b, largo, 0]; la primera de cada musico queda ademas de fondo.
    Encima de un momento de banda con ese musico manda el momento: esas no salen."""
    if plan.get('oficial'): return []                                   # cancion oficial: los loops se repiten hasta el siguiente, como los hizo el juego
    mc = momentos(); out = []
    vent = []
    for mm in plan.get('momentos', []):
        if 0 <= mm[2] < len(mc): vent.append((int(mm[0]), int(mm[0]) + tramo_momento(mm), {ROL_DE_LETRA[l] for l in (mc[mm[2]].get('roles') or {}) if l in ROL_DE_LETRA}))
    for x in sorted(plan['loops'], key=lambda q: q[0]):
        if pedazo(x) or int(x[0]) == primera_de_rol(plan, x[1]): continue
        t = int(x[0]); sig = min((int(y[0]) for y in plan['loops'] if y[1] == x[1] and int(y[0]) > t), default=None)
        largo = dura_anim(plan, x[2]) or (sig - t if sig else 0)
        if sig is not None: largo = min(largo, sig - t)
        if largo <= 0: continue
        if any(a <= t < b and x[1] in roles for a, b, roles in vent): continue
        out.append([t, x[1], x[2], x[3], int(largo), 0])
    return out


def clase_desde(sid, clase, desde, cuadros, por_s=60):
    """(clase, {clave nueva: clave de la animacion}) para un clip que arranca `desde` ms adentro y dura `cuadros`. El juego solo hace las animaciones
    sueltas desde el cuadro 0, asi que las del cuerpo y las de camara viajan cortadas (skas_cortadas) y la clase arranca en 0. por_s = cuadros por segundo de la clase."""
    import copy
    c = copy.deepcopy(clase); claves = {}; ini = 0
    def otra(k): n = key('%s_corte_%08x_%d' % (sid, k & 0xffffffff, desde)); claves[n] = k & 0xffffffff; return n
    for t_, i, v in c[2]:
        if i == CHARACTERS and isinstance(v, tuple):
            for e in v[2]: e[2][:] = [(tt, ii, otra(x) if ii == 0x98549ba4 else 0 if ii == STARTFRAME else cuadros if ii == ENDFRAME else x) for tt, ii, x in e[2]]
        elif i in [l for l, _ in LISTAS_CAMARAS] and isinstance(v, tuple):
            for e in v[2] or []: e[2][:] = [(tt, ii, otra(x) if ii == 0x98549ba4 else x) for tt, ii, x in e[2]]
        elif i == COMMANDS and isinstance(v, tuple):
            for e in v[2] or []:
                if isinstance(e, tuple): e[2][:] = [(tt, ii, max(0, int(x) - int(desde)) if ii == CTIME else x) for tt, ii, x in e[2]]
    return c, claves


def ska_desde(ska, cuadro):
    """Una animacion (de cuerpo o de camara) a partir de ese cuadro (60 por segundo)."""
    import ska_wt2wor as SK
    a = SK.parse(ska)
    if a.duration <= 0: return ska                                       # una pose quieta
    if a.bones <= 3:
        import camaras as CM; return CM.cortar(ska, cuadro / 60.0)
    return cortar_ska(ska, cuadro, int(round(a.duration * 60)))


ANOTADO = '_estudio'          # lista propia dentro del pak de la cancion: que se corto y de donde, para reabrirla igual (el juego no la usa)


def anotar(sid, nombre2, notas):
    """notas: [(clase, desde en ms, id del momento, [(clave nueva, clave original)])] y [('cam', clave, camara de la biblioteca, espejada)]."""
    out = []
    for n in notas:
        l = [1, n[1], n[2], int(n[3])] if n[0] == 'cam' else [2, n[0], int(n[1]), n[2]] + [x for par in n[3] for x in par]
        out += [len(l)] + [int(x) & 0xffffffff for x in l]
    return (2100224, key(sid + ANOTADO), nombre2, ('array', 65792, out, None, 0), False)


def leer_anotado(lista):
    """({clase: (desde, id del momento, {clave nueva: original})}, {camara: (camara de la biblioteca, espejada)})."""
    cortes, cams = {}, {}; q = 0; l = [int(x) & 0xffffffff for x in lista or []]
    while q < len(l):
        x = l[q + 1:q + 1 + l[q]]; q += 1 + l[q]
        if x[:1] == [1]: cams[x[1]] = (x[2], bool(x[3]))
        elif x[:1] == [2]: cortes[x[1]] = (x[2], x[3], dict(zip(x[4::2], x[5::2])))
    return cortes, cams


def cortar_ska(ska, desde, cuadros):
    """Los `cuadros` cuadros de una .ska de WoR a partir de `desde`, como animacion nueva que empieza en 0. El juego no hace nada con una clase
    de un solo musico que arranca en un cuadro distinto de 0 (medido el 18-12), asi que el tramo tiene que viajar cortado."""
    import core, numpy as np
    sk = core.Skeleton(); c = core.Clip.from_ska(ska); n = core.Clip(c.nbones)
    desde = max(0, min(int(desde), c.frames - 2)); fin = min(c.frames - 1, desde + int(cuadros)); n.frames = fin - desde + 1
    for viejo, nuevo, lee, rep in ((c.rot, n.rot, c.sample_rot, lambda b: sk.rest_q[b]), (c.trans, n.trans, c.sample_trans, lambda b: np.zeros(3))):
        for b, ks in viejo.items():
            if not ks or b >= sk.n: continue
            d = {f - desde: v for f, v in ks.items() if desde < f < fin}
            d[0] = lee(b, desde, rep(b)); d[fin - desde] = lee(b, fin, rep(b)); nuevo[b] = d
    import ska_wt2wor as SK
    return SK.write_wor(SK.parse(n.to_ska(sk)), dedupe=True, tol=3)          # sin claves repetidas


RETOMA_MIN = 400                 # ms: menos que esto no vale la pena retomar
RETOMA_ANTES = 30                # ms: arranca apenas antes de que termine lo de arriba, si no el juego muestra un instante la de fondo


def cortar_antes_de_las_nuestras(pedazos, plan):
    """Una animacion que sigue corriendo debajo de una de las «Animaciones del Estudio» le devuelve el instrumento al musico cuando termina (el bajo quedaba
    flotando en el medio del baile, 19-12): termina justo antes, y la que arrancaria encima no sale."""
    mc = momentos(); v = [(int(m[0]), int(m[0]) + int(m[1]), {ROL_DE_LETRA.get(l) for l in mc[m[2]]['roles']}) for m in plan.get('momentos', []) if 0 <= m[2] < len(mc) and mc[m[2]].get('estudio')]; out = []
    for x in pedazos:
        x = list(x); t = int(x[0])
        if any(a - 250 <= t < b - 250 and x[1] in r for a, b, r in v): continue
        corte = min((a - 100 for a, b, r in v if t < a and x[1] in r), default=None)
        if corte is not None: x[4] = min(int(x[4]), corte - t)
        out.append(x)
    return out


def retomas(pedazos, clips, momentos_plan):
    """Lo que el juego no hace solo: cuando un clip corto tapa a una animacion mas larga y termina, el juego vuelve a la de fondo (la cantante quedaba
    parada de 1:15 a 1:29 en callmewhenyouresober) y el Studio muestra que la larga sigue. Devuelve los tramos que faltan para que siga:
    [(inicio ms, largo ms, rol, clase, cuadro de arranque)]. clips = [(inicio, cuadros, letra)]."""
    mc = momentos(); ev = {}; nl = {v: k for k, v in ROL_DE_LETRA.items()}
    for x in pedazos:
        d, largo = pedazo(x)
        if x[1] in nl: ev.setdefault(x[1], []).append((int(x[0]), int(x[0]) + largo, ('p', x[2], d)))
    for t, cuadros, letra in clips:
        if letra in ROL_DE_LETRA: ev.setdefault(ROL_DE_LETRA[letra], []).append((int(t), int(t) + cuadros * 1000 // 60, ('c', None, 0)))
    for mm in momentos_plan:
        m = mc[mm[2]] if 0 <= mm[2] < len(mc) else None
        if not m: continue
        if m.get('evento') or m.get('estudio'):                          # clip propio de la cancion oficial: se queda como lo hizo el juego
            for l in m['roles']:
                if l in ROL_DE_LETRA: ev.setdefault(ROL_DE_LETRA[l], []).append((int(mm[0]), int(mm[0]) + int(mm[1]), ('c', None, 0)))
            continue
        for e in next((v[2] for _, i, v in m['clase'][2] if i == CHARACTERS), ()):
            r = {i: v for _, i, v in e[2]}.get(0xa1dc81f9, 0) & 0xffffffff
            if r in nl: ev.setdefault(r, []).append((int(mm[0]), int(mm[0]) + int((m['fin'] - m['ini']) * 1000 / 60) - desde_mom(mm), ('m', e, m['ini'] + desde_mom(mm) * 60 // 1000)))
    out = []
    for rol, l in ev.items():
        l.sort(key=lambda q: q[0]); hechos = set()
        for ini, fin, _ in l:
            if fin in hechos: continue
            activos = [x for x in l if x[0] <= fin < x[1]]
            if not activos: continue
            x = max(activos, key=lambda q: q[0])
            if x[0] > ini or x[2][0] == 'c': continue                      # ya esta sonando (empezo despues), o es una camara con animacion
            hasta = min([x[1]] + [y[0] for y in l if y[0] > fin]); t = max(0, fin - RETOMA_ANTES); largo = hasta - t
            if largo < RETOMA_MIN: continue
            hechos.add(fin); tipo, que, desde = x[2]
            if tipo == 'p':
                d = desde + t - x[0]; clase = clase_pedazo(rol, que, d, largo); s0 = int(round(d * 60 / 1000.0))
            else:
                import copy
                s0 = desde + int(round((t - x[0]) * 60 / 1000.0)); e = copy.deepcopy(que); s1 = s0 + max(1, int(round(largo * 60 / 1000.0)))
                e[2][:] = [(tt, i, s0 if i == STARTFRAME else s1 if i == ENDFRAME else v) for tt, i, v in e[2]]
                clase = ('struct', 256, [(68608, CHARACTERS, ('array', 68096, [e], None, 0)), (68608, 2493569173, ('array', 65536, [], 0, 0)),
                                         (68608, 0x65c1ecd3, ('array', 65536, [], 0, 0))], 0)
            out.append((t, largo, rol, clase, s0))
    return sorted(out, key=lambda q: q[0])


def pedazo(x):
    """(desde, largo) en ms si la animacion x de la linea es un pedazo elegido por el usuario, o None (loop que el juego repite)."""
    return (max(0, int(x[5] or 0)), int(x[4])) if len(x) > 5 and isinstance(x[4], int) and x[4] > 0 else None          # 6 campos: los planes viejos traen un largo suelto en x[4] que nunca llego al juego


def momento_tapado(mm, plan):
    """True si el usuario puso una camara suya (corte o camara propia) encima de este momento: entonces el momento no manda la camara."""
    a, b = mm[0], mm[0] + tramo_momento(mm)
    mc = momentos(); suyas = set(notas_de_clase(mc[mm[2]]['clase'])) if 0 <= mm[2] < len(mc) else set()          # un corte que elige una camara suya no lo tapa
    # un roce en el borde no lo tapa: la cola de la toma anterior (300 ms) o un corte que arranca en los ultimos 100 ms, que el juego igual dispara
    return any(c[0] < b - 100 and a + 300 < c[0] + c[1] for c in plan.get('cortes', []) if c[2] not in suyas)


def camaras_elegidas(plan, cortes=None, propias=None):
    """(resto de los cortes, [(inicio, largo, nota)]): los cortes que eligen una camara del momento o clip que corre ahi (nota de su ranura).
    Van a la lista de momentos del .perf. Duran hasta el corte que sigue o el final del momento: si no, el juego se comeria ese corte."""
    cortes = list(plan.get('cortes', []) if cortes is None else cortes)
    mc = momentos(); ventanas = []
    for mm in plan.get('momentos', []):
        if 0 <= mm[2] < len(mc):
            notas = notas_de_clase(mc[mm[2]]['clase'])
            if notas: ventanas.append((int(mm[0]), int(mm[0]) + tramo_momento(mm), notas))
    ventanas += [(int(e[0]), int(e[0]) + int(e[1]), (e[2],)) for e in (tomas_de_clips(plan) if propias is None else propias)]
    if not ventanas: return cortes, []
    inicios = sorted(int(c[0]) for c in cortes); resto, sacadas = [], []
    for c in cortes:
        t = int(c[0]); v = max((v for v in ventanas if v[0] <= t < v[1] and c[2] in v[2]), key=lambda v: v[0], default=None)          # el clip que empezo ultimo es el que suena
        if v is None: resto.append(c); continue
        fin = min([t + int(c[1]), v[1]] + [x for x in inicios if x > t][:1])
        sacadas.append((t, fin - t, int(c[2])))
    return resto, sacadas


def duenio_toma(plan, t, nota, propias=None):
    """De quien es la camara 'nota' en t: ('mom', momento), ('cp', indice del clip) o (None, None). De los que corren ahi y la tienen, el que empezo
    ultimo (el clip que suena en el juego)."""
    mc = momentos()
    c = [(x[0], 0, ('mom', x)) for x in plan.get('momentos', []) if 0 <= x[2] < len(mc) and x[0] <= t < x[0] + tramo_momento(x) and nota in notas_de_clase(mc[x[2]]['clase'])]
    c += [(e[0], 1, ('cp', e[3])) for e in (tomas_de_clips(plan) if propias is None else propias) if e[2] == nota and e[0] <= t < e[0] + e[1]]
    return max(c, key=lambda x: x[:2])[2] if c else (None, None)


def duenio_momento(plan, t, nota, propias=None):
    q, x = duenio_toma(plan, t, nota, propias); return x if q == 'mom' else None


def con_camara_a_la_vista(plan, cortes, propias):
    """Los momentos (indice) y los clips (-1 - indice) a los que les queda alguna toma en la cancion."""
    comunes, sacadas = camaras_elegidas(plan, cortes, propias); out = {e[3] for e in capas_camaras(plan, comunes, sacadas, propias)[2]}
    for a, l, n in sacadas:
        q, x = duenio_toma(plan, a, n, propias)
        if q == 'cp': out.add(-1 - x)
        elif q == 'mom': out.add(next(i for i, y in enumerate(plan['momentos']) if y is x))
    return out


def clase_sin_camaras(clase):
    """Copia de la clase del momento sin su lista de camaras (0x94a0d895): el juego la usa por su cuenta aunque no haya cortes."""
    import copy
    c = copy.deepcopy(clase); c[2][:] = [x for x in c[2] if x[1] != 0x94a0d895]; return c


def capas_camaras(plan, comunes, sacadas, propias_cam):
    """Regla de capas (24-11): las camaras del usuario (los cortes, elijan una de la sala o una de un momento) pisan siempre a las de los momentos y clips;
    entre las del usuario y entre momentos, la que empieza mas a la derecha queda arriba.
    Lo de abajo solo se ve donde no lo tapa nada posterior; un momento sigue con sus camaras cuando termina lo que le pusiste encima.
    (cortes comunes, elegidas, [(inicio, largo, nota, indice del momento o -1 - indice del clip, toma, total)])"""
    mc = momentos(); items = []; inicio_cp = {e[3]: int(e[0]) for e in propias_cam}
    for c in comunes: items.append(((int(c[0]), 1), 'c', tuple(c)))
    for e in sacadas: items.append(((int(e[0]), 2), 's', tuple(e)))
    for e in reparto_de_clips(propias_cam): items.append(((inicio_cp[e[3]], 1), 'm', tuple(e[:3]) + (-1 - e[3],) + tuple(e[4:])))
    for k, mm in enumerate(plan.get('momentos', [])):
        if 0 <= mm[2] < len(mc):
            ent = entradas_de(mm)
            for j, e in enumerate(ent): items.append(((int(mm[0]), 0), 'm', tuple(e) + (k, j, len(ent))))
    out = {'c': [], 's': [], 'm': []}
    ocultos = [(int(a), int(b) - int(a)) for a, b in plan.get('mom_recortes', [])]          # lo que cortaste de las tomas de los momentos
    for pr, tipo, e in items:
        # cualquier camara del usuario (corte, clip, elegida) pisa a las de los momentos, empiece donde empiece; entre las del usuario
        # manda la que empieza despues (un corte dura hasta el siguiente); entre momentos, el que empieza despues
        if tipo == 'm': tapas = [(o[0], o[1]) for pr2, t2, o in items if t2 != 'm' or pr2 > pr] + ocultos
        else: tapas = [(o[0], o[1]) for pr2, t2, o in items if t2 != 'm' and pr2 > pr]
        piezas = tapar_con_cortes([e], {'cortes': tapas}, minimo=300 if tipo == 'm' and (e[3] < 0 or 'entradas' not in mc[plan['momentos'][e[3]][2]]) else 1)
        if tipo in ('c', 's'): piezas = [x for x in piezas if x[0] == int(e[0])][:1]          # una toma no se retoma: en el juego cada pedazo es un corte nuevo y la toma arranca de nuevo ('la misma camara varias veces'); se ve desde su inicio hasta que la tapan
        out[tipo] += piezas
    return sorted(out['c']), sorted(out['s']), sorted(out['m'])


# Las notas 40 y 41 ('especial') son posiciones de relleno en WoR: miran fuera del escenario en todas las salas, salvo que este el mod de World
# Tour. Salen como Guitarrista a través del escenario (60) y Bajista 2 (19): las que existen en los 33 escenarios (69 falta en lhc/mall/paris; 18 en easterisland).
# La 9 falta en 23 de los 33 escenarios y las 34, 66 y 67 en casi todos: ahi el corte no se ve. Salen con una del mismo musico que esta en todos.
CAMARAS_DE_RELLENO = {40: 60, 41: 19, 9: 60, 34: 60, 66: 24, 67: 24}


def sin_relleno(cortes):
    return [tuple(c[:2]) + (CAMARAS_DE_RELLENO[c[2]],) + tuple(c[3:]) if c[2] in CAMARAS_DE_RELLENO else c for c in cortes]


def camaras_del_perf(plan, cortes_base, propias_cam, duracion):
    """(cortes, camaras de momento, cantidad de respaldos) tal como quedan en el .perf. Lo usan el export y la vista del Studio: una sola regla."""
    of = plan.get('oficial')
    if of:
        import oficiales
        if not propias_cam and oficiales.firma_camaras(plan) == of['firma_camaras']:          # sin tocar: las dos listas de la cancion tal cual
            cortes, mom_cam = list(of['cortes']), list(of['cam_mom'])
            if plan.get('escenas'):
                import escenas_video; cortes, mom_cam = escenas_video.capas(plan, cortes, mom_cam)
            return cortes, mom_cam, 0
    else: cortes_base = sin_relleno(cortes_base)
    comunes, sacadas = camaras_elegidas(plan, cortes_base, propias_cam)
    cortes, elegidas, mom = capas_camaras(plan, comunes, sacadas, propias_cam)
    mom_cam = elegidas + [e[:3] for e in mom]
    if plan.get('escenas'):
        import escenas_video; cortes, mom_cam = escenas_video.capas(plan, cortes, mom_cam)
    respaldo = [] if of else cortes_de_respaldo(cortes + mom_cam, duracion)
    if of and mom_cam and max(mom_cam)[0] > max([c[0] for c in cortes], default=-1):          # sin un corte comun despues, el juego no dispara el ultimo momento: este queda tapado por el
        u = max(mom_cam); cortes = list(cortes) + [(u[0], max(1, u[1]), 30)]
    return sorted(cortes + respaldo), sorted(mom_cam), len(respaldo)


def huecos_del_plan(plan):
    """Cortes de respaldo que agregaria el export (huecos sin camara -> toma general, nota 30): [(inicio, largo, nota)]."""
    if plan.get('oficial'): return []
    q = {}
    orig = camaras_del_perf
    def espia(plan_, base, propias, dur):
        comunes, sacadas = camaras_elegidas(plan_, base, propias); c, el, mom = capas_camaras(plan_, comunes, sacadas, propias)
        mc_ = el + [e[:3] for e in mom]
        if plan_.get('escenas'):
            import escenas_video; c, mc_ = escenas_video.capas(plan_, c, mc_)
        q['r'] = cortes_de_respaldo(list(c) + list(mc_), dur)
        return orig(plan_, base, propias, dur)
    g = globals(); g['camaras_del_perf'] = espia
    try: camaras_del_plan(plan)
    finally: g['camaras_del_perf'] = orig
    return q.get('r', [])


def cortes_fijados(plan, propias):
    """Los cortes que fijar_cortes volvio clip: el original (por si la toma no se puede llevar) y encima el que elige la camara de ese clip."""
    de = {e[3]: e for e in reversed(propias)}; out = []
    for i, cp in enumerate(plan.get('cam_propias', [])):
        par = cp[4] if len(cp) > 4 and isinstance(cp[4], dict) else {}
        if 'corte_original' in par: out += [tuple(par['corte_original'])] + ([de[i][:3]] if i in de else [])
    return out


def actualizar_plan(plan):
    """Un plan de antes del 30-12 (sin 'camaras_v'): sus cortes elegian la camara de un momento con el numero viejo y el clip de camara mandaba sin corte.
    Queda igual a la vista: los numeros nuevos y, por cada clip, el corte que elige su camara."""
    if (plan.get('camaras_v') or 0) < 3:                                 # hasta la version 2 el inicio recortado no llegaba al juego: queda como se veia
        for x in plan.get('loops') or []:
            if len(x) > 5 and isinstance(x, list): x[5] = 0
        for x in plan.get('momentos') or []:
            if len(x) > 3 and isinstance(x, list): del x[3:]
    if plan.get('camaras_v'): plan['camaras_v'] = CAMARAS_V; return
    mc = momentos()
    for c in plan.get('cortes') or []:
        mm = max((m for m in plan.get('momentos') or [] if 0 <= m[2] < len(mc) and m[0] <= c[0] < m[0] + tramo_momento(m) and c[2] in mc[m[2]].get('notas_de_antes', ())), key=lambda m: m[0], default=None)
        if mm: x = mc[mm[2]]; c[2] = notas_de_clase(x['clase'])[x['notas_de_antes'].index(c[2])]
    plan['cortes'] = sorted(list(plan.get('cortes') or []) + [list(e[:3]) for e in tomas_de_clips(plan)], key=lambda c: c[0]); plan['camaras_v'] = CAMARAS_V


CAMARAS_V = 3


def camaras_del_plan(plan):
    """(cortes, camaras de momento) que exportaria este plan."""
    if plan.get('forzar_camaras', False): plan, _ = fijar_cortes(plan)
    propias = tomas_de_clips(plan); base = list(plan['cortes']) + cortes_fijados(plan, propias)
    return camaras_del_perf(plan, base, propias, int(plan.get('est', {}).get('duracion_ms', 0)))[:2]


def plan_inicial(info, plantilla, sid=None, cara=True):
    """Todo lo que genera el conversor y el editor puede modificar: chart, cortes de camara, loops de banda y lipsync."""
    sid = sid or info['id']; S = key(sid)
    div, pistas = rb3.midi(info['mid']); secs, qs, est = rb3_chart.convertir(div, pistas)
    mapa = rb3.tempos(pistas); dur = max(est['duracion_ms'], int(info['longitud_ms'] or 0)); est['duracion_ms'] = dur
    cortes = camaras(info['venue'], mapa, div, dur)
    import rb3_face; rb3_face.MILO = info.get('milo') or None; rb3_face.VOZ = rb3_face.envolvente_voz(info); rb3_face.FORM = rb3_face.formantes_voz(info) if rb3_face.VOZ is not None else None; rb3_face.NOTAS = None
    loops, face = loops_y_cara(sid, S, secs, est, cara)
    try:                                                              # las animaciones que la cancion de RB3 pide ([idle] [play] [mellow] [intense])
        import rb3_anim
        rb = None if not RB3_ANIM else rb3_anim.loops_de_cancion(pistas, div, info.get('genero'), rb3.campo(info.get('dta') or [], 'anim_tempo'), dur, S)
        if rb:
            letras_rb = {x[1] for x in rb}; loops = sorted([x for x in loops if x[1] not in letras_rb] + rb); est['loops_rb3'] = len(rb)
    except Exception as ex: est['loops_rb3_error'] = repr(ex)
    b = plantilla.read_bytes(); b = chnk.unpack(b) if b[:4] == b'CHNK' else b
    rows = filas(b); qbs = [d for e, d in rows if e[0] == QB]; perf_t = next(d for e, d in rows if e[0] == PERF)
    luces = generar_luces(secs, qs, est, S)
    return dict(camaras_v=CAMARAS_V, sid=sid, secs=secs, qs=qs, est=est, luces=luces, ska_extra=[], cam_propias=[], momentos=[], cortes=[list(c) for c in cortes], loops=[list(x) for x in loops], face=face, coros=plan_coros(est) if cara else {},
                base=eventos_banda(qbs[1], sid), perf_t=perf_t, div=div, mapa=mapa)


LIMITE_PAK = 9_400_000
LIMITE_OFICIAL = 20_000_000          # las oficiales editadas son solo para Ultimate Edition, que reserva 64 MB para la cancion

def limite(est):
    o = est.get('pak_original')          # algunas importadas (los momentos de Metallica) ya vienen mas grandes
    return max(LIMITE_OFICIAL, o + 4_000_000) if o else LIMITE_PAK


def construir(info, plantilla, sid=None, plan=None):
    """Devuelve (bytes del pak, estadisticas, qs). Las animaciones de World Tour que se embeben se aligeran si el pak pasa el limite del juego."""
    if plan and (plan.get('efectos') or plan.get('tomas_escena') or plan.get('modelos_3d')):          # efectos 3D de escena (efectos_escena.py): arma la escena y vuelve a entrar sin ellos
        import efectos_escena
        return efectos_escena.construir(info, plantilla, sid, plan)
    for tol in (3, 30, 80):
        pak, est, qs = _construir(info, plantilla, sid, plan, tol)
        if len(pak) <= limite(est) or not (est.get('embebidas') or est.get('escenas')): break
    est['pak_bytes'] = len(pak); est['pak_excedido'] = len(pak) > limite(est)
    return pak, est, qs


def _construir(info, plantilla, sid=None, plan=None, tol=3):
    """Devuelve (bytes del pak, estadisticas, qs). Si no se da plan se genera uno."""
    sid = sid or info['id']; S = key(sid)
    plan = plan or plan_inicial(info, plantilla, sid); est = plan['est']; secs = plan['secs']; qs = plan['qs']
    est['cam_fijadas'] = 0
    if plan.get('forzar_camaras', False): plan, est['cam_fijadas'] = fijar_cortes(plan)
    note = rb3_chart.a_note(secs, sid)
    propias = plan.get('cam_propias', [])
    nombre1 = key('songs' + BS + sid + '.mid.qb'); nombre2 = key('songs' + BS + sid + '_scripts.qb')
    plano = [x for par in est['drums_notes'] for x in par]
    traste = [int(x) for par in est.get('anim_notes', ()) for x in par]
    def sec(n):
        if n == 'anim_notes' and traste: return ('array', 65792, traste, None, 0)
        if n == 'drums_notes' and plano: return ('array', 65792, [x - (1 << 32) if x >= (1 << 31) else x for x in plano], None, 0)
        if n == 'lightshow_notes' and plan.get('luces'): return ('array', 65792, [int(x) for t, v in sorted(plan['luces']) for x in (t, v - (1 << 32) if v >= (1 << 31) else v)], None, 0)
        if n == 'lightshow': return ('array', 68096, [('struct', 256, [(65792, 0x906b67ba, 0), (68864, key('scr'), key('LightShow_SetTime')),
                                                                      (68096, key('params'), ('struct', 256, [(65792, key('time'), 3)], 0))], 0)], None, 0)
        return ('array', 65536, [], None, 0)
    out1 = [(2100224, key(sid + '_' + n), nombre1, sec(n), False) for n in SONG_QB if n != 'scriptevents']
    # eventos de la plantilla (FreeRide) que no sean loops de banda: los loops los define el plan (sin duplicados de la plantilla en el segundo 0 y los primeros 3 s)
    ev_items = [st for st in plan['base'] if (dict((i, v) for t_, i, v in st[2]).get(KIND, 0) & 0xffffffff) != 0x0da14a2e]; extra_rows = []
    por_rol = {}
    pedazos = [x for x in plan['loops'] if pedazo(x)] + una_pasada(plan)
    pedazos = cortar_antes_de_las_nuestras(pedazos, plan)
    for _x in sorted(plan['loops'], key=lambda q: q[0]):
        if not pedazo(_x) and int(_x[0]) == primera_de_rol(plan, _x[1]): por_rol.setdefault(_x[1], {})[int(_x[0])] = list(_x[:4])      # solo la de fondo
    loops_final = []
    for r, d in por_rol.items():
        ts = sorted(d); lst = [d[t] for t in ts]
        if ts[0] > 0: lst.insert(0, [0] + list(d[ts[0]][1:]))                                              # todo rol arranca con un loop en 0: antes del primero el muneco queda rigido
        loops_final += lst
    of = plan.get('oficial')
    if of: loops_final, listas_perf, n_reemp = [], None, 0                   # sus loops y su lista de precarga quedan como estan (oficiales.armar)
    else: loops_final, listas_perf, n_reemp = preparar_loops(loops_final)
    est['loops_reemplazados'] = n_reemp
    tomas = tomas_de_clips(plan); exportadas = []
    cortes_base = list(plan['cortes']) + cortes_fijados(plan, tomas)
    est.update(cam_clips=0, cam_bajo_omitidas=0, cam_fuera_omitidas=0,
               cam_sin_cuerpo_omitidas=0)
    for cp in propias:
        cl, ska, frames, motivo = toma_de(plan, cp)
        if motivo:
            est[motivo] += 1
        if ska is not None:
            est['cam_clips'] += 1
        exportadas.append((cp, cl, ska, frames))

    a_la_vista = con_camara_a_la_vista(plan, cortes_base, tomas)
    cortes, mom_cam, est['cortes_respaldo'] = camaras_del_perf(plan, cortes_base, tomas, int(est.get('duracion_ms', 0)))
    ad = int(plan.get('adelanto_cortes', ADELANTO_CORTES)); est['adelanto_cortes'] = ad
    perf = perf_nuevo(plan['perf_t'], sid, adelantar(cortes, ad), listas_perf, adelantar(mom_cam, ad))
    for _x in loops_final:
        t, r, a, b_ = _x[:4]
        ev_items.append(('struct', 256, [(65792, TIME, int(t)), (68864, KIND, 0x0da14a2e),
                                         (68096, 0x7031f10c, ('struct', 256, [(68864, 0xa1dc81f9, r), (68864, 0xaa721f56, a), (68864, 0xb58b7593, b_), (65792, 0x3f52d9c3, 0)], 0))], 0))
    clases = []; retoma_clips = []; anotadas = []; cortadas = {}
    import camaras as CM
    def cortar(cid, clase, desde, cuadros, mid=0, vel=1.0):
        """La clase de un clip que arranca por la mitad; sus animaciones cortadas se agregan al final."""
        cl_, claves = clase_desde(sid, clase, desde, cuadros); ini = next((x for t_, i_, v_ in clase[2] if i_ == CHARACTERS for e_ in v_[2] for tt, ii, x in e_[2] if ii == STARTFRAME), 0) if mid else 0
        for n, k_ in claves.items(): cortadas[n] = (k_, ini + int(round(desde * 60 * vel / 1000.0)))
        anotadas.append((cid, desde, mid, list(claves.items()))); return cl_
    for i, (cp, cl, ska, frames) in enumerate(exportadas):
        if not cl:
            continue
        ks = []
        for j, s_ in skas_de(plan, cp):
            k = key('%s_cam_%d' % (sid, i) if j == 0 else '%s_cam_%d_%d' % (sid, i, j)); ks.append((j, k)); extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], s_))
            pj = camaras_de_cp(cp)[j]; pj = pj[4] if len(pj) > 4 and isinstance(pj[4], dict) else {}
            if pj.get('base') is not None and not any(pj.get(q) for q in ('dx', 'dy', 'dz', 'rx', 'ry', 'rz')) and pj.get('fov', 1.0) == 1.0: anotadas.append(('cam', k, pj['base'], bool(pj.get('espejo'))))
        cid, clase, fin = clase_clip(sid, i, cl, ks, frames); retoma_clips.append((int(cp[0]), fin, cl['letra']))
        if desde_de(cp):                                             # el cuerpo se corta; las camaras ya vienen cortadas de toma_de
            solo_cuerpo = cortar(cid, clase_sin_camaras(clase), desde_de(cp), fin)
            clase = (clase[0], clase[1], [(t_, q_, next((v2 for _, q2, v2 in solo_cuerpo[2] if q2 == q_), v_)) for t_, q_, v_ in clase[2]]) + tuple(clase[3:])
        if ska is None or -1 - i not in a_la_vista:          # sin toma a la vista: el juego la usaria por su cuenta
            clase = clase_sin_camaras(clase)
        clases.append((2099712, cid, nombre2, clase, False))
        ev_items.append(('struct', 256, [(CM.T_INT, TIME, int(cp[0])), (CM.T_KEY, KIND, CM.BODY),
                                         (CM.T_STRUCT, 0x7031f10c, ('struct', 256, [(CM.T_KEY, CM.CLIPKEY, cid), (CM.T_INT, CM.START, 1), (CM.T_INT, CM.END, fin)], 0))], 0))
        # tambien las de World Tour: el mod WT solo deja cargadas las que se usan como loop; la del cuerpo de un clip va dentro de la cancion,
        # como las de los momentos de banda (video 23:45: g_orbitstrum y B_Jam2Crowd01 no se movian en el juego)
        if not any(e[4] == cl['anim'] for e, d_ in extra_rows):
            lib_ = biblioteca(plan); ska_ = ska_de_biblioteca(lib_, cl['anim'], tol) if lib_.available() else None
            if ska_ is None and len(cp) > 4:
                ska_ = cp[4].get('clip_ska')
                if ska_ is not None and cp[4].get('clip_ska_desde'):          # vino ya cortada en el pak que se reabrio
                    n_ = key('%s_corte_%08x_%d' % (sid, cl['anim'], desde_de(cp)))
                    if n_ in cortadas: cortadas[n_] = (cl['anim'], max(0, (desde_de(cp) - int(cp[4]['clip_ska_desde'])) * 60 // 1000))
            if ska_ is None:
                raise ValueError('Falta la animación %08x del clip de cámara «%s».' % (cl['anim'], cp[2]))
            extra_rows.append(([key('.ska'), 0, 0, S, cl['anim'], cl['anim'], 0, 0], ska_))
    # Las animaciones que WoR no trae (World Tour, Rock Band 3) viajan dentro del pak, las de fondo y las de una pasada, y no hace falta ningun mod.
    # Lo que hacia caer al juego era la clave en la lista de precarga del .perf (busca ahi solo en su archivo de animaciones): preparar_loops las deja afuera.
    lib = None; wt = claves_wt(); dentro_ = {e[4] for e, d_ in extra_rows}; ajenas = sorted({k for _x in loops_final + pedazos for k in _x[2:4] if k in wt})
    for k in ajenas:
        if k in dentro_: continue
        if lib is None: lib = biblioteca(plan)
        ska = ska_de_biblioteca(lib, k, tol) if lib.available() else None
        if ska is None: raise ValueError('Falta en la biblioteca la animación %s, que WoR no trae.' % (nombres_anim().get(k) or '%08x' % k))
        extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska))
    est['embebidas'] = est['wt_en_uso'] = len(ajenas)
    ska_viejas = list(plan.get('ska_extra', []))               # copias que traia un custom reabierto: van al final y solo si la biblioteca no la tiene
    # momentos de banda: una clase de clip (cada musico con su animacion) + un evento BODY en el instante elegido; las animaciones viajan en el pak,
    # como en las canciones nativas (clase y .ska dentro del pak de la cancion)
    mom = momentos(); ya = {e[4] for e, d_ in extra_rows}; est['momentos'] = 0; est['momentos_sin_archivo'] = 0
    for i, mm in enumerate(sorted(plan.get('momentos', []), key=lambda q: q[0])):
        t0, largo, idx = mm[0], mm[1], mm[2]
        if not (0 <= idx < len(mom)): continue
        m = mom[idx]; ini_, fin_ = m['ini'], m['fin'] // 2 if m.get('estudio') else m['fin']          # las nuestras: 30 por segundo, como cuenta el juego
        if m.get('evento'): continue                                 # propio de la cancion oficial: sale de su pak (oficiales.armar)
        if m.get('falta'): est['momentos_sin_archivo'] += 1; continue          # de un juego que el usuario no tiene
        # 24-11: el recorte de momentos no anda en el juego; a pedido del usuario el momento sale entero (START/END del catalogo)
        cid = key('%s_momento_%d' % (sid, i)); cl = m['clase'] if next(j for j, x in enumerate(plan['momentos']) if x is mm) in a_la_vista else clase_sin_camaras(m['clase'])
        if desde_mom(mm):
            por_s = 30 if m.get('estudio') else 60; ini_ = 0; fin_ = max(1, int(round(min(largo, (m['fin'] - m['ini']) * 1000 / 60.0 / m.get('tf', 1) - desde_mom(mm)) * por_s / 1000.0)))
            cl = cortar(cid, cl, desde_mom(mm), fin_, m.get('id') or 0, m.get('tf', 1))
        clases.append((2099712, cid, nombre2, cl, False))
        ev_items.append(('struct', 256, [(CM.T_INT, TIME, int(t0)), (CM.T_KEY, KIND, CM.BODY),
                                         (CM.T_STRUCT, 0x7031f10c, ('struct', 256, [(CM.T_KEY, CM.CLIPKEY, cid), (CM.T_INT, CM.START, ini_), (CM.T_INT, CM.END, fin_)], 0))], 0))
        if lib is None:
            import core; lib = core.Library(plan.get('root'))
        for k in m['skas']:
            if k in ya: continue
            ska = ska_de_biblioteca(lib, k, tol) if lib.available() else None
            if ska is None: est['momentos_sin_archivo'] += 1
            else: extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska)); ya.add(k)
        est['momentos'] += 1
    ya = {e[4] for e, d_ in extra_rows}
    for k, ska in ska_viejas:
        if k in wt or k in ya: continue                          # (antes iban primero y pisaban a las arregladas de los momentos)
        if lib is None:
            import core; lib = core.Library(plan.get('root'))
        nueva = ska_de_biblioteca(lib, k, tol) if lib.available() else None
        extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], nueva or ska)); ya.add(k)
    # la animacion de un pedazo viaja siempre en el pak, tambien las propias de WoR: el juego solo precarga las de fondo (lista del .perf) y sin
    # el .ska el evento no hace nada (18-12: ninguna sonaba si no la usaba ademas un clip o un momento)
    for k in sorted({int(x[2]) & 0xffffffff for x in pedazos} - {int(q) & 0xffffffff for q in ya}):
        if lib is None:
            import core; lib = core.Library(plan.get('root'))
        ska = ska_de_biblioteca(lib, k, tol) if lib.available() else None
        if ska is not None: extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska)); ya.add(k)
    for i, x in enumerate(sorted(pedazos, key=lambda q: q[0])):          # el pedazo de animacion que eligio el usuario; despues sigue su loop
        desde, largo = pedazo(x); cid = key('%s_pedazo_%d' % (sid, i)); cl = clase_pedazo(x[1], x[2], 0, largo)
        if desde: cl = cortar(cid, cl, desde, max(1, int(round(largo * 60 / 1000.0)))); desde = 0
        clases.append((2099712, cid, nombre2, cl, False))
        s0 = int(round(desde * 60 / 1000.0)); ev_items.append(('struct', 256, [(CM.T_INT, TIME, int(x[0])), (CM.T_KEY, KIND, CM.BODY),
                                         (CM.T_STRUCT, 0x7031f10c, ('struct', 256, [(CM.T_KEY, CM.CLIPKEY, cid), (CM.T_INT, CM.START, s0), (CM.T_INT, CM.END, s0 + max(1, int(round(largo * 60 / 1000.0))))], 0))], 0))
    ret = retomas(pedazos, retoma_clips, plan.get('momentos', [])); est['retomas'] = len(ret)
    for i, (t, largo, _, clase, s0) in enumerate(ret):
        if s0 > 0:                                  # el juego solo hace las que arrancan en 0: viaja el tramo cortado
            e = next(v for _, q, v in clase[2] if q == CHARACTERS)[2][0]; k = {q: v for _, q, v in e[2]}[0x98549ba4] & 0xffffffff
            if lib is None:
                import core; lib = core.Library(plan.get('root'))
            ska = next((d_ for e_, d_ in extra_rows if (e_[4] & 0xffffffff) == k), None) or (ska_de_biblioteca(lib, k, tol) if lib.available() else None)
            if ska is None: continue
            kt = key('%s_tramo_%d' % (sid, i)); n_ = max(1, int(round(largo * 60 / 1000.0)))
            if __import__('struct').unpack_from('>f', ska, 0x28)[0] <= 0: kt = k          # una pose quieta (dura 0) no se corta: vuelve entera
            else: extra_rows.append(([key('.ska'), 0, 0, S, kt, kt, 0, 0], cortar_ska(ska, s0, n_ + 2)))
            e[2][:] = [(tt, q, kt if q == 0x98549ba4 else 0 if q == STARTFRAME else n_ if q == ENDFRAME else v) for tt, q, v in e[2]]; s0 = 0
        cid = key('%s_retoma_%d' % (sid, i)); clases.append((2099712, cid, nombre2, clase, False))
        ev_items.append(('struct', 256, [(CM.T_INT, TIME, t), (CM.T_KEY, KIND, CM.BODY),
                                         (CM.T_STRUCT, 0x7031f10c, ('struct', 256, [(CM.T_KEY, CM.CLIPKEY, cid), (CM.T_INT, CM.START, s0), (CM.T_INT, CM.END, s0 + max(1, int(round(largo * 60 / 1000.0))))], 0))], 0))
    for n_, (k, cuadro) in sorted(cortadas.items()):                    # las animaciones de los clips que arrancan por la mitad
        if lib is None:
            import core; lib = core.Library(plan.get('root'))
        ska = next((d_ for e_, d_ in extra_rows if (e_[4] & 0xffffffff) == k), None) or (ska_de_biblioteca(lib, k, tol) if lib.available() else None)
        if ska is None: raise ValueError('Falta la animación %s de un clip que arranca por la mitad.' % (nombres_anim().get(k) or '%08x' % k))
        extra_rows.append(([key('.ska'), 0, 0, S, n_, n_, 0, 0], ska_desde(ska, cuadro)))
    if cortadas:                                                        # las enteras que ya no usa nadie no viajan
        usan = {x & 0xffffffff for c_ in clases for _, q_, v_ in c_[3][2] if isinstance(v_, tuple) for e_ in v_[2] or [] if isinstance(e_, tuple) for _, i_, x in e_[2] if i_ == 0x98549ba4} | {int(q) & 0xffffffff for x in loops_final for q in x[2:4]}
        extra_rows = [r for r in extra_rows if (r[0][4] & 0xffffffff) in usan or (r[0][4] & 0xffffffff) not in {k for k, _ in cortadas.values()}]
    if anotadas: clases.append(anotar(sid, nombre2, anotadas))
    for i, (t0, ska) in enumerate([] if of else plan['face']):
        k = key('%s_face_%d' % (sid, i)); extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska))
        ev_items.append(('struct', 256, [(65792, TIME, int(t0)), (68864, KIND, 0x7166b360),
                                         (68096, 0x7031f10c, ('struct', 256, [(68864, 0xa1dc81f9, ROL['cantante']), (68864, 2555681700, k)], 0))], 0))
    coros_ = {} if of else plan.get('coros') or {}
    if coros_:                                                       # el rol que canta coros maneja su microfono: fuera los de la plantilla para ese rol
        roles_c = {ROL_DE_LETRA[l] for l in coros_}
        ev_items = [st for st in ev_items if not ((dict((i, v) for t_, i, v in st[2]).get(KIND, 0) & 0xffffffff) in (MIC_ON, MIC_OFF)
                    and isinstance(dict((i, v) for t_, i, v in st[2]).get(0x7031f10c), tuple)
                    and (dict((i, v) for t_, i, v in dict((i, v) for t_, i, v in st[2])[0x7031f10c][2]).get(0xa1dc81f9, 0) & 0xffffffff) in roles_c)]
    for letra, c in sorted(coros_.items()):
        rol = ROL_DE_LETRA[letra]
        for i, (t0, ska) in enumerate(c.get('face', [])):
            k = key('%s_coro_%s_%d' % (sid, letra, i)); extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska))
            ev_items.append(('struct', 256, [(65792, TIME, int(t0)), (68864, KIND, 0x7166b360),
                                             (68096, 0x7031f10c, ('struct', 256, [(68864, 0xa1dc81f9, rol), (68864, 2555681700, k)], 0))], 0))
        for t0, on in c.get('mic', []):
            ev_items.append(('struct', 256, [(65792, TIME, int(t0)), (68864, KIND, MIC_ON if on else MIC_OFF),
                                             (68096, 0x7031f10c, ('struct', 256, [(68864, 0xa1dc81f9, rol)], 0))], 0))
    if plan.get('escenas'):                                          # escenas de video: sus clips y cambios de lugar, y la escena que va al lado (<sid>_scene.pak.xen)
        import escenas_video as EVD
        cl_, ev_, sk_, est['_escena'], tr_ = EVD.exportar(sid, plan, int(est.get('duracion_ms', 0))); clases += [(2099712, c_, nombre2, s_, False) for c_, s_ in cl_]; est['escenas'] = len(EVD.ventanas(plan))
        def campo_(st, c_): return next((v for t_, i, v in st[2] if i == c_), 0)
        ev_items = [st for st in ev_items if not ((campo_(st, KIND) & 0xffffffff) == CM.BODY and any(a <= campo_(st, TIME) < z for a, z in tr_))] + ev_          # en esos tramos mandan sus clips
        ya = {e[4] & 0xffffffff for e, d_ in extra_rows}
        for k in sorted(sk_ - ya):
            if lib is None:
                import core; lib = core.Library(plan.get('root'))
            ska = ska_de_biblioteca(lib, k, tol)
            if ska is None: raise ValueError('Falta la animación %08x de una escena de video.' % k)
            extra_rows.append(([key('.ska'), 0, 0, S, k, k, 0, 0], ska))
    if of:
        import oficiales
        tramos_ = tr_ if plan.get('escenas') else []; est.update(cortes=len(cortes) + est['cam_clips'], eventos_banda=len(ev_items), cambios_loop=len(plan['loops']), tramos_cara=len(plan['face']))
        return oficiales.armar(plan, clases, ev_items, extra_rows, (cortes, mom_cam), tramos_, est), est, qs
    ev_items.sort(key=lambda st: next((v for t_, i, v in st[2] if i == TIME), 0))
    evs = ('array', 68096, ev_items, None, 0)
    out1.append((2100224, key(sid + '_scriptevents'), nombre1, ('array', 65536, [], None, 0), False))
    out2 = clases + [(2100224, key(sid + '_scriptevents'), nombre2, evs, False)]
    head = bytes.fromhex('00000000000000001c' + '00' * 19)
    qb1 = qbfile.write(head, out1); qb2 = qbfile.write(head, out2)
    NL = chr(10)
    lines = ''.join('%08x "%s"' % (k, v) + NL for k, v in qs.items()); qsraw = bytes([0xff, 0xfe]) + (lines + NL + NL).encode('utf-16-le')
    rows_out = [((QB, 0, 0, S, nombre1, S, 0, 0), qb1), ((QB, 0, 0, S, nombre2, S, 0, 0), qb2)]
    rows_out += [((x, 0, 0, S, key('songs' + BS + sid + '.mid.qs'), S, 0, 0), qsraw) for x in QS_LANG_EXT]
    rows_out += extra_rows
    rows_out += [((NOTE, 0, 0, S, key('songs' + BS + sid + '.note'), S, 0, 0), note), ((PERF, 0, 0, S, key('songs' + BS + sid + '.perf'), S, 0, 0), perf)]
    est.update(cortes=len(cortes) + est['cam_clips'], eventos_banda=len(ev_items), cambios_loop=len(plan['loops']), tramos_cara=len(plan['face']))
    return standalone(rows_out), est, qs


ADELANTO_CORTES = 0         # ms: el juego pone el corte de camara ~45 ms despues que el cambio de animacion; el .perf lo lleva antes


def adelantar(cortes, ms):
    """Cortes del .perf corridos ms antes (sin pasar de 0; el de 0 queda en 0, el largo no cambia)."""
    return [(max(0, int(a) - ms) if int(a) > 0 else 0, l, n) for a, l, n in cortes]


def ini_con_adelanto(txt, ms, recortes=(), escenas=''):
    """song.ini con la seccion [Studio] adelanto_cortes (la lee mod_abierto para devolver los cortes a su lugar)."""
    import re
    txt = re.sub(r'(?ms)^\[Studio\][^\[]*', '', txt).rstrip() + '\n'
    rec = ' '.join('%d-%d' % (int(a), int(b)) for a, b in recortes)          # tomas de momento que cortaste
    return txt + '\n[Studio]\nadelanto_cortes = %d\n' % int(ms) + ('mom_recortes = %s\n' % rec if rec else '') + ('escenas = %s\n' % escenas if escenas else '')


def song_ini(info, sid):
    g = info['dta']
    def campo(n, d=''):
        v = rb3.campo(g, n); return v if isinstance(v, str) else d
    genero = {'poprock': 'Pop Rock', 'rock': 'Rock', 'metal': 'Metal', 'pop': 'Pop', 'punk': 'Punk', 'alternative': 'Alternative', 'latin': 'Latin'}.get(info['genero'] or '', (info['genero'] or 'Rock').title())
    sing = info.get('cantante') or ('female' if campo('vocal_gender', 'male') == 'female' else 'male')
    cat = info.get('categoria', 'rb3')                     # seccion de la lista de WoR (Stage Tour: stagetour, con su icono)
    return '\n'.join(['[ModInfo]', 'name = %s' % info['nombre'], 'description = %s (convertida con GHWoR UE Animation Studio)' % info.get('origen', 'Rock Band 3'), 'author = ', 'version = 1', '',
                      '[SongInfo]', 'converted = 1', 'checksum = ' + sid, 'title = %s' % info['nombre'], 'artist = %s' % info['artista'], 'year = %s' % (info['anio'] or 2010),
                      'artisttext = artist_text_by', 'originalartist = 1', 'leaderboard = 1', 'singer = ' + sing, 'genre = ' + genero, 'countoff = sticks_normal',
                      'drumkit = heavyrock', 'volume = 0', 'gamecategory = ' + cat, 'modernstrobes = 1', ''])


def exportar(info, plantilla, destino, sid=None, plan=None, audio=True):
    sid = sid or ''.join(c for c in info['id'].lower() if c.isalnum())[:40]
    pak, est, qs = construir(info, plantilla, sid, plan)
    d = pathlib.Path(destino) / sid; (d / 'Content' / 'MUSIC').mkdir(parents=True, exist_ok=True)
    (d / 'Content' / ('a%s_song.pak.xen' % sid)).write_bytes(pak)
    import escenas_video; escena = est.pop('_escena', None); f_esc = d / 'Content' / ('%s_scene.pak.xen' % sid); ini_esc = escenas_video.a_texto(plan) if plan else ''
    if escena: f_esc.write_bytes(escena); escenas_video.guardar(plan, d)
    if escena and est.get('efectos'):
        import efectos_escena; est['efectos_autorizados'] = efectos_escena.autorizar(sid) is not None
    elif f_esc.is_file(): f_esc.unlink()                   # la de un export anterior de esta misma cancion
    if info.get('mod'):                                    # custom reabierto: su audio y su song.ini quedan como estaban
        import shutil
        origen = pathlib.Path(info['mod'])
        import mod_abierto
        if mod_abierto.pak_ue(origen) is not None:         # de Ultimate Edition: el audio va cifrado con su nombre, y aca se llama <sid>
            import audio_fsb
            for p in ('_1', '_2', '_3', '_preview'):
                f = next(x for x in origen.glob('*.fsb.xen') if x.name.lower().endswith(p + '.fsb.xen'))
                audio_fsb.transform(f, d / 'Content' / 'MUSIC' / ('%s%s.fsb.xen' % (sid, p)), '%s%s.fsb.xen' % (sid, p))
        elif origen.resolve() != d.resolve():
            for f in (origen / 'Content' / 'MUSIC').glob('*'): shutil.copyfile(f, d / 'Content' / 'MUSIC' / f.name)
        (d / 'song.ini').write_text(ini_con_adelanto(info['ini'], est.get('adelanto_cortes', 0), plan.get('mom_recortes', []), ini_esc), encoding='utf8'); est['audio'] = 'conservado'
        return d, est
    (d / 'song.ini').write_text(ini_con_adelanto(song_ini(info, sid), est.get('adelanto_cortes', 0), (plan or {}).get('mom_recortes', []), ini_esc), encoding='utf8')
    if audio:
      try:
        import rb3_audio
        est['audio'] = rb3_audio.convertir(info, d / 'Content' / 'MUSIC', sid)
      except Exception as ex:
        est['audio_error'] = repr(ex)
    return d, est


if __name__ == '__main__':
    car = sys.argv[1]; info = rb3.info(car)
    pl = dir_plantilla(__import__('juego').raiz())
    d, est = exportar(info, pl, sys.argv[2]); print(d, est)
