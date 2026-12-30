"""Abre en el editor un custom YA convertido por el Studio (carpeta de Mods con song.ini + Content\\a<id>_song.pak.xen), sin la cancion original.

Todo sale del propio pak: el chart del .note, los textos del .qs, las camaras del .perf, los loops de banda / lipsync / camaras propias del qb de
eventos y las animaciones .ska incluidas. El audio se conserva tal cual (los .fsb.xen ya hechos) y para escucharlo en el editor se mezcla desde ellos.
"""
import re
import math, pathlib, struct, sys

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import chnk, qbfile, rb3_chart, rb3_pak, camaras as CM
from qblib import key

SKA = key('.ska')
LOOP, CARA = 0x0da14a2e, 0x7166b360
U = lambda v: v & 0xffffffff


def nombres_secciones():
    n = ['fretbar', 'timesig', 'guitarmarkers', 'vocals', 'vocalphrase', 'vocalfreeform', 'vocalstarpower', 'vocallyrics', 'vocalsmarkers', 'bandmoment']
    for d in rb3_chart.DIFS:
        n.append(d + 'drumfill')
        for inst in ('guitar', 'bass', 'drums', 'keys'): n += [inst + d + 'instrument', inst + d + 'starpower', inst + d + 'tapping']
    return {key(x): x for x in n}


def campos_de(st): return {i: v for t, i, v in st[2]} if isinstance(st, tuple) and st and st[0] == 'struct' else {}


def skas_dur(data):
    """Duracion en ms de un .ska (cabecera WoR: segundos como float en el byte 0x28)."""
    try: return int(struct.unpack_from('>f', data, 0x28)[0] * 1000)
    except Exception: return 4000


def leer_ini(ruta):
    d = {}
    for ln in pathlib.Path(ruta).read_text(encoding='utf8', errors='replace').splitlines():
        if '=' in ln and not ln.lstrip().startswith(('[', ';', '#')): k, v = ln.split('=', 1); d[k.strip().lower()] = v.strip()
    return d


def pak_ue(carpeta):
    """La cancion de una carpeta exportada para Ultimate Edition (ue_export: los ocho archivos del paquete y el song.ini), o None."""
    return next(pathlib.Path(carpeta).glob('bdlc*_song.pak.xen'), None)


def musica(carpeta):
    """Donde estan los .fsb.xen de un custom: Content\\MUSIC, o la misma carpeta si es de Ultimate Edition."""
    c = pathlib.Path(carpeta)
    return c if pak_ue(c) is not None else c / 'Content' / 'MUSIC'


def es_mod(carpeta):
    c = pathlib.Path(carpeta)
    return (c / 'song.ini').is_file() and (pak_ue(c) is not None or any((c / 'Content').glob('*_song.pak.xen')))


def leer(carpeta, plantilla, temp):
    """Devuelve (info, plan, sid) listos para el editor."""
    c = pathlib.Path(carpeta); ini_f = c / 'song.ini'
    ini_txt = ini_f.read_text(encoding='utf8', errors='replace'); ini = leer_ini(ini_f)
    ue = pak_ue(c)
    pak_f = ue if ue is not None else next((c / 'Content').glob('*_song.pak.xen'))
    real = ini.get('checksum') or pak_f.name[1:-len('_song.pak.xen')]                  # el nombre del custom; adentro del pak de Ultimate Edition se llama dlc<N>
    sid = ue.name[1:-len('_song.pak.xen')] if pak_f == ue else real
    if not any(e[0] == rb3_pak.NOTE for e, d in rb3_pak.filas(chnk.unpack(pak_f.read_bytes()) if pak_f.read_bytes()[:4] == b'CHNK' else pak_f.read_bytes())):
        raise ValueError('Este custom no es de Warriors of Rock: el Studio abre los de GHWoR: Ultimate Edition.')
    if not re.search(r'ghwor\s+(\w+\s+)?animation studio', ini.get('description', ''), re.I):
        raise ValueError('Este custom no fue convertido con el Studio.\n\nSolo se pueden reabrir los customs hechos con el Studio (Rock Band 3 o Clone Hero): '
                         'los de otras herramientas traen datos que el editor no conoce y se perderían al exportar.')
    b = pak_f.read_bytes(); b = chnk.unpack(b) if b[:4] == b'CHNK' else b
    rows = rb3_pak.filas(b); S = key(sid)
    qbs = [d for e, d in rows if e[0] == rb3_pak.QB]; note = next(d for e, d in rows if e[0] == rb3_pak.NOTE); perf = next(d for e, d in rows if e[0] == rb3_pak.PERF)
    skas = {e[4]: d for e, d in rows if e[0] == SKA}
    # chart
    nombres = nombres_secciones(); tipos = {v: k for k, v in rb3_chart.TIPOS.items()}
    n_sec = struct.unpack_from('>I', note, 8)[0]; q = 28; secs = []
    for _ in range(n_sec):
        k, n, t, sz = struct.unpack_from('>4I', note, q); q += 16
        secs.append((nombres.get(k, k), tipos.get(t, t), sz, [note[q + i * sz:q + (i + 1) * sz] for i in range(n)])); q += n * sz
    secs, reparadas = rb3_chart.reparar_duraciones(secs)          # customs viejos: notas de largo 0 que el juego no muestra
    # textos
    qs = {}
    fila_qs = next((d for e, d in rows if e[0] in rb3_pak.QS_LANG_EXT), b'')
    for ln in fila_qs[2:].decode('utf-16-le', errors='replace').splitlines():
        if len(ln) > 10 and ln[8:10] == ' "': qs[int(ln[:8], 16)] = ln[10:].rstrip('"') if ln.endswith('"') else ln[10:]
    # qb 1: notas de bateria animada y luces
    est = {}; luces = []; clases = {}; eventos = []; cortadas = {}; de_biblioteca = {}
    for qb in qbs:
        h, ss = qbfile.read(qb)
        for t, iid, fid, v, linked in ss:
            if iid == key(sid + '_drums_notes') and v[2]: x = [U(a) for a in v[2]]; est['drums_notes'] = [tuple(x[i:i + 2]) for i in range(0, len(x) - 1, 2)]
            elif iid == key(sid + '_anim_notes') and v[2]: x = [U(a) for a in v[2]]; est['anim_notes'] = [tuple(x[i:i + 2]) for i in range(0, len(x) - 1, 2)]
            elif iid == key(sid + '_lightshow_notes') and v[2]: x = [U(a) for a in v[2]]; luces = [[x[i], x[i + 1]] for i in range(0, len(x) - 1, 2)]
            elif iid == key(sid + '_scriptevents') and v[2]: eventos = v[2]
            elif iid == key(sid + rb3_pak.ANOTADO): cortadas, de_biblioteca = rb3_pak.leer_anotado(v[2])
            elif isinstance(v, tuple) and v and v[0] == 'struct': clases[U(iid)] = v
    est.setdefault('drums_notes', [])
    est['anim_notes'], est['traste_deducido'] = rb3_chart.completar_traste(secs, est.get('anim_notes', ()))          # los customs viejos salian sin ellas
    # camaras del .perf
    k, n, t = struct.unpack_from('>3I', perf, 0x1c)
    cortes = [list(struct.unpack_from('>IHB', perf, 0x28 + i * 7)) for i in range(n)]
    q2 = 0x28 + n * 7; _, n2, _ = struct.unpack_from('>3I', perf, q2)
    cam_momento = [struct.unpack_from('>IHB', perf, q2 + 12 + i * 7) for i in range(n2)]
    try: ad = int(ini.get('adelanto_cortes', 0))           # el export los adelanta: vuelven a donde los puso el usuario
    except ValueError: ad = 0
    try: recortes = [[int(x.split('-')[0]), int(x.split('-')[1])] for x in str(ini.get('mom_recortes', '')).split()]
    except ValueError: recortes = []
    if ad:
        cortes = [[a + ad if a > 0 else 0, l, nn] for a, l, nn in cortes]
        cam_momento = [(a + ad if a > 0 else 0, l, nn) for a, l, nn in cam_momento]
    import escenas_video
    escenas = escenas_video.de_texto(ini.get('escenas')); esc_skas = set().union(*[escenas_video.claves_ska(b_) for b_ in escenas]); bordes = {x for a_, z_, b_ in escenas_video.ventanas({'escenas': escenas}) for x in (a_, z_)}
    # eventos de banda
    caras = {key('%s_face_%d' % (sid, i)): i for i in range(400)}; cams = {key('%s_playclip_cam%d' % (sid, i)): i for i in range(400)}
    loops = []; face = {}; propias = {}; base = []; usadas = set(); momentos = []; catalogo = rb3_pak.momentos()
    coros_ids = {key('%s_coro_%s_%d' % (sid, l, i)): (l, i) for l in 'gb' for i in range(400)}; coros = {}
    letra_rol = {v: k for k, v in rb3_pak.ROL_DE_LETRA.items()}
    firma = {tuple(sorted(m['roles'].items())): n for n, m in enumerate(catalogo)}
    mom_ids = {key('%s_momento_%d' % (sid, i)): i for i in range(400)}; clip_ids = {key('%s_clipcam_%d' % (sid, i)): i for i in range(400)}; pedazo_ids = {key('%s_pedazo_%d' % (sid, i)): i for i in range(400)}
    tramo_ids = {key('%s_tramo_%d' % (sid, i)) for i in range(400)}
    retoma_ids = {key('%s_retoma_%d' % (sid, i)) for i in range(400)}
    sin_cam = [(m['clase'][0], m['clase'][1], [x for x in m['clase'][2] if x[1] != 0x94a0d895]) + tuple(m['clase'][3:]) for m in catalogo]          # cada clase como la deja rb3_pak.clase_sin_camaras
    sonaron = []          # (inicio, fin, notas como estan en el pak, notas de ahora, es un clip de camara, su numero)
    for st in eventos:
        if escenas and escenas_video.es_nuestro(st, sid, bordes): continue          # las vuelve a armar el export
        d = {i: v for t_, i, v in st[2]}; kind = U(d.get(rb3_pak.KIND, 0)); t0 = d.get(rb3_pak.TIME, 0)
        p = {i: v for t_, i, v in d[0x7031f10c][2]} if isinstance(d.get(0x7031f10c), tuple) else {}
        if kind == LOOP and 0xaa721f56 in p: loops.append([t0, U(p[0xa1dc81f9]), U(p[0xaa721f56]), U(p[0xb58b7593])])
        elif kind == CARA and U(p.get(2555681700, 0)) in coros_ids and U(p[2555681700]) in skas:
            kk = U(p[2555681700]); l_, i_ = coros_ids[kk]; coros.setdefault(l_, {'face': {}, 'mic': []})['face'][i_] = (t0, skas[kk]); usadas.add(kk)
        elif kind in (rb3_pak.MIC_ON, rb3_pak.MIC_OFF) and letra_rol.get(U(p.get(0xa1dc81f9, 0))) in coros:
            coros[letra_rol[U(p[0xa1dc81f9])]]['mic'].append((t0, 1 if kind == rb3_pak.MIC_ON else 0))
        elif kind == CARA and U(p.get(2555681700, 0)) in caras and U(p[2555681700]) in skas:
            kk = U(p[2555681700]); face[caras[kk]] = (t0, skas[kk]); usadas.add(kk)
        elif kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in cams:
            i = cams[U(p[CM.CLIPKEY])]; kk = key('%s_cam_%d' % (sid, i)); usadas.add(kk)
            if kk in skas: propias[i] = [t0, int(math.ceil(p.get(CM.END, 240) * 1000 / 60.0)), 'cámara propia %d' % (i + 1), skas[kk], {}]
        elif kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in clip_ids:
            # camara con su animacion (clase con un evento de cuerpo y una camara): se reabre como camara propia con su clip
            cl = clases.get(U(p[CM.CLIPKEY])); i = clip_ids[U(p[CM.CLIPKEY])]
            if cl:
                dd = campos_de(cl); ev_ = [campos_de(e_) for e_ in dd.get(0xc5d6bef1, ('array', 0, []))[2]]; cams_ = [campos_de(c_) for c_ in dd.get(0x94a0d895, ('array', 0, []))[2]]
                letra = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v'}.get(U(ev_[0].get(0xa1dc81f9, 0))) if ev_ else None; kc = U(cams_[0].get(0x98549ba4, 0)) if cams_ else 0
                if letra and (not cams_ or kc in skas):
                    ak = U(ev_[0][0x98549ba4])
                    usadas.add(ak)
                    if cams_:
                        usadas.add(kc)
                    frames = int(p.get(CM.END, 2))
                    dur = max(1, (frames * 1000 + 59) // 60)
                    toma = skas[kc] if cams_ else None
                    etiqueta = 'Cámara con animación' if cams_ else 'Animación sin cámara'
                    corte = cortadas.get(U(p[CM.CLIPKEY])); de = corte[0] if corte else 0; ak0 = corte[2].get(ak, ak) if corte else ak          # arrancaba por la mitad
                    params = {'clip': dict(letra=letra, anim=ak0, frames=frames + de * 60 // 1000)}
                    if ak in skas:
                        params['clip_ska'] = skas[ak]
                    if de: params['desde'] = de; params['clip_ska_desde'] = de
                    def suya(c_):
                        k_ = U(c_.get(0x98549ba4, 0)); usadas.add(k_)
                        if k_ in de_biblioteca: b_, e_ = de_biblioteca[k_]; return skas.get(k_), dict({'base': b_, 'dx': 0.0, 'dy': 0.0, 'dz': 0.0, 'rx': 0.0, 'ry': 0.0, 'rz': 0.0, 'fov': 1.0}, **({'espejo': True} if e_ else {}))
                        return skas.get(k_), ({'cam_desde': de} if de else {})
                    if cams_:
                        params.update(suya(cams_[0])[1]); otras = [suya(c_) for c_ in cams_[1:]]
                        if otras: params['tomas'] = [dict(x_, ska=s_) for s_, x_ in otras if s_ is not None]
                    propias[i] = [t0, dur, '%s %d' % (etiqueta, i + 1), toma, params]
                    if cams_: sonaron.append((t0, t0 + dur, rb3_pak.notas_de_clase(cl), rb3_pak.notas_de_clase(cl) if len(cams_) > 1 else [rb3_pak.nota_de_letra(letra)], True, i))
        elif kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in mom_ids:
            cl = clases.get(U(p[CM.CLIPKEY])); roles = {}
            if cl:
                for e_ in campos_de(cl).get(0xc5d6bef1, ('array', 0, []))[2]:
                    q_ = campos_de(e_)
                    if 0xa1dc81f9 in q_ and 0x98549ba4 in q_: roles[U(q_[0xa1dc81f9])] = U(q_[0x98549ba4])
            corte = cortadas.get(U(p[CM.CLIPKEY]))
            if corte: usadas.update(corte[2]); roles = {r: corte[2].get(k, k) for r, k in roles.items()}
            letra = {0x3ac1877c: 'g', 0x6e965b60: 'b', 0xc2a28080: 'v', 0x4570735d: 'd'}
            crudas = rb3_pak.notas_de_clase(cl) if cl else []; cl = rb3_pak.con_ranuras(cl, [letra[r] for r in roles if r in letra]) if cl else cl          # los de versiones viejas traen otras ranuras
            sig_ = tuple(sorted((letra[r], k) for r, k in roles.items() if r in letra)); n_ = firma.get(sig_)
            # dos momentos del catalogo pueden tener los mismos musicos y animaciones (Playtogether01 de WoR y de World Tour): manda el que coincide
            # exacto con la clase exportada y su ventana
            exactos = [n for n, m in enumerate(catalogo) if cl is not None and (m['clase'] == cl or sin_cam[n] == cl)]
            exactos = [n for n in exactos if catalogo[n]['ini'] == p.get(CM.START, 1) and catalogo[n]['fin'] == p.get(CM.END, 1)] or exactos
            if exactos: n_ = exactos[0]
            if corte: n_ = next((n for n, m in enumerate(catalogo) if corte[1] and m.get('id') == corte[1]), n_)
            if n_ is not None:
                m_ = catalogo[n_]; usadas.update(m_['skas']); mm_ = [t0, int(round((p.get(CM.END, 1) - p.get(CM.START, 1)) * 1000 / 60.0)), n_]
                if corte: mm_[1] = int(round(p.get(CM.END, 1) * 1000 / (30.0 if m_.get('estudio') else 60.0))); mm_.append(corte[0])          # arrancaba por la mitad
                elif m_.get('estudio'): mm_[1] = int(round(m_['fin'] * 1000 / 60.0))
                momentos.append(mm_)
                if crudas: sonaron.append((t0, t0 + rb3_pak.tramo_momento(mm_), crudas, rb3_pak.notas_de_clase(m_['clase']), False, len(momentos) - 1))
        elif kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in retoma_ids: pass          # las calcula el export (rb3_pak.retomas)
        elif kind == CM.BODY and U(p.get(CM.CLIPKEY, 0)) in pedazo_ids:          # pedazo de animacion de un solo musico
            cl = clases.get(U(p[CM.CLIPKEY]))
            if cl:
                for e_ in campos_de(cl).get(0xc5d6bef1, ('array', 0, []))[2]:
                    q_ = campos_de(e_)
                    if 0xa1dc81f9 in q_ and 0x98549ba4 in q_:
                        s_, f_ = p.get(CM.START, 0), p.get(CM.END, 0); corte = cortadas.get(U(p[CM.CLIPKEY])); ka = U(q_[0x98549ba4])
                        if corte: usadas.add(ka); ka = corte[2].get(ka, ka)
                        loops.append([t0, U(q_[0xa1dc81f9]), ka, ka, max(1, int(round((f_ - s_) * 1000 / 60.0))), corte[0] if corte else 0])
        else: base.append(st)
    ska_extra = [(kk, d) for kk, d in skas.items() if kk not in usadas and kk not in tramo_ids and U(kk) not in esc_skas]
    en_escena = [(a_, z_) for a_, z_, b_ in escenas_video.ventanas({'escenas': escenas}) if b_[2] in escenas_video.CON_CLIPS]
    traducidas, de_quien = [], {}
    for e in cam_momento:          # de quien es cada camara de momento: del clip que empezo ultimo y la tiene (como en el juego)
        x = None if any(a_ <= e[0] < z_ for a_, z_ in en_escena) else max((s for s in sonaron if s[0] <= e[0] < s[1] + 34 and e[2] in s[2]), key=lambda s: s[0], default=None)
        if x and x[2].index(e[2]) < len(x[3]): e = (e[0], e[1], x[3][x[2].index(e[2])])
        traducidas.append(tuple(e))
        if x: de_quien[tuple(e)] = x
    cam_momento = traducidas
    largo_clip = {}
    for e, x in de_quien.items():
        if x[4]: largo_clip[x[0]] = max(largo_clip.get(x[0], 0), e[0] + e[1] - x[0])
    for pr in propias.values():          # el largo exacto sale del .perf: el redondeo a cuadros corria el corte siguiente
        if pr[3] is not None and pr[0] in largo_clip and abs(pr[1] - largo_clip[pr[0]]) <= 34: pr[1] = largo_clip[pr[0]]
    cortes += [list(e) for e, x in de_quien.items() if x[4]]          # las de los clips van siempre como corte
    auto = {id(mm): {tuple(e) for e in rb3_pak.entradas_camara(mm[0], rb3_pak.tramo_momento(mm), rb3_pak.notas_de_clase(catalogo[mm[2]]['clase']))} for mm in momentos}
    def duenio(e):
        """El momento al que pertenece una camara de momento del .perf: el que empezo ultimo antes de ella (el clip que sonaba)."""
        c = [mm for mm in momentos if mm[0] <= e[0] < mm[0] + rb3_pak.tramo_momento(mm) and e[2] in rb3_pak.notas_de_clase(catalogo[mm[2]]['clase'])]
        return max(c, key=lambda mm: mm[0]) if c else None
    for mm in momentos:
        notas = rb3_pak.notas_de_clase(catalogo[mm[2]]['clase'])
        ajenas = set().union(*[v for k, v in auto.items() if k != id(mm)])          # las que pone solo otro momento que se pisa con este
        mias = sorted(tuple(e) for e in cam_momento if mm[0] <= e[0] < mm[0] + rb3_pak.tramo_momento(mm) and e[2] in notas and not (tuple(e) in de_quien and de_quien[tuple(e)][4]) and tuple(e) not in ajenas and duenio(e) is mm)
        if mias and mias != sorted(tuple(e) for e in rb3_pak.entradas_camara(mm[0], rb3_pak.tramo_momento(mm), notas)): cortes += [list(e) for e in mias]
    cortes.sort()
    fin = max([c[0] + c[1] for c in cortes] + [struct.unpack('>I', x[:4])[0] for nm, tn, sz, its in secs for x in its[-1:] if sz >= 4 and nm != 'timesig'] + [1000])
    f3 = next(musica(c).glob('*_3.fsb.xen'), None)                # el audio manda: 2 pares de cuadros MP3 de 384 bytes (1152 muestras a 48 kHz)
    if f3 is not None: fin = max(fin, (f3.stat().st_size - 128) // 768 * 24)
    est['duracion_ms'] = int(fin)
    pt = pathlib.Path(plantilla).read_bytes(); pt = chnk.unpack(pt) if pt[:4] == b'CHNK' else pt
    perf_t = next(d for e, d in rb3_pak.filas(pt) if e[0] == rb3_pak.PERF)
    plan = dict(camaras_v=rb3_pak.CAMARAS_V, sid=sid, secs=secs, qs=qs, est=est, luces=luces, ska_extra=ska_extra, cam_propias=[propias[i] for i in sorted(propias)], momentos=sorted(momentos), cortes=cortes, loops=loops,
                face=[face[i] for i in sorted(face)], coros={l: dict(face=[c['face'][i] for i in sorted(c['face'])], mic=sorted(c['mic'])) for l, c in coros.items()}, base=base, mom_recortes=recortes, escenas=escenas, fondos=escenas_video.abrir(c) if escenas else {}, perf_t=perf_t, div=480, mapa=[(0, 500000)])
    sid = plan['sid'] = real
    beats = [struct.unpack('>I', x)[0] for nm, tn, sz, its in secs if nm == 'fretbar' for x in its]
    difs = sorted(b2 - a for a, b2 in zip(beats, beats[1:]) if b2 > a)
    temp = pathlib.Path(temp); temp.mkdir(parents=True, exist_ok=True)
    info = dict(id=sid, nombre=ini.get('title') or ini.get('name') or sid, artista=ini.get('artist', ''), anio=ini.get('year', ''), genero=ini.get('genre', ''), album='',
                longitud_ms=int(fin), canales={}, div=480, tempos=[(0, 500000)], pistas=[], venue=[], mid=str(temp / 'sin_original.mid'), mogg='', milo='', dta=[],
                bpm=round(60000.0 / difs[len(difs) // 2], 2) if difs else 120, mod=str(c), ini=ini_txt, notas_reparadas=reparadas)
    return info, plan, sid
