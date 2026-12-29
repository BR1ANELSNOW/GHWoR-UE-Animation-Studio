"""Genera data/utileria.pkl: como arma WoR los instrumentos de cada rockero (perfiles de fabrica).

Guarda solo la receta (claves de archivo, colores y numeros del perfil); modelos, texturas y marcadores los lee utileria.py de la copia del
juego al dibujar. Cada pieza = (malla, capas, tintes, montaje):
  capas    ((material, ((calco .img, color, opacidad, ubicacion), ...)), ...)   pre_layer + calcos, de abajo hacia arriba
  tintes   ((material, color), ...)                                             chosen_materials
  montaje  None o (malla del cuerpo, grupo, juego de puntos, indice)            puente, perillas, microfonos
"""
import pathlib
import pickle
import struct
import sys

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI)); sys.path.insert(0, str(AQUI / 'vendor'))
import core
import escenario
import personajes
import qbfile
import utileria
import juego
from qblib import files, key

CUERPO = 0x67dcc463
# el cuerpo va primero: las piezas chicas se montan sobre el
RANURAS = {'g': (0x901b46f9, 0xb9bd6a37, 0x4204b7d6, 0xc5e69719, 0x725387c7, 0x61c7198c, 0xd1c76185, 0x1db27b3f, 0x7d1e55a0),
           'b': (0x881484e1, 0xa1d7f6d7, 0x5a6e2b36, 0xdd8c0bf9, 0xab221a2f, 0xc1d59168, 0x08b6fc6d, 0x05d8e7df, 0x3902619c),
           'd': (0xa6e0a0cc, 0x45b69a33), 'v': (0x16f29792, 0x580f182f)}
BASES = (0xb9bd6a37, 0xa1d7f6d7)
DID, MESH, APP, COLOR, DIFUSO = key('desc_id'), key('mesh'), key('appearance'), key('color'), key('diffuse')
CAP, PRE, POST, DESTINOS, CAP_FABRICA = key('cap'), key('pre_layer'), 0x197712af, 0xd1bba3d0, 0x48ab0b63
BASE_TEX, MATERIAL, MATERIALES = key('base_tex'), key('material'), key('materials')
ELEGIDOS, VARIANTES, CUERPOS_VALIDOS, JUEGO_PUNTOS, MESHES, PUNTOS = key('chosen_materials'), 0xf15f85ce, 0x02afe295, 0x6acef858, key('Meshes'), 0x3ffbb4a6
TABLA_COLORES, TABLA_DEL_GRUPO = 0x58458293, 0xb4852540
U = lambda v: v & 0xffffffff
S = lambda v: v - (1 << 32) if v >= (1 << 31) else v


def campo(st, k):
    return next((x for t, i, x in st[2] if i == k), None) if isinstance(st, tuple) and st[0] == 'struct' else None


def lista(x):
    return x[2] if isinstance(x, tuple) and x[0] == 'array' else []


def entero(v):
    """Los indices vienen como entero o como los bits de un float."""
    v = U(v)
    return int(round(struct.unpack('>f', struct.pack('>I', v))[0])) if v > 0xffff else v


def recorrer(x, seccion, perfiles, fichas):
    if not (isinstance(x, tuple) and len(x) > 2 and isinstance(x[2], list)): return
    if x[0] == 'struct':
        a = campo(x, APP); d = campo(x, DID)
        if isinstance(a, tuple) and a[0] == 'struct' and len(a[2]) > 5: perfiles.append(a)
        if isinstance(d, int) and (isinstance(campo(x, MESH), int) or isinstance(campo(x, VARIANTES), tuple)):
            fichas.setdefault((seccion, U(d)), x)
        for t, i, y in x[2]: recorrer(y, seccion, perfiles, fichas)
    else:
        for y in x[2]: recorrer(y, seccion, perfiles, fichas)


class Armador:
    def __init__(self):
        self.perfiles, self.fichas, self.secciones = [], {}, {}
        datos = juego.datos() / 'pak'
        for doc, q in files(str(datos / 'qb.pak.xen'), str(datos / 'qb.pab.xen')):
            try: secs = qbfile.read(q)[1]
            except Exception: continue
            for s in secs:
                if isinstance(s[3], tuple) and s[3][0] == 'script': continue
                self.secciones[s[1]] = s[3]
                recorrer(s[3], s[1], self.perfiles, self.fichas)
        self.colores = {}
        for t, i, x in self.secciones[TABLA_COLORES][2]:
            c = lista(campo(x, DIFUSO))
            if len(c) >= 3: self.colores[U(i)] = tuple(round(min(255, int(v)) / 255.0, 4) for v in c[:3])

    def color(self, v):
        return self.colores.get(U(v)) if isinstance(v, int) else None

    def capas(self, puesta, ficha):
        destino = {}
        for d in lista(campo(ficha, DESTINOS)):
            b, m = campo(d, BASE_TEX), campo(d, MATERIAL)
            if isinstance(b, int) and isinstance(m, int): destino[U(b)] = U(m)
        out = []
        for c in lista(campo(puesta, CAP)) or lista(campo(ficha, CAP_FABRICA)):
            b = campo(c, BASE_TEX)
            mat = destino.get(U(b)) if isinstance(b, int) else None
            if mat is None: continue
            capa = []
            for grupo in (PRE, POST):
                for x in lista(campo(c, grupo)):
                    t = campo(x, key('texture'))
                    if not isinstance(t, int): continue
                    op = campo(x, key('a')); donde = None
                    if grupo == POST:
                        n = lambda nombre, si_falta=0: S(U(campo(x, key(nombre)))) if isinstance(campo(x, key(nombre)), int) else si_falta
                        donde = (n('x_trans') / 100.0, n('y_trans') / 100.0, n('x_scale', 100) / 100.0, n('y_scale', 100) / 100.0, n('rot') / 1000.0)
                    capa.append((U(t), self.color(campo(x, COLOR)), min(100, entero(op)) / 100.0 if isinstance(op, int) else 1.0, donde))
            if capa: out.append((mat, tuple(capa)))
        return tuple(out)

    def tintes(self, puesta, ficha):
        el = campo(puesta, ELEGIDOS) or campo(ficha, ELEGIDOS)
        out = []
        for n, m in enumerate(lista(campo(ficha, MATERIALES))):
            c = self.color(campo(el, key('material%d' % (n + 1)))) if el else None
            if c and isinstance(m, int): out.append((U(m), c))
        return tuple(out)

    def piezas(self, ranuras, puesto):
        out, cuerpo = [], None
        for r in ranuras:
            x = puesto.get(r)
            if x is None: continue
            did = U(campo(x, DID)); f = self.fichas.get((r, did))
            if f is None: continue
            capas, tintes = self.capas(x, f), self.tintes(x, f)
            m = campo(f, MESH)
            if isinstance(m, int):
                if r in BASES: cuerpo = (did, U(m))
                if utileria.archivo(U(m), '.skin'): out.append((U(m), capas, tintes, None))
                continue
            if cuerpo is None: continue
            var = campo(f, VARIANTES)
            grupo_id = next((U(x_) for t, i, x_ in var[2] if not i and isinstance(x_, int)), None)
            grupo = campo(self.secciones.get(grupo_id), TABLA_DEL_GRUPO) if grupo_id in self.secciones else None
            if not isinstance(grupo, int): continue
            opciones = [o for t, i, a in var[2] for o in lista(a)]
            sirven = [o for o in opciones if cuerpo[0] in [U(v) for v in lista(campo(o, CUERPOS_VALIDOS))]]
            # un cuerpo puede figurar en dos variantes: vale la que tiene sus puntos en los marcadores de ese cuerpo
            con_puntos = [o for o in sirven if all(utileria.punto_de_montaje(cuerpo[1], U(grupo), entero(campo(o, JUEGO_PUNTOS) or 0), entero(n))
                                                  for mm in lista(campo(o, MESHES)) for n in lista(campo(mm, PUNTOS)))]
            op = next(iter(con_puntos or sirven), None)
            if op is None: continue
            juego = entero(campo(op, JUEGO_PUNTOS) or 0)
            for mm in lista(campo(op, MESHES)):
                k = campo(mm, MESH)
                if not isinstance(k, int) or not utileria.archivo(U(k), '.skin'): continue
                for n in lista(campo(mm, PUNTOS)):
                    out.append((U(k), capas, tintes, (cuerpo[1], U(grupo), juego, entero(n))))
        return out


def construir():
    """Recetas de la instalación elegida: se leen una vez y quedan guardadas hasta que cambien los archivos del juego."""
    import guardado
    cuerpos = {f['malla']: c for c, f in personajes.fichas().items() if not f.get('mod') and f.get('malla')}
    d = juego.datos() / 'pak'; clave = guardado.firma([d / 'qb.pak.xen', d / 'qb.pab.xen', __file__], sorted(cuerpos.items()))
    return guardado.leer_o_hacer('instrumentos', clave, lambda: _construir(cuerpos))


def _construir(cuerpos):
    A = Armador(); out = {}
    for a in A.perfiles:
        puesto = {i: x for t, i, x in a[2] if isinstance(campo(x, DID), int)}
        f = A.fichas.get((CUERPO, U(campo(puesto[CUERPO], DID)))) if CUERPO in puesto else None
        m = campo(f, MESH) if f else None
        quien = cuerpos.get(U(m)) if isinstance(m, int) else None
        if not quien: continue
        tiene = {l: A.piezas(rs, puesto) for l, rs in RANURAS.items()}
        viejo = out.setdefault(quien, tiene)
        for l, ps in tiene.items():
            if not viejo.get(l): viejo[l] = ps
    for c in cuerpos.values():
        h = next((v for k, v in out.items() if k.split('_')[0] == c.split('_')[0]), None)
        if h and c not in out: out[c] = h
    defecto = {l: next((v[l] for v in [out.get('Johnny_1', {})] + list(out.values()) if v.get(l)), []) for l in RANURAS}
    return dict(personajes=out, defecto=defecto)


