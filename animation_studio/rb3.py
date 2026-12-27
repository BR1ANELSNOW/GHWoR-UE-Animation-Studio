"""Lector de canciones de Rock Band 3 (paquete CON/STFS): dta, MIDI y audio MOGG."""
import collections, pathlib, re, struct, subprocess, sys, shutil, os

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'vendor'))
import stfs


def extraer(paquete, destino):
    """Extrae el paquete; devuelve la carpeta de la cancion (songs/<id>)."""
    s = stfs.Stfs(str(paquete))
    for e in s.entradas(): s.extraer(e, str(destino))
    songs = pathlib.Path(destino) / 'songs'
    if not songs.is_dir():
        if any(pathlib.Path(destino).glob('*_song.pak.xen')):
            raise ValueError('Este paquete ya es una canción de Warriors of Rock (trae el pak y el audio del juego), no una de Rock Band. '
                             'Instalalo desde la pestaña DLC / Customs del launcher.')
        raise ValueError('el paquete no tiene carpeta songs/<id>: no es una canción de Rock Band')
    for d in songs.iterdir():
        if d.is_dir(): return d
    raise ValueError('el paquete no tiene carpeta songs/<id>')


# ---- dta (s-expresiones)
def tokenizar(t):
    t = re.sub(r';[^\n]*', '', t)
    return re.findall(r'"[^"]*"|\(|\)|[^\s()]+', t)


def parsear(tokens, i=0):
    out = []
    while i < len(tokens):
        k = tokens[i]
        if k == '(':
            sub, i = parsear(tokens, i + 1); out.append(sub)
        elif k == ')': return out, i + 1
        else: out.append(k.strip('"') if k.startswith('"') else k.strip(chr(39))); i += 1
    return out, i


def dta(ruta):
    raw = pathlib.Path(ruta).read_bytes()
    if raw[:3] == bytes([0xef, 0xbb, 0xbf]): raw = raw[3:]
    t = raw.decode('latin1')
    arbol, _ = parsear(tokenizar(t))
    return arbol[0] if arbol and isinstance(arbol[0], list) else arbol


def campo(nodo, nombre):
    for x in nodo:
        if isinstance(x, list) and x and x[0] == nombre: return x[1:] if len(x) > 2 else (x[1] if len(x) > 1 else None)
    return None


# ---- MIDI
def varint(d, p):
    v = 0
    while True:
        b = d[p]; p += 1; v = (v << 7) | (b & 0x7f)
        if not b & 0x80: return v, p


def midi(ruta):
    d = pathlib.Path(ruta).read_bytes()
    fmt, n, div = struct.unpack('>HHH', d[8:14]); p = 14; pistas = []
    for _ in range(n):
        l = struct.unpack('>I', d[p + 4:p + 8])[0]; body = d[p + 8:p + 8 + l]; p += 8 + l
        q = 0; t = 0; run = 0; ev = []; name = ''
        while q < len(body):
            dt, q = varint(body, q); t += dt; b = body[q]
            if b == 0xff:
                typ = body[q + 1]; ln, q2 = varint(body, q + 2); data = body[q2:q2 + ln]; q = q2 + ln
                if typ == 3 and not name: name = data.decode('latin1')
                ev.append((t, 'meta', typ, data))
            elif b in (0xf0, 0xf7):
                ln, q2 = varint(body, q + 1); q = q2 + ln
            else:
                if b & 0x80: run = b; q += 1
                st = run & 0xf0; ch = run & 0x0f
                if st in (0xc0, 0xd0): ev.append((t, 'prog', run, body[q])); q += 1
                else: ev.append((t, 'note' if st in (0x80, 0x90) else 'cc', run, body[q], body[q + 1])); q += 2
        pistas.append((name, ev))
    return div, pistas


def tempos(pistas):
    # Un tick = un tempo: el ultimo del archivo. Antes sorted(set(...)) dejaba el 500000 por defecto DESPUES del tempo real del
    # tick 0 cuando este era menor (cancion de mas de 120 BPM) y ganaba el de relleno: notas corridas hasta el primer cambio.
    out = {}
    for name, ev in pistas:
        for e in ev:
            if e[1] == 'meta' and e[2] == 0x51: out[e[0]] = struct.unpack('>I', b'\0' + e[3])[0]
        if out: break
    out.setdefault(0, 500000)
    return sorted(out.items())


def ticks_a_ms(t, div, mapa):
    ms = 0.0; ult = 0; us = 500000
    for tt, u in mapa:
        if tt >= t: break
        ms += (tt - ult) * us / div / 1000.0; ult = tt; us = u
    return ms + (t - ult) * us / div / 1000.0


DIFICULTAD = {0: 'Fácil', 1: 'Medio', 2: 'Difícil', 3: 'Experto'}


def resumen_pista(name, ev):
    notas = [e for e in ev if e[1] == 'note' and (e[2] & 0xf0) == 0x90 and e[4] > 0]
    textos = [e for e in ev if e[1] == 'meta' and e[2] in (1, 5)]
    por = collections.Counter()
    if name in ('PART GUITAR', 'PART BASS', 'PART DRUMS', 'PART KEYS'):
        base = {0: 60, 1: 72, 2: 84, 3: 96}
        for e in notas:
            for dif, b in base.items():
                if b <= e[3] <= b + 4: por[DIFICULTAD[dif]] += 1
    elif name == 'PART VOCALS': por['Notas de voz'] = sum(1 for e in notas if 36 <= e[3] <= 84); por['Frases'] = sum(1 for e in notas if e[3] in (105, 106))
    return dict(nombre=name, notas=len(notas), eventos_texto=len(textos), por_dificultad=dict(por))


def venue(pistas):
    """Eventos de camara y luces de la pista VENUE y de EVENTS: [(tick, texto)]."""
    out = []
    for name, ev in pistas:
        if name in ('VENUE', 'EVENTS'):
            for e in ev:
                if e[1] == 'meta' and e[2] in (1, 5):
                    out.append((e[0], name, e[3].decode('latin1').strip()))
    return out


# ---- audio
def mogg_a_ogg(mogg, destino):
    """Saca el .ogg de un .mogg (descifrado propio en rb3_mogg, sin programas externos)."""
    import rb3_mogg
    return rb3_mogg.a_ogg(mogg, destino)


def canales(dta_nodo):
    """{instrumento: [canales]} segun el dta."""
    tr = None
    song = next((x for x in dta_nodo if isinstance(x, list) and x and x[0] == 'song'), None)
    if not song: return {}
    for x in song:
        if isinstance(x, list) and x and x[0] == 'tracks': tr = x[1]
    out = {}
    if tr:
        for par in tr:
            if isinstance(par, list) and len(par) == 2:
                v = par[1]; out[par[0]] = [int(a) for a in v] if isinstance(v, list) else [int(v)]
    return out


def info(carpeta):
    """Todo lo que se puede decir de la cancion extraida."""
    c = pathlib.Path(carpeta); sid = c.name
    nodo = dta(c.parent / 'songs.dta')
    midi_f = next(c.glob('*.mid')); div, pistas = midi(midi_f); mapa = tempos(pistas)
    d = dict(id=sid, nombre=campo(nodo, 'name'), artista=campo(nodo, 'artist'), anio=campo(nodo, 'year_released'), genero=campo(nodo, 'genre'),
             album=campo(nodo, 'album_name'), longitud_ms=campo(nodo, 'song_length'), canales=canales(nodo), div=div, tempos=mapa,
             pistas=[resumen_pista(n, e) for n, e in pistas], venue=venue(pistas), mid=str(midi_f),
             mogg=str(next(c.glob('*.mogg'), '')), milo=str(next((c / 'gen').glob('*.milo_xbox'), '')), dta=nodo)
    d['bpm'] = round(60e6 / mapa[0][1], 2) if mapa else 0
    return d


if __name__ == '__main__':
    import json, tempfile
    t = pathlib.Path(tempfile.mkdtemp()); car = extraer(sys.argv[1], t); i = info(car); i.pop('dta')
    print(json.dumps({k: v for k, v in i.items() if k not in ('venue',)}, indent=1, default=str)[:3000]); print(len(i['venue']), i['venue'][:15])
