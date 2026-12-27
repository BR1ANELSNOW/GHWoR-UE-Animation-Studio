"""Exportar para Stage Tour (con el mod Stage Tour Enhanced, que carga canciones de Clone Hero desde <Stage Tour>\\CustomSongs).

Se escribe una carpeta de Clone Hero comun:
  notes.mid  - el MIDI original de la cancion si lo hay (Clone Hero, Rock Band, Stage Tour, «Crear chart»: exacto, con HOPO forzados,
               bateria pro y armonias); si la cancion es un custom de WoR reabierto, se arma desde el chart de WoR (plan['secs']).
  audio      - un OGG por stem (guitar, bass, drums_1..4 = bombo, tambor, toms, platillos, vocals, song). Mismo tiempo que el chart
               (rb3_audio ya descuenta el 'delay' de Clone Hero), asi que el song.ini lleva delay = 0.
  song.ini   - datos de la cancion; album.png/jpg si la carpeta original tenia portada.
El mod arma solo camaras, luces y animaciones de Stage Tour: la performance del Studio (clips, camaras de WoR) no viaja.
"""
import sys, pathlib, re, shutil, struct, subprocess, tempfile

import numpy as np

from beat_sync import FFMPEG
from stagetour import JUEGO
RES = 480
STEMS = (('guitar', 'guitar'), ('bass', 'bass'), ('kick', 'drums_1'), ('snare', 'drums_2'), ('toms', 'drums_3'), ('cymbals', 'drums_4'),
         ('vocals', 'vocals'), ('backing', 'song'))


def carpeta_por_defecto():
    return (JUEGO / 'MODS' / 'Musica') if JUEGO.is_dir() else None


def nombre_carpeta(info):
    n = '%s - %s' % (info.get('artista') or '', info.get('nombre') or info.get('id') or 'Cancion')
    return re.sub(r'[<>:"/\\|?*]', '', n).strip(' .-') or 'Cancion'


# ---------------------------------------------------------------- MIDI desde el chart de WoR
def _vlq(n):
    out = [n & 0x7f]; n >>= 7
    while n: out.append(0x80 | (n & 0x7f)); n >>= 7
    return bytes(reversed(out))


def _pista(nombre, ev):
    body = bytearray(b'\x00\xff\x03' + _vlq(len(nombre)) + nombre.encode('latin1')); t = 0
    for tick, orden, datos in sorted(ev, key=lambda e: (e[0], e[1])):
        body += _vlq(tick - t) + datos; t = tick
    body += b'\x00\xff\x2f\x00'
    return b'MTrk' + struct.pack('>I', len(body)) + bytes(body)


def _nota(ev, a, z, n, vel=100):
    ev.append((a, 2, bytes([0x90, n, vel]))); ev.append((max(z, a + 1), 0, bytes([0x80, n, 0])))


def _texto(ev, t, s, tipo=1):
    b = s.encode('latin1', 'replace'); ev.append((t, 1, bytes([0xff, tipo]) + _vlq(len(b)) + b))


class _Reloj:
    """ms <-> ticks con un pulso (negra) por cada linea de compas de WoR."""
    def __init__(self, pulsos):
        p = sorted(set(int(x) for x in pulsos))
        if len(p) < 2: p = [0, 500]
        if p[0] > 0: p = [0] + p                          # antes de la primera linea: un pulso largo hasta el cero
        self.p = p
        self.tempos = [(i * RES, max(1, int(round((p[i + 1] - p[i]) * 1000)))) for i in range(len(p) - 1)]

    def tick(self, ms):
        p = self.p; import bisect
        i = min(max(bisect.bisect_right(p, ms) - 1, 0), len(p) - 2)
        return max(0, int(round(i * RES + (ms - p[i]) * RES / (p[i + 1] - p[i]))))


def _secs(plan):
    return {n: its for n, tn, sz, its in plan['secs']}


def midi_desde_wor(plan, largo_ms=0):
    S = _secs(plan)
    barras = [struct.unpack('>I', x)[0] for x in S.get('fretbar', [])]
    R = _Reloj(barras); tk = R.tick
    t0 = [(t, 0, b'\xff\x51\x03' + q.to_bytes(3, 'big')) for t, q in R.tempos]
    for x in S.get('timesig', []):
        t, n, d = struct.unpack('>IBB', x); t0.append((tk(t), 0, b'\xff\x58\x04' + bytes([n, max(0, d.bit_length() - 1), 24, 8])))
    pistas = [_pista('tempo', t0)]
    ev = []
    for x in S.get('guitarmarkers', []):
        t, k = struct.unpack('>II', x)
        nom = str(plan.get('qs', {}).get(k, '')).replace('\\u[m]', '').strip() or 'Seccion'
        _texto(ev, tk(t), '[section %s]' % nom.replace(' ', '_'))
    if largo_ms: _texto(ev, tk(largo_ms), '[end]')
    pistas.append(_pista('EVENTS', ev))
    for inst, nombre in (('guitar', 'PART GUITAR'), ('bass', 'PART BASS')):
        ev = []
        for d, base in zip(('easy', 'medium', 'hard', 'expert'), (60, 72, 84, 96)):
            for x in S.get(inst + d + 'instrument', []):
                t, dur, m, _ = struct.unpack('>IHBB', x[:8])
                a = tk(t); z = tk(t + dur) if dur > 80 else a + 60
                frets = [i for i in range(5) if m & (1 << i)] or [0]          # nota al aire de WoR (bit 5): va en verde
                for i in frets: _nota(ev, a, z, base + i)
                _nota(ev, a, a + 1, base + (5 if m & 64 else 6))              # HOPO / rasgueo forzado: igual que en WoR
        for x in S.get(inst + 'experttapping', []):
            t, l = struct.unpack('>II', x); _nota(ev, tk(t), tk(t + l), 104)
        for x in S.get(inst + 'expertstarpower', []):
            t, l = struct.unpack('>IH', x); _nota(ev, tk(t), tk(t + l), 116)
        if ev: pistas.append(_pista(nombre, ev))
    ev = []
    golpes = {d: [struct.unpack('>IHBB', x[:8]) for x in S.get('drums' + d + 'instrument', [])] for d in ('easy', 'medium', 'hard', 'expert')}
    # Los marcadores de tom (110-112) valen para TODAS las dificultades: si otra dificultad tiene tom verde en ese instante, el platillo
    # naranja va como platillo azul (WoR lee el azul sin tom como naranja), y el tom azul se marca una sola vez.
    tom_verde = {tk(t) for g in golpes.values() for t, _, m, _ in g if m & 1}
    tom_azul = {tk(t) for g in golpes.values() for t, _, m, _ in g if m & 8}
    for a in sorted(tom_verde): _nota(ev, a, a + 1, 112)
    for a in sorted(tom_azul): _nota(ev, a, a + 1, 111)
    for d, base in zip(('easy', 'medium', 'hard', 'expert'), (60, 72, 84, 96)):
        for t, _, m, acc in golpes[d]:
            a = tk(t)
            # carriles de WoR (0 tom verde, 1 tambor, 2 platillo amarillo, 3 tom azul, 4 platillo naranja, 5 bombo) -> bateria pro de 4
            if m & 32: _nota(ev, a, a + 1, base)
            if m & 2: _nota(ev, a, a + 1, base + 1)
            if m & 4: _nota(ev, a, a + 1, base + 2)
            if m & 8: _nota(ev, a, a + 1, base + 3)
            if m & 1: _nota(ev, a, a + 1, base + 4)
            if m & 16:
                if a not in tom_verde: _nota(ev, a, a + 1, base + 4)
                elif a not in tom_azul and not m & 8: _nota(ev, a, a + 1, base + 3)
                elif not m & 4: _nota(ev, a, a + 1, base + 2)
    for x in S.get('drumsexpertstarpower', []):
        t, l = struct.unpack('>IH', x); _nota(ev, tk(t), tk(t + l), 116)
    if ev: pistas.append(_pista('PART DRUMS', ev))
    notas = sorted(struct.unpack('>IHB', x) for x in S.get('vocals', []))
    if notas:
        ev = []
        letras = {}
        for x in S.get('vocallyrics', []):
            t = struct.unpack('>I', x[:4])[0]; letras[t] = x[4:].decode('utf-16-be', 'replace').rstrip('\0')
        lt = sorted(letras)
        import bisect
        for t, dur, n in notas:
            a = tk(t); _nota(ev, a, tk(t + dur), min(84, max(36, n)))
            i = bisect.bisect_left(lt, t - 2)
            s = letras[lt[i]] if i < len(lt) and abs(lt[i] - t) <= 2 else '+'
            _texto(ev, a, s, 5)
        inicios = sorted(struct.unpack('>I', x)[0] for x in S.get('vocalphrase', [])) or [notas[0][0]]
        fin = max(t + d for t, d, n in notas)
        for i, a in enumerate(inicios):
            z = inicios[i + 1] if i + 1 < len(inicios) else fin
            if z > a: _nota(ev, tk(a), max(tk(a) + 1, tk(z) - 1), 105)
        for x in S.get('vocalstarpower', []):
            t, l = struct.unpack('>IH', x); _nota(ev, tk(t), tk(t + l), 116)
        pistas.append(_pista('PART VOCALS', ev))
    return b'MThd' + struct.pack('>IHHH', 6, 1, len(pistas), RES) + b''.join(pistas)


# ---------------------------------------------------------------- audio
def _ffmpeg(*args):
    return subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error'] + list(args), capture_output=True,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def _ogg(pcm, hz, destino):
    p = subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(hz), '-ac', '2', '-i', 'pipe:0',
                        '-c:a', 'libvorbis', '-q:a', '6', str(destino)], input=np.ascontiguousarray(pcm).tobytes(), capture_output=True,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if p.returncode: raise RuntimeError('ffmpeg: ' + p.stderr.decode('latin1')[-200:])


def _stems(pares, hz, d):
    """{par de WoR: pcm estereo int16} -> OGG por stem en d (los que estan en silencio no van). Devuelve los archivos."""
    out = []
    suena = {par: pcm for par, pcm in pares.items() if pcm is not None and len(pcm) and int(np.max(np.abs(pcm))) >= 8}
    bat = [p for p in ('kick', 'snare', 'toms', 'cymbals') if p in suena]
    for par, nombre in STEMS:
        if par not in suena: continue
        if len(bat) == 1 and par == bat[0]: nombre = 'drums'                                  # bateria en un solo stem
        _ogg(suena[par], hz, d / (nombre + '.ogg')); out.append(nombre + '.ogg')
    return out


def _wor(info, d, tmp):
    """Custom de WoR reabierto: un stem por cada par estereo de sus .fsb (rb3_audio.GRUPOS); si no se reconoce el reparto, todo en song.ogg."""
    import rb3_audio
    m = pathlib.Path(info.get('mod') or '')
    import mod_abierto
    musica = next((c / 'Content' / 'MUSIC' for c in (m, m.parent) if (c / 'Content' / 'MUSIC').is_dir()), mod_abierto.musica(m))
    pares = rb3_audio.pares_de_fsb(musica, tmp)
    if not pares: raise RuntimeError('No hay audio (.fsb.xen) en ' + str(musica))
    if all(p for p, _ in pares):
        pcm = {}
        for par, mp3 in pares:
            r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', str(mp3), '-f', 's16le', '-ar', '48000', '-ac', '2', 'pipe:1'],
                               capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if r.returncode: raise RuntimeError('No se pudo leer el audio del custom de WoR.')
            pcm[par] = np.frombuffer(r.stdout, np.int16).reshape(-1, 2)
        n = max(len(v) for v in pcm.values())
        pcm = {k: np.concatenate([v, np.zeros((n - len(v), 2), np.int16)]) if len(v) < n else v for k, v in pcm.items()}
        return _stems(pcm, 48000, d)
    args = [x for _, mp3 in pares for x in ('-i', str(mp3))]
    r = _ffmpeg(*args, '-filter_complex', 'amix=inputs=%d:normalize=0' % len(pares), '-c:a', 'libvorbis', '-q:a', '6', str(d / 'song.ogg'))
    if r.returncode: raise RuntimeError('No se pudo leer el audio del custom de WoR.')
    return ['song.ogg']


def audio(info, d, tmp):
    """Escribe los stems en d. Devuelve la lista de archivos."""
    import rb3_audio
    if info.get('stems') or info.get('mogg'):
        hz, pares, mezcla = rb3_audio.fuentes(info, tmp)
        out = _stems(pares, hz, d)
    else:
        out = _wor(info, d, tmp)
    if not out: raise RuntimeError('La canción no tiene audio.')
    return out


def portada(info):
    cands = [pathlib.Path(r).parent for r in (info.get('stems') or {})] + [pathlib.Path(info.get('mid') or '.').parent]
    for c in cands:
        for n in ('album.png', 'album.jpg', 'album.jpeg'):
            if (c / n).is_file(): return c / n
    return None


def song_ini(info, largo_ms):
    pv = next((x[1][0] for x in info.get('dta') or [] if isinstance(x, list) and x and x[0] == 'preview'), 0)
    lineas = ['[song]', 'name = ' + (info.get('nombre') or ''), 'artist = ' + (info.get('artista') or ''), 'album = ' + (info.get('album') or ''),
              'genre = ' + (info.get('genero') or 'Rock'), 'year = ' + str(info.get('anio') or ''), 'charter = GHWoR UE Animation Studio',
              'song_length = %d' % int(largo_ms), 'preview_start_time = %d' % int(pv or 0), 'delay = 0', '']
    return '\r\n'.join(lineas)


def exportar(info, plan, destino, tmp=None):
    """Carpeta de Clone Hero para Stage Tour Enhanced dentro de destino. Devuelve (carpeta, estadisticas)."""
    d = pathlib.Path(destino) / nombre_carpeta(info)
    if d.exists(): shutil.rmtree(d)
    d.mkdir(parents=True)
    propio = tmp is None; TEMP_E.mkdir(parents=True, exist_ok=True); tmp = pathlib.Path(tmp or tempfile.mkdtemp(prefix='stagetour_', dir=TEMP_E))   # nunca en C
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        mid = pathlib.Path(info.get('mid') or '')
        largo = int(info.get('longitud_ms') or plan.get('est', {}).get('duracion_ms') or 0)
        if mid.is_file() and mid.name != 'sin_original.mid':
            shutil.copyfile(mid, d / 'notes.mid'); chart = 'original'
        else:
            (d / 'notes.mid').write_bytes(midi_desde_wor(plan, largo)); chart = 'desde WoR'
        archivos = audio(info, d, tmp)
        p = portada(info)
        if p: shutil.copyfile(p, d / p.name)
        (d / 'song.ini').write_bytes(song_ini(info, largo).encode('utf8'))
    except Exception:
        shutil.rmtree(d, ignore_errors=True); raise
    finally:
        if propio: shutil.rmtree(tmp, ignore_errors=True)
    hornear = animaciones_y_luces(info, d)
    return d, dict(chart=chart, audio=archivos, portada=bool(p), animaciones=hornear)


TEMP_E = pathlib.Path(tempfile.gettempdir()) / 'GHWoR UE Animation Studio' / 'stagetour'
_H = pathlib.Path('Stage Tour Animation Studio') / 'herramientas' / 'animacion'          # el programa de Stage Tour, si esta en alguna carpeta de arriba (D:\Stage Tour Animation Studio)
HORNEAR = next((p / _H for p in pathlib.Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parents if (p / _H).is_dir()), _H)


def animaciones_y_luces(info, d):
    """Animaciones, camaras (adaptadas a la altura de los personajes de Stage Tour) y luces de WoR para el plugin WoRAnimaciones:
    wor_perf.bin, wor_cam_obj.bin y wor_luces.bin en la carpeta de la cancion. Salen del custom de WoR guardado (info['mod']), en segundo plano."""
    import sys
    m = pathlib.Path(info.get('mod') or '')
    if not (m / 'song.ini').is_file(): return 'sin custom de WoR guardado: exportá primero a WoR'
    if not (HORNEAR / 'hornear_cancion.py').is_file(): return 'para las animaciones y luces hace falta la carpeta Stage Tour Animation Studio en el mismo disco'
    py = sys.executable if not getattr(sys, 'frozen', False) else 'python'
    sin = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    log = open(d / 'animaciones.log', 'w', encoding='utf8')
    subprocess.Popen('"%s" "%s" "%s" "%s" && "%s" "%s" "%s" "%s"' % (py, HORNEAR / 'hornear_cancion.py', m, d, py, HORNEAR / 'hornear_luces.py', m, d),
                     shell=True, cwd=str(HORNEAR), stdout=log, stderr=subprocess.STDOUT, creationflags=sin)
    return 'preparandose en segundo plano (animaciones.log)'
