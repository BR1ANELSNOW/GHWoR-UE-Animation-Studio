"""Los loops de animacion tal como los carga Warriors of Rock.

WoR trae su propia version de casi todos los loops de GH5 y World Tour con el mismo nombre (137 de 185 son otra pose u otro largo): para esas
claves manda el archivo del juego, no el juego de origen. Se lee el ya armado con los mods (Mods/_build: indice + segmentos de links.txt) y, si
todavia no hay armado, el original de WoR.
"""
import bisect
import pathlib
import struct

FIN_INDICE = (0x2cb3ef3b, 0xb524565f, 0)
BASE = ('pak', 'archive')


def _indice(b):
    filas, p = {}, 0
    while p + 32 <= len(b):
        e = struct.unpack_from('>8I', b, p)
        if e[0] in FIN_INDICE: break
        filas[e[4]] = e
        p += 32
    return filas


class Archivo:
    def __init__(self, filas, segmentos):
        self.filas, self.segs, pos = filas, [], 0
        for ruta, o, n in segmentos:
            self.segs.append((pos, ruta, o, n)); pos += n
        self.ini = [s[0] for s in self.segs]

    importadas = ()                                               # archivos de loops de los juegos importados (loops_importados)

    def importada(self, k):
        """El loop k de otro Guitar Hero importado, o None. Tienen nombre propio (_ghm, _ghwt...): nunca tapan uno de WoR."""
        for a in self.importadas:
            if k in a.filas: return a.leer(k)
        return None

    def leer(self, k):
        e = self.filas.get(k)
        if not e: return self.importada(k)
        off, n, out, i = e[1], e[2], b'', bisect.bisect_right(self.ini, e[1]) - 1
        while n and 0 <= i < len(self.segs):
            pos, ruta, o, t = self.segs[i]
            d = off - pos; q = min(n, t - d)
            if ruta:
                with open(ruta, 'rb') as f:
                    f.seek(o + d); out += f.read(q)
            else:
                out += bytes(q)
            off += q; n -= q; i += 1
        import chnk
        return chnk.unpack(out) if out[:4] == b'CHNK' else out


def loops_importados():
    """Los archivos de loops que deja Ultimate Edition 2.3 o mas nueva al importar canciones: imported-songs-<juego>/loops/data/pak/archive."""
    import oficiales
    out = []
    for c in oficiales.carpetas_importadas():
        for p in sorted((c / 'loops' / 'data' / 'pak' / 'archive').glob('anim_loops_*.pak.xen')):
            pab = p.with_name(p.name[:-len('.pak.xen')] + '.pab.xen')
            if pab.is_file(): out.append(Archivo(_indice(p.read_bytes()), [(str(pab), 0, pab.stat().st_size)]))
    return tuple(out)


def abrir(root=None):
    """Archivo (con los loops de los juegos importados), o None si no se encuentra el juego."""
    a = _abrir(root)
    if a is not None: a.importadas = loops_importados()
    return a


def _abrir(root=None):
    try:
        import personajes
        mods = personajes.MODS or personajes.carpeta_mods()
        b = pathlib.Path(mods) / '_build'
        linea = next(l for l in (b / 'links.txt').read_text(encoding='utf8').split('\n') if 'anim_loops.pab.xen\t' in l)
        segs = [(r, int(o), int(n)) for r, o, n in (x.rsplit('*', 2) for x in linea.split('\t')[1][4:].split('|'))]
        return Archivo(_indice((b / 'data' / 'pak' / 'archive' / 'anim_loops.pak.xen').read_bytes()), segs)
    except Exception:
        pass
    try:
        import juego
        d = juego.datos(root).joinpath(*BASE); pab = d / 'anim_loops.pab.xen'
        return Archivo(_indice((d / 'anim_loops.pak.xen').read_bytes()), [(str(pab), 0, pab.stat().st_size)])
    except Exception:
        return None


def claves_de_loops():
    """Los loops de la biblioteca (hombre y mujer) y sus camaras _c01 / _c02."""
    try:
        import rb3_pak
        from qblib import key
        nombres = rb3_pak.nombres_anim()
        out = {key('DrumDroid_StandardLP' + s) for s in ('_C01', '_C02')}      # camaras del baterista
        for lista in rb3_pak.pool_loops().values():
            for a, b, _ in lista:
                for k in (a, b):
                    out.add(k)
                    if nombres.get(k):
                        out.update((key(nombres[k] + '_c01'), key(nombres[k] + '_c02')))
        return frozenset(out)
    except Exception:
        return frozenset()
