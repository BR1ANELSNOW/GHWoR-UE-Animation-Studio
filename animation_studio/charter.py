"""Custom Song Chart: cartear una cancion desde sus audios, con el tempo sincronizado solo (beat_sync).

Formato de salida = carpeta de Clone Hero (la que abre el Studio y cualquier juego/herramienta de la comunidad):
  notes.chart  [Song] / [SyncTrack] (TS y B = BPM x 1000) / [Events] (secciones) / [<Dificultad><Instrumento>] (N traste largo, S 2 = star power)
  song.ini     nombre, artista, album, año, genero, charter, largo y dificultades
  song.ogg / guitar.ogg / bass.ogg / rhythm.ogg / drums.ogg / vocals.ogg / keys.ogg   (cada audio con su papel)
Rock Band usa un notes.mid con las mismas ideas (PART GUITAR: notas 96-100 en Experto; 120 por negra en el mapa de tempo):
el Studio ya convierte el .chart a ese MIDI al abrir la carpeta (clonehero.chart_a_midi).

Teclas en el carril: 1-5 ponen/sacan nota en la linea de reproduccion (6 = abierta), Espacio reproduce, flechas avanzan un paso de grilla,
rueda = desplazar, Ctrl+rueda = zoom. Ctrl+arrastrar / boton derecho = elegir notas, Ctrl+C/X/V = copiar, cortar y pegar en la linea roja. Clic izquierdo pone/saca, arrastrar hacia arriba = nota larga, Shift+clic en bateria = platillo.
"""
import juego
import copy, json, math, os, pathlib, shutil, subprocess, tempfile, time, wave

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

import beat_sync as BS

RES = 192
ENTRADA_REC = 3.0                                                   # silencio recomendado delante de la cancion al cartear (s)
INSTR = [('Guitarra', 'Single'), ('Bajo', 'DoubleBass'), ('Ritmo', 'DoubleRhythm'), ('Teclado', 'Keyboard'), ('Batería', 'Drums')]
DIFS = [('Experto', 'Expert'), ('Difícil', 'Hard'), ('Medio', 'Medium'), ('Fácil', 'Easy')]
ROLES = [('Canción (todo junto)', 'song'), ('Guitarra', 'guitar'), ('Bajo', 'bass'), ('Ritmo', 'rhythm'), ('Batería', 'drums'), ('Voz', 'vocals'), ('Teclado', 'keys'), ('Público', 'crowd'),
         ('Voz para lipsync (no suena)', 'lipsync')]
# palabras en el nombre del archivo -> papel (pistas separadas: "3 Bass.wav", "drum.wav", "vocal.wav", "lipsync.wav"...)
PALABRAS_ROL = (('lipsync', ('lipsync', 'lip sync', 'lip_sync', 'lips')), ('vocals', ('vocal', 'voz', 'voice', 'vox', 'voces', 'sing')),
                ('drums', ('drum', 'bateria', 'batería', 'percu')), ('bass', ('bass', 'bajo')), ('rhythm', ('rhythm', 'ritmo')),
                ('guitar', ('guitar', 'guitarra', 'gtr')), ('keys', ('keys', 'key', 'piano', 'teclado', 'synth')), ('crowd', ('crowd', 'publico', 'público')),
                ('song', ('song', 'mezcla', 'mix', 'backing', 'instrumental', 'other', 'otros')))
AUDIO_EXT = ('.ogg', '.opus', '.mp3', '.wav', '.flac', '.m4a')
VOZ = ('Voz', 'Vocals')                     # la voz se cartea aparte: una nota por tiempo, con tono y silaba
VOZ_CARRILES = 25                           # dos octavas en el carril de la voz
NOMBRES_NOTA = ['Do', 'Do#', 'Re', 'Re#', 'Mi', 'Fa', 'Fa#', 'Sol', 'Sol#', 'La', 'La#', 'Si']


def rol_de_nombre(nombre):
    n = pathlib.Path(nombre).stem.lower()
    for r in [r for _, r in ROLES]:
        if n == r: return r
    for r, pal in PALABRAS_ROL:
        if any(p in n for p in pal): return r
    return None


def nombre_nota(n): return '%s%d' % (NOMBRES_NOTA[n % 12], n // 12 - 1)


def frases_voz(voz, compas=RES * 4):
    """[(ini, fin)] en ticks: una frase nueva donde hay un silencio de un pulso o mas, o si la frase ya pasa de 2 compases y hay medio pulso de silencio."""
    out = []; ini = fin = None
    for tk in sorted(voz):
        ln = voz[tk][1]
        if ini is not None and (tk - fin >= RES or (tk - ini > 2 * compas and tk - fin >= RES // 2)): out.append((ini, fin)); ini = None
        if ini is None: ini = tk
        fin = max(fin or 0, tk + max(1, ln))
    if ini is not None: out.append((ini, fin))
    return out
GRILLAS = [('1/4', 1), ('1/8', 2), ('1/12', 3), ('1/16', 4), ('1/24', 6), ('1/32', 8), ('1/64', 16)]
COLORES = ['#2fbf4a', '#e0393b', '#f0d23a', '#3a7ee0', '#f08a2a']
COLOR_ABIERTA = '#b056e8'
ACENTO, FANTASMA = 33, 39                     # bateria en notes.chart (Clone Hero): N 33+carril = acento, N 39+carril = nota fantasma
COLORES_BAT = ['#e0393b', '#f0d23a', '#3a7ee0', '#f08a2a', '#2fbf4a']          # bateria de 5 carriles como en GH: rojo, amarillo, azul, naranja, verde
INI_DIF = {'Single': 'diff_guitar', 'DoubleBass': 'diff_bass', 'DoubleRhythm': 'diff_rhythm', 'Keyboard': 'diff_keys', 'Drums': 'diff_drums'}


def _camino(poligono):
    c = QtGui.QPainterPath(); c.addPolygon(poligono); c.closeSubpath(); return c


def _qimage(rgba):
    a = np.ascontiguousarray(rgba); return QtGui.QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888).copy()


class Proyecto:
    """Todo lo que se cartea: vive en el Estudio aunque se cierre la pestaña (la pantalla de inicio se rehace al volver)."""
    def __init__(self):
        self.audios = []                     # [[ruta, papel]]
        self.analisis = None                 # resultado de beat_sync.analizar
        self.tempos = [(0, 120.0)]; self.firmas = [(0, 4)]
        self.entrada = 0.0                   # silencio agregado delante de los audios al cargarlos (s; los audios del proyecto ya lo traen)
        self.inicio = 0.0                    # segundo del audio donde cae el tick 0 (tempo fijo: <= 0, el audio se rellena con silencio al guardar)
        self.notas = {}                      # (instr, dif) -> {tick: {traste: largo}}
        self.estrella = {}                   # (instr, dif) -> [[tick, largo]]
        self.secciones = []                  # [[tick, nombre]]
        self.voz = {}                        # tick -> [nota midi, largo, silaba]
        self.meta = dict(name='', artist='', album='', year='', genre='rock', charter='')
        self.carpeta = None                  # donde se guardo
        self.mezcla = None; self.pcm = None  # audio en memoria para escuchar (estereo 44.1 kHz)
        self.deshacer = []; self.rehacer = []

    def foto(self): return copy.deepcopy((self.notas, self.estrella, self.secciones, self.tempos, self.firmas, self.voz, self.inicio))

    def grilla(self): return BS.Grilla(self.tempos, RES, getattr(self, 'inicio', 0.0))

    def guardar_paso(self):
        self.deshacer.append(self.foto()); self.deshacer = self.deshacer[-200:]; self.rehacer = []

    def volver(self, desde, hacia):
        if not desde: return False
        hacia.append(self.foto()); x = desde.pop(); self.notas, self.estrella, self.secciones, self.tempos, self.firmas = x[:5]; self.voz = x[5] if len(x) > 5 else self.voz
        self.inicio = x[6] if len(x) > 6 else 0.0; return True

    def sonoros(self): return [a for a, rol in self.audios if rol != 'lipsync']          # lo que suena (la voz de lipsync es solo para la cara)


# ---------------------------------------------------------------- archivos
def rellenar_audios(papeles, seg):
    """Copias de los audios con `seg` segundos de silencio delante (FLAC, sin perdida), para cartear con la entrada que piden las guias.
    Los originales no se tocan; las copias van a la carpeta temporal del charter y al guardar pasan a OGG como siempre."""
    d = pathlib.Path(tempfile.gettempdir()) / 'ghwor_studio_chart' / ('entrada_%d' % int(time.time() * 1000)); d.mkdir(parents=True, exist_ok=True)
    out = []
    for a, rol in papeles:
        sal = d / (pathlib.Path(a).stem + '.flac')
        r = subprocess.run([BS.FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(a), '-vn', '-af', 'adelay=%d:all=1' % int(round(seg * 1000)),
                            '-c:a', 'flac', str(sal)], capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode != 0: raise ValueError('%s:\n%s' % (pathlib.Path(a).name, r.stderr.decode('utf8', 'replace')[-300:]))
        out.append([str(sal), rol]); ORIGINAL[str(sal)] = (str(a), float(seg))
    return out


ORIGINAL = {}                                                       # copia con silencio -> (audio original, segundos agregados)


def analizar_con_entrada(p, archivos):
    """beat_sync.analizar de los audios; si son copias con silencio delante se analizan los originales y se corre el resultado
    (la envolvente no da igual con silencio delante: el tempo fijo salia distinto)."""
    o = [ORIGINAL.get(a) for a in archivos]
    if not all(o) or len({L for _, L in o}) != 1: return BS.analizar(archivos)
    L = o[0][1]; r = BS.analizar([a for a, _ in o])
    r['pulsos'] = [v + L for v in r['pulsos']]; r['duracion'] += L; r['t0_fijo'] = r.get('t0_fijo', 0.0) + L; r['desplazo'] = L
    if r.get('onda') is not None: r['onda'] = np.concatenate([np.zeros(int(round(L * r['hz_onda'])), np.float32), r['onda']])
    return r


def escribir_chart(p, ruta):
    L = ['[Song]', '{']
    m = p.meta
    for k, v in (('Name', m['name']), ('Artist', m['artist']), ('Charter', m['charter']), ('Album', m['album']), ('Year', ', ' + m['year'] if m['year'] else ''),
                 ('Genre', m['genre'])):
        L.append('  %s = "%s"' % (k, str(v).replace('"', "'")))
    L += ['  Offset = 0', '  Resolution = %d' % RES, '  Player2 = bass', '  Difficulty = 0', '  PreviewStart = 0', '  PreviewEnd = 0', '  MediaType = "cd"']
    for a, rol in p.audios:
        k = {'song': 'MusicStream', 'guitar': 'GuitarStream', 'bass': 'BassStream', 'rhythm': 'RhythmStream', 'drums': 'DrumStream', 'vocals': 'VocalStream', 'keys': 'KeysStream', 'crowd': 'CrowdStream'}.get(rol)
        if k: L.append('  %s = "%s.ogg"' % (k, rol))
    L += ['}', '[SyncTrack]', '{']
    ev = [(tk, 0, 'TS %d' % n if n != 'x' else '') for tk, n in p.firmas] + [(tk, 1, 'B %d' % int(round(b * 1000))) for tk, b in p.tempos]
    for tk, _, s in sorted(ev): L.append('  %d = %s' % (tk, s))
    L += ['}', '[Events]', '{']
    ev = [(tk, 0, 'E "section %s"' % nom) for tk, nom in p.secciones]
    for a, z in frases_voz(p.voz): ev += [(a, 1, 'E "phrase_start"'), (z, -1, 'E "phrase_end"')]
    for tk, (n, ln, sil) in p.voz.items():
        if sil: ev.append((tk, 2, 'E "lyric %s"' % sil.replace('"', "'")))
    for tk, _, s in sorted(ev): L.append('  %d = %s' % (tk, s))
    L.append('}')
    if p.voz:
        L += ['[Vocals]', '{']
        for tk in sorted(p.voz):
            n, ln, sil = p.voz[tk]; L.append('  %d = V %d %d "%s"' % (tk, n, max(1, ln), (sil or '').replace('"', "'")))
        L.append('}')
    for _, ins in INSTR:
        for _, dif in DIFS:
            notas = p.notas.get((ins, dif)) or {}; sp = p.estrella.get((ins, dif)) or []
            if not notas: continue
            L += ['[%s%s]' % (dif, ins), '{']
            filas = []; tambor = ins == 'Drums'
            for tk, tr in notas.items():
                for f, ln in tr.items(): filas.append((tk, 0, 'N %d %d' % (f, 0 if tambor else ln)))
                if tambor:                                      # nota de bateria estirada = redoble (en dos tambores a la vez: redoble doble)
                    largas = [ln for f, ln in tr.items() if 0 < f < 32 and ln > 0]
                    if largas: filas.append((tk, 1, 'S %d %d' % (66 if len(largas) > 1 else 65, max(largas))))
            for tk, ln in sp: filas.append((tk, 1, 'S 2 %d' % ln))
            for tk, _, s in sorted(filas): L.append('  %d = %s' % (tk, s))
            L.append('}')
    pathlib.Path(ruta).write_text('\r\n'.join(L) + '\r\n', encoding='utf-8-sig')


def leer_chart(ruta):
    """notes.chart -> Proyecto (mapa de tempo, notas, star power, secciones, metadatos)."""
    p = Proyecto(); sec = None; res = RES
    raw = pathlib.Path(ruta).read_bytes()
    try: txt = raw.decode('utf-8-sig')
    except UnicodeDecodeError: txt = raw.decode('latin1')
    datos = {}
    for ln in txt.splitlines():
        ln = ln.strip()
        if ln.startswith('['): sec = ln.strip('[]'); datos.setdefault(sec, []); continue
        if '=' in ln and sec: k, v = ln.split('=', 1); datos[sec].append((k.strip(), v.strip()))
    for k, v in datos.get('Song', []):
        if k == 'Resolution': res = int(v)
        kk = {'Name': 'name', 'Artist': 'artist', 'Album': 'album', 'Genre': 'genre', 'Charter': 'charter', 'Year': 'year'}.get(k)
        if kk: p.meta[kk] = v.strip('"').lstrip(', ').strip()
    f = RES / float(res); tk_ = lambda s: int(round(int(s) * f))
    p.tempos = []; p.firmas = []
    for k, v in datos.get('SyncTrack', []):
        x = v.split()
        if x[0] == 'B': p.tempos.append((tk_(k), int(x[1]) / 1000.0))
        elif x[0] == 'TS': p.firmas.append((tk_(k), int(x[1])))
    p.tempos = p.tempos or [(0, 120.0)]; p.firmas = p.firmas or [(0, 4)]
    for k, v in datos.get('Events', []):
        if v.startswith('E "section '): p.secciones.append([tk_(k), v[len('E "section '):].rstrip('"')])
    for k, v in datos.get('Vocals', []):
        x = v.split(None, 3)
        if x and x[0] == 'V' and len(x) >= 3: p.voz[tk_(k)] = [int(x[1]), tk_(x[2]), x[3].strip().strip('"') if len(x) > 3 else '']
    for _, ins in INSTR:
        for _, dif in DIFS:
            for k, v in datos.get(dif + ins, []):
                x = v.split()
                if x[0] == 'N': p.notas.setdefault((ins, dif), {}).setdefault(tk_(k), {})[int(x[1])] = tk_(x[2])
                elif x[0] == 'S' and x[1] == '2': p.estrella.setdefault((ins, dif), []).append([tk_(k), tk_(x[2])])
            if ins == 'Drums':                                  # redobles (S 65 / 66): la nota de cada tambor del comienzo queda estirada
                notas = p.notas.get((ins, dif), {})
                for k, v in datos.get(dif + ins, []):
                    x = v.split()
                    if x[0] == 'S' and x[1] in ('65', '66'):
                        a, ln = tk_(k), tk_(x[2]); cand = [t for t in notas if a <= t <= a + RES // 8 and any(0 < f < 32 for f in notas[t])]
                        if not cand: continue
                        t0 = min(cand); tambores = [f for f in sorted(notas[t0]) if 0 < f < 32]
                        for f in tambores[:2 if x[1] == '66' else 1]: notas[t0][f] = ln
    return p


def _midi_pistas(raw):
    """notes.mid -> (resolucion, {nombre de pista: [(tick, tipo, dato1, dato2, texto)]})."""
    import struct
    if raw[:4] != b'MThd': raise ValueError('no es un archivo MIDI')
    _, _, n, div = struct.unpack('>IHHH', raw[4:14]); i = 14; pistas = {}; anon = 0
    for _ in range(n):
        if raw[i:i + 4] != b'MTrk': break
        ln = struct.unpack('>I', raw[i + 4:i + 8])[0]; d = raw[i + 8:i + 8 + ln]; i += 8 + ln
        j = 0; tk = 0; run = 0; ev = []; nombre = None
        while j < len(d):
            v = 0
            while True:
                b = d[j]; j += 1; v = (v << 7) | (b & 127)
                if b < 128: break
            tk += v; st = d[j]
            if st in (0xFF, 0xF0, 0xF7):
                if st == 0xFF: ty = d[j + 1]; j += 2
                else: ty = None; j += 1
                L = 0
                while True:
                    b = d[j]; j += 1; L = (L << 7) | (b & 127)
                    if b < 128: break
                dat = d[j:j + L]; j += L
                if ty == 3 and nombre is None: nombre = dat.decode('latin1')
                if ty is not None: ev.append((tk, 'meta', ty, 0, dat))
            else:
                if st & 0x80: run = st; j += 1
                k = run & 0xF0
                if k in (0xC0, 0xD0): j += 1; continue
                a, b = d[j], d[j + 1]; j += 2
                if k == 0x90 and b > 0: ev.append((tk, 'on', a, b, None))
                elif k in (0x80, 0x90): ev.append((tk, 'off', a, 0, None))
        if nombre is None: nombre = 'pista%d' % anon; anon += 1
        pistas.setdefault(nombre, ev)
    return div, pistas


def leer_midi(ruta):
    """notes.mid de Rock Band / Clone Hero -> Proyecto: tempo, secciones, guitarra, bajo, teclado y bateria (toms y platillos, acentos y
    fantasmas por la fuerza de la nota con [ENABLE_CHART_DYNAMICS], redobles 126 / 127, star power 116)."""
    div, pistas = _midi_pistas(pathlib.Path(ruta).read_bytes()); k_ = RES / float(div); T = lambda tk: int(round(tk * k_))
    p = Proyecto(); p.tempos = []; p.firmas = []
    for tk, ty, a, b, dat in pistas.get(next(iter(pistas)), []):
        if ty == 'meta' and a == 0x51: p.tempos.append((T(tk), round(60000000.0 / int.from_bytes(dat, 'big'), 3)))
        elif ty == 'meta' and a == 0x58: p.firmas.append((T(tk), dat[0]))
    p.tempos = p.tempos or [(0, 120.0)]; p.firmas = p.firmas or [(0, 4)]
    for tk, ty, a, b, dat in pistas.get('EVENTS', []):
        if ty == 'meta' and a in (1, 6):
            s = dat.decode('latin1', 'replace').strip('[]')
            for pre in ('section ', 'prc_'):
                if s.startswith(pre): p.secciones.append([T(tk), s[len(pre):].replace('_', ' ')])
    BASE = {'Expert': 96, 'Hard': 84, 'Medium': 72, 'Easy': 60}
    for parte, ins in (('PART GUITAR', 'Single'), ('PART BASS', 'DoubleBass'), ('PART KEYS', 'Keyboard'), ('PART DRUMS', 'Drums')):
        ev = pistas.get(parte)
        if not ev: continue
        tambor = ins == 'Drums'
        dinamica = any(ty == 'meta' and b'ENABLE_CHART_DYNAMICS' in (dat or b'') for _, ty, _, _, dat in ev)
        abiertas = {}; notas = []                                  # (tick, nota, largo, fuerza)
        for tk, ty, a, b, dat in sorted(ev, key=lambda e: (e[0], e[1] != 'off')):
            if ty == 'on': abiertas.setdefault(a, []).append((tk, b))
            elif ty == 'off' and abiertas.get(a): t0, v = abiertas[a].pop(0); notas.append((t0, a, tk - t0, v))
        toms = {(t0, n - 110 + 2) for t0, n, _, _ in notas if 110 <= n <= 112}
        rangos = lambda n0: [(t0, t0 + ln) for t0, n, ln, _ in notas if n == n0]
        sp = rangos(116); redobles = [(a, z, 1) for a, z in rangos(126)] + [(a, z, 2) for a, z in rangos(127)]
        for dif, b0 in BASE.items():
            dest = {}
            for t0, n, ln, v in notas:
                if not (b0 <= n <= b0 + 4 or (tambor and dif == 'Expert' and n == 95)): continue
                tk = T(t0); tr = dest.setdefault(tk, {})
                if tambor:
                    if n == 95: tr[0] = 0; tr[32] = 0; continue    # bombo doble (Expert+)
                    fr = n - b0                                     # 0 bombo, 1 rojo, 2 amarillo, 3 azul, 4 verde (4 carriles, como el .chart de Clone Hero)
                    tr[fr] = 0
                    if fr in (2, 3, 4) and (t0, fr) not in toms: tr[64 + fr] = 0
                    if dinamica and fr:
                        if v == 1: tr[FANTASMA + fr] = 0
                        elif v == 127: tr[ACENTO + fr] = 0
                else:
                    tr[n - b0] = T(ln) if T(ln) > RES // 4 else 0
            if tambor:                                              # redoble: la primera nota de tambor del tramo queda estirada hasta el final
                for a, z, cuantos in redobles:
                    ts = sorted(t for t in dest if T(a) <= t < T(z) and any(0 < f < 32 for f in dest[t]))
                    if not ts: continue
                    tr = dest[ts[0]]
                    for f in [f for f in sorted(tr) if 0 < f < 32][:cuantos]: tr[f] = T(z) - ts[0]
            if dest:
                p.notas[(ins, dif)] = dest
                p.estrella[(ins, dif)] = [[T(a), T(z) - T(a)] for a, z in sp]
    return p


# ---------------------------------------------------------------- audio para escuchar
def decodificar_estereo(archivos, hz=44100):
    pistas = []
    for a in archivos:
        r = subprocess.run([BS.FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', str(a), '-ac', '2', '-ar', str(hz), '-f', 'f32le', '-'], capture_output=True)
        if r.returncode == 0 and r.stdout: pistas.append(np.frombuffer(r.stdout, np.float32).reshape(-1, 2))
    if not pistas: raise ValueError('No se pudo leer ningún audio.')
    n = max(len(x) for x in pistas); out = np.zeros((n, 2), np.float32)
    for x in pistas: out[:len(x)] += x
    pico = float(np.abs(out).max()) or 1.0
    return out / max(1.0, pico)


def escribir_wav(pcm, ruta, hz=44100):
    with wave.open(str(ruta), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(hz)
        w.writeframes((np.clip(pcm, -1, 1) * 32000).astype('<i2').tobytes())


def con_metronomo(pcm, golpes, fuertes, hz=44100):
    """Mezcla + click en cada negra (mas agudo en el 1 del compas)."""
    out = pcm * 0.8; n = int(0.03 * hz); t = np.arange(n) / hz; env = np.exp(-t * 90)
    c1 = (np.sin(2 * np.pi * 1800 * t) * env * 0.6).astype(np.float32); c2 = (np.sin(2 * np.pi * 1100 * t) * env * 0.45).astype(np.float32)
    for s, fuerte in zip(golpes, fuertes):
        i = int(s * hz)
        if 0 <= i < len(out) - n: c = c1 if fuerte else c2; out[i:i + n, 0] += c; out[i:i + n, 1] += c
    return out


# ---------------------------------------------------------------- carril
class Carril(QtWidgets.QWidget):
    """Arriba (donde en el juego se ve la banda): el highway acostado para cartear, el tiempo corre a la derecha y la linea roja es el ahora.
    Abajo: el highway de Warriors of Rock en perspectiva, encuadrado como en el juego, siempre a la par de la linea roja."""
    cambio = QtCore.Signal()
    ALTO_TIRA = 0.42                   # fraccion de alto para el highway de cartear (la banda en el juego)
    REGLA = 22                         # regla de compases, secciones y tempo
    ONDA = 34                          # onda del audio

    def __init__(self, pan):
        super().__init__(); self.pan = pan; self.p = pan.p
        self.px_seg = 260.0; self.seg = 0.0; self.setFocusPolicy(QtCore.Qt.StrongFocus); self.setMinimumWidth(520); self.setMinimumHeight(420); self.setMouseTracking(True)
        self.arr = None; self.hover = None
        self.sel = set(); self.marco = None                         # notas elegidas {(tick, traste o 'voz')} y recuadro de seleccion en curso

    # geometria del highway de cartear (arriba)
    def con_juego(self): return self.pan.cjuego.isChecked()
    def alto_tira(self): return int(self.height() * self.ALTO_TIRA) if self.con_juego() else self.height()
    def carriles(self):
        if self.pan.es_voz(): return VOZ_CARRILES                   # voz: un carril por semitono
        return 6                                                    # guitarra: 5 + abierta · bateria: 5 pads + bombo
    def y_carril(self, i):
        """(y, alto) del carril i: el verde (o el tono mas agudo de la voz) arriba, como en la linea de tiempo del editor."""
        y0 = self.REGLA + self.ONDA; alto = (self.alto_tira() - y0 - 4) / float(self.carriles())
        if self.pan.es_voz(): i = VOZ_CARRILES - 1 - i
        return y0 + i * alto, alto
    def x_ahora(self): return self.width() * 0.2
    def x_seg(self, s): return self.x_ahora() + (s - self.seg) * self.px_seg
    def seg_x(self, x): return self.seg + (x - self.x_ahora()) / self.px_seg

    def grilla(self): return self.p.grilla()

    def ajustar(self, tick):
        paso = RES // self.pan.div() if RES % self.pan.div() == 0 else RES / self.pan.div()
        return int(round(round(tick / paso) * paso))

    def paintEvent(self, e):
        q = QtGui.QPainter(self); q.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width(); h = self.alto_tira()
        q.save(); q.setClipRect(QtCore.QRect(0, 0, w, h)); self.pintar_tira(q, w, h); q.restore()
        if self.con_juego():
            q.save(); q.setClipRect(QtCore.QRect(0, h, w, self.height() - h)); self.pintar_juego(q, QtCore.QRectF(0, h, w, self.height() - h)); q.restore()
            q.setPen(QtGui.QPen(QtGui.QColor('#2b2f3a'), 2)); q.drawLine(0, h, w, h)
        q.end()

    def pintar_tira(self, q, w, h):
        q.fillRect(QtCore.QRect(0, 0, w, h), QtGui.QColor('#14161c'))
        g = self.grilla(); s0, s1 = max(0.0, self.seg_x(0)), self.seg_x(w)
        n = self.carriles(); ya, _ = self.y_carril(0); yb = ya + _ * n
        if self.pan.es_voz(): ya, yb = self.y_carril(VOZ_CARRILES - 1)[0], self.y_carril(0)[0] + self.y_carril(0)[1]
        # onda del audio
        an = self.p.analisis; yo = self.REGLA + self.ONDA / 2.0
        if an is not None:
            o = an['onda']; hz = an['hz_onda']; q.setPen(QtGui.QColor('#3d6fa8'))
            for x in range(0, w, 2):
                i = int(self.seg_x(x) * hz)
                if 0 <= i < len(o): v = float(o[i]) * (self.ONDA / 2.0 - 2); q.drawLine(QtCore.QPointF(x, yo - v), QtCore.QPointF(x, yo + v))
        q.fillRect(QtCore.QRectF(0, ya, w, yb - ya), QtGui.QColor('#1d2029'))
        T = self.pan.texturas_wor(); im = (T or {}).get('mastil')
        if im is not None and not self.pan.es_voz():                     # el mastil de WoR acostado, corriendo con la cancion
            acost = self.pan.mastil_acostado(); AL = acost.width() * (yb - ya) / float(acost.height()); x_ = self.x_seg(0.0) % AL - AL
            q.save(); q.setClipRect(QtCore.QRectF(0, ya, w, yb - ya)); q.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            while x_ < w: q.drawImage(QtCore.QRectF(x_, ya, AL, yb - ya), acost); x_ += AL
            q.fillRect(QtCore.QRectF(0, ya, w, yb - ya), QtGui.QColor(10, 11, 16, 90)); q.restore()
        if not self.pan.es_voz():
            for i in range(n + 1):
                y = ya + (yb - ya) * i / n; q.setPen(QtGui.QColor(60, 64, 78, 160)); q.drawLine(QtCore.QPointF(0, y), QtCore.QPointF(w, y))
        # grilla: negras, compases y la division elegida
        t0 = max(0, int(g.tick(s0))); t1 = int(g.tick(s1)) + RES
        sub = RES / float(self.pan.div()); k = int(t0 // sub); firmas = sorted(self.p.firmas)
        def compas_de(tk):
            n_c = 0; ini = 0; num = 4
            for i, (ft, fn) in enumerate(firmas):
                if ft > tk: break
                if i: n_c += (ft - firmas[i - 1][0]) // (RES * firmas[i - 1][1])
                ini, num = ft, fn
            return ini, num, n_c
        while k * sub <= t1:
            tk = k * sub; x = self.x_seg(g.seg(tk)); k += 1
            if x < -2 or x > w + 2: continue
            ini, num, nc = compas_de(tk); rel = tk - ini
            if rel % (RES * num) == 0:
                q.setPen(QtGui.QPen(QtGui.QColor('#c9ced9'), 2)); q.drawLine(QtCore.QPointF(x, ya), QtCore.QPointF(x, yb))
                q.setPen(QtGui.QColor('#c9ced9')); q.drawText(QtCore.QPointF(x + 3, 14), str(int(nc + rel // (RES * num) + 1)))
            elif rel % RES == 0: q.setPen(QtGui.QPen(QtGui.QColor('#6b7180'), 1)); q.drawLine(QtCore.QPointF(x, ya), QtCore.QPointF(x, yb))
            else: q.setPen(QtGui.QPen(QtGui.QColor('#2f3340'), 1, QtCore.Qt.DotLine)); q.drawLine(QtCore.QPointF(x, ya), QtCore.QPointF(x, yb))
        # cambios de tempo y secciones (en la regla de arriba)
        q.setPen(QtGui.QColor('#ffb347'))
        if len(self.p.tempos) < 40:
            for tk, b in self.p.tempos:
                x = self.x_seg(g.seg(tk))
                if -60 < x < w: q.drawText(QtCore.QPointF(x + 3, self.REGLA + 12), '%.2f BPM' % b)
        for tk, nom in self.p.secciones:
            x = self.x_seg(g.seg(tk))
            if -10 < x < w + 10:
                q.setPen(QtGui.QPen(QtGui.QColor('#6fd3ff'), 1, QtCore.Qt.DashLine)); q.drawLine(QtCore.QPointF(x, 0), QtCore.QPointF(x, yb))
                q.setPen(QtGui.QColor('#6fd3ff')); q.drawText(QtCore.QPointF(x + 4, 14), nom)
        # star power (franja celeste abajo del highway)
        clave = self.pan.clave()
        for tk, ln in self.p.estrella.get(clave, []):
            xa, xb = self.x_seg(g.seg(tk)), self.x_seg(g.seg(tk + ln)); q.fillRect(QtCore.QRectF(xa, yb + 1, xb - xa, 3), QtGui.QColor('#7fe7ff'))
        # notas
        tambor = self.pan.instr() == 'Drums'; voz = self.pan.es_voz()
        if voz: self.pintar_voz(q, g, ya, yb, w)
        for tk, tr in ({} if voz else self.p.notas.get(clave, {})).items():
            xa = self.x_seg(g.seg(tk))
            if xa > w + 40 or self.x_seg(g.seg(tk + max(tr.values() or [0]))) < -40: continue
            for f, ln in tr.items():
                if (f in (5, 6) and not tambor) or f >= 32: continue
                if f == 7 or (tambor and f == 0):                         # abierta / bombo: barra a lo alto
                    cb = QtGui.QColor(COLOR_ABIERTA if f == 7 else '#f08a2a'); q.setPen(QtCore.Qt.NoPen); q.setBrush(cb)
                    q.drawRoundedRect(QtCore.QRectF(xa - 4, ya + 3, 8, yb - ya - 6), 3, 3); continue
                i = f if not tambor else f - 1
                y, a = self.y_carril(i); col = QtGui.QColor(COLORES[f] if not tambor else COLORES_BAT[i])
                if ln > 0:
                    xb = self.x_seg(g.seg(tk + ln)); q.fillRect(QtCore.QRectF(xa, y + a / 2 - 3, xb - xa, 6), col.darker(130))
                platillo = tambor and (64 + f) in tr
                q.setPen(QtGui.QPen(QtGui.QColor('white'), 2)); q.setBrush(col); r = min(a * 0.42, 16)
                if tambor and (FANTASMA + f) in tr: r *= 0.62; col.setAlpha(150); q.setBrush(col); q.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 140), 1, QtCore.Qt.DashLine))
                if tambor and (ACENTO + f) in tr:
                    q.save(); q.setPen(QtGui.QPen(QtGui.QColor('#ffffff'), 3)); q.setBrush(QtCore.Qt.NoBrush); q.drawEllipse(QtCore.QPointF(xa, y + a / 2), r * 1.35, r * 1.35); q.restore()
                if platillo: q.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(xa, y + a / 2 - r), QtCore.QPointF(xa + r, y + a / 2), QtCore.QPointF(xa, y + a / 2 + r), QtCore.QPointF(xa - r, y + a / 2)])); continue
                if T and 'gema' in T: self.sprite(q, T, 'gema', col, xa, y + a / 2, r * 2.6); continue
                q.drawEllipse(QtCore.QPointF(xa, y + a / 2), r, r)
        # notas seleccionadas y recuadro
        for tk, f in self.sel:
            x = self.x_seg(g.seg(tk))
            if not -40 < x < w + 40: continue
            q.setPen(QtGui.QPen(QtGui.QColor('#ffe14d'), 2)); q.setBrush(QtGui.QColor(255, 225, 77, 60)); q.drawRoundedRect(self.caja_nota(tk, f, g), 4, 4)
        if self.marco is not None:
            q.setPen(QtGui.QPen(QtGui.QColor('#ffe14d'), 1, QtCore.Qt.DashLine)); q.setBrush(QtGui.QColor(255, 225, 77, 35)); q.drawRect(self.caja_marco())
        # marca bajo el mouse
        if self.hover is not None:
            tk, i = self.hover; x = self.x_seg(g.seg(tk)); y, a = self.y_carril(i); r = min(a * 0.42, 16)
            q.setPen(QtGui.QPen(QtGui.QColor('#ffffff'), 1, QtCore.Qt.DashLine)); q.setBrush(QtCore.Qt.NoBrush); q.drawEllipse(QtCore.QPointF(x, y + a / 2), r, r)
        # linea de reproduccion
        x = self.x_ahora(); q.setPen(QtGui.QPen(QtGui.QColor('#ff4d6d'), 2)); q.drawLine(QtCore.QPointF(x, 0), QtCore.QPointF(x, h))
        mm, ss = divmod(self.seg, 60); q.setPen(QtGui.QColor('#ff4d6d')); q.drawText(QtCore.QPointF(x - 64, self.REGLA + 12), '%d:%06.3f' % (mm, ss))

    def pintar_voz(self, q, g, ya, yb, w):
        """Highway de la voz: un carril por semitono (Do resaltado, el agudo arriba), las notas como barras con su silaba y las frases abajo."""
        base = self.pan.voz_base()
        for i in range(VOZ_CARRILES):
            y, a = self.y_carril(i); n = base + i
            if n % 12 in (1, 3, 6, 8, 10): q.fillRect(QtCore.QRectF(0, y, w, a), QtGui.QColor(0, 0, 0, 70))       # teclas negras, mas oscuras
            if n % 12 == 0:
                q.setPen(QtGui.QColor(90, 96, 112)); q.drawLine(QtCore.QPointF(0, y + a), QtCore.QPointF(w, y + a))
                q.setPen(QtGui.QColor('#8d93a5')); q.drawText(QtCore.QPointF(4, y + a - 2), nombre_nota(n))
        for a_, z_ in frases_voz(self.p.voz):
            xa, xb = self.x_seg(g.seg(a_)), self.x_seg(g.seg(z_))
            if xb < 0 or xa > w: continue
            q.fillRect(QtCore.QRectF(xa, yb + 1, xb - xa, 3), QtGui.QColor('#c77dff'))
        f = q.font(); f.setPointSizeF(9); q.setFont(f)
        for tk, (n, ln, sil) in self.p.voz.items():
            xa = self.x_seg(g.seg(tk)); xb = self.x_seg(g.seg(tk + max(1, ln)))
            if xb < -20 or xa > w + 20: continue
            fuera = not (0 <= n - base < VOZ_CARRILES); i = min(VOZ_CARRILES - 1, max(0, n - base)); y, a = self.y_carril(i)
            col = QtGui.QColor('#8a8f9c' if fuera else '#ff9de2')
            q.setPen(QtGui.QPen(QtGui.QColor('white'), 1)); q.setBrush(col); q.drawRoundedRect(QtCore.QRectF(xa, y + 1, max(6.0, xb - xa), max(4.0, a - 2)), 3, 3)
            q.setPen(QtGui.QColor('#ffffff')); q.drawText(QtCore.QPointF(xa + 2, y - 2), (sil or '·') + ('  (%s)' % nombre_nota(n) if fuera else ''))

    def voz_en(self, tk):
        """tick de la nota de voz que cubre ese tick, o None."""
        for t0, (n, ln, sil) in self.p.voz.items():
            if t0 <= tk < t0 + max(1, ln): return t0
        return None

    ADELANTE = 1.5                     # segundos de chart que se ven por delante de la linea de golpe
    # boton de cada color: grupo de texturas y espejo horizontal, como 9766de59 del qb (verde/naranja y rojo/azul comparten texturas)
    BOTON_COLOR = {'#2fbf4a': ('go', 1), '#e0393b': ('rb', 1), '#f0d23a': ('y', 1), '#3a7ee0': ('rb', -1), '#f08a2a': ('go', -1)}

    def pintar_juego(self, q0, RR):
        """Highway de WoR armado como lo arma el juego (qb vanilla: script 423bc7d4 y medidas 83b70988 de un jugador, pantalla de 1280x720):
        mastil en trapecio de 160 px arriba a 512 en la linea de golpe, 350 de alto y la perspectiva del juego (ensancha 2,2); rieles cromados
        (388dd606, escala 0,64 x 1) inclinados con el borde; cuerdas trenzadas (2ed9ac77, 0,65 x 0,75, alfa 200) que salen de cada boton
        siguiendo su carril; barras de pulso (18fc2c43); botones de 5 capas a escala 0,8; y fundido de 30 px en la punta lejana."""
        import highway_wor as HW
        Lg = HW.LAYOUT
        w = RR.width(); H = RR.height(); top = RR.top()
        q0.fillRect(RR, QtGui.QColor('#060608'))
        if w < 20 or H < 20: return
        g = self.grilla(); ahora = self.seg; tambor = self.pan.instr() == 'Drums'; n = 5
        Y_LEJOS = Lg['abajo'] - Lg['alto']; VISTA = (Y_LEJOS - 12.0, 730.0)              # se ve de la punta lejana al pie de la pantalla
        sc = min(H / (VISTA[1] - VISTA[0]), w / 820.0); cx = w / 2.0
        y_tope = H - (VISTA[1] - VISTA[0]) * sc                                           # sobra de alto: el highway queda abajo, como en el juego
        def G(xg, yg): return cx + xg * sc, y_tope + (yg - VISTA[0]) * sc
        K = Lg['ensancha']; s_lejos = 1.0 / (1.0 + K); MEDIO = Lg['ancho_arriba'] * (1.0 + K) / 2.0   # medio ancho en la linea de golpe: 256
        def proy(dt, u):
            """dt = segundos por delante de la linea de golpe, u = -1..1 a lo ancho -> (x, y, escala en pixeles por pixel del juego)."""
            d = max(-0.2, dt) / self.ADELANTE; s = 1.0 / (1.0 + K * d)
            f = (s - s_lejos) / (1.0 - s_lejos)
            x, y = G(u * MEDIO * s, Y_LEJOS + Lg['alto'] * f); return x, y, s * sc
        def P(x, y): return QtCore.QPointF(x, y)
        def u_carril(i): return -1.0 + (2.0 * i + 1.0) / n
        img = QtGui.QImage(int(w) + 1, int(H) + 1, QtGui.QImage.Format_ARGB32_Premultiplied); img.fill(0)
        q = QtGui.QPainter(img); q.setRenderHint(QtGui.QPainter.Antialiasing); q.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        T = self.pan.texturas_wor()
        # mastil (z 0.1)
        a0, a1 = proy(self.ADELANTE, -1), proy(self.ADELANTE, 1); b0, b1 = proy(-0.2, -1), proy(-0.2, 1)
        mastil = QtGui.QPolygonF([P(*a0[:2]), P(*a1[:2]), P(*b1[:2]), P(*b0[:2])])
        q.setPen(QtCore.Qt.NoPen); q.setBrush(QtGui.QColor('#15120f')); q.drawPolygon(mastil)
        if T is not None and T.get('mastil') is not None:                # el mastil corre con la cancion en la perspectiva del juego
            im = T['mastil']; PX = 380.0; L = self.ADELANTE
            AN = 256.0; AL = im.height() * AN / im.width()                # todos los mastiles a la misma escala (el de WoR es 512x1024, los viejos 256x512)
            plano = QtGui.QPolygonF([P(0, -0.2 * PX), P(AN, -0.2 * PX), P(AN, L * PX), P(0, L * PX)])
            pant = QtGui.QPolygonF([P(*b0[:2]), P(*b1[:2]), P(*a1[:2]), P(*a0[:2])])
            M = QtGui.QTransform()
            if QtGui.QTransform.quadToQuad(plano, pant, M):
                q.save(); q.setClipPath(_camino(mastil)); q.setTransform(M)
                y_ = -((ahora * PX) % AL) - AL
                while y_ < L * PX: q.drawImage(QtCore.QRectF(0, y_, AN, AL), im); y_ += AL
                q.restore()
        # barras de pulso: negras y compases (fretbar_containerp, debajo de las cuerdas)
        t0 = int(g.tick(max(0.0, ahora - 0.2))); t1 = int(g.tick(ahora + self.ADELANTE)) + 1; tk = (t0 // RES) * RES
        firmas = sorted(self.p.firmas); tr_im = (T or {}).get('traste')
        while tk <= t1:
            dt = g.seg(tk) - ahora
            if -0.2 <= dt <= self.ADELANTE:
                ini, num = max([(a, b) for a, b in firmas if a <= tk] or [(0, 4)]); fuerte = (tk - ini) % (RES * num) == 0
                p0, p1 = proy(dt, -1), proy(dt, 1)
                if tr_im is not None:
                    alto = (30.0 if fuerte else 20.0) * p0[2]; mitad = tr_im.height() // 2
                    q.save(); q.setOpacity(1.0 if fuerte else 0.7)
                    q.drawImage(QtCore.QRectF(p0[0], p0[1] - alto / 2, p1[0] - p0[0], alto), tr_im, QtCore.QRectF(0, 0 if fuerte else mitad, tr_im.width(), mitad)); q.restore()
                else:
                    q.setPen(QtGui.QPen(QtGui.QColor(200, 200, 210, 230 if fuerte else 120), (3.0 if fuerte else 1.6) * p0[2])); q.drawLine(P(*p0[:2]), P(*p1[:2]))
            tk += RES
        # botones: pie de cada boton (e7b824ce) en su carril, un poco debajo de la linea de golpe para que el plato quede sobre ella
        y_pie = Lg['abajo'] + 57.0; esc = Lg['escala_boton']
        def carril_xy(i):
            xb = u_carril(i) * MEDIO; xt = u_carril(i) * Lg['ancho_arriba'] / 2.0
            return xb + (xb - xt) * (y_pie - Lg['abajo']) / Lg['alto'], math.degrees(math.atan2(xt - xb, Lg['alto']))
        # cuerdas (z 1): salen del pie del boton y suben por el carril
        cu = (T or {}).get('cuerda')
        for i in range(n):
            xb, ang = carril_xy(i); x, y = G(xb, y_pie)
            q.save(); q.translate(x, y); q.rotate(ang)
            if cu is not None:
                an, al = cu.width() * Lg['cuerda'][0] * sc, cu.height() * Lg['cuerda'][1] * sc
                q.setOpacity(200 / 255.0); q.drawImage(QtCore.QRectF(-an / 2, -al, an, al), cu)
            else: q.setPen(QtGui.QPen(QtGui.QColor(190, 190, 200, 160), 2)); q.drawLine(P(0, 0), P(0, -380 * sc))
            q.restore()
        # rieles (sidebar_left / right, z 3): cromados, inclinados con el borde del highway
        ri = (T or {}).get('riel'); th = math.degrees(math.atan2(MEDIO - Lg['ancho_arriba'] / 2.0, Lg['alto']))
        for lado in (-1, 1):
            yb = 745.0; xb = lado * (MEDIO + (MEDIO - Lg['ancho_arriba'] / 2.0) * (yb - Lg['abajo']) / Lg['alto'])
            q.save(); q.translate(*G(xb, yb)); q.rotate(-lado * th)
            if lado > 0: q.scale(-1, 1)
            if ri is not None:
                an, al = ri.width() * Lg['riel'] * sc, ri.height() * sc
                q.drawImage(QtCore.QRectF(-an + 2 * sc, -al, an, al), ri)
            else: q.setPen(QtGui.QPen(QtGui.QColor('#c9ced9'), 4 * sc)); q.drawLine(P(0, 0), P(0, -512 * sc))
            q.restore()
        # star power (franja celeste por fuera de los rieles)
        for tk_, ln in self.p.estrella.get(self.pan.clave(), []):
            d0, d1 = g.seg(tk_) - ahora, g.seg(tk_ + ln) - ahora
            if d1 < -0.2 or d0 > self.ADELANTE: continue
            d0, d1 = max(-0.2, d0), min(self.ADELANTE, d1)
            for u0, u1 in ((-1.16, -1.1), (1.1, 1.16)):
                a, b_, c, d = proy(d0, u0), proy(d0, u1), proy(d1, u1), proy(d1, u0)
                q.setPen(QtCore.Qt.NoPen); q.setBrush(QtGui.QColor(127, 231, 255, 200)); q.drawPolygon(QtGui.QPolygonF([P(*a[:2]), P(*b_[:2]), P(*c[:2]), P(*d[:2])]))
        # botones de la linea de golpe (z 4.1 a 4.4)
        colores = COLORES_BAT if tambor else COLORES
        notas = self.p.notas.get(self.pan.clave(), {})
        prendido = set()                                                 # trastes que acaban de pasar (destello)
        for tk_, tr in notas.items():
            dt = g.seg(tk_) - ahora
            if -0.09 <= dt <= 0.01:
                for f in tr:
                    if f < 32: prendido.add(f)
            for f, ln in tr.items():                                     # nota larga que se sigue tocando
                if ln > 0 and dt < 0 and g.seg(tk_ + ln) - ahora > 0: prendido.add(f)
        for i in range(n):
            f = i + 1 if tambor else i; c = QtGui.QColor(colores[i]); xb, _ = carril_xy(i); x, y = G(xb, y_pie)
            grupo, espejo = self.BOTON_COLOR.get(colores[i], ('go', 1)); piezas = (T or {}).get('boton_' + grupo)
            an, al = 128 * esc * sc, 64 * esc * sc; caja = QtCore.QRectF(-an / 2, -al, an, al)
            q.save(); q.translate(x, y); q.scale(espejo, 1)
            if piezas:
                for capa in ('plato', 'carpa', 'labio', 'aro', 'tapa', 'aro_tapa'):   # medio (plato + carpa), labio, aro de color, tapa con su aro de color
                    q.drawImage(caja, self.pan.tenido_capa(grupo, capa, c) if capa in ('aro', 'aro_tapa') else piezas[capa])
            else:
                q.setPen(QtGui.QPen(c, 4 * sc)); q.setBrush(QtGui.QColor('#101218')); q.drawEllipse(P(0, -al * 0.42), an * 0.42, al * 0.36)
            q.restore()
            if f in prendido:
                if T is not None: self.sprite(q, T, 'brillo', c, x, y - al * 0.6, an * 1.5)
                else:
                    halo = QtGui.QRadialGradient(x, y - al * 0.42, an * 0.7); halo.setColorAt(0, QtGui.QColor(255, 255, 255, 220)); halo.setColorAt(0.4, c); halo.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
                    q.setPen(QtCore.Qt.NoPen); q.setBrush(halo); q.drawEllipse(P(x, y - al * 0.42), an * 0.7, al * 0.6)
        p0, p1 = proy(0, -1), proy(0, 1)
        if tambor and 0 in prendido:
            q.setPen(QtCore.Qt.NoPen); q.setBrush(QtGui.QColor(240, 138, 42, 120)); q.drawRect(QtCore.QRectF(p0[0], p0[1] - 6 * sc, p1[0] - p0[0], 12 * sc))
        # notas, de la mas lejana a la mas cercana
        visibles = [] if self.pan.es_voz() else sorted(((g.seg(tk_) - ahora, tk_, tr) for tk_, tr in notas.items()), key=lambda x: -x[0])
        for dt, tk_, tr in visibles:
            fin = max([g.seg(tk_ + ln) - ahora for f, ln in tr.items() if f < 32] or [dt])
            if fin < -0.2 or dt > self.ADELANTE: continue
            for f, ln in tr.items():                                     # colas de las notas largas
                if ln <= 0 or f >= 32 or f == 7 or (tambor and f == 0): continue
                i = f - 1 if tambor else f; u = u_carril(i); d0, d1 = max(0.0, dt), min(self.ADELANTE, g.seg(tk_ + ln) - ahora)
                if d1 <= d0: continue
                col = QtGui.QColor(colores[i])
                # barra solida centrada en el carril como en el juego: borde oscuro, color lleno y una franja clara al medio
                for ancho_, c_ in ((0.05, col.darker(220)), (0.04, col), (0.014, col.lighter(160))):
                    a, b_ = proy(d0, u - ancho_), proy(d0, u + ancho_); c, d = proy(d1, u + ancho_), proy(d1, u - ancho_)
                    q.setPen(QtCore.Qt.NoPen); q.setBrush(c_); q.drawPolygon(QtGui.QPolygonF([P(*a[:2]), P(*b_[:2]), P(*c[:2]), P(*d[:2])]))
            if dt < -0.06: continue                                      # ya se toco
            for f, ln in tr.items():
                if f >= 32 or (f in (5, 6) and not tambor): continue
                if f == 7 or (tambor and f == 0):                        # abierta / bombo: barra a lo ancho
                    a, b_ = proy(dt, -0.96), proy(dt, 0.96)
                    if T is not None: self.sprite(q, T, 'barra', QtGui.QColor(COLOR_ABIERTA if f == 7 else '#f08a2a'), (a[0] + b_[0]) / 2, a[1], b_[0] - a[0], alto=40 * a[2]); continue
                    q.setPen(QtGui.QPen(QtGui.QColor('white'), 1.5 * a[2]))
                    q.setBrush(QtGui.QColor(COLOR_ABIERTA if f == 7 else '#f08a2a')); q.drawRoundedRect(QtCore.QRectF(a[0], a[1] - 7 * a[2], b_[0] - a[0], 14 * a[2]), 5, 5); continue
                i = f - 1 if tambor else f; x, y, s = proy(dt, u_carril(i)); r = 44 * s
                col = QtGui.QColor(colores[i])
                if tambor and (FANTASMA + f) in tr: s *= 0.7; r *= 0.7; col.setAlpha(160)
                if tambor and (ACENTO + f) in tr:
                    q.save(); q.setPen(QtGui.QPen(QtGui.QColor('white'), 4 * s)); q.setBrush(QtCore.Qt.NoBrush); q.drawEllipse(QtCore.QPointF(x, y), r * 1.25, r * 0.6); q.restore()
                if tambor and (64 + f) in tr:                            # platillo
                    q.setPen(QtGui.QPen(QtGui.QColor('white'), 2 * s)); q.setBrush(col)
                    q.drawPolygon(QtGui.QPolygonF([P(x - r, y), P(x, y - r * 0.45), P(x + r, y), P(x, y + r * 0.45)])); continue
                gj = (T or {}).get('gema_juego')
                if gj:                                                   # gema del juego: borde blanco, cono del color del traste (gris plateado en star power), tapa blanca
                    en_estrella = any(a <= tk_ < a + b for a, b in self.p.estrella.get(self.pan.clave(), []))
                    an = 120 * s; caja = QtCore.QRectF(x - an / 2, y - an * 0.8, an, an)
                    q.drawImage(caja, gj['borde']); q.drawImage(caja, self.pan.cuerpo_gema(QtGui.QColor('#c8ccd4') if en_estrella else col)); q.drawImage(caja, gj['tapa']); continue
                if T is not None: self.sprite(q, T, 'gema', col, x, y, 100 * s); continue
                gema = QtGui.QRadialGradient(x - r * 0.3, y - r * 0.25, r * 1.2); gema.setColorAt(0, col.lighter(170)); gema.setColorAt(1, col.darker(140))
                q.setPen(QtGui.QPen(QtGui.QColor('#f4f4f8'), 3 * s)); q.setBrush(gema); q.drawEllipse(P(x, y), r, r * 0.55)
                q.setPen(QtCore.Qt.NoPen); q.setBrush(QtGui.QColor('#15161c')); q.drawEllipse(P(x, y), r * 0.42, r * 0.22)
        # fundido de la punta lejana (sethighwayfadeparams: de transparente en la punta a opaco 30 px mas abajo)
        _, ya = G(0, Y_LEJOS); _, yb = G(0, Y_LEJOS + Lg['fundido'])
        fade = QtGui.QLinearGradient(0, ya, 0, yb); fade.setColorAt(0, QtGui.QColor(0, 0, 0, 0)); fade.setColorAt(1, QtGui.QColor(0, 0, 0, 255))
        q.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn); q.fillRect(img.rect(), fade); q.end()
        q0.drawImage(P(RR.left(), top), img)
        # tiempo y seccion actual
        sec = max([s for s in self.p.secciones if s[0] <= g.tick(ahora)] or [[0, '']], key=lambda s: s[0])[1]
        mm, ss = divmod(ahora, 60); q0.setPen(QtGui.QColor('#c9ced9')); q0.drawText(P(12, top + 22), '%d:%05.2f   %s' % (mm, ss, sec))

    def sprite(self, q, T, nombre, color, x, y, ancho, alto=None):
        im = self.pan.tenido(nombre, color)
        if im is None: return
        alto = alto if alto is not None else ancho * im.height() / float(im.width())
        q.drawImage(QtCore.QRectF(x - ancho / 2.0, y - alto / 2.0, ancho, alto), im)

    def cola(self, q, T, color, esquinas):
        im = self.pan.tenido('cola', color)
        if im is None: return False
        a, b_, c, d = esquinas; M = QtGui.QTransform()
        plano = QtGui.QPolygonF([QtCore.QPointF(0, im.height()), QtCore.QPointF(im.width(), im.height()), QtCore.QPointF(im.width(), 0), QtCore.QPointF(0, 0)])
        if not QtGui.QTransform.quadToQuad(plano, QtGui.QPolygonF([QtCore.QPointF(*a[:2]), QtCore.QPointF(*b_[:2]), QtCore.QPointF(*c[:2]), QtCore.QPointF(*d[:2])]), M): return False
        q.save(); q.setTransform(M); q.drawImage(0, 0, im); q.restore(); return True

    def lugar(self, pos):
        """(tick ajustado a la grilla, carril) bajo el mouse, o None."""
        if pos.y() >= self.alto_tira(): return None
        g = self.grilla(); tk = self.ajustar(g.tick(self.seg_x(pos.x())))
        for i in range(self.carriles()):
            y, a = self.y_carril(i)
            if y <= pos.y() < y + a and tk >= 0: return tk, i
        return None

    # ---- notas ya puestas: cual esta bajo el mouse, seleccion, copiar y pegar
    def dibujada(self, f): return f < 32 and (self.pan.instr() == 'Drums' or f not in (5, 6))     # 5, 6 y 64+ son marcas, no notas
    def es_barra(self, f): return f == 0 if self.pan.instr() == 'Drums' else f == 7
    def radio(self): return min(self.y_carril(0)[1] * 0.42, 16)

    def caja_nota(self, tk, f, g=None):
        """Rectangulo que ocupa la nota en el highway de cartear."""
        g = g or self.grilla(); x = self.x_seg(g.seg(tk))
        if f == 'voz':
            n, ln, _ = self.p.voz[tk]; y, a = self.y_carril(min(VOZ_CARRILES - 1, max(0, n - self.pan.voz_base())))
            return QtCore.QRectF(x, y, max(6.0, self.x_seg(g.seg(tk + max(1, ln))) - x), a)
        r = self.radio()
        if self.es_barra(f):
            y0 = self.y_carril(0)[0]; y, a = self.y_carril(self.carriles() - 1); return QtCore.QRectF(x - 6, y0 + 2, 12, y + a - y0 - 4)
        y, a = self.y_carril(f - 1 if self.pan.instr() == 'Drums' else f); return QtCore.QRectF(x - r * 1.3, y + a / 2 - r, r * 2.6, r * 2)

    def todas(self):
        if self.pan.es_voz(): return {(tk, 'voz') for tk in self.p.voz}
        return {(tk, f) for tk, tr in self.p.notas.get(self.pan.clave(), {}).items() for f in tr if self.dibujada(f)}

    def nota_en(self, pos):
        """(tick, traste) de la nota dibujada bajo el mouse aunque no caiga en la grilla, o None."""
        l = self.lugar(pos)
        if l is None: return None
        g = self.grilla()
        if self.pan.es_voz(): t0 = self.voz_en(int(g.tick(self.seg_x(pos.x())))); return None if t0 is None else (t0, 'voz')
        tk, i = l; f = self.traste(i); notas = self.p.notas.get(self.pan.clave(), {})
        if f in notas.get(tk, {}): return tk, f                         # la de la linea de grilla mas cercana manda
        alc = max(8.0, self.radio() * 1.3); a, z = g.tick(self.seg_x(pos.x() - alc)), g.tick(self.seg_x(pos.x() + alc)); mejor = None
        paso_px = abs(self.x_seg(g.seg(tk + RES / float(self.pan.div()))) - self.x_seg(g.seg(tk)))
        for t, tr in notas.items():
            if not a <= t <= z or f not in tr: continue
            if self.ajustar(t) == t and paso_px < 2 * alc: continue     # con la grilla apretada, la vecina no tapa el lugar libre de al lado
            d = abs(self.x_seg(g.seg(t)) - pos.x())
            if mejor is None or d < mejor[0]: mejor = (d, t)
        return None if mejor is None else (mejor[1], f)

    def sacar(self, quitar):
        """Saca esas notas (sin guardar el paso para deshacer)."""
        notas = self.p.notas.get(self.pan.clave(), {}); tambor = self.pan.instr() == 'Drums'
        for tk, f in quitar:
            if f == 'voz': self.p.voz.pop(tk, None); continue
            tr = notas.get(tk)
            if tr is None: continue
            for m in (f, 64 + f, ACENTO + f, FANTASMA + f): tr.pop(m, None)
            if not any(self.dibujada(x) for x in tr): del notas[tk]

    def elegir(self, sel): self.sel = set(sel); self.pan.refrescar()

    def caja_marco(self):
        s0, y0, s1, y1, _, _ = self.marco; return QtCore.QRectF(QtCore.QPointF(self.x_seg(s0), y0), QtCore.QPointF(self.x_seg(s1), y1)).normalized()

    def mover_marco(self, pos):
        self.marco[2] = self.seg_x(pos.x()); self.marco[3] = min(max(0.0, pos.y()), float(self.alto_tira())); c = self.caja_marco()
        if not self.marco[5] and c.width() < 4 and c.height() < 4: return
        self.marco[5] = True; g = self.grilla(); a, z = g.tick(self.seg_x(c.left() - 60)), g.tick(self.seg_x(c.right() + 60)); dentro = set()
        for tk, f in self.todas():
            if f != 'voz' and not a <= tk <= z: continue
            k = self.caja_nota(tk, f, g)
            if (c.intersects(k) if f == 'voz' or self.es_barra(f) else c.contains(k.center())): dentro.add((tk, f))
        self.elegir(self.marco[4] | dentro)

    def tipo_notas(self): return 'voz' if self.pan.es_voz() else 'bateria' if self.pan.instr() == 'Drums' else 'trastes'

    def copiar(self):
        if not self.sel: return False
        datos = {}; notas = self.p.notas.get(self.pan.clave(), {})
        for tk, f in self.sel:
            if f == 'voz': datos[tk] = list(self.p.voz[tk]); continue
            tr = notas[tk]; d = datos.setdefault(tk, {}); d[f] = tr[f]
            for m in (64 + f, ACENTO + f, FANTASMA + f) + (() if self.pan.instr() == 'Drums' else (5, 6)):       # platillo y marcas de HOPO / tap
                if m in tr: d[m] = tr[m]
        self.pan.porta = (self.tipo_notas(), self.ajustar(min(datos)), datos); self.pan.refrescar(); return True

    def borrar_sel(self):
        if not self.sel: return
        self.p.guardar_paso(); self.sacar(self.sel); self.sel = set(); self.cambio.emit()

    def cortar(self):
        if self.copiar(): self.borrar_sel()

    def pegar(self):
        """Pega desde la linea roja con las mismas distancias; lo que hubiera en ese tramo se reemplaza (queda igual a lo copiado)."""
        if self.pan.porta is None: return
        tipo, base, datos = self.pan.porta
        if tipo != self.tipo_notas(): self.pan.lcuenta.setText('Lo copiado es de otro tipo de instrumento'); return
        corre = self.ajustar(self.grilla().tick(self.seg)) - base; nuevo = {tk + corre: copy.deepcopy(d) for tk, d in datos.items() if tk + corre >= 0}
        if not nuevo: return
        a, z = min(nuevo), max(nuevo); self.p.guardar_paso()
        if tipo == 'voz':
            z = max(tk + max(1, d[1]) for tk, d in nuevo.items())
            for tk, d in list(self.p.voz.items()):
                if a <= tk < z: del self.p.voz[tk]
                elif tk < a < tk + d[1]: d[1] = a - tk
            self.p.voz.update(nuevo); self.sel = {(tk, 'voz') for tk in nuevo}
        else:
            notas = self.p.notas.setdefault(self.pan.clave(), {})
            self.sacar([(tk, f) for tk, f in self.todas() if a <= tk <= z])
            puestas = {}                                                # primera nota pegada de cada traste: una larga de antes no la pisa
            for tk in sorted(nuevo):
                for f in nuevo[tk]: puestas.setdefault(f, tk)
            for tk, tr in notas.items():
                for f, ln in tr.items():
                    if tk < a and f in puestas and tk + ln > puestas[f]: tr[f] = puestas[f] - tk
            for tk, d in nuevo.items(): notas.setdefault(tk, {}).update(d)
            self.sel = {(tk, f) for tk, d in nuevo.items() for f in d if self.dibujada(f)}
        self.cambio.emit()

    def dinamica(self, cuales, tipo=None):
        """Bateria: acento / nota fantasma. Sin tipo, cada nota pasa de normal a acento, de acento a fantasma y de fantasma a normal;
        con tipo ('acento' o 'fantasma') lo prende en todas, o lo apaga si ya lo tenian todas."""
        notas = self.p.notas.get(self.pan.clave(), {}); cuales = [(tk, f) for tk, f in cuales if f not in ('voz', 0) and f in notas.get(tk, {})]
        if not cuales: return
        if tipo is not None:
            m = ACENTO if tipo == 'acento' else FANTASMA; apagar = all(m + f in notas[tk] for tk, f in cuales)
        for tk, f in cuales:
            tr = notas[tk]
            if tipo is None:
                ahora = 'acento' if ACENTO + f in tr else 'fantasma' if FANTASMA + f in tr else ''
                sig = {'': ACENTO, 'acento': FANTASMA, 'fantasma': None}[ahora]
            else: sig = None if apagar else m
            tr.pop(ACENTO + f, None); tr.pop(FANTASMA + f, None)
            if sig is not None: tr[sig + f] = 0
        self.update(); self.cambio.emit()

    def traste(self, i):
        if self.pan.instr() == 'Drums': return i + 1 if i < 5 else 0          # bateria de 5 carriles (GH): rojo, amarillo, azul, naranja, verde; el bombo en el ultimo
        return 7 if i == 5 else i

    def mousePressEvent(self, e):
        self.setFocus(); l = self.lugar(e.position()); ctrl = bool(e.modifiers() & QtCore.Qt.ControlModifier)
        if e.button() not in (QtCore.Qt.LeftButton, QtCore.Qt.RightButton) or self.marco is not None: return
        if e.position().y() < self.alto_tira() and (ctrl or self.pan.bsel.isChecked() or e.button() == QtCore.Qt.RightButton) \
                and not (self.pan.es_voz() and e.button() == QtCore.Qt.RightButton):
            s = self.seg_x(e.position().x()); self.marco = [s, e.position().y(), s, e.position().y(), set(self.sel) if ctrl else set(), False]; return
        if l is None: return
        if self.sel: self.elegir(())
        if self.pan.es_voz(): return self.clic_voz(e, l)
        tk, i = l; f = self.traste(i); tr = self.p.notas.setdefault(self.pan.clave(), {}); ya = self.nota_en(e.position())
        if ya is not None: tk = ya[0]                                   # clic en una nota: es esa, aunque este entre dos lineas de la grilla
        self.p.guardar_paso()
        if e.modifiers() & QtCore.Qt.AltModifier and self.pan.instr() == 'Drums' and f != 0:
            if tk in tr and f in tr[tk]: self.dinamica([(tk, f)])
        elif e.modifiers() & QtCore.Qt.ShiftModifier and self.pan.instr() == 'Drums' and f in (2, 3, 4):
            x = tr.setdefault(tk, {})
            if f not in x: x[f] = 0
            if 64 + f in x: del x[64 + f]
            else: x[64 + f] = 0
        elif tk in tr and f in tr[tk]:
            self.sacar([(tk, f)])
        else:
            tr.setdefault(tk, {})[f] = 0; self.arr = (tk, f)
        self.update(); self.cambio.emit()

    def clic_voz(self, e, l):
        """Voz: clic en un carril pone la nota (arrastrar hacia arriba la alarga); clic en una nota del mismo tono la saca, en otro tono la cambia;
        clic derecho en una nota: su silaba."""
        tk, i = l; n = self.pan.voz_base() + i; g = self.grilla(); t_real = int(g.tick(self.seg_x(e.position().x()))); t0 = self.voz_en(t_real)
        if t0 is None and tk in self.p.voz: t0 = tk
        if e.button() == QtCore.Qt.RightButton:
            if t0 is None: return
            sil, ok = QtWidgets.QInputDialog.getText(self, 'Sílaba', 'Sílaba de esta nota (terminala en - si la palabra sigue en la próxima nota):', text=self.p.voz[t0][2])
            if ok: self.p.guardar_paso(); self.p.voz[t0][2] = sil.strip(); self.update(); self.cambio.emit()
            return
        self.p.guardar_paso()
        if t0 is not None:
            if self.p.voz[t0][0] == n: del self.p.voz[t0]
            else: self.p.voz[t0][0] = n
        else:
            paso = max(1, int(RES / self.pan.div())); sig = min([t for t in self.p.voz if t > tk] or [tk + paso])
            self.p.voz[tk] = [n, max(1, min(paso, sig - tk)), '']; self.arr = (tk, 'voz')
        self.update(); self.cambio.emit()

    def mouseMoveEvent(self, e):
        if self.marco is not None: self.mover_marco(e.position()); self.update(); return
        if self.arr is not None and self.arr[1] == 'voz' and e.buttons() & QtCore.Qt.LeftButton:
            g = self.grilla(); tk0 = self.arr[0]; tk = self.ajustar(g.tick(self.seg_x(e.position().x())))
            if tk0 in self.p.voz:
                sig = min([t for t in self.p.voz if t > tk0] or [10 ** 9]); paso = max(1, int(RES / self.pan.div()))
                self.p.voz[tk0][1] = max(paso, min(tk - tk0, sig - tk0))
            self.update(); return
        if self.arr is not None and e.buttons() & QtCore.Qt.LeftButton:
            g = self.grilla(); tk0, f = self.arr; tk = self.ajustar(g.tick(self.seg_x(e.position().x())))
            nota = self.p.notas.get(self.pan.clave(), {}).get(tk0)
            if nota is not None and f in nota:
                ln = tk - tk0; nota[f] = ln if ln >= RES // 4 else 0
            self.update(); return
        self.hover = self.lugar(e.position()); ya = None if self.pan.es_voz() else self.nota_en(e.position())
        if ya is not None and self.hover is not None: self.hover = (ya[0], self.hover[1])
        self.update()

    def mouseReleaseEvent(self, e):
        if self.marco is not None:
            if e.buttons() & (QtCore.Qt.LeftButton | QtCore.Qt.RightButton): return
            m = self.marco; self.marco = None
            if not m[5]:                                                # sin arrastrar: elige la nota (Ctrl: la suma o la saca); en lo vacio suelta todo
                ya = self.nota_en(e.position()); self.elegir(m[4] ^ {ya} if ya is not None else m[4])
            self.update(); return
        if self.arr is not None: self.arr = None; self.cambio.emit()

    def leaveEvent(self, e): self.hover = None; self.update()

    def wheelEvent(self, e):
        d = e.angleDelta().y() / 120.0
        if e.modifiers() & QtCore.Qt.ControlModifier: self.px_seg = float(np.clip(self.px_seg * (1.15 ** d), 40, 2400))
        else:
            g = self.grilla(); tk = g.tick(self.seg); paso = RES / float(self.pan.div())
            self.seg = max(0.0, g.seg(max(0, round(tk / paso) * paso + d * paso * 2)))
            self.pan.mover_a(self.seg)
        if self.marco is not None: self.mover_marco(e.position())       # la rueda estira el recuadro mas alla de la pantalla
        self.update()

    def keyPressEvent(self, e):
        k = e.key()
        if k == QtCore.Qt.Key_Space:
            if not e.isAutoRepeat(): self.pan.reproducir()
            return
        for tecla, fn in ((QtGui.QKeySequence.Copy, self.copiar), (QtGui.QKeySequence.Cut, self.cortar), (QtGui.QKeySequence.Paste, self.pegar),
                          (QtGui.QKeySequence.SelectAll, lambda: self.elegir(self.todas()))):
            if e.matches(tecla): fn(); return
        if k in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace): self.borrar_sel(); return
        if k == QtCore.Qt.Key_Escape: self.marco = None; self.pan.bsel.setChecked(False); self.elegir(()); return
        if k == QtCore.Qt.Key_S and not e.modifiers(): self.pan.bsel.toggle(); return
        if k in (QtCore.Qt.Key_A, QtCore.Qt.Key_G) and not e.modifiers() and self.pan.instr() == 'Drums':
            cuales = self.sel or ({self.nota_en(self.mapFromGlobal(QtGui.QCursor.pos()))} - {None})
            if cuales: self.p.guardar_paso(); self.dinamica(cuales, 'acento' if k == QtCore.Qt.Key_A else 'fantasma')
            return
        g = self.grilla(); paso = RES / float(self.pan.div()); tk = round(g.tick(self.seg) / paso) * paso
        if k in (QtCore.Qt.Key_Up, QtCore.Qt.Key_Down, QtCore.Qt.Key_Left, QtCore.Qt.Key_Right):
            self.seg = max(0.0, g.seg(max(0, tk + (paso if k in (QtCore.Qt.Key_Up, QtCore.Qt.Key_Right) else -paso)))); self.pan.mover_a(self.seg); self.update(); return
        teclas = {QtCore.Qt.Key_1: 0, QtCore.Qt.Key_2: 1, QtCore.Qt.Key_3: 2, QtCore.Qt.Key_4: 3, QtCore.Qt.Key_5: 4, QtCore.Qt.Key_6: 5}
        if k in teclas and not self.pan.es_voz():
            i = teclas[k]
            if i >= self.carriles(): return
            tk = int(round(tk)); f = self.traste(i); tr = self.p.notas.setdefault(self.pan.clave(), {}); self.p.guardar_paso()
            if f not in tr.get(tk, {}):                                 # una nota fuera de la grilla casi en la linea roja: es esa
                cerca = [t for t in tr if f in tr[t] and self.ajustar(t) != t and abs(t - tk) < min(paso / 2.0, RES / 8)]
                if cerca: tk = min(cerca, key=lambda t: abs(t - tk))
            if tk in tr and f in tr[tk]: self.sacar([(tk, f)])
            else: tr.setdefault(tk, {})[f] = 0
            self.update(); self.cambio.emit(); return
        super().keyPressEvent(e)


# ---------------------------------------------------------------- panel
class Charter(QtWidgets.QWidget):
    """Pestaña 'Custom Song Chart'."""
    def __init__(self, estudio, proyecto):
        super().__init__(); self.est = estudio; self.p = proyecto; self.player = None; self._reloj = None; self.porta = None            # porta: notas copiadas
        v = QtWidgets.QVBoxLayout(self)
        # fila 1: audio y sincronizacion
        f1 = QtWidgets.QHBoxLayout(); v.addLayout(f1)
        b = QtWidgets.QPushButton('🎵  Elegir audio(s)…'); b.setObjectName('export'); b.clicked.connect(self.elegir_audios); f1.addWidget(b)
        b = QtWidgets.QPushButton('📂  Abrir chart…'); b.clicked.connect(self.abrir_chart); f1.addWidget(b)
        self.laudio = QtWidgets.QLabel('Sin audio'); self.laudio.setStyleSheet('color:#8d93a5'); f1.addWidget(self.laudio, 1)
        b = QtWidgets.QPushButton('🔄  Sincronizar de nuevo'); b.clicked.connect(self.sincronizar); f1.addWidget(b)
        # fila 2: correccion del tempo
        f2 = QtWidgets.QHBoxLayout(); v.addLayout(f2)
        f2.addWidget(QtWidgets.QLabel('Tempo:')); self.lbpm = QtWidgets.QLabel('-'); self.lbpm.setMinimumWidth(170); f2.addWidget(self.lbpm)
        self.sbpm = QtWidgets.QDoubleSpinBox(); self.sbpm.setRange(30, 400); self.sbpm.setDecimals(3); self.sbpm.setValue(120); f2.addWidget(self.sbpm)
        self.sbpm.setToolTip('BPM del tempo fijo: escribí el que quieras y apretá Enter (con «Tempo fijo» tildado).'); self.sbpm.editingFinished.connect(self.bpm_escrito)
        self.cfijo = QtWidgets.QCheckBox('Tempo fijo'); self.cfijo.setChecked(True)
        self.cfijo.setToolTip('Un solo BPM para toda la canción: el que mejor calza en todo el tema, con la grilla ubicada donde mejor cae. Destildado, la grilla sigue a la banda pulso a pulso (tempo variable).')
        self.cfijo.toggled.connect(self.cambiar_fijo); f2.addWidget(self.cfijo)
        b = QtWidgets.QPushButton('Usar BPM fijo'); b.setToolTip('Un solo tempo para toda la canción con el BPM de la casilla, ubicado donde mejor calza con el audio.'); b.clicked.connect(self.bpm_fijo); f2.addWidget(b)
        for txt, fn, tip in (('x2', lambda: self.escalar(2.0), 'Dos pulsos por cada uno: el detector tomó la mitad del tempo'),
                             ('÷2', lambda: self.escalar(0.5), 'Un pulso cada dos: el detector tomó el doble del tempo'),
                             ('Medio tiempo', self.medio, 'Corre la grilla medio pulso: el detector enganchó el contratiempo'),
                             ('◀ 10 ms', lambda: self.correr(-0.010), 'Adelanta toda la grilla 10 ms'), ('10 ms ▶', lambda: self.correr(0.010), 'Atrasa toda la grilla 10 ms'),
                             ('El 1 ◀', lambda: self.fase(-1), 'El 1 del compás un pulso antes'), ('El 1 ▶', lambda: self.fase(1), 'El 1 del compás un pulso después')):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); f2.addWidget(b)
        f2.addWidget(QtWidgets.QLabel('Compás:')); self.cts = QtWidgets.QComboBox()
        for n in (4, 3, 2, 5, 6, 7): self.cts.addItem('%d/4' % n, n)
        self.cts.currentIndexChanged.connect(self.cambiar_compas); f2.addWidget(self.cts)
        self.cmet = QtWidgets.QCheckBox('Metrónomo'); self.cmet.setToolTip('Se escucha un click en cada pulso de la grilla: si coincide con la batería, el tempo está bien.'); self.cmet.toggled.connect(self.rehacer_mezcla); f2.addWidget(self.cmet)
        self.ldesvio = QtWidgets.QLabel(''); self.ldesvio.setStyleSheet('color:#8d93a5'); f2.addWidget(self.ldesvio); self.desvio = None
        f2.addStretch(1)
        # fila 3: que se cartea
        f3 = QtWidgets.QHBoxLayout(); v.addLayout(f3)
        f3.addWidget(QtWidgets.QLabel('Instrumento:')); self.cins = QtWidgets.QComboBox()
        for nom, k in INSTR + [VOZ]: self.cins.addItem(nom, k)
        f3.addWidget(self.cins); f3.addWidget(QtWidgets.QLabel('Dificultad:')); self.cdif = QtWidgets.QComboBox()
        for nom, k in DIFS: self.cdif.addItem(nom, k)
        f3.addWidget(self.cdif); f3.addWidget(QtWidgets.QLabel('Grilla:')); self.cgr = QtWidgets.QComboBox()
        for nom, k in GRILLAS: self.cgr.addItem(nom, k)
        self.cgr.setCurrentIndex(3); f3.addWidget(self.cgr)
        for w in (self.cins, self.cdif, self.cgr): w.currentIndexChanged.connect(self.refrescar)
        b = QtWidgets.QPushButton('▶ / ⏸  Reproducir'); b.clicked.connect(self.reproducir); f3.addWidget(b)
        f3.addWidget(QtWidgets.QLabel('Velocidad'))
        self.cvel = QtWidgets.QComboBox(); self.cvel.setToolTip('Escuchar más lento o más rápido sin cambiar el tono: los dos highways siguen la música.')
        for x_ in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0): self.cvel.addItem('%d %%' % round(x_ * 100), x_)
        self.cvel.setCurrentIndex(self.cvel.findData(1.0)); self.cvel.currentIndexChanged.connect(self.rehacer_mezcla); f3.addWidget(self.cvel); self._vel = 1.0
        f3.addWidget(QtWidgets.QLabel('Mástil:')); self.cmast = QtWidgets.QComboBox(); self.cmast.setToolTip('Mástiles de Warriors of Rock, leídos del juego instalado'); f3.addWidget(self.cmast)
        self.cmast.currentIndexChanged.connect(self._elegir_mastil); self._tex = None; self._tinte = {}
        self.cjuego = QtWidgets.QCheckBox('Highway del juego abajo'); self.cjuego.setChecked(True); self.cjuego.setToolTip('Abajo se ve el highway de Warriors of Rock como en el juego, a la par de la línea roja; arriba se cartea.'); self.cjuego.toggled.connect(lambda *_: self.carril.update()); f3.addWidget(self.cjuego)
        b = QtWidgets.QPushButton('Sección aquí…'); b.setToolTip('Marca una sección (Intro, Verso, Estribillo…) en la línea de reproducción'); b.clicked.connect(self.seccion); f3.addWidget(b)
        b = QtWidgets.QPushButton('Star power…'); b.setToolTip('Frase de star power desde la línea de reproducción, la cantidad de compases que elijas'); b.clicked.connect(self.estrella); f3.addWidget(b)
        b = QtWidgets.QPushButton('Copiar a otra dificultad…'); b.clicked.connect(self.copiar_dif); f3.addWidget(b)
        b = QtWidgets.QPushButton('Deshacer'); b.setShortcut('Ctrl+Z'); b.clicked.connect(lambda: self.p.volver(self.p.deshacer, self.p.rehacer) and self.refrescar()); f3.addWidget(b)
        b = QtWidgets.QPushButton('Rehacer'); b.setShortcut('Ctrl+Y'); b.clicked.connect(lambda: self.p.volver(self.p.rehacer, self.p.deshacer) and self.refrescar()); f3.addWidget(b)
        f3.addStretch(1); self.lcuenta = QtWidgets.QLabel(''); self.lcuenta.setStyleSheet('color:#8d93a5'); f3.addWidget(self.lcuenta)
        # fila de edicion: seleccionar, copiar y pegar
        f5 = QtWidgets.QHBoxLayout(); v.addLayout(f5)
        self.bsel = QtWidgets.QPushButton('Seleccionar notas'); self.bsel.setCheckable(True); self.bsel.setToolTip('Prendido, arrastrar en el highway de arriba elige notas en vez de ponerlas (tecla S). Sin prenderlo: Ctrl+arrastrar o arrastrar con el botón derecho.')
        self.bsel.setStyleSheet('QPushButton:checked{background:#5a4a12;border:1px solid #ffe14d}'); f5.addWidget(self.bsel); self.bedit = []
        for txt, fn, tip in (('Copiar notas', lambda: self.carril.copiar(), 'Ctrl+C'), ('Cortar notas', lambda: self.carril.cortar(), 'Ctrl+X'),
                             ('Pegar en la línea roja', lambda: self.carril.pegar(), 'Ctrl+V · reemplaza lo que haya en ese tramo'), ('Borrar selección', lambda: self.carril.borrar_sel(), 'Supr')):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); f5.addWidget(b); self.bedit.append(b)
        self.lsel = QtWidgets.QLabel(''); self.lsel.setStyleSheet('color:#ffe14d'); f5.addWidget(self.lsel); f5.addStretch(1)
        # fila 4 (solo con Voz): tono, deteccion desde la pista de voz y letra
        self.fvoz = QtWidgets.QWidget(); f4 = QtWidgets.QHBoxLayout(self.fvoz); f4.setContentsMargins(0, 0, 0, 0); v.addWidget(self.fvoz)
        f4.addWidget(QtWidgets.QLabel('Nota más grave del carril:')); self.cbase = QtWidgets.QComboBox()
        for n in range(36, 61): self.cbase.addItem(nombre_nota(n), n)
        self.cbase.setCurrentIndex(self.cbase.findData(48)); self.cbase.currentIndexChanged.connect(lambda *_: self.carril.update()); f4.addWidget(self.cbase)
        b = QtWidgets.QPushButton('🎤  Detectar notas de la voz'); b.setObjectName('export'); b.setToolTip('Saca las notas (tono y largo) de la pista de voz separada y las acomoda a la grilla. Después se corrigen a mano.'); b.clicked.connect(self.detectar_voz); f4.addWidget(b)
        b = QtWidgets.QPushButton('Letra…'); b.setToolTip('Pegá la letra: cada sílaba va a una nota, en orden, desde la línea roja. Separá las sílabas con - (mi nu-me-ro).'); b.clicked.connect(self.letra); f4.addWidget(b)
        b = QtWidgets.QPushButton('Borrar notas de voz'); b.clicked.connect(self.borrar_voz); f4.addWidget(b)
        ay4 = QtWidgets.QLabel('Clic: poner / sacar / cambiar tono · arrastrar a la derecha: alargar · clic derecho: sílaba'); ay4.setStyleSheet('color:#8d93a5'); f4.addWidget(ay4)
        f4.addStretch(1); self.fvoz.setVisible(False)
        # centro: carril + datos de la cancion
        c = QtWidgets.QHBoxLayout(); v.addLayout(c, 1)
        self.carril = Carril(self); self.carril.cambio.connect(self.refrescar); c.addWidget(self.carril, 1)
        der = QtWidgets.QVBoxLayout(); c.addLayout(der)
        g = QtWidgets.QGroupBox('Datos de la canción'); fl = QtWidgets.QFormLayout(g); self.campos = {}
        for k, nom in (('name', 'Nombre'), ('artist', 'Artista'), ('album', 'Álbum'), ('year', 'Año'), ('genre', 'Género'), ('charter', 'Charter')):
            e = QtWidgets.QLineEdit(self.p.meta.get(k, '')); e.textChanged.connect(lambda t, k=k: self.p.meta.__setitem__(k, t)); fl.addRow(QtWidgets.QLabel(nom), e); self.campos[k] = e
        der.addWidget(g)
        ay = QtWidgets.QLabel('<b>Cómo se cartea</b><br>Clic: poner / sacar nota<br>Arrastrar a la derecha: nota larga<br>Shift+clic (batería): platillo<br>Alt+clic (batería): acento → fantasma → normal<br>A / G: acento / fantasma en las elegidas<br>Arrastrar una de batería: redoble<br>'
                              'Teclas 1-5: nota en la línea roja (6 = abierta / bombo)<br>Espacio: reproducir · ←→: un paso de grilla<br>Rueda: moverse · Ctrl+rueda: zoom<br><br>'
                              '<b>Tempo</b><br>Al elegir el audio se sincroniza solo. Prendé el metrónomo y escuchá: si el click no cae con la batería, '
                              'usá x2 / ÷2 / Medio tiempo o corré la grilla de a 10 ms.')
        ay2 = QtWidgets.QLabel('<b>Copiar y pegar</b><br>Ctrl+arrastrar (o botón derecho): elegir notas<br>Ctrl+clic: sumar / sacar una<br>Ctrl+C / Ctrl+X / Ctrl+V: copiar, cortar, pegar en la línea roja<br>Supr: borrar · Esc: soltar · Ctrl+A: todas')
        ay2.setWordWrap(True); ay2.setStyleSheet('color:#8d93a5'); ay2.setMaximumWidth(300)
        ay.setWordWrap(True); ay.setStyleSheet('color:#8d93a5'); ay.setMaximumWidth(300); der.addWidget(ay); der.addWidget(ay2); der.addStretch(1)
        b = QtWidgets.QPushButton('💾  Guardar canción (Clone Hero)…'); b.setObjectName('export'); b.clicked.connect(self.guardar); der.addWidget(b)
        b = QtWidgets.QPushButton('🎬  Abrir en el Studio'); b.setToolTip('Guarda y abre la canción en el editor de performance (cámaras, banda, luces) para exportarla al juego.'); b.clicked.connect(self.abrir_en_studio); der.addWidget(b)
        # el teclado es del highway: botones, casillas y listas no se quedan con el foco (la barra espaciadora los volvia a apretar)
        for w in self.findChildren(QtWidgets.QAbstractButton) + self.findChildren(QtWidgets.QComboBox): w.setFocusPolicy(QtCore.Qt.NoFocus)
        self.sbpm.setFocusPolicy(QtCore.Qt.ClickFocus); self.sbpm.installEventFilter(self); self.sbpm.lineEdit().installEventFilter(self)
        self.sbpm.lineEdit().returnPressed.connect(self.carril.setFocus)
        for e in self.campos.values(): e.returnPressed.connect(self.carril.setFocus)
        at = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Space), self); at.setAutoRepeat(False); at.activated.connect(self.reproducir)   # en toda la ventana, salvo al escribir texto
        self.timer = QtCore.QTimer(self); self.timer.setTimerType(QtCore.Qt.PreciseTimer); self.timer.setInterval(16); self.timer.timeout.connect(self._tic)
        self.refrescar()
        if self.p.analisis is None and self.p.audios: QtCore.QTimer.singleShot(0, self.sincronizar)

    def eventFilter(self, o, e):
        if e.type() == QtCore.QEvent.ShortcutOverride and e.key() == QtCore.Qt.Key_Space: e.ignore(); return True      # en el BPM el espacio no se escribe: reproduce
        return super().eventFilter(o, e)

    def showEvent(self, e): super().showEvent(e); self.carril.setFocus()

    def hideEvent(self, e):                                            # al cambiar de pestaña o abrir el editor, deja de sonar
        if self.player is not None and self._reloj is not None: self.player.pause(); self._reloj = None; self.timer.stop()
        super().hideEvent(e)

    # ---- texturas de WoR para la vista de juego
    def texturas_wor(self):
        if self._tex is None:
            import core, highway_wor
            d = highway_wor.cargar(self.est.aj.get('root') or juego.raiz())
            if d is None: self._tex = False; self.cmast.setEnabled(False); return None
            S = d['sprites']; self._tex = {n: _qimage(S[k]) for n, k in (('gema', highway_wor.GEMA), ('boton', highway_wor.BOTON), ('brillo', highway_wor.BRILLO),
                                                                      ('barra', highway_wor.BARRA), ('cola', highway_wor.COLA),
                                                                      ('riel', highway_wor.RIEL), ('cuerda', highway_wor.CUERDA), ('traste', highway_wor.TRASTE)) if k in S}
            if all(k in S for k in highway_wor.GEMA_JUEGO.values()):
                self._tex['gema_juego'] = {n: _qimage(S[k]) for n, k in highway_wor.GEMA_JUEGO.items()}; self._gema_cuerpo = S[highway_wor.GEMA_JUEGO['cuerpo']]
            for g_, piezas in highway_wor.BOTONES.items():                # botones del juego por capas
                if all(k in S for k in piezas.values()): self._tex['boton_' + g_] = {n: _qimage(S[k]) for n, k in piezas.items()}
            self._mastiles = [(k, _qimage(im)) for k, im in d['mastiles']]
            self.cmast.blockSignals(True); self.cmast.clear(); self.cmast.addItem('Liso (sin textura)', 0)
            for n, (k, _) in enumerate(self._mastiles): self.cmast.addItem('Warriors of Rock' if k == highway_wor.MASTIL_WOR else 'GH3 / World Tour %d' % n, k)
            elegido = self.est.aj.get('mastil_chart', highway_wor.MASTIL_DEF); i = self.cmast.findData(elegido); self.cmast.setCurrentIndex(i if i >= 0 else 0); self.cmast.blockSignals(False)
            self._tex['mastil'] = dict(self._mastiles).get(self.cmast.currentData())
        return self._tex or None

    def mastil_acostado(self):
        """El mastil elegido girado para el highway de cartear (el tiempo corre a la derecha)."""
        T = self._tex or {}; im = T.get('mastil')
        if im is None: return None
        if getattr(self, '_acost', (None, None))[0] is not im: self._acost = (im, im.transformed(QtGui.QTransform().rotate(-90)))
        return self._acost[1]

    def _elegir_mastil(self, *_):
        if not self._tex: return
        k = self.cmast.currentData(); self.est.aj['mastil_chart'] = k; self._tex['mastil'] = dict(self._mastiles).get(k); self.carril.update()

    def tenido(self, nombre, color):
        """Sprite de WoR teñido del color del traste (el juego los guarda en gris cromado y los colorea igual)."""
        T = self._tex or {}
        if nombre not in T: return None
        k = (nombre, color.rgba())
        if k not in self._tinte:
            base = T[nombre]; im = base.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied); q = QtGui.QPainter(im)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Overlay); q.fillRect(im.rect(), color)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Multiply); c2 = QtGui.QColor(color); c2.setAlpha(110); q.fillRect(im.rect(), c2)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn); q.drawImage(0, 0, base); q.end(); self._tinte[k] = im
        return self._tinte[k]

    def cuerpo_gema(self, color):
        """Cono de la gema con el color del traste conservando los reflejos del juego: lo oscuro toma el color y lo mas claro de
        la textura cromada queda blanco (el brillo que se ve en las gemas de WoR)."""
        k = ('cuerpo_gema', color.rgba())
        if k not in self._tinte:
            a = self._gema_cuerpo.astype(np.float32) / 255.0; L = a[..., :3].mean(-1, keepdims=True)
            rgb = np.array([color.redF(), color.greenF(), color.blueF()], np.float32)
            brillo = np.clip((L - 0.55) / 0.4, 0, 1) ** 1.6
            out = np.clip(rgb * np.clip(L * 1.5, 0, 1) * (1 - brillo) + brillo, 0, 1)
            self._tinte[k] = _qimage(np.concatenate([out, a[..., 3:]], -1).__mul__(255).astype(np.uint8))
        return self._tinte[k]

    def tenido_img(self, nombre, base, color):
        """Pieza gris del juego con el color del traste (como la pasada de color de su material)."""
        k = (nombre, color.rgba())
        if k not in self._tinte:
            im = base.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied); q = QtGui.QPainter(im)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Multiply); q.fillRect(im.rect(), color)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Screen); c2 = QtGui.QColor(color); c2.setAlpha(110); q.fillRect(im.rect(), c2)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn); q.drawImage(0, 0, base); q.end(); self._tinte[k] = im
        return self._tinte[k]

    def tenido_capa(self, grupo, capa, color):
        """Capa de un boton del juego (el aro) con el color del traste: el material le pone el color del traste a esa pasada."""
        k = ('boton', grupo, capa, color.rgba())
        if k not in self._tinte:
            base = self._tex['boton_' + grupo][capa]; im = base.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied); q = QtGui.QPainter(im)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Multiply); q.fillRect(im.rect(), color)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_Screen); c2 = QtGui.QColor(color); c2.setAlpha(150); q.fillRect(im.rect(), c2)
            q.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn); q.drawImage(0, 0, base); q.end(); self._tinte[k] = im
        return self._tinte[k]

    # ---- estado
    def instr(self): return self.cins.currentData()
    def es_voz(self): return self.cins.currentData() == VOZ[1]
    def voz_base(self): return self.cbase.currentData() or 48
    def clave(self): return (self.cins.currentData(), self.cdif.currentData())
    def div(self): return self.cgr.currentData()

    def refrescar(self, *_):
        t = self.p.tempos
        if len(t) == 1 or len({b for _, b in t[1:]}) == 1: self.lbpm.setText('%.3f BPM (fijo)' % t[-1][1])          # el tramo de entrada no cuenta
        elif t: bs = [b for _, b in t[1:]] or [t[0][1]]; self.lbpm.setText('%.1f BPM (variable, %d cambios)' % (float(np.median(bs)), len(t)))
        voz = self.es_voz(); self.fvoz.setVisible(voz); self.cdif.setEnabled(not voz)
        if voz: self.lcuenta.setText('%d notas de voz, %d con sílaba, %d frases' % (len(self.p.voz), sum(1 for x in self.p.voz.values() if x[2]), len(frases_voz(self.p.voz))))
        else:
            n = sum(len(x) for x in self.p.notas.get(self.clave(), {}).values())
            self.lcuenta.setText('%d notas en %s %s' % (n, self.cdif.currentText(), self.cins.currentText()))
        num = dict(self.p.firmas).get(max([tk for tk, _ in self.p.firmas if tk <= RES * 8] or [0]), 4)
        i = self.cts.findData(num)
        if i >= 0 and i != self.cts.currentIndex(): self.cts.blockSignals(True); self.cts.setCurrentIndex(i); self.cts.blockSignals(False)
        c = self.carril
        if getattr(self, '_clave_sel', None) != self.clave(): self._clave_sel = self.clave(); c.sel = set(); c.marco = None
        elif c.sel: c.sel &= c.todas()
        self.lsel.setText('%d notas seleccionadas' % len(c.sel) if c.sel else '')
        for b, si in zip(self.bedit, (c.sel, c.sel, self.porta, c.sel)): b.setEnabled(bool(si))
        self.carril.update()

    # ---- audio
    def elegir_audios(self):
        fs, _ = QtWidgets.QFileDialog.getOpenFileNames(self, 'Audio de la canción (uno, o varios: pistas separadas de la misma canción)', self.est.aj.get('ultima_dir', ''),
                                                       'Audio (*.ogg *.opus *.mp3 *.wav *.flac *.m4a);;Todos los archivos (*)')
        if not fs: return
        self.est.aj['ultima_dir'] = str(pathlib.Path(fs[0]).parent)
        papeles = []
        for f in fs:
            rol = rol_de_nombre(f)
            if rol is None and len(fs) > 1:
                rol, ok = QtWidgets.QInputDialog.getItem(self, 'Audio', '¿Qué es «%s»?' % pathlib.Path(f).name, [x for x, _ in ROLES], 0, False)
                if not ok: return
                rol = dict(ROLES)[rol]
            papeles.append([f, rol or 'song'])
        self.usar_audios(papeles, pathlib.Path(fs[0]).parent.name if len(fs) > 1 else pathlib.Path(fs[0]).stem)

    def usar_audios(self, papeles, titulo):
        self.p.audios = papeles; self.p.analisis = None; self.p.pcm = None
        if not self.p.meta.get('name'):
            st = titulo
            if ' - ' in st: a, n = st.split(' - ', 1); self.campos['artist'].setText(a.strip()); self.campos['name'].setText(n.strip())
            else: self.campos['name'].setText(st)
        self.sincronizar()

    def cargar_carpeta(self, carpeta, preguntar=True):
        """Proyecto desde una carpeta con los audios de la cancion (pistas separadas: guitarra, bajo, bateria, voz, voz de lipsync...).
        El papel de cada audio sale del nombre; lo que no se reconoce se pregunta (o va a la mezcla)."""
        c = pathlib.Path(carpeta)
        fs = [f for f in sorted(c.iterdir()) if f.is_file() and f.suffix.lower() in AUDIO_EXT and f.stem.lower() != 'preview']
        if not fs: QtWidgets.QMessageBox.warning(self, 'Crear chart', 'En esa carpeta no hay audios (.wav, .ogg, .mp3, .flac, .opus).'); return False
        papeles = []
        for f in fs:
            rol = rol_de_nombre(f)
            if rol is None and preguntar and len(fs) > 1:
                r, ok = QtWidgets.QInputDialog.getItem(self, 'Audio', '¿Qué es «%s»?' % f.name, [x for x, _ in ROLES], 0, False)
                if not ok: return False
                rol = dict(ROLES)[r]
            papeles.append([str(f), rol or 'song'])
        self.est.aj['ultima_dir'] = str(c.parent)
        self.p.entrada = 0.0
        if preguntar:
            # las guias de charteo piden unos segundos de silencio antes de la primera nota (2-3 s; el juego necesita tiempo para que baje el highway)
            seg, ok = QtWidgets.QInputDialog.getDouble(self, 'Silencio al principio',
                                                       '¿Agregar silencio delante de los audios para que el highway llegue antes de la primera nota?\n'
                                                       'Se recomiendan 3 segundos.\n'
                                                       '0 = no agregar nada.', ENTRADA_REC, 0.0, 30.0, 1)
            self.p.entrada = float(seg) if ok else 0.0
        if self.p.entrada > 0:
            import espera
            try: papeles = espera.correr(self, 'Agregando el silencio a los audios…', lambda: rellenar_audios(papeles, self.p.entrada))
            except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Crear chart', 'No se pudo agregar el silencio:\n\n%s' % ex); return False
        self.usar_audios(papeles, c.name); return True

    def sincronizar(self):
        if not self.p.audios: QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Primero elegí el audio.'); return
        import espera
        archivos = self.p.sonoros() or [a for a, _ in self.p.audios]
        try:
            r = espera.correr(self, 'Sincronizando el tempo con el audio…', lambda: analizar_con_entrada(self.p, archivos))
            if self.p.pcm is None: self.p.pcm = espera.correr(self, 'Preparando el audio para escuchar…', lambda: decodificar_estereo(archivos))
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Custom Song Chart', 'No se pudo analizar el audio:\n\n%s' % ex); return
        r['pulsos_seguidos'] = list(r['pulsos']); r['fase_seguida'] = r['fase']
        self.p.analisis = r; self.p.guardar_paso()
        self.laudio.setText(' + '.join('%s (%s)' % (pathlib.Path(a).name, rol) for a, rol in self.p.audios) + '   ·   %d:%02d' % divmod(int(r['duracion']), 60))
        self.sbpm.blockSignals(True); self.sbpm.setValue(round(r.get('bpm_fijo', r['bpm']), 3)); self.sbpm.blockSignals(False)
        if self.cfijo.isChecked(): self.aplicar_fijo(avisar=False)
        else: self.aplicar_pulsos(r['pulsos'], r['fase'])

    def aplicar_pulsos(self, pulsos, fase=0):
        num = self.cts.currentData() or 4
        if self.cfijo.isChecked() and len(pulsos) >= 2:
            # tempo fijo como se hace en los editores de charts: UN solo BPM desde el tick 0 y el chart arranca en un 1 de compas;
            # lo que haya antes del primer compas entero es silencio que se agrega delante del audio al guardar (inicio <= 0)
            bpm = round(self.sbpm.value(), 3) or round(60.0 / float(np.median(np.diff(pulsos))), 3); per = 60.0 / bpm; compas = per * num
            fase = fase if 0 <= fase < len(pulsos) else 0; uno = float(pulsos[fase])
            ini = uno - compas * np.ceil(uno / compas - 1e-6)
            self.p.tempos = [(0, bpm)]; self.p.firmas = [(0, num)]; self.p.inicio = float(ini)
            self._pulsos = list(ini + per * np.arange(int((pulsos[-1] - ini) / per) + 2))
        else:
            self.p.tempos, self.p.firmas, self._pulsos = BS.mapa_tempo(pulsos, fase, RES, num); self.p.inicio = 0.0
        self.p.analisis['pulsos'] = list(pulsos); self.p.analisis['fase'] = fase
        self.refrescar(); self.rehacer_mezcla()

    def _pulsos_actuales(self):
        a = self.p.analisis
        if a is None: QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Primero elegí el audio.'); return None
        return list(a['pulsos']), a.get('fase', 0)

    def aplicar_fijo(self, avisar=True):
        """Grilla de tempo fijo con el BPM de la casilla, ubicada donde mejor calza en toda la cancion (no desde el primer pulso)."""
        a = self.p.analisis
        if a is None: return
        bpm = round(self.sbpm.value(), 3); fin = a['duracion']
        if a.get('env') is not None:
            L = a.get('desplazo', 0.0)                                   # silencio agregado: el analisis es de los audios originales
            pul, fase, desvio = BS.grilla_fija(a['env'], a['graves'], bpm, fin - L); fase = fase % (self.cts.currentData() or 4); pul = [v + L for v in pul]
        else:                                                           # chart abierto sin analisis del audio: desde el primer pulso
            t = list(a['pulsos']); per = 60.0 / bpm; pul = list(t[0] + per * np.arange(int((fin - t[0]) / per) + 2)); fase = a.get('fase', 0); desvio = None
        self.aplicar_pulsos(pul, fase); self.desvio = desvio
        self.ldesvio.setText('' if desvio is None else ('la canción se corre hasta %d ms de esta grilla' % desvio) if desvio >= 25 else 'calza en toda la canción')
        self.ldesvio.setStyleSheet('color:%s' % ('#ffb347' if desvio is not None and desvio >= 40 else '#8d93a5'))
        if avisar and desvio is not None and desvio >= 40:
            QtWidgets.QMessageBox.information(self, 'Crear chart', ('Tempo fijo de %.3f BPM. La canción no fue grabada con click: en algún tramo se corre hasta %d ms de la grilla.' + chr(10) + 'Si las notas no caen con el audio, destildá «Tempo fijo» para que la grilla siga a la banda.') % (bpm, desvio))

    def bpm_fijo(self):
        if self.p.analisis is None: QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Primero elegí el audio.'); return
        self.p.guardar_paso()
        if not self.cfijo.isChecked(): self.cfijo.blockSignals(True); self.cfijo.setChecked(True); self.cfijo.blockSignals(False)
        self.aplicar_fijo()

    def bpm_escrito(self):
        if self.cfijo.isChecked() and self.p.analisis is not None and abs(round(self.sbpm.value(), 3) - self._bpm_fijo_actual()) > 1e-4:
            self.p.guardar_paso(); self.aplicar_fijo()

    def _bpm_fijo_actual(self):
        t = self.p.tempos; return t[-1][1] if t else 0.0

    def cambiar_fijo(self, fijo):
        a = self.p.analisis
        if a is None: return
        self.p.guardar_paso()
        if fijo: self.aplicar_fijo()
        else:
            self.ldesvio.setText('tempo variable: la grilla sigue a la banda'); self.ldesvio.setStyleSheet('color:#8d93a5')
            self.aplicar_pulsos(a.get('pulsos_seguidos', a['pulsos']), a.get('fase_seguida', a.get('fase', 0)))

    def escalar(self, k):
        x = self._pulsos_actuales()
        if not x: return
        t, f = x; self.p.guardar_paso()
        if k == 2.0: t = sorted(t + [(a + b) / 2 for a, b in zip(t, t[1:])]); f = f * 2
        else: t = t[::2]; f = f // 2
        if self.cfijo.isChecked(): self.sbpm.blockSignals(True); self.sbpm.setValue(round(self.sbpm.value() * k, 3)); self.sbpm.blockSignals(False)
        self.aplicar_pulsos(t, f)

    def medio(self):
        x = self._pulsos_actuales()
        if not x: return
        t, f = x; self.p.guardar_paso(); self.aplicar_pulsos([(a + b) / 2 for a, b in zip(t, t[1:])], f)

    def correr(self, s):
        x = self._pulsos_actuales()
        if not x: return
        t, f = x; self.p.guardar_paso(); self.aplicar_pulsos([max(0.0, v + s) for v in t], f)

    def fase(self, d):
        x = self._pulsos_actuales()
        if not x: return
        t, f = x; num = self.cts.currentData() or 4; self.p.guardar_paso(); self.aplicar_pulsos(t, (f + d) % num)

    def cambiar_compas(self, *_):
        if self.p.analisis is None:
            self.p.firmas = [(0, self.cts.currentData())]; self.carril.update(); return
        t, f = self._pulsos_actuales(); self.p.guardar_paso(); self.aplicar_pulsos(t, f % (self.cts.currentData() or 4))

    # ---- escuchar
    def rehacer_mezcla(self, *_):
        if self.p.pcm is None: return
        seg = self.carril.seg
        sonando = self._reloj is not None
        if sonando: self.player.pause()
        pcm = self.p.pcm
        if self.cmet.isChecked():
            g = self.p.grilla(); fin = len(pcm) / 44100.0; golpes = []; fuertes = []; tk = 0
            firmas = sorted(self.p.firmas)
            while True:
                s = g.seg(tk)
                if s > fin: break
                if s < 0: tk += RES; continue                        # el compas de entrada en silencio (tempo fijo)
                ini, num = max([(a, b) for a, b in firmas if a <= tk] or [(0, 4)])
                golpes.append(s); fuertes.append((tk - ini) % (RES * num) == 0); tk += RES
            pcm = con_metronomo(pcm, golpes, fuertes)
        d = pathlib.Path(tempfile.gettempdir()) / 'ghwor_studio_chart'; d.mkdir(exist_ok=True)
        ruta = d / ('mezcla_%d.wav' % int(time.time() * 1000))
        for viejo in d.glob('mezcla_*.wav'):
            try: viejo.unlink()
            except Exception: pass
        escribir_wav(pcm, ruta); self.p.mezcla = ruta
        vel = self.cvel.currentData() or 1.0
        if abs(vel - 1.0) > 1e-3:                                       # mas lento o mas rapido sin cambiar el tono (atempo va de 0.5 a 2: 0.25 = dos pasadas)
            lenta = d / ('mezcla_%d_v.wav' % int(time.time() * 1000)); filtro = 'atempo=0.5,atempo=0.5' if vel < 0.5 else 'atempo=%g' % vel
            r = subprocess.run([BS.FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(ruta), '-af', filtro, str(lenta)], capture_output=True)
            if r.returncode == 0: ruta = lenta
            else: vel = 1.0
        self._vel = vel
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        if self.player is None:
            self.player = QMediaPlayer(self); self.salida = QAudioOutput(self); self.player.setAudioOutput(self.salida); self.salida.setVolume(0.9)
        self.player.setSource(QtCore.QUrl.fromLocalFile(str(ruta))); self.player.setPosition(int(seg * 1000 / self._vel))
        if sonando: self.player.play(); self._reloj = (seg, time.perf_counter())

    def reproducir(self):
        if self.player is None:
            if self.p.pcm is None: return
            self.rehacer_mezcla()
        if self._reloj is not None:
            self.player.pause(); self._reloj = None; self.timer.stop(); self.carril.update(); return
        self.player.setPosition(int(self.carril.seg * 1000 / self._vel)); self.player.play()
        self._reloj = (self.carril.seg, time.perf_counter()); self._pos_audio = None; self.timer.start()

    def _tic(self):
        if self._reloj is None: return
        s0, t0 = self._reloj; s = s0 + (time.perf_counter() - t0) * self._vel     # segundos de la cancion: a otra velocidad corren mas lento o mas rapido
        pos = self.player.position()
        if pos != self._pos_audio:                                  # el reproductor avisa su posicion a saltos (cada ~50-100 ms): solo se mira cuando cambia
            self._pos_audio = pos; d = pos / 1000.0 * self._vel - s
            if abs(d) > 0.3: s0, t0 = pos / 1000.0 * self._vel, time.perf_counter(); s = s0      # salto de verdad (buscar, trabarse): ir ahi
            else: s0 += d * 0.1; s += d * 0.1                       # si no, se acerca de a poco: el highway no salta ni vuelve
            self._reloj = (s0, t0)
        self.carril.seg = s; self.carril.update()

    def mover_a(self, s):
        if self._reloj is not None: self.player.setPosition(int(s * 1000 / self._vel)); self._reloj = (s, time.perf_counter())

    # ---- edicion
    def seccion(self):
        nom, ok = QtWidgets.QInputDialog.getText(self, 'Sección', 'Nombre de la sección (Intro, Verso 1, Estribillo…):')
        if not ok or not nom.strip(): return
        g = self.p.grilla(); tk = self.carril.ajustar(g.tick(self.carril.seg)); self.p.guardar_paso()
        self.p.secciones = [s for s in self.p.secciones if s[0] != tk] + [[tk, nom.strip()]]; self.carril.update()

    def estrella(self):
        n, ok = QtWidgets.QInputDialog.getInt(self, 'Star power', 'Compases de star power desde la línea roja (0 = sacar el que está ahí):', 2, 0, 16)
        if not ok: return
        g = self.p.grilla(); tk = self.carril.ajustar(g.tick(self.carril.seg)); lst = self.p.estrella.setdefault(self.clave(), []); self.p.guardar_paso()
        lst[:] = [x for x in lst if not (x[0] <= tk < x[0] + x[1])]
        if n: lst.append([tk, n * RES * (self.cts.currentData() or 4)])
        self.carril.update()

    def detectar_voz(self):
        voz = [a for a, rol in self.p.audios if rol == 'vocals'] or [a for a, rol in self.p.audios if rol == 'lipsync']
        if not voz: QtWidgets.QMessageBox.information(self, 'Crear chart', 'No hay pista de voz separada (un audio con el papel «Voz»).'); return
        if self.p.voz and QtWidgets.QMessageBox.question(self, 'Crear chart', 'Ya hay notas de voz. ¿Reemplazarlas por las detectadas?') != QtWidgets.QMessageBox.Yes: return
        import espera, voz_auto
        try: crudas = espera.correr(self, 'Buscando las notas de la voz…', lambda: voz_auto.notas(voz[0], BS.FFMPEG))
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Crear chart', 'No se pudo leer la voz:\n\n%s' % ex); return
        g = self.p.grilla(); paso = max(1, int(RES / self.div())); nuevo = {}
        for a, z, n in crudas:
            t0 = self.carril.ajustar(g.tick(a)); t1 = self.carril.ajustar(g.tick(z))
            if t0 in nuevo: continue
            nuevo[t0] = [n, max(paso, t1 - t0), '']
        ts = sorted(nuevo)
        for i, t in enumerate(ts[:-1]): nuevo[t][1] = max(1, min(nuevo[t][1], ts[i + 1] - t))         # sin pisarse
        self.p.guardar_paso(); self.p.voz = nuevo
        if nuevo:
            med = int(np.median([x[0] for x in nuevo.values()])); i = self.cbase.findData(max(36, min(60, med - 12)))
            if i >= 0: self.cbase.setCurrentIndex(i)
        self.refrescar()
        QtWidgets.QMessageBox.information(self, 'Crear chart', '%d notas de voz detectadas. Revisalas escuchando y poné la letra con «Letra…».' % len(nuevo))

    def letra(self):
        if not self.p.voz: QtWidgets.QMessageBox.information(self, 'Crear chart', 'Primero poné las notas de voz (a mano o con «Detectar notas de la voz»).'); return
        txt, ok = QtWidgets.QInputDialog.getMultiLineText(self, 'Letra', 'Pegá la letra. Cada sílaba va a una nota, en orden, desde la línea roja.\nSeparadas por espacio las palabras y por - las sílabas (mi nu-me-ro). Un + deja una nota sin sílaba (la misma sílaba sigue).')
        if not ok or not txt.strip(): return
        sil = []
        for pal in txt.split():
            partes = [x for x in pal.split('-') if x] or [pal]
            sil += [x + ('-' if j < len(partes) - 1 else '') for j, x in enumerate(partes)]
        g = self.p.grilla(); desde = self.carril.ajustar(g.tick(self.carril.seg)); ts = [t for t in sorted(self.p.voz) if t >= desde]
        self.p.guardar_paso()
        for t, x in zip(ts, sil): self.p.voz[t][2] = x
        self.refrescar()
        if len(sil) > len(ts): QtWidgets.QMessageBox.information(self, 'Crear chart', '%d sílabas y %d notas desde la línea roja: sobran sílabas.' % (len(sil), len(ts)))
        elif len(sil) < len(ts): QtWidgets.QMessageBox.information(self, 'Crear chart', '%d sílabas y %d notas desde la línea roja: quedan notas sin sílaba.' % (len(sil), len(ts)))

    def borrar_voz(self):
        if self.p.voz and QtWidgets.QMessageBox.question(self, 'Crear chart', '¿Borrar todas las notas de voz?') == QtWidgets.QMessageBox.Yes:
            self.p.guardar_paso(); self.p.voz = {}; self.refrescar()

    def copiar_dif(self):
        nombres = [n for n, k in DIFS if k != self.cdif.currentData()]
        d, ok = QtWidgets.QInputDialog.getItem(self, 'Copiar', 'Copiar las notas de %s a:' % self.cdif.currentText(), nombres, 0, False)
        if not ok: return
        dk = dict(DIFS)[d]; ins = self.instr(); self.p.guardar_paso()
        self.p.notas[(ins, dk)] = copy.deepcopy(self.p.notas.get(self.clave(), {})); self.p.estrella[(ins, dk)] = copy.deepcopy(self.p.estrella.get(self.clave(), []))
        QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Copiado. Ahora podés sacarle notas para que quede más fácil.')

    # ---- archivos
    def abrir_chart(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de una canción de Clone Hero o Rock Band (con notes.chart o notes.mid)', self.est.aj.get('ultima_dir', ''))
        if not d: return
        c = pathlib.Path(d)
        if (c / 'notes.chart').is_file(): nuevo = leer_chart(c / 'notes.chart')
        elif (c / 'notes.mid').is_file():
            try: nuevo = leer_midi(c / 'notes.mid')
            except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Custom Song Chart', 'No se pudo leer notes.mid:\n\n%s' % ex); return
            import clonehero
            ini = clonehero.leer_ini(c / 'song.ini') if (c / 'song.ini').is_file() else {}
            for k in ('name', 'artist', 'album', 'genre', 'charter', 'year'): nuevo.meta[k] = str(ini.get(k, nuevo.meta.get(k, '')) or '')
        else: QtWidgets.QMessageBox.warning(self, 'Custom Song Chart', 'En esa carpeta no hay notes.chart ni notes.mid.'); return
        nuevo.carpeta = c
        nuevo.audios = [[str(f), f.stem.lower() if f.stem.lower() in dict((r, 1) for _, r in ROLES) else 'song'] for f in sorted(c.iterdir())
                        if f.suffix.lower() in ('.ogg', '.opus', '.mp3', '.wav', '.flac') and f.stem.lower() not in ('preview',)]
        import espera
        self.p.__dict__.update(nuevo.__dict__)
        for k, e in self.campos.items(): e.setText(self.p.meta.get(k, ''))
        if self.p.audios:
            try:
                archivos = self.p.sonoros() or [a for a, _ in self.p.audios]
                an = espera.correr(self, 'Leyendo el audio…', lambda: BS.analizar(archivos))
                self.p.pcm = espera.correr(self, 'Preparando el audio para escuchar…', lambda: decodificar_estereo(archivos))
                g = self.p.grilla()                     # los pulsos son los del chart (no los detectados): se respeta el mapa que ya tiene
                an['pulsos'] = [g.seg(tk) for tk in range(0, int(g.tick(an['duracion'])) + RES, RES)]; an['fase'] = 0; self.p.analisis = an
                fijo = len({b for _, b in self.p.tempos[1:]}) <= 1                 # el chart ya trae su mapa: solo se marca la casilla, no se cambia
                self.cfijo.blockSignals(True); self.cfijo.setChecked(fijo); self.cfijo.blockSignals(False); self.ldesvio.setText('')
                if fijo: self.sbpm.blockSignals(True); self.sbpm.setValue(self.p.tempos[-1][1]); self.sbpm.blockSignals(False)
                self.laudio.setText(' + '.join('%s (%s)' % (pathlib.Path(a).name, rol) for a, rol in self.p.audios))
                self.rehacer_mezcla()
            except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Custom Song Chart', 'No se pudo leer el audio:\n\n%s' % ex)
        self.refrescar()

    def guardar(self, preguntar=True):
        if not self.p.audios: QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Primero elegí el audio.'); return None
        if not any(self.p.notas.values()) and not self.p.voz:
            if QtWidgets.QMessageBox.question(self, 'Custom Song Chart', 'Todavía no hay notas. ¿Guardar igual (solo audio y tempo)?') != QtWidgets.QMessageBox.Yes: return None
        nombre = '%s - %s' % (self.p.meta.get('artist') or 'Artista', self.p.meta.get('name') or 'Canción')
        nombre = ''.join(c for c in nombre if c not in '<>:"/\\|?*').strip()
        dest = self.p.carpeta
        if dest is None or preguntar:
            base = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta donde guardar la canción (se crea una carpeta «%s» adentro)' % nombre, self.est.aj.get('chart_dir', self.est.aj.get('ultima_dir', '')))
            if not base: return None
            self.est.aj['chart_dir'] = base; dest = pathlib.Path(base) / nombre
        dest = pathlib.Path(dest); dest.mkdir(parents=True, exist_ok=True)
        import espera
        relleno = max(0, int(round(-self.p.inicio * 1000)))              # tempo fijo: silencio delante del audio para que el tick 0 sea un 1 de compas
        def tarea():
            for a, rol in self.p.audios:                                  # cada audio con el nombre que esperan los juegos, en OGG
                sal = dest / (rol + '.ogg'); mismo = pathlib.Path(a).resolve() == sal.resolve()
                if mismo and not relleno: continue
                tmp = sal.with_name(rol + '.nuevo.ogg') if mismo else sal
                filtro = ['-af', 'adelay=%d:all=1' % relleno] if relleno else []
                r = subprocess.run([BS.FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(a), '-vn'] + filtro + ['-c:a', 'libvorbis', '-q:a', '6', '-ar', '44100', str(tmp)], capture_output=True)
                if r.returncode != 0: raise ValueError('No se pudo convertir %s a OGG:\n%s' % (pathlib.Path(a).name, r.stderr.decode('utf8', 'replace')[-300:]))
                if mismo: os.replace(tmp, sal)
            escribir_chart(self.p, dest / 'notes.chart')
            m = self.p.meta; dur = int((self.p.analisis or {}).get('duracion', 0) * 1000) + relleno
            ini = ['[song]', 'name = ' + m['name'], 'artist = ' + m['artist'], 'album = ' + m['album'], 'genre = ' + m['genre'], 'year = ' + m['year'],
                   'charter = ' + m['charter'], 'song_length = %d' % dur, 'delay = 0', 'preview_start_time = %d' % (dur // 3)]
            for _, ins in INSTR:
                ini.append('%s = %d' % (INI_DIF[ins], 3 if any(self.p.notas.get((ins, d)) for _, d in DIFS) else -1))
            ini.append('diff_vocals = %d' % (3 if self.p.voz else -1)); ini.append('diff_band = -1')
            if any(rol == 'lipsync' for _, rol in self.p.audios) or any(rol == 'vocals' for _, rol in self.p.audios):
                ini.append('studio_lipsync = rb3')                       # el Studio arma la cara con los visemas de Rock Band 3 desde la voz
            if any(5 in tr for _, d in DIFS for tr in (self.p.notas.get(('Drums', d)) or {}).values()): ini.append('five_lane_drums = True')
            (dest / 'song.ini').write_text('\r\n'.join(ini) + '\r\n', encoding='utf8')
            return dest
        try: dest = espera.correr(self, 'Guardando la canción…', tarea)
        except Exception as ex: QtWidgets.QMessageBox.warning(self, 'Custom Song Chart', 'No se pudo guardar:\n\n%s' % ex); return None
        self.p.carpeta = dest
        if not relleno: self.p.audios = [[str(dest / (rol + '.ogg')), rol] for _, rol in self.p.audios]   # con relleno se sigue editando sobre el audio original
        if preguntar: QtWidgets.QMessageBox.information(self, 'Custom Song Chart', 'Canción guardada en:\n%s\n\nSe abre en Clone Hero (copiá la carpeta a Songs) y en el Studio con «Abrir en el Studio».' % dest)
        return dest

    def abrir_en_studio(self):
        modo = None if getattr(self.est, 'juego_elegido', False) else 'wor'          # se entro por «Crear chart»: falta abrir el editor
        d = self.guardar(preguntar=self.p.carpeta is None)
        if d is None: return
        if self.player is not None: self.player.pause(); self._reloj = None; self.timer.stop()
        if modo is not None:
            self.est.archivo_inicial = str(d); self.est.elegir_juego(modo)
            if not getattr(self.est, 'juego_elegido', False): self.est.archivo_inicial = None          # no se pudo abrir ese juego: queda el chart
            return
        self.est.abrir_cancion(str(d))
