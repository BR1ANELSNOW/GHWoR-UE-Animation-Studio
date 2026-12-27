"""Audio de Rock Band 3 (MOGG multicanal) -> FSB4 de WoR (MP3 multicanal), con la distribucion de pares que usa Onyx para GH:WoR:

  _1.fsb (4 pares): patada, caja, toms, platillos        _2.fsb (3 pares): guitarra, bajo, voz        _3.fsb (2 pares): fondo (+ bateria), publico
  _preview.fsb (1 par)

Cada par es un MP3 estereo de 128 kbps a 48 kHz (cuadros de 384 bytes) y el FSB4 los entrelaza cuadro a cuadro.
En una cancion de RB3 la bateria llega como patada + caja + 'kit' mezclado: el kit va al fondo (igual que Onyx cuando la bateria no es de GH).
"""
import contextlib
import pathlib, re, shutil, struct, subprocess, sys, tempfile

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import rb3

GRUPOS = [('1', ['kick', 'snare', 'toms', 'cymbals']), ('2', ['guitar', 'bass', 'vocals']), ('3', ['backing', 'crowd'])]
FRAME = 384
FFMPEG = str(AQUI / 'vendor' / 'ffmpeg' / 'ffmpeg.exe') if (AQUI / 'vendor' / 'ffmpeg' / 'ffmpeg.exe').is_file() else shutil.which('ffmpeg') or 'ffmpeg'


def ffmpeg(*args):
    return subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y'] + list(args), capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)


def lista(song, nombre):
    for x in song:
        if isinstance(x, list) and x and x[0] == nombre: return x[1]
    return None


def canales_por_instrumento(dta_nodo, total):
    """{'kick': [c], 'snare': [c...], 'kit': [c...], 'bass': [...], 'guitar': [...], 'vocals': [...], 'backing': [...]} segun el dta."""
    song = next(x for x in dta_nodo if isinstance(x, list) and x and x[0] == 'song')
    tracks = lista(song, 'tracks') or []
    mapa = {}
    for par in tracks:
        if isinstance(par, list) and len(par) == 2:
            v = par[1]; mapa[par[0]] = [int(a) for a in v] if isinstance(v, list) else [int(v)]
    d = mapa.get('drum', []); out = {'kick': [], 'snare': [], 'kit': []}
    if len(d) == 1: out['kit'] = d
    elif len(d) == 2: out['kit'] = d
    elif len(d) == 3: out['kick'] = d[:1]; out['kit'] = d[1:]
    elif len(d) == 4: out['kick'] = d[:1]; out['snare'] = d[1:2]; out['kit'] = d[2:]
    elif len(d) >= 5: out['kick'] = d[:1]; out['snare'] = d[1:3]; out['kit'] = d[3:5]
    for k in ('bass', 'guitar', 'vocals', 'keys'): out[k] = mapa.get(k, [])
    usados = {c for v in out.values() for c in v}
    out['backing'] = [c for c in range(total) if c not in usados]
    return out


def decodificar(mogg, tmp):
    ogg = rb3.mogg_a_ogg(mogg, pathlib.Path(tmp) / 'a.ogg')
    pr = subprocess.run([FFMPEG, '-hide_banner', '-i', str(ogg)], capture_output=True).stderr.decode('latin1')
    m = re.search(r'(\d+) Hz, (\w+)', pr); hz = int(m.group(1)) if m else 44100
    r = ffmpeg('-i', str(ogg), '-f', 's16le', '-acodec', 'pcm_s16le', str(pathlib.Path(tmp) / 'a.raw'))
    if r.returncode: raise RuntimeError(r.stderr.decode('latin1'))
    return hz, np.fromfile(str(pathlib.Path(tmp) / 'a.raw'), dtype=np.int16)


def stems(datos, canales_n, dta_nodo):
    """Devuelve (hz ya aplicado, {nombre: array estereo float32 (n,2)})."""
    song = next(x for x in dta_nodo if isinstance(x, list) and x and x[0] == 'song')
    pans = [float(x) for x in (lista(song, 'pans') or [])]; vols = [float(x) for x in (lista(song, 'vols') or [])]
    ch = canales_n
    if datos.size % ch: raise ValueError('el audio no tiene un numero entero de muestras por canal')
    data = datos.reshape(-1, ch).astype(np.float32)
    mapa = canales_por_instrumento(dta_nodo, ch)
    def mezclar(lst):
        L = np.zeros(data.shape[0], np.float32); R = np.zeros_like(L)
        for c in lst:
            if c >= ch: continue
            pan = pans[c] if c < len(pans) else 0.0; g = 10 ** ((vols[c] if c < len(vols) else 0.0) / 20.0)
            a = (pan + 1) / 2
            L += data[:, c] * g * float(np.cos(a * np.pi / 2)) * 1.414; R += data[:, c] * g * float(np.sin(a * np.pi / 2)) * 1.414
        return np.stack([L, R], 1)
    silencio = np.zeros((data.shape[0], 2), np.float32)
    s = {'kick': mezclar(mapa['kick']), 'snare': mezclar(mapa['snare']), 'toms': silencio, 'cymbals': silencio,
         'guitar': mezclar(mapa['guitar']), 'bass': mezclar(mapa['bass']), 'vocals': mezclar(mapa['vocals']),
         'backing': mezclar(mapa['backing'] + mapa['kit'] + mapa['keys']), 'crowd': silencio}
    suma = sum(s.values()); pico = max(float(np.max(np.abs(suma))), 1.0); f = 0.9 * 32767 / pico
    return {k: (v * f).clip(-32768, 32767).astype(np.int16) for k, v in s.items()}, (suma * f).clip(-32768, 32767).astype(np.int16)


def fuentes_archivos(info, tmp):
    """Clone Hero: cada archivo de audio va a su par de WoR (48 kHz estereo). Devuelve (hz, pares, mezcla)."""
    hz = 48000; acum = {}; n_max = 0; salto = max(0, int(info.get('retraso_ms') or 0)) * hz // 1000
    for i, (ruta, grupo) in enumerate(info['stems'].items()):
        raw = pathlib.Path(tmp) / ('s%d.raw' % i)
        r = ffmpeg('-i', str(ruta), '-vn', '-f', 's16le', '-acodec', 'pcm_s16le', '-ac', '2', '-ar', str(hz), str(raw))
        if r.returncode: raise RuntimeError('No se pudo leer %s: %s' % (pathlib.Path(ruta).name, r.stderr.decode('latin1')[-200:]))
        d = np.fromfile(str(raw), dtype=np.int16).reshape(-1, 2)[salto:].astype(np.float32); raw.unlink(missing_ok=True)
        n_max = max(n_max, len(d)); prev = acum.get(grupo)
        if prev is None: acum[grupo] = d
        else:
            if len(prev) < len(d): prev, d = d, prev
            prev[:len(d)] += d; acum[grupo] = prev
    silencio = np.zeros((n_max, 2), np.float32); s = {}
    for k in ('kick', 'snare', 'toms', 'cymbals', 'guitar', 'bass', 'vocals', 'backing', 'crowd'):
        d = acum.get(k)
        if d is None: s[k] = silencio
        elif len(d) < n_max: s[k] = np.concatenate([d, np.zeros((n_max - len(d), 2), np.float32)])
        else: s[k] = d
    suma = np.zeros((n_max, 2), np.float32)
    for k, v in s.items():
        if v is not silencio: suma += v
    f = 0.9 * 32767 / max(float(np.max(np.abs(suma))) if n_max else 1.0, 1.0)
    return hz, {k: (v * f).clip(-32768, 32767).astype(np.int16) for k, v in s.items()}, (suma * f).clip(-32768, 32767).astype(np.int16)


_RECORDADO = None


@contextlib.contextmanager
def una_sola_decodificacion():
    """Mientras dura, la cancion se decodifica una vez (la voz, sus formantes y la mezcla piden el mismo audio). Despues suelta la memoria."""
    global _RECORDADO
    _RECORDADO = {}
    try: yield
    finally: _RECORDADO = None


def fuentes(info, tmp):
    """(hz, {par: pcm estereo}, mezcla); ver _fuentes."""
    if _RECORDADO is None: return _fuentes(info, tmp)
    if id(info) not in _RECORDADO: _RECORDADO[id(info)] = _fuentes(info, tmp)
    return _RECORDADO[id(info)]


def _fuentes(info, tmp):
    """(hz, {par: pcm estereo}, mezcla) de la cancion, venga de Rock Band (MOGG) o de Clone Hero (archivos sueltos)."""
    if info.get('stems'): return fuentes_archivos(info, tmp)
    hz, datos = decodificar(info['mogg'], tmp)
    total = max(max(v) for v in info['canales'].values() if v) + 1
    song = next(x for x in info['dta'] if isinstance(x, list) and x and x[0] == 'song'); pl = lista(song, 'pans')
    s, mezcla = stems(datos, len(pl) if pl else total, info['dta'])
    return hz, s, mezcla


def _xma(d, tam_sh, datos, destino):
    """Audio de las canciones de la consola (XMA2, varios pares estereo en un solo flujo): un .wav que abre ffmpeg."""
    muestras, = struct.unpack_from('<I', d, 0x30 + 32); hz, = struct.unpack_from('<I', d, 0x30 + 52); canales, = struct.unpack_from('<H', d, 0x30 + 0x3e)
    datos = datos[:len(datos) // 2048 * 2048]; bloque = 2048
    fmt = struct.pack('<HHIIHHH', 0x166, canales, hz, hz * canales * 2, bloque, 16, 34) + struct.pack('<HIIIIIIIBBH', (canales + 1) // 2, 0, muestras, 65536, 0, muestras, 0, 0, 0, 4, max(1, -(-len(datos) // 65536)))
    destino.write_bytes(b'RIFF' + struct.pack('<I', 20 + len(fmt) + len(datos)) + b'WAVEfmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(datos)) + datos); return destino


def pares_de_fsb(carpeta_music, tmp, empieza=''):
    """Custom ya convertido: cada par estereo de sus .fsb.xen como un MP3 suelto en tmp. Devuelve [(nombre del par segun GRUPOS o None, mp3)]."""
    import audio_fsb
    tmp = pathlib.Path(tmp); out = []
    for f in sorted(pathlib.Path(carpeta_music).glob('*.fsb.xen')):
        if '_preview' in f.name.lower() or not f.name.lower().startswith(empieza): continue
        raw = f.read_bytes()
        d = raw if raw[:4] == b'FSB4' else audio_fsb.xor_bytes(raw.translate(audio_fsb.REVERSE), audio_fsb.fsb_key(f.name))
        if d[:4] != b'FSB4': continue
        n_s, tam_sh, tam_d = struct.unpack_from('<III', d, 4); pares = max(1, struct.unpack_from('<H', d, 0x30 + 32 + 0x1e)[0] // 2)
        datos = d[0x30 + tam_sh:0x30 + tam_sh + tam_d]
        if struct.unpack_from('<I', d, 0x30 + 48)[0] & 0x1000000: out.append((None, _xma(d, tam_sh, datos, tmp / (f.name.split('.')[0] + '.wav')))); continue
        if len(datos) < 4 or datos[0] != 0xff: raise ValueError('el audio de este custom no es MP3 (no lo hizo el Studio)')
        h = struct.unpack_from('>I', datos, 0)[0]
        br = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320][(h >> 12) & 15]; sr = [44100, 48000, 32000][(h >> 10) & 3]
        fr = 144 * br * 1000 // sr + ((h >> 9) & 1); a = np.frombuffer(datos[:len(datos) // (fr * pares) * fr * pares], dtype=np.uint8).reshape(-1, pares, fr)
        parte = f.name.split('.')[0].rsplit('_', 1)[-1]
        nombres = dict(GRUPOS).get(parte, [])
        for p in range(pares):
            m = tmp / ('%s_%d.mp3' % (f.name.split('.')[0], p)); m.write_bytes(a[:, p, :].tobytes())
            out.append((nombres[p] if p < len(nombres) and len(nombres) == pares else None, m))
    return out


def mezcla_de_fsb(carpeta_music, destino, empieza=''):
    """Custom ya convertido: mezcla para el editor a partir de sus .fsb.xen (MP3 estereo entrelazados cuadro a cuadro, cifrados por nombre)."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        entradas = [m for _, m in pares_de_fsb(carpeta_music, tmp, empieza)]
        if not entradas: raise ValueError('no hay audio (.fsb.xen) en ' + str(carpeta_music))
        args = [x for m in entradas for x in ('-i', str(m))]; pre = ''; ent = ''
        for i, m in enumerate(entradas):
            c = struct.unpack('<H', m.read_bytes()[22:24])[0] if m.suffix == '.wav' else 2          # en las de la consola los pares vienen como canales del mismo archivo
            if c > 2: pre += '[%d:a]pan=stereo|c0=%s|c1=%s[p%d];' % (i, '+'.join('c%d' % x for x in range(0, c, 2)), '+'.join('c%d' % x for x in range(1, c, 2)), i)
            ent += '[p%d]' % i if c > 2 else '[%d:a]' % i
        r = ffmpeg(*args, '-filter_complex', pre + ent + 'amix=inputs=%d:normalize=0' % len(entradas), '-ar', '48000', '-ac', '2', '-codec:a', 'libmp3lame', '-b:a', '128k', '-f', 'mp3', str(destino))
        if r.returncode: raise RuntimeError(r.stderr.decode('latin1')[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def a_mp3(pcm, hz, destino, ganancia=1.0, desde=0.0, hasta=None):
    tmp = pathlib.Path(destino).with_suffix('.raw'); pcm.tofile(str(tmp))
    args = ['-f', 's16le', '-ar', str(hz), '-ac', '2', '-i', str(tmp)]
    if desde or hasta: args += ['-ss', '%.3f' % desde] + (['-to', '%.3f' % hasta] if hasta else [])
    r = ffmpeg(*args, '-af', 'volume=%.4f' % ganancia, '-ar', '48000', '-ac', '2', '-codec:a', 'libmp3lame', '-b:a', '128k', '-write_xing', '0', '-id3v2_version', '0',
               '-reservoir', '0', '-f', 'mp3', str(destino))
    tmp.unlink(missing_ok=True)
    if r.returncode: raise RuntimeError(r.stderr.decode('latin1'))
    return pathlib.Path(destino).read_bytes()


def cuadros(mp3):
    out = []; p = 0
    while p + 4 <= len(mp3):
        if mp3[p] != 0xff or (mp3[p + 1] & 0xe0) != 0xe0: p += 1; continue
        h = struct.unpack_from('>I', mp3, p)[0]
        br = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320][(h >> 12) & 15]; sr = [44100, 48000, 32000][(h >> 10) & 3]; pad = (h >> 9) & 1
        n = 144 * br * 1000 // sr + pad
        if p + n > len(mp3): break
        out.append(mp3[p:p + n]); p += n
    return out


def fsb(nombre, flujos, plantilla):
    """FSB4 con un solo sample multicanal: len(flujos) pares estereo MP3 entrelazados cuadro a cuadro."""
    n = min(len(f) for f in flujos)
    datos = b''.join(b''.join(f[i] for f in flujos) for i in range(n))
    muestras = n * 1152
    sh = bytearray(plantilla[0x30:0x30 + 80]); sh[2:32] = nombre.encode('ascii')[:30].ljust(30, b'\0')
    struct.pack_into('<IIII', sh, 32, muestras, len(datos), 0, max(0, muestras - 1)); struct.pack_into('<H', sh, 32 + 0x1e, 2 * len(flujos))
    head = bytearray(plantilla[:0x30]); struct.pack_into('<IIII', head, 4, 1, 80, len(datos), 0x40000)
    return bytes(head) + bytes(sh) + datos


def convertir(info, destino, sid):
    """Crea sid_1/2/3/preview .fsb.xen (cifrados por nombre, como los de las canciones de WT convertidas)."""
    import audio_fsb
    destino = pathlib.Path(destino); destino.mkdir(parents=True, exist_ok=True); tmp = pathlib.Path(tempfile.mkdtemp())
    # FSB4, una muestra MP3 a 48 kHz. fsb() completa los tamaños y canales.
    modelo = bytearray(48 + 80)
    modelo[:4] = b'FSB4'
    struct.pack_into('<H', modelo, 48, 80)
    struct.pack_into('<IIIHhHHff', modelo, 48 + 44, 0, 0x04000200, 48000, 255, 128, 128, 0, 1.0, 10000.0)          # fin del loop, modo (MPEG), Hz, volumen, paneo, prioridad, canales, distancias
    hz, s, mezcla = fuentes(info, tmp); fr = {}
    for k, v in s.items():
        mp3 = a_mp3(v, hz, tmp / (k + '.mp3')); fr[k] = cuadros(mp3)
        if set(len(c) for c in fr[k]) != {FRAME}: raise RuntimeError('cuadros MP3 de tamano inesperado en ' + k)
    est = {}
    for parte, nombres in GRUPOS:
        nombre = '%s_%s' % (sid, parte); plano = tmp / (nombre + '.fsb')
        plano.write_bytes(fsb(nombre, [fr[n] for n in nombres], modelo))
        audio_fsb.transform(plano, destino / (nombre + '.fsb.xen'), nombre + '.fsb.xen'); est[parte] = len(nombres)
    pv = rb3.campo(info['dta'], 'preview'); ini, fin = (int(pv[0]) / 1000.0, int(pv[1]) / 1000.0) if isinstance(pv, list) and len(pv) >= 2 else (30.0, 60.0)
    fp = cuadros(a_mp3(mezcla, hz, tmp / 'p.mp3', 0.5, ini, fin)); nombre = sid + '_preview'
    (tmp / (nombre + '.fsb')).write_bytes(fsb(nombre, [fp], modelo))
    audio_fsb.transform(tmp / (nombre + '.fsb'), destino / (nombre + '.fsb.xen'), nombre + '.fsb.xen')
    shutil.rmtree(tmp, ignore_errors=True)
    est['duracion_s'] = len(fr['backing']) * 1152 / 48000.0
    return est


def mezcla_mp3(info, destino):
    """MP3 con la mezcla completa de la cancion (para escuchar en el editor)."""
    if info.get('mod'): import mod_abierto; return mezcla_de_fsb(mod_abierto.musica(info['mod']), destino)
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        hz, s, mezcla = fuentes(info, tmp)
        a_mp3(mezcla, hz, pathlib.Path(destino))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
