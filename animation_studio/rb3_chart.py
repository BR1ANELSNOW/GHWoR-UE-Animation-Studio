"""Rock Band 3 (MIDI) -> chart de Warriors of Rock (.note).

Entradas: el resultado de rb3.midi() (div, pistas). Salida: bytes del .note + estadisticas + lineas de texto (qs) de las secciones.
"""
import collections, struct, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'vendor'))
import rb3
from qblib import key

NOTE_VER, NOTE_MAGIC = 0x40c001a3, 0x304205eb
TIPOS = {n: key(n) for n in ['gh5_instrument_note', 'gh6_expert_drum_note', 'gh5_star_note', 'gh5_tapping_note', 'gh5_drumfill_note', 'gh5_fretbar_note',
                             'gh5_timesig_note', 'gh5_marker_note', 'gh5_vocal_note', 'gh5_vocal_phrase', 'gh5_vocal_freeform_note', 'gh5_vocal_lyric',
                             'gh5_vocal_marker_note', 'gh5_band_moment_note']}
DIFS = ['easy', 'medium', 'hard', 'expert']
DUR_BATERIA = 40                                                    # largo de un golpe de bateria en ms (los nativos van de 37 a 57)
BASE = {'easy': 60, 'medium': 72, 'hard': 84, 'expert': 96}          # nota MIDI del carril verde / patada de cada dificultad
HOPO_TICKS = 170                                                     # a 480 ticks por negra (se escala)
# Carriles de bateria de Rock Band -> mascara de WoR. SIN VERIFICAR EN EL JUEGO: se calibra con una cancion de prueba.
DRUM_MASK = {'kick': 32, 'red': 1, 'yellow': 2, 'blue': 4, 'orange': 8, 'green': 16}


class Chart:
    pass


def pares(ev, desde, hasta):
    """[(inicio, fin, nota, velocidad)] de las notas MIDI en [desde, hasta]."""
    on = {}; out = []
    for e in ev:
        if e[1] != 'note' or not desde <= e[3] <= hasta: continue
        es_on = (e[2] & 0xf0) == 0x90 and e[4] > 0
        if es_on: on[e[3]] = (e[0], e[4])
        elif e[3] in on:
            t0, v = on.pop(e[3]); out.append((t0, e[0], e[3], v))
    return sorted(out)


def guitarra(ev, dif, div, ms):
    """Notas de guitarra/bajo de una dificultad: [(ms, dur_ms, mascara)] con HOPO."""
    b = BASE[dif]; notas = pares(ev, b, b + 4)
    forz_on = pares(ev, b + 5, b + 5); forz_off = pares(ev, b + 6, b + 6)
    en = lambda lst, t: any(a <= t < z for a, z, _, _ in lst)
    por = collections.OrderedDict()
    for t0, t1, n, v in notas:
        d = por.setdefault(t0, [0, 0]); d[0] |= 1 << (n - b); d[1] = max(d[1], t1 - t0)
    out = []; prev = None; thr = HOPO_TICKS * div / 480.0
    for t0 in por:
        mask, ln = por[t0]; n_bits = bin(mask).count('1')
        auto = prev is not None and (t0 - prev[0]) <= thr and mask != prev[1] and n_bits == 1 and not (prev[1] & mask)
        hopo = auto
        if en(forz_on, t0): hopo = True
        if en(forz_off, t0): hopo = False
        if prev is None: hopo = False
        # WoR no tiene notas de largo 0 (en 82 000 notas nativas la mas corta dura 22 ms): con largo 0 el juego no las muestra.
        # Sin cola se escribe un largo corto real (hasta una fusa); con cola, el largo completo.
        dur = ms(t0 + ln) - ms(t0) if ln > div / 4 else max(25, min(60, ms(t0 + min(ln, div / 8)) - ms(t0)))
        out.append((int(round(ms(t0))), int(round(dur)), mask | (64 if hopo else 0)))
        prev = (t0, mask)
    return out


def bateria(ev, dif, div, ms):
    """Bateria de RB3 -> carriles de WoR, con las reglas de Onyx (GuitarHero5/Logic.hs, rama 'pro').
    Bits: 0 verde, 1 rojo, 2 amarillo, 3 azul, 4 naranja, 5 patada. Devuelve [(ms, 0, mascara, acento, fantasma)]."""
    b = BASE[dif]; notas = pares(ev, b, b + 4)
    toms = {'yellow': pares(ev, 110, 110), 'blue': pares(ev, 111, 111), 'green': pares(ev, 112, 112)}
    hay_marcas = any(toms.values())
    dinamica = any(e[1] == 'meta' and e[2] in (1, 5) and b'ENABLE_CHART_DYNAMICS' in e[3] for e in ev)
    en = lambda lst, t: any(a <= t < z for a, z, _, _ in lst)
    grupos = collections.OrderedDict()
    for t0, t1, n, v in notas:
        lane = ['kick', 'red', 'yellow', 'blue', 'green'][n - b]
        # sin marcadores de tom en la cancion: es una bateria de 4 carriles (todo tom); con marcadores, lo no marcado es platillo
        tom = (not hay_marcas) or (lane in toms and en(toms[lane], t0))
        vel = 'acento' if (dinamica and v >= 127) else 'fantasma' if (dinamica and v <= 1) else 'normal'
        grupos.setdefault(t0, []).append((lane, tom, vel))
    out = []
    for t0, evs in grupos.items():
        res = []                                                                    # (bit, velocidad)
        for lane, tom, vel in evs:
            if lane == 'kick': res.append((5, vel))
            elif lane == 'red': res.append((1, vel))
        ycym = [v for l, tm, v in evs if l == 'yellow' and not tm]; gcym = [v for l, tm, v in evs if l == 'green' and not tm]; bcym = [v for l, tm, v in evs if l == 'blue' and not tm]
        res += [(2, v) for v in ycym] + [(4, v) for v in gcym] + [(4 if not gcym else 2, v) for v in bcym]
        ytom = [v for l, tm, v in evs if l == 'yellow' and tm]; gtom = [v for l, tm, v in evs if l == 'green' and tm]; btom = [v for l, tm, v in evs if l == 'blue' and tm]
        res += [(3, v) for v in ytom] + [(0, v) for v in gtom] + [(0 if not gtom else 3, v) for v in btom]
        mask = acc = gho = 0
        for bit, vel in res:
            if vel != 'fantasma': mask |= 1 << bit
            if vel == 'acento' and bit != 5: acc |= 1 << bit
            if vel == 'fantasma' and bit != 5: gho |= 1 << bit
        out.append((int(round(ms(t0))), 1, mask, acc, gho))
    return out


# animaciones de bateria del MIDI (notas 24-51 de PART DRUMS) -> notas de animacion de WoR (Onyx: makeDrumAnimations)
ANIM_MIDI = {24: 30, 26: 5, 27: 35, 28: 5, 29: 35, 30: 11, 31: 41, 32: 33, 34: 17, 35: 17, 36: 47, 37: 47, 38: 48, 39: 48, 40: 48, 41: 47,
             42: 42, 43: 12, 44: 18, 45: 18, 46: 4, 47: 34, 48: 3, 49: 33, 50: 2, 51: 32}


def anim_bateria(ev, ms):
    """[ms, 0x77000000 + nota*0x10000 + 0x60, ...] para el array drums_notes de la cancion."""
    out = []
    for e in ev:
        if e[1] == 'note' and (e[2] & 0xf0) == 0x90 and e[4] > 0 and e[3] in ANIM_MIDI:
            out.append((int(round(ms(e[0]))), 0x77000000 + ANIM_MIDI[e[3]] * 0x10000 + 0x60))
    return sorted(out)


# mano del traste -> anim_notes: 127..109 guitarra y 103..85 bajo, de la cejuela hacia el cuerpo (tabla track_<nota> 74d529d3/465639f9 del juego)
TRASTE = {'guitar': 127, 'bass': 103}
# si el MIDI no la trae: posicion = a x carril medio + b, ajustado con las 35.646 posiciones de las canciones originales de WoR
TRASTE_DEL_CHART = {'guitar': (1.46, 3.09), 'bass': (1.14, 2.75)}
TRASTE_CADA = 600                                                    # separacion mediana entre cambios en las originales (ms)


def nota_traste(inst, pos):
    return 0x64000000 + (TRASTE[inst] - max(0, min(18, int(pos)))) * 0x10000 + 0x60


def anim_traste(ev, inst, ms):
    """[(ms, valor)] de las posiciones de mano izquierda del MIDI de Rock Band (notas 40-59, 40 = cejuela)."""
    por = {}
    for e in ev:
        if e[1] == 'note' and (e[2] & 0xf0) == 0x90 and e[4] > 0 and 40 <= e[3] <= 59: por[int(round(ms(e[0])))] = nota_traste(inst, e[3] - 40)
    return sorted(por.items())


def traste_del_chart(secs, inst):
    """[(ms, valor)] deducido del chart experto, para los MIDI y customs que no traen posiciones de mano."""
    its = next((x for n, t, sz, x in secs if n == inst + 'expertinstrument'), [])
    gemas = [(struct.unpack_from('>I', x)[0], [b for b in range(5) if x[6] >> b & 1]) for x in its]
    a, b = TRASTE_DEL_CHART[inst]; out = []; i = 0; antes = None
    while i < len(gemas):
        t0 = gemas[i][0]; carriles = []
        while i < len(gemas) and gemas[i][0] < t0 + TRASTE_CADA:
            carriles += gemas[i][1]; i += 1
        if not carriles: continue
        pos = int(round(a * sum(carriles) / len(carriles) + b))
        if pos != antes: out.append((t0, nota_traste(inst, pos))); antes = pos
    return out


def completar_traste(secs, notas=()):
    """(anim_notes, instrumentos deducidos): lo que haya y, para el instrumento que no traiga posiciones, lo que sale del chart."""
    out = list(notas); deducidos = []
    for inst, n0 in TRASTE.items():
        if any(n0 - 18 <= ((v >> 16) & 0xff) <= n0 for _, v in notas): continue
        nuevas = traste_del_chart(secs, inst)
        if nuevas: out += nuevas; deducidos.append(inst)
    return sorted(out), deducidos


CORO_DE = {'HARM2': 'g', 'HARM3': 'b'}          # HARM1 es la voz principal (la canta el cantante)


def letra_de(ev, ms):
    out = []
    for e in ev:
        if e[1] == 'meta' and e[2] == 5:
            tx = e[3].decode('latin1').strip()
            if not tx or tx in ('+',) or tx.startswith('['): continue
            hyph = tx.endswith('-') or tx.endswith('=')
            tx = tx.rstrip('-=').replace('#', '').replace('^', '').replace('$', '').replace('%', '').replace('§', '-').replace('_', ' ')
            if tx: out.append((int(round(ms(e[0]))), tx + ('-' if hyph else '')))
    return out


def coros(P, ms):
    """{letra: {'notas': [(ms, largo, tono)], 'letras': [(ms, texto)], 'frases': [(ini, fin)]}} de HARM2/HARM3."""
    out = {}
    for pista, letra in CORO_DE.items():
        ev = P.get(pista, [])
        notas = [(int(round(ms(a))), max(1, int(round(ms(z) - ms(a)))), n) for a, z, n, v in pares(ev, 36, 84)]
        if not notas: continue
        frases = [(int(round(ms(a))), int(round(ms(z)))) for a, z, n, v in pares(ev, 105, 106)]
        if not frases:                                                  # sin marcas de frase: se agrupan las notas con pausas de mas de 2 s
            a = notas[0][0]; z = notas[0][0] + notas[0][1]
            for t, d, n in notas[1:]:
                if t - z > 2000: frases.append((a, z)); a = t
                z = max(z, t + d)
            frases.append((a, z))
        frases = [(a, z) for a, z in frases if any(a <= t < z for t, d, n in notas)]
        out[letra] = dict(notas=notas, letras=letra_de(ev, ms), frases=frases)
    return out


def convertir(div, pistas, nombre_marker=None):
    mapa = rb3.tempos(pistas); ms = lambda t: rb3.ticks_a_ms(t, div, mapa)
    ALIAS = {'T1 GEMS': 'PART GUITAR', 'PART GUITAR COOP': 'PART BASS', 'PART RHYTHM': 'PART BASS', 'PART DRUM': 'PART DRUMS'}
    P = {}; secs = []; est = {}
    for n, e in pistas: P.setdefault(ALIAS.get(n, n), e)
    for inst, pista in (('guitar', 'PART GUITAR'), ('bass', 'PART BASS'), ('drums', 'PART DRUMS')):
        ev = P.get(pista, [])
        star = [(int(round(ms(a))), int(round(ms(z) - ms(a)))) for a, z, _, _ in pares(ev, 116, 116)]
        taps = [(int(round(ms(a))), int(round(ms(z) - ms(a)))) for a, z, _, _ in pares(ev, 104, 104)] if inst != 'drums' else []   # tapping de Clone Hero (nota 104): (inicio, largo) como en WoR
        fills = []                                                    # Onyx tambien los deja vacios (los fills de WoR no terminaban bien)
        todas = {d: (bateria(ev, d, div, ms) if inst == 'drums' else guitarra(ev, d, div, ms)) for d in DIFS}
        for i, d in enumerate(DIFS):                                  # dificultad sin notas (charts de Clone Hero solo en experto): usa la siguiente que tenga
            if not todas[d]: todas[d] = next((todas[x] for x in DIFS[i + 1:] if todas[x]), [])
        for d in DIFS:
            if inst == 'drums':
                nt = todas[d]; expert = d == 'expert'
                items = [struct.pack('>IHBB', t, DUR_BATERIA, m, a) + (struct.pack('>B', g) if expert else b'') for t, _, m, a, g in nt]
                secs.append(('drums' + d + 'instrument', 'gh6_expert_drum_note' if expert else 'gh5_instrument_note', 9 if expert else 8, items))
            else:
                nt = todas[d]
                secs.append((inst + d + 'instrument', 'gh5_instrument_note', 8, [struct.pack('>IHBB', t, dur, m & 0x7f, 0x1f) for t, dur, m in nt]))
            est['%s %s' % (inst, d)] = len(nt)
            secs.append((inst + d + 'starpower', 'gh5_star_note', 6, [struct.pack('>IH', t, min(l, 65535)) for t, l in star]))
            if inst != 'drums': secs.append((inst + d + 'tapping', 'gh5_tapping_note', 8, [struct.pack('>II', t, l) for t, l in taps]))
    for d in DIFS: secs.append((d + 'drumfill', 'gh5_drumfill_note', 8, [struct.pack('>II', a, z) for a, z in fills]))
    # compas
    beat = P.get('BEAT', []); beats = [int(round(ms(a))) for a, z, n, v in pares(beat, 12, 13)]
    if not beats:                                                 # Clone Hero no trae pista BEAT: un golpe por tiempo del compas
        fin_t = max((e[0] for _, ev in pistas for e in ev), default=0); cambios = sorted((e[0], e[3][0], 1 << e[3][1]) for _, ev in pistas[:1] for e in ev if e[1] == 'meta' and e[2] == 0x58) or [(0, 4, 4)]
        if cambios[0][0] > 0: cambios.insert(0, (0, 4, 4))
        for i, (t0, num, den) in enumerate(cambios):
            t1 = cambios[i + 1][0] if i + 1 < len(cambios) else fin_t + div * 4; paso = max(1, div * 4 // den); t = t0
            while t < t1: beats.append(int(round(ms(t)))); t += paso
    secs.append(('fretbar', 'gh5_fretbar_note', 4, [struct.pack('>I', t) for t in beats]))
    ts = []
    for name, ev in pistas:
        for e in ev:
            if e[1] == 'meta' and e[2] == 0x58: ts.append((int(round(ms(e[0]))), e[3][0], 1 << e[3][1]))
        if ts: break
    secs.append(('timesig', 'gh5_timesig_note', 6, [struct.pack('>IBB', t, n, d) for t, n, d in (ts or [(0, 4, 4)])]))
    # secciones
    marks = []; qs = {}
    for e in P.get('EVENTS', []):
        if e[1] == 'meta' and e[2] in (1, 5):
            t = e[3].decode('latin1').strip()
            if t.startswith('[section ') or t.startswith('[prc_'):
                nom = t.split(' ', 1)[1].rstrip(']') if t.startswith('[section ') else t[5:-1]
                nom = nom.replace('_', ' ').strip().title(); k = key('ghwor_seccion_' + nom.lower()); qs[k] = '\\u[m]' + nom
                marks.append(struct.pack('>II', int(round(ms(e[0]))), k))
    secs.append(('guitarmarkers', 'gh5_marker_note', 8, marks))
    # voz
    voz = P.get('PART VOCALS', [])
    vn = [(int(round(ms(a))), max(1, int(round(ms(z) - ms(a)))), n) for a, z, n, v in pares(voz, 36, 84)]
    secs.append(('vocals', 'gh5_vocal_note', 7, [struct.pack('>IHB', t, min(d, 65535), n) for t, d, n in vn]))
    ph = sorted({a for a, z, n, v in pares(voz, 105, 106)})
    secs.append(('vocalphrase', 'gh5_vocal_phrase', 4, [struct.pack('>I', int(round(ms(a)))) for a in ph]))
    secs.append(('vocalfreeform', 'gh5_vocal_freeform_note', 10, []))
    secs.append(('vocalstarpower', 'gh5_star_note', 6, [struct.pack('>IH', int(round(ms(a))), min(int(round(ms(z) - ms(a))), 65535)) for a, z, n, v in pares(voz, 116, 116)]))
    lyr = []
    for e in voz:
        if e[1] == 'meta' and e[2] == 5:
            tx = e[3].decode('latin1').strip()
            if not tx or tx in ('+',) or tx.startswith('['): continue
            hyph = tx.endswith('-') or tx.endswith('=')
            tx = tx.rstrip('-=').replace('#', '').replace('^', '').replace('$', '').replace('%', '').replace('§', '-').replace('_', ' ')
            if not tx: continue
            lyr.append([int(round(ms(e[0]))), tx + ('-' if hyph else '')])
    secs.append(('vocallyrics', 'gh5_vocal_lyric', 68, [struct.pack('>I', t) + s.encode('utf-16-be')[:62].ljust(64, b'\0') for t, s in lyr]))
    secs.append(('vocalsmarkers', 'gh5_vocal_marker_note', 260, []))
    secs.append(('bandmoment', 'gh5_band_moment_note', 8, []))
    est['drums_notes'] = anim_bateria(P.get('PART DRUMS', []), ms)
    est['coros'] = coros(P, ms)
    est['anim_notes'], est['traste_deducido'] = completar_traste(
        secs, anim_traste(P.get('PART GUITAR', []), 'guitar', ms) + anim_traste(P.get('PART BASS', []), 'bass', ms))
    est.update(compases=len(beats), secciones=len(marks), notas_voz=len(vn), frases=len(ph), letras=len(lyr), fills=len(fills), duracion_ms=int(ms(max((e[0] for _, ev in pistas for e in ev), default=0))))
    return secs, qs, est


def reparar_duraciones(secs):
    """Charts hechos antes de este arreglo: notas de guitarra/bajo con largo 0 y golpes de bateria con largo 1. Devuelve (secs, cantidad reparada)."""
    out = []; n = 0
    for name, tn, sz, items in secs:
        if isinstance(name, str) and name.endswith('instrument') and sz >= 8:
            bat = name.startswith('drums'); nuevos = []
            for x in items:
                d = struct.unpack_from('>H', x, 4)[0]
                if d <= (1 if bat else 0): x = x[:4] + struct.pack('>H', DUR_BATERIA if bat else 50) + x[6:]; n += 1
                nuevos.append(x)
            items = nuevos
        out.append((name, tn, sz, items))
    return out, n


def a_note(secs, sid):
    note = bytearray(struct.pack('>4I', NOTE_VER, key(sid), len(secs), NOTE_MAGIC) + bytes(12))
    for name, tn, sz, items in secs: note += struct.pack('>4I', name if isinstance(name, int) else key(name), len(items), tn if isinstance(tn, int) else TIPOS[tn], sz) + b''.join(items)
    return bytes(note)


def desde_cancion(carpeta, sid=None):
    i = rb3.info(carpeta); div, pistas = rb3.midi(i['mid'])
    secs, qs, est = convertir(div, pistas); return a_note(secs, sid or i['id']), qs, est, i


if __name__ == '__main__':
    import json
    note, qs, est, i = desde_cancion(sys.argv[1]); print(len(note), 'bytes'); print(json.dumps(est, indent=1))
