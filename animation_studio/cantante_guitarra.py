"""Mod 'Cantante con guitarra': la guitarra del cantante se ve solo en las canciones marcadas en el Studio.

La banda de WoR es persistente: el modelo se arma una vez. Por eso:
  a1e6a6e3  true si la cancion esta marcada (el juego ya lo usa para las poses de espera y de final del cantante con guitarra)
  d12a5385  el cantante se arma con 7ae6e178 (guitarra + microfono, variante del propio juego) y las piezas de guitarra nacen ocultas
  59ffaac9  al preparar cada cancion muestra las piezas si esta marcada y las oculta si no
La parte sigue siendo Vocals: pasarle f431a5cb a d266db62 da 'ASSERT: unknown instrument' (logs 224 y 226).
"""
import json, pathlib, pickle, struct, sys
AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))

ARCHIVO, SCRIPT = 0x7c805a10, 0xa1e6a6e3
NOMBRE = 'Cantante con guitarra'


def _key(s):
    from qblib import key
    return key(s)


def _script_nuevo():
    c = __import__('datos_juego').cache() / 'cantante_guitarra_script.pkl'
    if c.is_file(): return pickle.load(open(c, 'rb'))
    r = _armar_script(); pickle.dump(r, open(c, 'wb')); return r


def _armar_script():
    import qbfile
    from qblib import files, lzss
    from qbtok import tokens
    import mk_mod_log as M
    q = next(q for fn, q in files(str(__import__('juego').datos() / 'pak' / 'qb.pak.xen'), str(__import__('juego').datos() / 'pak' / 'qb.pab.xen')) if fn == ARCHIVO)
    head, secs = qbfile.read(q); s = next(x for x in secs if x[1] == SCRIPT)
    _, crc, us, data = s[3]; b = lzss(data, us) if len(data) != us else bytes(data)
    T = tokens(b)
    ret = next((p, e) for p, t, e in T if t == 0x29)                 # 'return { true }' original: 29 + estructura 4A
    est = next((p, e) for p, t, e in T if t == 0x4A and p > ret[0]); bloque_true = b[est[0]:est[1]]
    K = lambda n: b'\x16' + struct.pack('<I', n if isinstance(n, int) else _key(n))
    pre = K(0x542449ae) + b'\x01'                                      # playlist_getcurrentsong
    cond = K(0xdeef04cd) + K(0x90fec815) + b'\x07\x4b' + K('vocalist_guitar_songs') + b'\x2d' + K(0x03a17838) + b'\x01'   # StructureContains structure = * vocalist_guitar_songs <current_song>
    pos = 1; ins = bytearray(pre); p_if = len(ins); ins += b'\x47\x00\x00' + cond
    while (pos + len(ins) + 1) % 4 != est[0] % 4: ins += b'\x01'      # la estructura 4A va con la misma alineacion que la original
    ins += b'\x29' + bloque_true + b'\x01'; p_endif = len(ins); ins += b'\x28\x01'
    while len(ins) % 4: ins += b'\x01'
    struct.pack_into('<H', ins, p_if + 1, p_endif - p_if)            # el if salta al endif si no esta
    nb = M.insertar(b, pos, bytes(ins))
    n = list(s); n[3] = ('script', crc, len(nb), nb)
    return tuple(n) if isinstance(s, tuple) else n




PIEZAS = (0xb9bd6a37, 0x4204b7d6, 0xc5e69719, 0x7d1e55a0, 0x725387c7, 0x61c7198c, 0xd1c76185, 0x1db27b3f, 0xbd1ed4e3, 0x901b46f9)          # filtro 667c5d95 / Guitar
OCULTAR, MOSTRAR = 0xe48fd084, 0x07d0c128          # metodos del musico, los mismos de f6af8054 / 01ee92bc


def _crear_nuevo():
    c = __import__('datos_juego').cache() / 'cantante_guitarra_crear.pkl'
    if c.is_file(): return pickle.load(open(c, 'rb'))
    r = _armar_crear(); pickle.dump(r, open(c, 'wb')); return r


def _prep_nuevo():
    c = __import__('datos_juego').cache() / 'cantante_guitarra_prep.pkl'
    if c.is_file(): return pickle.load(open(c, 'rb'))
    r = _armar_prep(); pickle.dump(r, open(c, 'wb')); return r


def _vanilla(archivo, script):
    import qbfile
    from qblib import files, lzss
    q = next(q for fn, q in files(str(__import__('juego').datos() / 'pak' / 'qb.pak.xen'), str(__import__('juego').datos() / 'pak' / 'qb.pab.xen')) if fn == archivo)
    s = next(x for x in qbfile.read(q)[1] if x[1] == script)
    _, crc, us, data = s[3]
    return s, crc, (lzss(data, us) if len(data) != us else bytes(data))


def _K(n): return b'\x16' + struct.pack('<I', n if isinstance(n, int) else _key(n))
def _local(n): return b'\x2d' + _K(n)


def _si(cond, cuerpo, sino=None):
    """if cond / cuerpo [/ else / sino] / endif: cada desplazamiento se cuenta desde su propio campo."""
    b = bytearray(b'\x47\x00\x00' + cond + b'\x01' + cuerpo)
    if sino is None: struct.pack_into('<H', b, 1, len(b))          # cae despues del endif, como los del juego
    else:
        e = len(b); b += b'\x48\x00\x00\x01'
        struct.pack_into('<H', b, 1, e + 3 - 1); b += sino
        struct.pack_into('<H', b, e + 1, len(b) - e)
    return bytes(b + b'\x28\x01')


def _es_voz(var): return b'\x0e' + _local(var) + b'\x07' + _K('Vocals') + b'\x0f'
def _piezas(metodo): return b''.join(_local('name') + b'\x42' + _K(metodo) + _K(p) + b'\x01' for p in PIEZAS)


def _poner(d, pos, ins):
    """Inserta antes del token que esta en pos. Un salto que caia justo ahi pasa a correr lo insertado."""
    from mk_camaras_fieles import piezas, saltos
    assert pos in {a for a, _, _ in piezas(d)}, 'no es principio de token'
    ins += b'\x01' * (-len(ins) % 4)          # los struct van alineados a 4
    b = bytearray(d[:pos] + ins + d[pos:]); n = len(ins)
    for campo, base, destino in saltos(d):
        c = campo + n if campo >= pos else campo
        struct.pack_into('<H', b, c, (destino + n if destino > pos else destino) - c)
    return bytes(b)


def _unico(d, ancla):
    assert d.count(ancla) == 1, 'el script no es el esperado'
    return d.index(ancla)


def _armar_crear():
    s, crc, b = _vanilla(ARCHIVO_CREAR, SCRIPT_CREAR)
    # al final, despues de que el juego ya oculto el microfono de los que no cantan (7b4b2258)
    llamada = _unico(b, _K(0x84baaaa2))
    from mk_camaras_fieles import piezas
    pos = max(a for a, t, _ in piezas(b) if t == 0x47 and a < llamada)
    b = _poner(b, pos, _si(_es_voz('instrument'), _piezas(OCULTAR)))
    ancla = _K('cas_instrument') + b'\x07' + _local('instrument') + b'\x01'
    b = _poner(b, _unico(b, ancla) + len(ancla), _si(_es_voz('instrument'), _local('cas_instrument') + b'\x07' + _K(0x7ae6e178) + b'\x01'))
    return type(s)([*s[:3], ('script', crc, len(b), b), *s[4:]])


def _armar_prep():
    s, crc, b = _vanilla(ARCHIVO_PREP, SCRIPT_PREP)
    pos = _unico(b, _local('stored_character_index') + b'\x07')
    b = _poner(b, pos, _si(_es_voz('part'), _si(_K(SCRIPT), _piezas(MOSTRAR), _piezas(OCULTAR))))
    return type(s)([*s[:3], ('script', crc, len(b), b), *s[4:]])


ARCHIVO_CREAR, SCRIPT_CREAR = 0xe9d2113e, 0xd12a5385          # create_band_member
ARCHIVO_PREP, SCRIPT_PREP = 0x7c805a10, 0x59ffaac9          # persistent_band_prepare_for_song


def carpeta_mods():
    import personajes
    return pathlib.Path(personajes.carpeta_mods() or 'sin_mods')


def carpeta_del_mod(mods=None):
    """El mod vive en Mods/System."""
    m = pathlib.Path(mods or carpeta_mods())
    return m / NOMBRE if (m / NOMBRE).is_dir() else m / 'System' / NOMBRE


def activado(mods=None):
    import re
    try: return bool(re.search(r'(?im)^\s*enabled\s*=\s*1', (carpeta_del_mod(mods) / 'mod.ini').read_text(encoding='utf8')))
    except OSError: return False          # un mod de scripts nuevo nace apagado


def generar(canciones, mods=None):
    """Escribe el mod con la lista de canciones (ids) cuyo cantante lleva guitarra."""
    prendido = activado(mods); out = carpeta_del_mod(mods); out.mkdir(parents=True, exist_ok=True)
    items = [(68864, 0, _key(c)) for c in sorted(set(canciones))] or [(68864, 0, _key('ninguna'))]
    ops = [('add_section', ARCHIVO, (2099712, _key('vocalist_guitar_songs'), ARCHIVO, ('struct', 256, items, 0), False)),
           ('replace_section', ARCHIVO, _script_nuevo()), ('replace_section', ARCHIVO_CREAR, _crear_nuevo()),
           ('replace_section', ARCHIVO_PREP, _prep_nuevo())]
    pickle.dump(ops, open(out / 'qb.delta', 'wb'))
    (out / 'canciones.json').write_text(json.dumps(sorted(set(canciones)), indent=1), encoding='utf8')
    (out / 'mod.ini').write_text('[Mod]\nname = %s\npriority = 80\nenabled = %d\n' % (NOMBRE, prendido), encoding='utf8')
    return out


def lista(mods=None):
    try: return json.loads((carpeta_del_mod(mods) / 'canciones.json').read_text(encoding='utf8'))
    except Exception: return []


def marcar(sid, si=True, mods=None):
    l = set(lista(mods))
    if si: l.add(sid)
    else: l.discard(sid)
    return generar(l, mods)


if __name__ == '__main__':
    print(marcar(sys.argv[1], sys.argv[2:] != ['no']))
