"""Lee una cancion de Clone Hero (carpeta con song.ini + notes.mid o notes.chart + audio por instrumento) y la deja como la espera el conversor.

notes.mid ya trae las pistas con los nombres de Rock Band (PART GUITAR, PART BASS, PART DRUMS, PART VOCALS, EVENTS). notes.chart se pasa aqui mismo
a un MIDI equivalente. El audio no es un MOGG: son archivos sueltos (guitar, bass, rhythm, drums, drums_1..4, vocals, keys, song, crowd...).
"""
import pathlib, re, struct, sys

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import rb3

AUDIO_EXT = ('.ogg', '.opus', '.mp3', '.wav', '.flac')
# archivo de Clone Hero -> par estereo de WoR
GRUPO = {'guitar': 'guitar', 'bass': 'bass', 'rhythm': 'bass', 'vocals': 'vocals', 'vocals_1': 'vocals', 'vocals_2': 'vocals', 'drums_1': 'kick', 'drums_2': 'snare',
         'drums_3': 'toms', 'drums_4': 'cymbals', 'drums': 'toms', 'crowd': 'crowd'}
ALIAS = {'T1 GEMS': 'PART GUITAR', 'PART GUITAR COOP': 'PART BASS', 'PART RHYTHM': 'PART BASS', 'PART DRUM': 'PART DRUMS'}


def es_cancion(carpeta):
    c = pathlib.Path(carpeta)
    return (c / 'song.ini').is_file() and ((c / 'notes.mid').is_file() or (c / 'notes.chart').is_file()) and not (c / 'Content').is_dir()


def leer_ini(ruta):
    d = {}
    raw = pathlib.Path(ruta).read_bytes()
    try: t = raw.decode('utf-8-sig')
    except UnicodeDecodeError: t = raw.decode('latin1')
    for ln in t.splitlines():
        if '=' in ln and not ln.lstrip().startswith(('[', ';', '#')): k, v = ln.split('=', 1); d[k.strip().lower()] = re.sub(r'<[^>]+>', '', v).strip()
    return d


# ---- notes.chart -> MIDI
def vlq(n):
    out = [n & 0x7f]; n >>= 7
    while n: out.append((n & 0x7f) | 0x80); n >>= 7
    return bytes(reversed(out))


def pista_midi(nombre, eventos):
    """eventos: [(tick, orden, bytes)] -> pista MIDI con su nombre."""
    body = bytearray(b'\x00\xff\x03' + vlq(len(nombre)) + nombre.encode('latin1')); t = 0
    for tick, orden, datos in sorted(eventos, key=lambda e: (e[0], e[1])):
        body += vlq(tick - t) + datos; t = tick
    body += b'\x00\xff\x2f\x00'
    return b'MTrk' + struct.pack('>I', len(body)) + bytes(body)


def nota(ev, tick, largo, n, fuerza=100):
    ev.append((tick, 1, bytes([0x90, n, fuerza]))); ev.append((tick + max(1, largo), 0, bytes([0x80, n, 0])))


def texto(tick, s, tipo=1):
    d = s.encode('latin1', errors='replace'); return (tick, 2, b'\xff' + bytes([tipo]) + vlq(len(d)) + d)


def chart_a_midi(chart, destino):
    raw = pathlib.Path(chart).read_bytes()
    try: t = raw.decode('utf-8-sig')
    except UnicodeDecodeError: t = raw.decode('latin1')
    secs = {}; actual = None
    for ln in t.splitlines():
        ln = ln.strip()
        if ln.startswith('[') and ln.endswith(']'): actual = secs.setdefault(ln[1:-1], [])
        elif actual is not None and '=' in ln: k, v = ln.split('=', 1); actual.append((k.strip(), v.strip()))
    res = 192
    for k, v in secs.get('Song', []):
        if k == 'Resolution': res = int(v)
    corta = max(1, res // 8)                                    # nota sin cola: mas corta que el umbral de sustain del conversor
    tempo = []
    for k, v in secs.get('SyncTrack', []):
        p = v.split()
        if p[0] == 'B': us = int(round(60000000000.0 / max(1, int(p[1])))); tempo.append((int(k), 0, b'\xff\x51\x03' + struct.pack('>I', us)[1:]))
        elif p[0] == 'TS': tempo.append((int(k), 0, b'\xff\x58\x04' + bytes([int(p[1]), int(p[2]) if len(p) > 2 else 2, 24, 8])))
    pistas = [pista_midi('notes', tempo)]
    evs = []
    for k, v in secs.get('Events', []):
        m = re.match(r'E\s+"(.*)"', v)
        if m and m.group(1).startswith('section '): evs.append(texto(int(k), '[section %s]' % m.group(1)[8:]))
    pistas.append(pista_midi('EVENTS', evs))
    letras = []; frases = []; abre = None
    for k, v in secs.get('Events', []):
        m = re.match(r'E\s+"(.*)"', v)
        if not m: continue
        x = m.group(1); tk = int(k)
        if x.startswith('lyric '): letras.append((tk, x[6:].strip()))
        elif x == 'phrase_start':
            if abre is not None and tk > abre: frases.append((abre, tk))
            abre = tk
        elif x == 'phrase_end' and abre is not None: frases.append((abre, max(tk, abre + 1))); abre = None
    vocales = []                                                # notas de voz con tono (las escribe «Crear chart» del Studio en [Vocals])
    for k, v in secs.get('Vocals', []):
        p = v.split(None, 3)
        if p and p[0] == 'V' and len(p) >= 3:
            try: vocales.append((int(k), int(p[1]), int(p[2]), p[3].strip().strip('"') if len(p) > 3 else ''))
            except ValueError: pass
    if vocales:
        voz = []
        for tk, n, largo, sil in vocales:
            if sil: voz.append(texto(tk, sil, 5))
            nota(voz, tk, max(1, largo), max(36, min(84, n)))
        if not frases:                                          # sin frases marcadas: una por cada silencio de un pulso
            ini = fin = None
            for tk, n, largo, _ in sorted(vocales):
                if ini is not None and tk - fin >= res: frases.append((ini, fin)); ini = None
                if ini is None: ini = tk
                fin = max(fin or 0, tk + max(1, largo))
            if ini is not None: frases.append((ini, fin))
        for a, z in frases: nota(voz, a, max(1, z - a), 105)
        pistas.append(pista_midi('PART VOCALS', voz))
    elif letras:
        voz = []; cortes_t = sorted([tk for tk, _ in letras] + [z for a, z in frases])
        for i, (tk, s) in enumerate(letras):
            sig = next((c for c in cortes_t if c > tk), tk + res)
            voz.append(texto(tk, s, 5)); nota(voz, tk, max(1, min(sig - tk - 1, res // 2)), 60)
        for a, z in frases: nota(voz, a, z - a, 105)
        pistas.append(pista_midi('PART VOCALS', voz))
    BASE = {'Easy': 60, 'Medium': 72, 'Hard': 84, 'Expert': 96}
    for parte, nombres in (('PART GUITAR', ['Single']), ('PART BASS', ['DoubleBass', 'DoubleRhythm']), ('PART DRUMS', ['Drums'])):
        ev = []; sp = set(); hay = False; dinamica = False
        for suf in nombres:
            if any((d + suf) in secs for d in BASE):
                for d, b in BASE.items():
                    lineas = secs.get(d + suf, []); platos = set(); marcas = {}
                    for k, v in lineas:
                        p = v.split()
                        if p[0] == 'N' and parte == 'PART DRUMS' and 66 <= int(p[1]) <= 68: platos.add((int(k), int(p[1]) - 64))
                        if p[0] == 'N' and parte == 'PART DRUMS' and 34 <= int(p[1]) <= 44 and int(p[1]) != 39:     # acento (33+carril) y fantasma (39+carril) de Clone Hero
                            f_ = int(p[1]) - (33 if int(p[1]) < 39 else 39); marcas[(int(k), 4 if f_ == 5 else f_)] = 127 if int(p[1]) < 39 else 1
                        if p[0] == 'S' and parte == 'PART DRUMS' and p[1] in ('65', '66') and d == 'Expert': nota(ev, int(k), max(1, int(p[2])), 126 if p[1] == '65' else 127)
                    if marcas and d == 'Expert': dinamica = True
                    for k, v in lineas:
                        p = v.split(); tk = int(k)
                        if p[0] == 'S' and p[1] == '2': sp.add((tk, int(p[2])))
                        if p[0] != 'N': continue
                        f = int(p[1]); largo = int(p[2]) if len(p) > 2 else 0; hay = True
                        if parte == 'PART DRUMS':
                            if f == 5: f = 4                                   # verde de bateria de 5 pads
                            if 0 <= f <= 4:
                                nota(ev, tk, corta, b + f, marcas.get((tk, f), 100))
                                if d == 'Expert' and platos and f in (2, 3, 4) and (tk, f) not in platos: nota(ev, tk, corta, 108 + f)      # 110-112: es tom, no platillo
                        else:
                            if f == 7: f = 0                                   # nota al aire: WoR no tiene en guitarra, va al verde
                            if 0 <= f <= 4: nota(ev, tk, largo if largo > res // 4 else corta, b + f)
                break
        for tk, largo in sp: nota(ev, tk, largo, 116)
        if dinamica: ev.append(texto(0, '[ENABLE_CHART_DYNAMICS]'))         # Rock Band / YARG: fuerza 127 = acento, 1 = fantasma
        if hay: pistas.append(pista_midi(parte, ev))
    pathlib.Path(destino).write_bytes(b'MThd' + struct.pack('>IHHH', 6, 1, len(pistas), res) + b''.join(pistas))
    return destino


def info(carpeta, temp):
    """Mismo diccionario que rb3.info(), con 'stems' ({archivo: par de WoR}) en lugar de MOGG."""
    c = pathlib.Path(carpeta); temp = pathlib.Path(temp); temp.mkdir(parents=True, exist_ok=True); ini = leer_ini(c / 'song.ini')
    mid = c / 'notes.mid'
    if not mid.is_file(): mid = chart_a_midi(c / 'notes.chart', temp / 'notes.mid')
    else: mid = pathlib.Path(temp / 'notes.mid'); mid.write_bytes((c / 'notes.mid').read_bytes())
    div, pistas = rb3.midi(mid); mapa = rb3.tempos(pistas)
    stems = {}; lipsync = None
    for f in sorted(c.iterdir()):
        if f.suffix.lower() in AUDIO_EXT and f.stem.lower() == 'lipsync': lipsync = str(f); continue          # voz solo para la cara: no suena
        if f.suffix.lower() in AUDIO_EXT and f.stem.lower() != 'preview': stems[str(f)] = GRUPO.get(f.stem.lower(), 'backing')
    if not stems: raise ValueError('La carpeta no tiene audio (song.ogg, guitar.ogg, ...).')
    def num(k, d=0):
        try: return int(float(ini.get(k, d)))
        except ValueError: return d
    nombre = ini.get('name') or c.name; pv = max(0, num('preview_start_time', 30000))
    sid = ''.join(ch for ch in (ini.get('artist', '') + nombre).lower() if ch.isascii() and ch.isalnum())[:40] or 'cancion'
    d = dict(id=sid, nombre=nombre, artista=ini.get('artist', ''), anio=ini.get('year', '').strip(', '), genero=ini.get('genre', ''), album=ini.get('album', ''),
             longitud_ms=num('song_length'), canales={}, div=div, tempos=mapa, pistas=[rb3.resumen_pista(ALIAS.get(n, n), e) for n, e in pistas], venue=rb3.venue(pistas),
             mid=str(mid), mogg='', milo='', dta=[['preview', [pv, pv + 30000]]], stems=stems, retraso_ms=num('delay'), origen='Clone Hero')
    d['chart_original'] = str(c / ('notes.chart' if (c / 'notes.chart').is_file() and not (c / 'notes.mid').is_file() else 'notes.mid'))
    d['ini_original'] = ini
    d['bpm'] = round(60e6 / mapa[0][1], 2) if mapa else 0
    if lipsync:
        d['voz_lipsync'] = lipsync
    if lipsync or any(group == 'vocals' for group in stems.values()) or ini.get('studio_lipsync', '').lower() == 'rb3':
        d['lipsync_rb3'] = True
    return d
