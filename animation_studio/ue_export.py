"""Exportar para GHWoR: Ultimate Edition (recompilacion de ElGuslml).

Ese juego lee las canciones propias como contenido descargable de WoR: una carpeta por cancion en
<perfil>\\0000000000000000\\41560883\\00000002\\<carpeta>, con los mismos ocho archivos que trae un paquete de la consola:
  bdlc<N>_song.pak.xen                  la cancion (chart, camaras, luces, animaciones, lipsync): la misma que arma rb3_pak, con el nombre dlc<N>
  adlc<N>_1/_2/_3/_preview.fsb.xen      el audio, cifrado con el nombre sin la 'a'
  cdl<N>.pak.xen, cdl<N>_text.pak.xen   el indice: lista de canciones, sus datos y los textos en cinco idiomas
  cmanifest_<clave>.pak.xen             el manifiesto; <clave> sale del NOMBRE DE LA CARPETA (si se la renombra, el juego no la reconoce)
  song.ini                              no es del juego: con el se reabre la cancion en el Studio (mod_abierto)
El launcher de ese juego junta los indices de todos los paquetes antes de cada partida, asi que no hay que tocar qb.pak ni otros archivos.

Las animaciones que WoR no trae (World Tour y Rock Band 3 usadas como loop de fondo) las instalan mods nuestros que ese juego no tiene, y sin ellas
se cae al cargar: se cambian por loops propios de WoR y se avisa cuantas fueron. Los clips y momentos llevan sus animaciones dentro de la cancion.
"""
import copy, pathlib, re, shutil, struct, tempfile

import rb3_pak
from rb3_pak import QB, QS_LANG_EXT, key, qbfile, standalone

TITULO = '41560883'
EXE = 'GHWoRRecomp.exe'
T_INT, T_FLOAT, T_STR, T_KEY, T_QS, T_STRUCT, T_ARR = 0x10100, 0x10200, 0x10300, 0x10d00, 0x11c00, 0x10a00, 0x10c00
CAB = bytes.fromhex('000000000000001c1c' + '00' * 19)        # cabecera de un QB (qbfile.write pone los tamanos)
PARTES = ('_1', '_2', '_3', '_preview')


# ---------------------------------------------------------------- lugares
def carpeta_dlc(juego):
    """Carpeta de contenido de una instalacion (la que tiene GHWoRRecomp.exe); None si no es una instalacion."""
    j = pathlib.Path(juego)
    if not (j / EXE).is_file(): return None
    return j / 'userdata' / '0000000000000000' / TITULO / '00000002'


def juego_por_defecto():
    """La primera instalacion que haya en los discos, se llame como se llame su carpeta; None si no hay."""
    import string
    for d in (pathlib.Path(x + ':/') for x in string.ascii_uppercase if x > 'B'):
        for c in (d, d / 'Games', d / 'Juegos', d / 'Program Files', d / 'Program Files (x86)'):
            try: p = next((p for p in c.iterdir() if (p / EXE).is_file()), None)
            except OSError: continue
            if p is not None: return p
    return None


def juego_instalado(ajustes):
    """La instalacion elegida la ultima vez, si sigue ahi; si no, la copia de la que lee el Studio (cuando es de Ultimate Edition) o la que se encuentre sola; '' si no hay."""
    import juego
    from fuentes_ue import instalacion
    for d in (ajustes.get('root'), juego.raiz(), ajustes.get('ue_juego')):
        ue = instalacion(d)
        if ue: return str(ue)
        if d and carpeta_dlc(d): return str(d)
    return str(juego_por_defecto() or '')


# ---------------------------------------------------------------- nombres
def numero(sid):
    """Numero de la cancion: siempre el mismo para el mismo custom (al volver a exportar se pisa), de diez cifras y entero positivo de 32 bits."""
    return 1_000_000_000 + key('ghworstudio_' + sid.lower()) % 700_000_000


def clave_de_carpeta(nombre):
    return key(''.join(c if c.isascii() and c.isalnum() else '_' for c in nombre.lower()[:42]))


def nombre_de_carpeta(sid):
    return ('studio_' + re.sub(r'[^a-z0-9]', '_', sid.lower()))[:42]


# ---------------------------------------------------------------- indice y manifiesto
def _st(items): return ('struct', 0x100, items, 0)
def _arr(t, items): return ('array', t, items, None, 0)


def datos_cancion(info):
    """Los datos de la lista de canciones; un custom reabierto los trae en su song.ini."""
    ini = {}
    for l in (info.get('ini') or '').splitlines() if info.get('mod') else rb3_pak.song_ini(info, 'x').splitlines():
        if '=' in l and not l.strip().startswith(';'): k, v = l.split('=', 1); ini[k.strip().lower()] = v.strip()
    return ini


def _entero(v, d):
    try: return int(float(v))
    except (TypeError, ValueError): return d


def indice(n, ini, duracion_s):
    """(cdl<N>.pak.xen, cdl<N>_text.pak.xen)"""
    nombre = 'dlc%d' % n; S = key(nombre); doc = key('cdl%d_text.qb' % n)
    textos = {'title': ini.get('title') or ini.get('name') or nombre, 'artist': ini.get('artist', ''), 'album_title': ini.get('album', '')}
    qs = {c: key('%s_%s' % (nombre, c)) for c in textos}
    dif = lambda c: max(0, min(7, _entero(ini.get(c + '_tier'), 4)))
    sonido = lambda c: (T_STR, key(c), ini.get(c, 'ModernRock').encode('latin1', 'replace'))
    props = [(T_KEY, key('checksum'), S), (T_STR, key('name'), nombre.encode()), (T_QS, key('title'), qs['title']), (T_QS, key('artist'), qs['artist']),
             (0x11a00, key('artist_text'), key(ini.get('artisttext', 'artist_text_by'))), (T_INT, key('original_artist'), _entero(ini.get('originalartist'), 1)),
             (T_INT, key('year'), _entero(ini.get('year'), 2010)), (T_QS, key('album_title'), qs['album_title']),
             (T_KEY, key('singer'), key(ini.get('singer', 'male'))), (T_KEY, key('genre'), key(ini.get('genre', 'Rock'))),
             (T_INT, key('leaderboard'), 0), (T_INT, key('duration'), int(duracion_s)), (T_INT, key('flags'), 0), (T_INT, key('double_kick'), 0),
             (T_INT, key('thin_fretbar_8note_params_low_bpm'), 1), (T_INT, key('thin_fretbar_8note_params_high_bpm'), 180),
             (T_INT, key('thin_fretbar_16note_params_low_bpm'), 1), (T_INT, key('thin_fretbar_16note_params_high_bpm'), 120)]
    props += [(T_INT, key(c + '_difficulty_rating'), dif(c)) for c in ('guitar', 'bass', 'drums', 'vocals', 'band')]
    props += [sonido(c) for c in ('snare', 'kick', 'hihat', 'cymbal', 'tom1', 'tom2', 'drum_kit')]
    props += [(T_STR, key('countoff'), b'Sticks_Huge'), (T_FLOAT, 0xe84dcba8, 0x3f000000), (T_FLOAT, key('overall_song_volume'), 0)]   # 0xe84dcba8 = 0,5 en todos los paquetes
    qb = qbfile.write(CAB, [(0x200c00, key('gh6_dlc_songlist'), doc, _arr(0x10d00, [S]), False),
                            (0x200a00, key('gh6_dlc_songlist_props'), doc, _st([(T_STRUCT, S, _st(props))]), False)])
    utf = lambda s: b'\xff\xfe' + s.encode('utf-16-le')
    lineas = utf(''.join('%08x "\\L%s"\n' % (qs[c], t.replace('"', "'").replace('\n', ' ')) for c, t in textos.items()) + '\n\n')
    e_txt = key('download_songlist'); e_cdl = 0x0179eac5     # la segunda es igual en todos los paquetes
    filas_t = [((QB, 0, 0, 0, doc, e_txt, 0, 0), qb)]; filas_c = [((QB, 0, 0, 0, key('cdl%d.qb' % n), e_cdl, 0, 0), CAB)]
    for i, ext in enumerate(QS_LANG_EXT):
        filas_c.append(((ext, 0, 0, 0, key('cdl%d.qs%d' % (n, i)), e_cdl, 0, 0), utf('\n\n\n')))
        filas_t.append(((ext, 0, 0, 0, key('cdl%d_text.qs%d' % (n, i)), e_txt, 0, 0), lineas))
    return standalone(filas_c), standalone(filas_t)


def manifiesto(n, carpeta):
    """(nombre del archivo, bytes)"""
    k = clave_de_carpeta(carpeta); doc = key('cmanifest_%x.qb' % k)
    paquete = _st([(T_ARR, key('package_name_checksums'), _arr(0x10d00, [k])), (T_KEY, key('format'), 0x60a7806a),
                   (T_STR, 0x691b4a65, b'cdl%d' % n), (T_ARR, key('songs'), _arr(0x10100, [n]))])
    qb = qbfile.write(CAB, [(0x200100, 0xe57c7c6d, doc, 2, False), (0x200100, 0x53a97911, doc, 0, False),
                            (0x200c00, key('dlc_manifest'), doc, _arr(0x10a00, [paquete]), False)])
    return 'cmanifest_%x.pak.xen' % k, standalone([((QB, 0, 0, 0, doc, 0xb2a7df81, 0, 0), qb)])


# ---------------------------------------------------------------- exportar
def exportar(info, plantilla, destino, sid, plan):
    """Escribe <destino>\\studio_<sid>. Se arma al lado y recien al final reemplaza a la anterior. Devuelve (carpeta, estadisticas)."""
    import audio_fsb
    destino = pathlib.Path(destino); destino.mkdir(parents=True, exist_ok=True)
    n = numero(sid); nombre = 'dlc%d' % n; carpeta = nombre_de_carpeta(sid)
    plan = copy.deepcopy(plan); sin_escenas = len(plan.pop('escenas', None) or []) + len(plan.pop('efectos', None) or []); plan.pop('tomas_escena', None)          # las escenas de video van solo con la cancion en la carpeta Mods
    pak, est, _ = rb3_pak.construir(info, plantilla, nombre, plan)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='.studio_', dir=destino))
    try:
        (tmp / ('b%s_song.pak.xen' % nombre)).write_bytes(pak)
        if info.get('mod'):
            import mod_abierto
            musica = mod_abierto.musica(info['mod'])
            for p in PARTES:
                f = next((x for x in musica.glob('*.fsb.xen') if x.name.lower().endswith(p + '.fsb.xen')), None)
                if f is None: raise ValueError('Al custom le falta el audio %s.fsb.xen' % p)
                audio_fsb.transform(f, tmp / ('a%s%s.fsb.xen' % (nombre, p)), 'a%s%s.fsb.xen' % (nombre, p))
        else:
            import rb3_audio
            rb3_audio.convertir(info, tmp, nombre)
            for p in PARTES: (tmp / ('%s%s.fsb.xen' % (nombre, p))).rename(tmp / ('a%s%s.fsb.xen' % (nombre, p)))
        ini = datos_cancion(info)
        a, t = indice(n, ini, int(est.get('duracion_ms', 0)) // 1000)
        (tmp / ('cdl%d.pak.xen' % n)).write_bytes(a); (tmp / ('cdl%d_text.pak.xen' % n)).write_bytes(t)
        nm, m = manifiesto(n, carpeta); (tmp / nm).write_bytes(m)
        txt = info['ini'] if info.get('mod') else rb3_pak.song_ini(info, sid)
        (tmp / 'song.ini').write_text(rb3_pak.ini_con_adelanto(txt, est.get('adelanto_cortes', 0), plan.get('mom_recortes', [])), encoding='utf8')
        d = destino / carpeta
        if d.exists(): shutil.rmtree(d)                          # solo la de esta misma cancion, escrita por el Studio
        tmp.rename(d)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    est['nombre'] = nombre; est['sin_escenas'] = sin_escenas
    return d, est


# ---------------------------------------------------------------- customs ya hechos


