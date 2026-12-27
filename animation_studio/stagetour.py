"""Canciones de Stage Tour para el Studio: carpeta extraida (STAGE TOUR\\SongsPort\\Extracted\\<id>: song.json + chart.stct + audio.native)
-> carpeta de Clone Hero en un temporal (notes.mid + song.ini + stems WAV) -> clonehero.info. Asi la abre el editor y la exporta a WoR.

Chart (chart.stct, magia 'STct', little endian, descifrado 2026-12-10 sobre las 95 canciones):
  cabecera de 20 bytes: 'STct', version, resolucion (480), 8 bytes; despues 10 bloques 'STtk' (magia, largo, datos).
  Numeros: u32 para cantidades, LEB128 (v) para tiempos. Tiempos en microsegundos con delta salvo el tempo (ticks).
  0 tempo:     n, (v ticks, u32 us por negra); despues compases: n, (v ticks, u8 numerador, u8 potencia del denominador)
  1 pulsos:    n, (v us, u8 0 = primer tiempo del compas / 1)
  2 secciones: n, (v us, u8 largo, texto)
  3 animo del publico: (no se usa)
  4 guitarra (LeadGuitar) / 5 ritmica (RhythmGuitar -> bajo de WoR, la toca el bajista del juego):
     frases de poder (pares: v inicio, v largo), solos, 2 listas vacias, posicion de la mano (v, u8 0..10),
     lista vacia, y 4 dificultades (facil..experto): n, (v us, u8 mascara, v sustain us).
     mascara: bits 1-5 verde..naranja, bit 6 HOPO forzado, bit 7 tapping (bit 0, nota al aire, no aparece).
  6 bateria: frases, 3 vacias, fills (pares), 3 vacias, animacion del baterista (v, u8, float), 2 vacias,
     4 dificultades: n, (v us, u8 mascara, u8 marca). mascara: 0 bombo, 1 tambor, 2-4 toms amarillo/azul/verde,
     5-7 platillos amarillo/azul/verde. Al final, golpes de doble bombo (no se usan).
  7 voz: animacion (v, v, u8), 3 vacias, frases de poder (pares), otra lista de pares, vacia, letras: n, (v us, u8 largo, texto;
     '' = ligado), notas: 2 eventos por silaba (v us, u8): inicio = tono | 0x80, fin = tono (| 0x80 si se liga a la siguiente).
  8, 9 pads de 4 y 5 carriles: no se usan (WoR no los tiene).
El tiempo del chart y el del audio coinciden (medido: primera nota de cada instrumento = primer sonido de su stem, +-20 ms).

Audio: audio.native es un banco FSB5 (Vorbis) con un stem por instrumento (guitar, bass, drums, vocals, song, count-in); se
decodifica con el fmodstudio.dll del Stage Tour instalado (solo decodifica, sin salida de sonido) y se escribe en WAV de 16 bits.
"""
import ctypes as C, json, os, pathlib, re, shutil, struct, sys, wave

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import struct, pathlib

RES = 480


class R:
    def __init__(s, p): s.p = p; s.i = 0
    def u32(s):
        v = struct.unpack_from('<I', s.p, s.i)[0]; s.i += 4; return v
    def u8(s):
        v = s.p[s.i]; s.i += 1; return v
    def f32(s):
        v = struct.unpack_from('<f', s.p, s.i)[0]; s.i += 4; return v
    def v(s):
        x = 0; sh = 0
        while True:
            b = s.p[s.i]; s.i += 1; x |= (b & 0x7f) << sh; sh += 7
            if b < 0x80: return x
    def texto(s):
        n = s.u8(); t = s.p[s.i:s.i + n].decode('utf-8', 'replace'); s.i += n; return t


def pares(r):
    out = []; t = 0
    for _ in range(r.u32()):
        a = r.v(); b = r.v(); t += a; out.append((t, b))
    return out


def bloques(raw):
    if raw[:4] != b'STct': raise ValueError('no es un chart de Stage Tour')
    res = struct.unpack_from('<I', raw, 8)[0]
    o = 20; T = []
    while o < len(raw):
        if raw[o:o + 4] != b'STtk': raise ValueError('bloque roto en %d' % o)
        n = struct.unpack_from('<I', raw, o + 4)[0]; T.append(raw[o + 8:o + 8 + n]); o += 8 + n
    if len(T) != 10: raise ValueError('el chart tiene %d bloques (se esperaban 10)' % len(T))
    return res, T


def notas_dif(r, byte_extra):
    out = []
    for _ in range(4):
        t = 0; N = []
        for _ in range(r.u32()):
            t += r.v(); m = r.u8(); x = r.u8() if byte_extra else r.v(); N.append((t, m, x))
        out.append(N)
    return out


def leer(raw):
    res, T = bloques(raw); c = {'res': res}
    r = R(T[0]); tk = 0; c['tempo'] = []
    for _ in range(r.u32()):
        tk += r.v(); q = r.u32()
        if c['tempo'] and c['tempo'][-1][0] == tk: c['tempo'][-1] = (tk, q)      # el chart trae 500000 de relleno en el tick 0 y despues el real: vale el ultimo
        else: c['tempo'].append((tk, q))
    c['compases'] = []; tk = 0
    if r.i < len(T[0]):
        for _ in range(r.u32()): tk += r.v(); c['compases'].append((tk, r.u8(), 1 << r.u8()))
    r = R(T[1]); t = 0; c['pulsos'] = []
    for _ in range(r.u32()): t += r.v(); c['pulsos'].append((t, r.u8()))
    r = R(T[2]); t = 0; c['secciones'] = []
    for _ in range(r.u32()): t += r.v(); c['secciones'].append((t, r.texto()))
    for k, nom in ((4, 'guitarra'), (5, 'ritmica')):
        r = R(T[k]); g = {'fases': pares(r), 'solos': pares(r)}; pares(r); pares(r)
        t = 0; g['mano'] = []
        for _ in range(r.u32()): t += r.v(); g['mano'].append((t, r.u8()))
        pares(r); g['difs'] = notas_dif(r, False)
        if r.i != len(T[k]): raise ValueError('%s: sobran %d bytes' % (nom, len(T[k]) - r.i))
        c[nom] = g
    r = R(T[6]); b = {'fases': pares(r)}; pares(r); pares(r); pares(r); b['fills'] = pares(r); pares(r); pares(r); pares(r)
    t = 0; b['anim'] = []
    for _ in range(r.u32()): t += r.v(); b['anim'].append((t, r.u8(), r.f32()))
    pares(r); pares(r); b['difs'] = notas_dif(r, True); c['bateria'] = b
    r = R(T[7]); v = {}
    t = 0
    for _ in range(r.u32()): t += r.v(); r.v(); r.u8()
    for _ in range(3): r.u32()
    v['fases'] = pares(r); v['otras'] = pares(r); r.u32()
    t = 0; v['letras'] = []
    for _ in range(r.u32()): t += r.v(); v['letras'].append((t, r.texto()))
    t = 0; ev = []
    for _ in range(r.u32()): t += r.v(); ev.append((t, r.u8()))
    if len(ev) != 2 * len(v['letras']): raise ValueError('voz: %d eventos para %d silabas' % (len(ev), len(v['letras'])))
    v['notas'] = [(ev[2 * i][0], ev[2 * i + 1][0], ev[2 * i][1] & 0x7f, bool(ev[2 * i + 1][1] & 0x80)) for i in range(len(v['letras']))]
    c['voz'] = v
    return c


# ---------------------------------------------------------------- MIDI
def vlq(n):
    out = [n & 0x7f]; n >>= 7
    while n: out.append((n & 0x7f) | 0x80); n >>= 7
    return bytes(reversed(out))


def pista(nombre, eventos):
    body = bytearray(b'\x00\xff\x03' + vlq(len(nombre)) + nombre.encode('latin1')); t = 0
    for tick, orden, datos in sorted(eventos, key=lambda e: (e[0], e[1])):
        body += vlq(tick - t) + datos; t = tick
    body += b'\x00\xff\x2f\x00'
    return b'MTrk' + struct.pack('>I', len(body)) + bytes(body)


def nota(ev, a, z, n, vel=100):
    ev.append((a, 1, bytes([0x90, n, vel]))); ev.append((max(z, a + 1), 0, bytes([0x80, n, 0])))


def texto(ev, tick, s, tipo=1):
    d = s.encode('latin1', errors='replace'); ev.append((tick, 2, b'\xff' + bytes([tipo]) + vlq(len(d)) + d))


class Reloj:
    """microsegundos <-> ticks con el mapa de tempo del chart."""
    def __init__(s, tempo, res):
        s.res = res; s.seg = []; us = 0.0; pt, pq = 0, tempo[0][1] if tempo else 500000
        for tk, q in tempo:
            us += (tk - pt) * pq / res; s.seg.append((tk, us, q)); pt, pq = tk, q
        if not s.seg: s.seg = [(0, 0.0, 500000)]
    def tick(s, us):
        tk, u0, q = s.seg[0]
        for x in s.seg:
            if x[1] <= us: tk, u0, q = x
            else: break
        return int(round(tk + (us - u0) * s.res / q))


GUITARRA = 0x3e   # bits 1-5
BASE = (60, 72, 84, 96)
CORTA = 60        # nota sin sustain: 1/32 a 480 ticks


def pista_guitarra(g, tk, nombre):
    ev = []
    for d, notas in enumerate(g['difs']):
        b = BASE[d]
        for t, m, sus in notas:
            a = tk(t); z = tk(t + sus) if sus else a + CORTA
            for f in range(5):
                if m >> (f + 1) & 1: nota(ev, a, z, b + f)
            if m & 0x80: pass                                            # tapping: va en la nota 104 (abajo)
            elif m & 0x40: nota(ev, a, a + 1, b + 5)                     # HOPO forzado
            else: nota(ev, a, a + 1, b + 6)                               # rasgueo forzado: el juego no deduce HOPO
    for t, l in g['fases']: nota(ev, tk(t), tk(t + l), 116)
    # tapping: tramos seguidos de notas con el bit 7 en experto (el mismo tramo para todas las dificultades)
    ex = g['difs'][3]; tramo = None
    for i, (t, m, sus) in enumerate(ex):
        if m & 0x80:
            fin = t + max(sus, 1)
            tramo = [t, fin] if tramo is None else [tramo[0], fin]
        elif tramo is not None:
            nota(ev, tk(tramo[0]), tk(tramo[1]) + 1, 104); tramo = None
    if tramo is not None: nota(ev, tk(tramo[0]), tk(tramo[1]) + 1, 104)
    return pista(nombre, ev)


def pista_bateria(b, tk):
    ev = []
    for d, notas in enumerate(b['difs']):
        base = BASE[d]
        for t, m, x in notas:
            a = tk(t); z = a + CORTA
            if m & 1: nota(ev, a, z, base)
            if m & 2: nota(ev, a, z, base + 1)
            for k, carril in enumerate((2, 3, 4)):                      # amarillo, azul, verde
                cym, tom = m >> (5 + k) & 1, m >> (2 + k) & 1
                if cym or tom:
                    nota(ev, a, z, base + carril)
                    if tom and not cym and d == 3: nota(ev, a, z, 110 + k)   # marcador de tom (lo no marcado es platillo)
    # los marcadores de tom valen para todas las dificultades en RB: se marcan los toms de cada dificultad
    for d in range(3):
        for t, m, x in b['difs'][d]:
            a = tk(t)
            for k in range(3):
                if m >> (2 + k) & 1 and not m >> (5 + k) & 1: nota(ev, a, a + CORTA, 110 + k)
    for t, l in b['fases']: nota(ev, tk(t), tk(t + l), 116)
    return pista('PART DRUMS', ev)


def pista_voz(v, tk, corte_us=700000):
    ev = []; notas = v['notas']; letras = v['letras']
    for (t0, t1, tono, liga), (tl, s) in zip(notas, letras):
        a = tk(t0); z = tk(t1)
        hablada = tono == 0
        n = tono if not hablada else 60
        while n < 36: n += 12
        while n > 84: n -= 12
        nota(ev, a, z, n)
        txt = s if s else '+'
        if hablada and txt != '+': txt += '#'
        texto(ev, a, txt, 5)
    # frases: se corta donde hay un silencio largo
    if notas:
        ini = notas[0][0]; prev_fin = notas[0][1]
        for t0, t1, _, _ in notas[1:]:
            if t0 - prev_fin > corte_us:
                nota(ev, tk(ini), tk(prev_fin) + 1, 105); ini = t0
            prev_fin = max(prev_fin, t1)
        nota(ev, tk(ini), tk(prev_fin) + 1, 105)
    for t, l in v['fases']: nota(ev, tk(t), tk(t + l), 116)
    return pista('PART VOCALS', ev)


def a_midi(c, largo_ms=None):
    """largo_ms: largo del audio; los pulsos de despues (el chart los sigue de largo) no van."""
    res = c['res']; R_ = Reloj(c['tempo'], res); tk = R_.tick
    t0 = []
    for tick, q in c['tempo']: t0.append((tick, 0, b'\xff\x51\x03' + q.to_bytes(3, 'big')))
    for tick, num, den in (c['compases'] or [(0, 4, 4)]):
        t0.append((tick, 0, b'\xff\x58\x04' + bytes([num, den.bit_length() - 1, 24, 8])))
    pistas = [pista('tempo', t0)]
    ev = []
    for t, primero in c['pulsos']:
        if largo_ms and t > largo_ms * 1000: break
        a = tk(t); nota(ev, a, a + 1, 12 if primero == 0 else 13)
    pistas.append(pista('BEAT', ev))
    ev = []
    for t, s in c['secciones']: texto(ev, tk(t), '[section %s]' % s.replace(' ', '_'), 1)
    pistas.append(pista('EVENTS', ev))
    pistas.append(pista_guitarra(c['guitarra'], tk, 'PART GUITAR'))
    pistas.append(pista_guitarra(c['ritmica'], tk, 'PART BASS'))
    pistas.append(pista_bateria(c['bateria'], tk))
    if c['voz']['notas']: pistas.append(pista_voz(c['voz'], tk))
    return b'MThd' + struct.pack('>IHHH', 6, 1, len(pistas), res) + b''.join(pistas)


# ---------------------------------------------------------------- audio
def _buscar_juego():
    """Stage Tour en las bibliotecas de Steam de esta PC (libraryfolders.vdf); una carpeta que no existe si no esta instalado."""
    import re, winreg
    nada = pathlib.Path('sin_stage_tour')
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: steam = pathlib.Path(winreg.QueryValueEx(k, 'SteamPath')[0])
        t = (steam / 'steamapps' / 'libraryfolders.vdf').read_text('utf8', 'replace')
    except OSError: return nada
    for b in [steam] + [pathlib.Path(x.replace('\\\\', '\\')) for x in re.findall(r'"path"\s+"([^"]+)"', t)]:
        d = b / 'steamapps' / 'common' / 'STAGE TOUR'
        if d.is_dir(): return d
    return nada


JUEGO = _buscar_juego()
# stem de Stage Tour -> archivo de Clone Hero (clonehero.GRUPO lo lleva al par de WoR). count-in (palillos) no va.
STEMS = {'guitar': 'guitar', 'bass': 'bass', 'drums': 'drums', 'vocals': 'vocals', 'song': 'song', 'keys': 'keys', 'crowd': 'crowd'}


def raiz_juego(carpeta=None):
    """Carpeta del Stage Tour instalado (la que tiene StageTour_Data): subiendo desde la cancion, si no la de siempre."""
    if carpeta is not None:
        for p in [pathlib.Path(carpeta).resolve(), *pathlib.Path(carpeta).resolve().parents]:
            if (p / 'StageTour_Data' / 'Plugins' / 'x86_64' / 'fmodstudio.dll').is_file(): return p
    if (JUEGO / 'StageTour_Data').is_dir(): return JUEGO
    raise ValueError('No encuentro Stage Tour instalado (hace falta su fmodstudio.dll para leer el audio).')


def nombres_fsb(path):
    with open(path, 'rb') as f:
        h = f.read(60)
        if h[:4] != b'FSB5': raise ValueError('el audio no es un banco FSB5')
        ver, n, sh, ns = struct.unpack_from('<4I', h, 4)
        f.seek(60 + sh); tabla = f.read(ns)
    out = []
    for i in range(n):
        o = struct.unpack_from('<I', tabla, i * 4)[0]; out.append(tabla[o:tabla.find(b'\0', o)].decode('utf-8'))
    return out


class FMOD:
    def __init__(self, raiz):
        carpeta = pathlib.Path(raiz) / 'StageTour_Data' / 'Plugins' / 'x86_64'
        self._dir = os.add_dll_directory(str(carpeta))
        self.dll = C.CDLL(str(carpeta / 'fmodstudio.dll')); self.sis = C.c_void_p()
        self.f('System_Create', [C.POINTER(C.c_void_p), C.c_uint], C.byref(self.sis), 0x20300)
        self.f('System_SetOutput', [C.c_void_p, C.c_int], self.sis, 2)                 # sin dispositivo de salida
        self.f('System_Init', [C.c_void_p, C.c_int, C.c_uint, C.c_void_p], self.sis, 32, 0, None)

    def f(self, nombre, tipos, *args):
        fn = getattr(self.dll, 'FMOD_' + nombre); fn.argtypes = tipos; fn.restype = C.c_int
        rc = fn(*args)
        if rc: raise RuntimeError('FMOD %s: error %d' % (nombre, rc))

    def stems(self, fsb, destino):
        """Escribe <stem>.wav (16 bits) de cada stem del banco. Devuelve {stem: (ruta, segundos)}."""
        import numpy as np
        nombres = nombres_fsb(fsb); out = {}
        snd = C.c_void_p(); P = C.c_void_p
        self.f('System_CreateSound', [P, C.c_char_p, C.c_uint, P, C.POINTER(P)], self.sis, str(fsb).encode('utf-8'), 0x100, None, C.byref(snd))
        try:
            for i, nom in enumerate(nombres):
                if nom not in STEMS: continue
                sub = P(); self.f('Sound_GetSubSound', [P, C.c_int, C.POINTER(P)], snd, i, C.byref(sub))
                fm = [C.c_int() for _ in range(4)]
                self.f('Sound_GetFormat', [P] + [C.POINTER(C.c_int)] * 4, sub, *[C.byref(x) for x in fm])
                hz = C.c_float(); pri = C.c_int(); self.f('Sound_GetDefaults', [P, C.POINTER(C.c_float), C.POINTER(C.c_int)], sub, C.byref(hz), C.byref(pri))
                largo = C.c_uint(); self.f('Sound_GetLength', [P, C.POINTER(C.c_uint), C.c_uint], sub, C.byref(largo), 4)   # PCMBYTES
                a, b = P(), P(); na, nb = C.c_uint(), C.c_uint()
                self.f('Sound_Lock', [P, C.c_uint, C.c_uint, C.POINTER(P), C.POINTER(P), C.POINTER(C.c_uint), C.POINTER(C.c_uint)], sub, 0, largo.value, C.byref(a), C.byref(b), C.byref(na), C.byref(nb))
                try:
                    raw = C.string_at(a.value, na.value) + (C.string_at(b.value, nb.value) if nb.value else b'')
                finally:
                    self.f('Sound_Unlock', [P, P, P, C.c_uint, C.c_uint], sub, a, b, na, nb)
                canales = fm[2].value; formato = fm[1].value
                if formato == 2: pcm = np.frombuffer(raw, '<i2')
                elif formato == 5: pcm = (np.clip(np.frombuffer(raw, '<f4'), -1, 1) * 32767).astype('<i2')
                else: raise ValueError('formato PCM %d sin soporte' % formato)
                ruta = pathlib.Path(destino) / (STEMS[nom] + '.wav')
                with wave.open(str(ruta), 'wb') as w:
                    w.setnchannels(canales); w.setsampwidth(2); w.setframerate(int(round(hz.value))); w.writeframes(pcm.tobytes())
                out[nom] = (ruta, len(pcm) / canales / hz.value)
        finally:
            self.f('Sound_Release', [P], snd)
        return out

    def cerrar(self):
        try: self.f('System_Release', [C.c_void_p], self.sis)
        except Exception: pass


_FMOD = {}


def fmod(raiz):
    raiz = str(raiz)
    if raiz not in _FMOD: _FMOD[raiz] = FMOD(raiz)
    return _FMOD[raiz]


# ---------------------------------------------------------------- carpeta de la cancion
def es_cancion(carpeta):
    c = pathlib.Path(carpeta)
    return all((c / n).is_file() for n in ('song.json', 'chart.stct', 'audio.native'))


def song_ini(meta, cid):
    s, ch = meta.get('Song', {}), meta.get('Chart', {})
    genero = s.get('Genre') or ['Rock']
    lineas = ['[Song]', 'name = %s' % s.get('Name', cid), 'artist = %s' % s.get('Artist', ''), 'album = %s' % s.get('Album', ''),
              'year = %s' % s.get('Year', ''), 'genre = %s' % (genero[0] if isinstance(genero, list) else genero),
              'charter = %s' % ', '.join(ch.get('Author') or []), 'song_length = %d' % int(s.get('SongLength', 0)),
              'preview_start_time = %d' % int(ch.get('PreviewStart', 0)), 'delay = 0', 'studio_lipsync = rb3', '']
    return '\r\n'.join(lineas)


def preparar(carpeta, destino):
    """Deja en destino la cancion como una de Clone Hero (notes.mid, song.ini, stems WAV, album.png). Devuelve (meta, stems)."""
    c = pathlib.Path(carpeta); d = pathlib.Path(destino); d.mkdir(parents=True, exist_ok=True)
    meta = json.loads((c / 'song.json').read_text(encoding='utf8'))
    ch = leer((c / 'chart.stct').read_bytes())
    (d / 'notes.mid').write_bytes(a_midi(ch, meta.get('Song', {}).get('SongLength')))
    (d / 'song.ini').write_bytes(song_ini(meta, c.name).encode('utf8'))
    if (c / 'album.png').is_file(): shutil.copyfile(c / 'album.png', d / 'album.png')
    st = fmod(raiz_juego(c)).stems(c / 'audio.native', d)
    if not st: raise ValueError('el banco de audio de Stage Tour no trae stems conocidos')
    return meta, st


def info(carpeta, temp):
    """Mismo diccionario que clonehero.info(), con la seccion y el cantante de Stage Tour para el song.ini de WoR."""
    import clonehero
    temp = pathlib.Path(temp); ch = temp / 'stagetour'
    shutil.rmtree(ch, ignore_errors=True)
    meta, st = preparar(carpeta, ch)
    d = clonehero.info(ch, temp / 'info')
    s = meta.get('Song', {})
    d['id'] = ''.join(c for c in pathlib.Path(carpeta).name.lower() if c.isascii() and c.isalnum())[:40] or d['id']
    d['origen'] = 'Stage Tour'; d['categoria'] = 'stagetour'
    d['cantante'] = 'female' if str(s.get('VocalGender', '')).lower() == 'female' else 'male'
    if (pathlib.Path(carpeta) / 'lipsync.bin').is_file():                  # el lipsync del propio Stage Tour (rb3_face.lipsync_stagetour)
        d['lipsync_stagetour'] = str(pathlib.Path(carpeta) / 'lipsync.bin')
    return d
