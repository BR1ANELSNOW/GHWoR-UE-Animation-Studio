"""Efectos 3D de escena para cualquier cancion (GHWoR: Ultimate Edition): los mismos que se recrearon del video de Band Hero 2 (Song 2).

Cada efecto puesto en el plan es [inicio ms, largo ms, tipo, parametros] en plan['efectos']. Las tomas de camara propias van en plan['tomas_escena']
([{'a', 'z', 'claves'}], ver tomas_escena.py). Al exportar, rb3_pak.construir llama a construir(): arma la escena con escena_objetos.Escena
(objetos encima de la sala, sus guiones y las tomas) y escribe <id>_scene.pak.xen al lado de la cancion. Se ve solo con la cancion en la carpeta Mods.
Ejes: x a la derecha del publico, y arriba, z hacia el publico; (0, 0, 0) es el lugar del cantante."""
import copy, math, pathlib, random, struct, sys, tempfile

TOPE_ESCENA = 4_250_000          # mas grande, el juego no carga la escena

# ---- colores que se eligen en el Studio: (nombre, color, costado)
COLORES = {'oro': 'Dorado', 'crema': 'Crema', 'blanco': 'Blanco', 'rosa': 'Rosa', 'cian': 'Celeste', 'rojo': 'Rojo', 'verde': 'Verde', 'violeta': 'Violeta'}
ESTELA = {'lima': (190, 255, 50), 'rosa': (255, 70, 200), 'verde': (90, 255, 60), 'cian': (60, 220, 255), 'oro': (255, 200, 50), 'violeta': (170, 90, 255), 'rojo': (255, 60, 40), 'blanco': (255, 255, 255), 'crema': (255, 235, 190)}
QUIEN = {'guitarist': 'Guitarrista', 'bassist': 'Bajista', 'vocalist': 'Cantante', 'drummer': 'Baterista'}

# tipo: (nombre, que hace, largo por defecto ms, parametros {nombre: valor por defecto}, con camara propia por defecto)
EFECTOS = {
    'letras': ('Letras 3D', 'Un texto grande con volumen arriba de la banda, que se acerca despacio.', 2900, {'texto': 'Woo Hoo!', 'color': 'crema'}, True),
    'letras_salta': ('Letras que saltan', 'El texto sale de abajo del piso, rebota y queda.', 2000, {'texto': 'Woo Hoo!', 'color': 'crema'}, True),
    'letras_vuelan': ('Letras a la cámara', 'Un texto finito que sale de atrás de la banda y pasa volando por la cámara.', 1500, {'texto': 'Woo Hoo!', 'color': 'oro'}, True),
    'estallido': ('Estallido de palabras', 'Decenas de copias del texto que estallan hacia la cámara.', 1900, {'texto': 'Woo Hoo!', 'color': 'oro'}, True),
    'pintura': ('Pintura y alas', 'Manchones de pintura detrás de la banda y unas alas que se abren.', 2900, {'color': 'rosa'}, False),
    'neon': ('Cintas de neón', 'Cintas de luz de neón a los costados del escenario y por el piso.', 6000, {}, False),
    'arco': ('Arco de neón', 'Un arco de cintas de neón arriba de la banda.', 3000, {}, False),
    'rayas': ('Rayas al público', 'Rayas de luz que se abren desde el escenario hacia el público.', 3600, {}, False),
    'notas': ('Notas musicales', 'Notitas que flotan sobre el escenario.', 5000, {}, False),
    'humo': ('Humo de colores', 'Nubes de colores que cruzan el escenario una tras otra.', 4000, {}, False),
    'brillos': ('Brillitos', 'Brillitos de colores que quedan flotando sobre la banda.', 8000, {}, False),
    'munecos': ('Muñecos que bailan', 'Siluetas blancas que bailan detrás de la banda.', 4000, {}, False),
    'iconos': ('Íconos sobre el público', 'Estrellas, corazones y notas flotando sobre el público.', 10000, {}, False),
    'chispas': ('Chispas', 'Chispas de colores sobre el público.', 6000, {}, False),
    'flechas': ('Caminos con flecha', 'Líneas que se dibujan por el escenario y terminan en flecha.', 3400, {}, False),
    'pared': ('Pintura detrás del guitarrista', 'Manchas de pintura saturadas a la altura de la cadera del guitarrista.', 2100, {}, True),
    'ciudad': ('Ciudad que sube', 'Edificios que suben del piso a los dos lados.', 3200, {}, False),
    'barras': ('Barras y trazos', 'Barras de colores y dos trazos largos que suben.', 5200, {}, False),
    'avion': ('Avión con letras', 'Un avión pasa sobre el público tirando notas en chorro; a los costados, el texto en varios colores.', 5200, {'texto': 'JUMBO JET'}, True),
    'blanco': ('Tramo blanco', 'Fondo blanco detrás de la banda, la sala en siluetas, el texto, pinceladas, rayos y carteles.', 3600, {'texto': 'Woo  Hoo'}, True),
    'captura': ('Foto congelada', 'La imagen congelada de un músico, con marco, que entra por un costado.', 2900, {'quien': 'guitarist', 'lado': 'izq'}, False),
    'palabras': ('Palabras de la letra', 'Las palabras que se cantan en ese tramo aparecen en escalera, cada una cuando se canta.', 2700, {}, True),
    'dibujo': ('Dibujo propio', 'Un dibujo tuyo (hecho en el Studio o traído de una imagen) con volumen arriba de la banda: aparece, flota o vuela a la cámara.', 3000, {'imagen': '', 'mueve': 'aparece', 'alto': 3.0}, True),
    'estelas': ('Estelas de luz', 'Las manos del músico dejan estelas de luz de color: varias cintas finitas que siguen la mano y se apagan (como en Band Hero 2).', 8000, {'quien': 'vocalist', 'color': 'rosa'}, False),
    'cinta_guitarra': ('Cinta de la guitarra', 'Una cinta de luz gruesa y suave que sale del mástil de la guitarra y la sigue (como en Band Hero 2).', 4000, {'quien': 'guitarist', 'color': 'rosa'}, False),
    'luz_manos': ('Luces en las manos', 'Un brillo de luz pegado a cada mano del músico.', 4000, {'quien': 'vocalist', 'color': 'cian'}, False),
    'cintas': ('Cintas que giran', 'Cintas de luz que giran alrededor del cuerpo del músico (como BH2_LightStreaks).', 4000, {'quien': 'vocalist', 'color': 'verde'}, False),
    'chispazo': ('Chispazo en la mano', 'Chispitas eléctricas en la mano del músico que terminan en una explosión de rayitas de luz (por ejemplo, al tocar el micrófono).', 1800, {'quien': 'vocalist', 'color': 'verde'}, False),
    'monedas': ('Lluvia de monedas', 'Monedas doradas que caen girando sobre la banda.', 4000, {}, False),
    'pila': ('Pila de palabras', 'Varias copias del texto, de colores, apiladas.', 2300, {'texto': 'Yeah!'}, True),
}
ORDEN = list(EFECTOS)
# Donde queda cada letra o dibujo (ejes del juego, (0, 0, 0) = cantante) y su tamaño (ancho por letra, alto). Estos se pueden correr a gusto:
# el desplazamiento va en el parametro 'pos' [x, y, z] y se suma a todos sus lugares al exportar (lo mismo que se ve en la vista 3D del Studio).
ANCLA = {'letras': ((0, 5.4, -2.2), .95, 1.75), 'letras_salta': ((0, 2.7, -1.3), .95, 1.75), 'letras_vuelan': ((0, 4.2, -4), .8, 1.5), 'estallido': ((0, 4.4, -3), 1.6, 5),
         'pila': ((0, 5.3, -1.8), .9, 4), 'dibujo': ((0, 4.6, -2), None, 3.0)}


def lugar(b):
    '''(centro x, y, z, medio ancho, medio alto) donde se ve la letra o el dibujo, con su desplazamiento; None si no se puede mover.'''
    if b[2] not in ANCLA: return None
    (x, y, z), por_letra, alto = ANCLA[b[2]]; p = b[3]; dx, dy, dz = (list(p.get('pos') or (0, 0, 0)) + [0, 0, 0])[:3]
    if b[2] == 'dibujo': alto = float(p.get('alto') or 3); ancho = alto / 2
    else: txt = (p.get('texto') or '').strip() or EFECTOS[b[2]][3].get('texto', ' '); ancho = max(.8, len(txt) * por_letra / 2)
    return (x + dx, y + dy, z + dz), ancho, alto / 2


class _Corrido:
    '''La escena con todos los lugares corridos en d (para las letras y dibujos que el usuario acomodo).'''
    def __init__(self, S, d): self.S, self.d = S, d
    def __getattr__(self, k): return getattr(self.S, k)
    def _m(self, v): return None if v is None else tuple(float(a) + b for a, b in zip(v, self.d))
    def objeto(self, nombre, forma, pos=(0, 0, 0), vista=None, solido=False): return self.S.objeto(nombre, forma, self._m(pos), vista, solido)
    def pone(self, t, n, hasta=None, desde=None, a=None, dur=None, giro=None, pegar=None):
        if pegar is not None: return self.S.pone(t, n, hasta, desde, a, dur, giro, pegar)
        return self.S.pone(t, n, hasta, self._m(desde), self._m(a), dur, giro, pegar)
    def salta(self, t, n, hasta, pos, a=None, alto=1.0): return self.S.salta(t, n, hasta, self._m(pos), self._m(a), alto)
    def flota(self, n, t0, t1, pos=(0, 0, 0), paso=1700, fase=0): return self.S.flota(n, t0, t1, self._m(pos), paso, fase)


def nombre(tipo): return EFECTOS[tipo][0]
def nuevo(tipo, t): return [int(t), EFECTOS[tipo][2], tipo, dict(EFECTOS[tipo][3])]


def texto_de(b):
    """Lo que se lee del efecto en la lista del Studio."""
    p = b[3]; extra = p.get('texto') or (QUIEN.get(p.get('quien'), '') if b[2] == 'captura' else '') or p.get('imagen') or ''
    return '%s%s  ·  %.2f s' % (nombre(b[2]), (' «%s»' % extra) if extra else '', b[0] / 1000)


def toma_defecto(tipo, t, largo):
    """La camara que acompaña al efecto (se puede editar despues). None = quedan las de la cancion."""
    a, z = int(t) - 120, int(t) + int(largo)
    frente = lambda y=3.6, f=40, d0=17.5, d1=15.4: [[0, [-.8, 3.6, d0 + 6.5], [0, y - .6, 0], f + 24, 2.5], [.3, [0, 3.2, d0 + 5], [0, y - .2, 0], f + 8, -1], [1, [.4, 2.8, d1 + 2.6], [0, y, 0], f + 2, 1]]
    cl = {'letras_vuelan': frente(3.6, 54, 10.5, 9.5), 'estallido': [[0, [.8, 3.6, 24], [0, 3, 0], 64, -3], [.4, [.2, 3, 17.5], [0, 3.2, 0], 50, 1], [1, [-.8, 2.2, 9.5], [0, 2.4, 0], 44, 2]],
          'letras_salta': [[0, [3.4, 9.2, 19], [0, 1.4, 1], 60, -9], [.25, [2.8, 8.6, 17.5], [0, 1.4, 1], 50, -8], [1, [1.6, 7.4, 16], [0, 1.6, 1], 46, -5]],
          'pared': [[0, [1.2, 1.5, 3.3], [2.3, 1.55, -.5], 66, 3], [.45, [1.8, 1.45, 3], [2.3, 1.5, -.5], 58, 0], [1, [3.2, 1.4, 2.6], [2, 1.5, -.5], 58, -2]],
          'avion': [[0, [0, 3, 24], [0, 3.8, 0], 72, 0], [1, [0, 2.5, 18.5], [0, 4.2, 0], 58, 0]],
          'blanco': [[0, [0, 1.35, 9.6], [0, 1, 0], 48, 0], [.2, [0, 1.45, 11.5], [0, 1.05, 0], 48, 0], [1, [0, 2.7, 20.5], [0, 1.9, 0], 48, 0]],
          'pila': [[0, [-5, 3, 24], [0, 3.6, 0], 66, -4], [.3, [-4.2, 2.6, 21], [0, 4, 0], 50, 0], [1, [-3, 2.2, 16.5], [0, 4.2, 0], 46, 2]]}.get(tipo)
    if tipo == 'avion':          # dos tomas mas desde el publico, mirando las letras de los costados
        return [dict(a=a - 80, z=a + 1820, claves=cl), dict(a=a + 1820, z=a + 2470, claves=[[0, [-4.6, 1.3, 7.4], [6, 3.4, 4.2], 60, 4], [1, [-4.2, 1.35, 7], [6, 3.4, 4.2], 56, 3]]),
                dict(a=a + 2470, z=z, claves=[[0, [4.4, 1.3, 7.6], [-6, 3.4, 4.2], 60, -4], [1, [4, 1.35, 7.2], [-6, 3.4, 4.2], 56, -3]])]
    if tipo == 'blanco': a = int(t) - 130
    if cl is None and EFECTOS[tipo][4]: cl = frente()
    return [dict(a=a, z=z, claves=cl)] if cl else []


# ---------------------------------------------------------------- armar
def _formas():
    import formas3d as F
    return F


def _par(F, c):
    return {'oro': (F.AMARILLO, F.LADO_ORO), 'crema': (F.LETRA, F.LADO), 'blanco': (F.BLANCO, F.GRIS), 'rosa': (F.ROSA, F.VIOLETA), 'cian': (F.CIAN, F.AZUL),
            'rojo': (F.ROJO, F.LADO_ORO), 'verde': (F.VERDE, F.AZUL), 'violeta': (F.VIOLETA, F.AZUL)}.get(c, (F.LETRA, F.LADO))


def letra_de(plan):
    """[(ms, palabra)] de la voz que trae la cancion."""
    s = next((s for s in plan.get('secs') or [] if s[0] == 'vocallyrics'), None)
    if not s: return []
    return [(struct.unpack('>I', it[:4])[0], it[4:].decode('utf-16-be', 'replace').rstrip('\0')) for it in s[3]]


def aplicar(S, plan):
    """Pone en la escena S todos los efectos del plan y sus tomas."""
    import numpy as np
    F = _formas(); r = random.Random(7); letra = letra_de(plan); S0 = S; blancos = []
    for i, (t, largo, tipo, prm) in enumerate(sorted(plan.get('efectos') or [], key=lambda b: b[0])):
        d = (list(prm.get('pos') or (0, 0, 0)) + [0, 0, 0])[:3]
        S = _Corrido(S0, d) if tipo in ANCLA and any(d) else S0; o, p = S.objeto, S.pone
        t, z, n = int(t), int(t) + int(largo), 'e%d_' % i; txt = (prm.get('texto') or '').strip() or EFECTOS[tipo][3].get('texto', ' '); col, lado = _par(F, prm.get('color'))
        if tipo == 'letras': o(n + 'l', F.texto(txt, 1.75, col, lado), (0, 5.4, -2.2)); p(t, n + 'l', z, desde=(0, 5.4, -2.6), a=(0, 5.4, -1.8))
        elif tipo == 'letras_salta': o(n + 'l', F.texto(txt, 1.75, col, lado), (0, 5.4, -2.2)); S.salta(t - 40, n + 'l', z, (0, 2.7, -1.3), (0, 2.8, -1.2))
        elif tipo == 'letras_vuelan': o(n + 'l', F.texto(txt, 1.5, col, lado, .05, grosor=6), (0, 3.6, -3)); p(t, n + 'l', z, desde=(0, 4.2, -4), a=(0, 4.4, 30), dur=max(300, int(largo) - 200))
        elif tipo == 'estallido':
            a1 = F.texto(txt, .62, col, lado, 0, finura=2.4); b1 = F.texto(txt, .7, F.BLANCO, F.GRIS, 0, finura=2.4)
            o(n + 'e', F.unir(F.nube(b1, 20, (13, 5, 2), 31 + i, (.45, 1), 12), F.nube(a1, 8, (14, 5, 2.4), 32 + i, (.6, 1.1), 12)), (0, 4.4, -3)); p(t - 60, n + 'e', z, desde=(0, 4.2, -3), a=(0, 6.6, 30))
        elif tipo == 'pintura':
            M = F.MANCHA; o(n + 'p', F.unir(F.mover(F.mancha(5.6, F.ROJO + M, 3, 34), (-1.4, 0, -.5)), F.mover(F.mancha(4.6, F.LETRA + M, 8, 34), (2.6, -.2, -.42)), F.mover(F.mancha(4, F.ROSA + M, 12, 30), (-4, -.4, -.46)),
                                           F.montones(260, lambda q: (q.gauss(0, 3.1), q.gauss(-.2, 1.3), q.uniform(-.4, .5)), (11, 11, 23, 2, 8, 18, 5, 1), 61, (.12, .42))))
            o(n + 'a', F.radial(.5, 3.5, 14, [F.BLANCO, col], .66, .55, F.ROSA), (0, 5.4, -3)); p(t, n + 'p', z); p(t + min(800, int(largo) // 3), n + 'a', z, giro=(0, 0, 16))
        elif tipo == 'neon':
            c = lambda x, cc, an: F.cinta([(x, 9.5, -1.8), (x + .5, 7.6, -1.7), (x - .35, 5.6, -1.6), (x + .4, 3.6, -1.7), (x - .1, 1.6, -1.8)], an, cc, 18)
            o(n + 'n', F.unir(c(-6, F.ROSA, .34), c(-6.7, F.VIOLETA, .22), c(6.2, F.CIAN, .3), c(6.9, F.ROSA, .16), F.cinta([(-6.6, 9, -2), (-5, 8.2, -1.8), (-4.4, 6.8, -1.9), (-5.3, 5.5, -2)], .2, F.ROJO),
                              F.camino([(6.9, 8.6, -2.2), (6.9, 5.4, -2.2), (6.2, 5.4, -2.2), (6.2, 3.8, -2.2)], .12, F.CIAN)))
            o(n + 'p', F.unir(F.cinta([(-7, .04, 1.2), (-4.5, .04, 2.1), (-2.2, .04, 1.4), (-1.6, .04, .3)], .55, F.CIAN, plano=True), F.cinta([(5.8, .05, 2), (4, .05, 1.2), (4.2, .05, .1), (6, .05, -.4)], .45, F.ROSA, plano=True)))
            p(t, n + 'n', z); p(t, n + 'p', z)
        elif tipo == 'arco':
            o(n + 'a', F.unir(*[F.cinta([(s * 3.1, 8.6, -2.4), (s * 1.6, 7.9, -2.3), (s * 1.3, 6.6, -2.3), (s * 2.6, 5.8, -2.4), (s * 2.9, 4.6, -2.4)], .42, F.ROSA, 25) for s in (-1, 1)],
                              *[F.cinta([(s * 2.6, 8.8, -2.5), (s * 1.1, 8.1, -2.4), (s * .9, 6.9, -2.4), (s * 2.1, 6, -2.5)], .28, k, 25) for s, k in ((-1, F.CIAN), (1, F.ROJO))])); p(t, n + 'a', z)
        elif tipo == 'rayas':
            izq = [F.camino([(-4.5 - .6 * j, 4.3 - .16 * j, -1), (-7 - .5 * j, 4.3 - .16 * j, -1), (-7 - .5 * j, 5.6 - .75 * j, -1), (-9 - .3 * j, 5.6 - .75 * j, 12)], .16, F.BLANCO) for j in range(5)]
            der = [F.camino([(4.6 + .5 * j, 3.4 - .2 * j, -1), (6.4 + .4 * j, 3.4 - .2 * j, -1), (6.4 + .4 * j, 4.4 - .72 * j, -1), (9 + .3 * j, 4.4 - .72 * j, 12)], .16, F.VERDE) for j in range(5)]
            o(n + 'r', F.unir(*izq, *der)); p(t - 120, n + 'r', z)
        elif tipo == 'notas':
            o(n + 'n', F.montones(130, lambda q: [q.uniform(-.5, .5) * c for c in (12, 4.5, 8)], (0, 1), 4 + i, (.2, .45)), (0, 2.4, 1)); p(t, n + 'n', z, desde=(0, 1.6, 1), a=(0, 3.8, 1), giro=(0, 30, 0))
        elif tipo == 'humo':
            def enjambre(an, al, fo, rr=random.Random(i)):
                ns = [(rr.uniform(-.8, .8) * an, rr.uniform(-.7, .7) * al) for _ in range(7)]
                def f(q): x, y = q.choice(ns); return x + q.gauss(0, an * .22), y + q.gauss(0, al * .24), q.uniform(-fo, fo)
                return f
            cs = ((11, 11, 23, 2, 3, 4, 1), (8, 18, 18, 9, 5, 16), (12, 12, 13, 14, 20, 0), (16, 17, 17, 8, 18, 7), (6, 10, 15, 15, 7, 19)); k = max(2, min(8, int(largo) // 900)); paso = int(largo) / k
            for j in range(k):
                for m in range(2): nm = '%sh%d_%d' % (n, j, m); S.dobles.add(nm); o(nm, F.montones(170, enjambre(3.8, 2.2, 1.3), cs[(j + i) % 5], 70 + 2 * j + m + 13 * i, (.1, .42)), (0, 4.2, -2))
                s = 1 if j % 2 else -1; a = int(t + j * paso); p(a, '%sh%d_0' % (n, j), int(a + paso * 1.5), desde=(s * 3.6, 4.7, -2), a=(s * .4, 3.8, -.8)); p(a + 90, '%sh%d_1' % (n, j), int(a + paso * 1.35), desde=(s * 2.4, 3.8, -1.6), a=(-s * 1.4, 4.9, -1), giro=(0, 0, s * 25))
        elif tipo == 'brillos':
            todas = tuple(range(12)) + (16, 18, 19)
            for k in range(2): nm = '%sb%d' % (n, k); S.dobles.add(nm); o(nm, F.montones(420, lambda q: (q.gauss(0, 4), q.gauss(0, 1.5), q.uniform(-2, 4)), todas, 95 + k + 3 * i, (.07, .26)), (0, 4.3, -1))
            S.flota(n + 'b0', t, z, (0, 4.3, -1), 1500); S.flota(n + 'b1', t, z, (0, 4.4, -.6), 1900, 2)
        elif tipo == 'munecos':
            for k in range(2): o('%sm%d' % (n, k), F.unir(*[F.mover(F.publico(.01, 1, 81 + 7 * k + q, .95, 1, F.BLANCO), (u, 0, w)) for q, (u, w) in enumerate(((-4.2, -1), (-1.5, -2.2), (1.4, -2.2), (4, -1)))]), (0, 0, 0))
            for k, a in enumerate(range(t, z, 470)): p(a, '%sm%d' % (n, k % 2), min(a + 470, z))
        elif tipo == 'iconos':
            nm = n + 'i'; S.dobles.add(nm); o(nm, F.montones(230, lambda q: (q.choice((-1, 1)) * q.uniform(1.6, 14), q.uniform(1, 6), q.uniform(3.5, 14)), tuple(range(12)) + (13, 18), 41 + i, (.2, .46), 20)); S.flota(nm, t, z)
        elif tipo == 'chispas':
            nm = n + 'c'; S.dobles.add(nm); todas = tuple(range(12)) + (16, 18, 19)
            o(nm, F.montones(600, lambda q: (q.uniform(-13, 13), q.uniform(-2.7, 3), q.uniform(-7, 7)), todas + (2, 2, 0, 1), 91 + i, (.08, .3)), (0, 2.6, 8)); p(t, nm, z, desde=(0, 2, 8), a=(0, 4, 8))
        elif tipo == 'flechas':
            o(n + 'f1', F.camino([(-7, .5, .6), (-4.6, .5, .6), (-4.6, 2.5, .6), (-2.9, 2.5, .6)], .14, F.BLANCO)); o(n + 'f2', F.camino([(-2.9, 2.5, .6), (-2.9, 4.9, .6), (2.6, 4.9, .6)], .14, F.BLANCO, True))
            o(n + 'f3', F.unir(F.camino([(7.4, .4, .5), (5.6, .4, .5), (5.6, 2.3, .5), (4.6, 2.3, .5), (4.6, .9, .5)], .12, F.VERDE), F.camino([(-1.5, 2.6, .4), (-1.5, 4.2, .4), (1.6, 4.2, .4), (1.6, 6.2, .4)], .12, F.VERDE, True)))
            p(t, n + 'f1', z); p(t + 450, n + 'f2', z); p(t + 200, n + 'f3', z)
        elif tipo == 'pared':
            o(n + 'a', F.unir(F.mover(F.mancha(4.8, F.ROSA, 51, 34), (-1.6, .3, -.5)), F.mover(F.mancha(3.6, F.VERDE, 52, 30), (2.2, -.4, -.44))), (2.4, 1.3, -1.4))
            o(n + 'b', F.unir(F.mover(F.mancha(4.4, F.LETRA, 53, 34), (.6, .5, -.4)), F.mover(F.mancha(3.2, F.ROJO, 54, 26), (-2.8, -.6, -.36)), F.mover(F.mancha(2.8, F.VIOLETA, 55, 24), (3.6, .9, -.38))), (2.4, 1.3, -1.32))
            p(t, n + 'a', z); p(t + 220, n + 'b', z)
        elif tipo == 'ciudad':
            o(n + 'c', F.unir(F.mover(F.edificios(-1, 3), (-6.6, 0, 6), (0, 12, 0)), F.mover(F.edificios(1, 9), (6.6, 0, 6), (0, -12, 0))), (0, -9.5, 0), solido=True); p(t, n + 'c', z, a=(0, -1.6, 0), dur=min(1500, int(largo)))
        elif tipo == 'barras':
            o(n + 'b', F.unir(*[F.caja(x, 0, 0, w, h, .02, k, .3) for x, w, h, k in ((-1.9, .3, 2, F.ROSA), (-1.1, .22, 1.6, F.ROSA), (-.75, .22, 1.8, F.ROJO), (-.4, .3, 1.5, F.ROSA), (-3.1, .2, 1.1, F.CIAN))]), (0, .1, -1.2))
            o(n + 'l', F.unir(F.trazo([(-.1, 1.2, -1.2), (-.5, 3, -1.3), (.3, 5, -1.4), (-.3, 7.4, -1.5), (.2, 10, -1.6)], .34, F.ROSA), F.trazo([(.5, .8, -1.2), (.9, 2.6, -1.3), (.3, 4.6, -1.4), (1.2, 7, -1.5), (.8, 10, -1.6)], .34, F.CIAN)))
            p(t, n + 'b', z); p(t, n + 'l', z)
        elif tipo == 'avion':
            J = lambda c, l: F.texto(txt, 2.1, c, l, .16, 'arialbd.ttf', 7, hippie=True); lados = lambda f, x, y, zz, e: F.unir(F.mover(f, (-x, y, zz), (0, 58, 0), e), F.mover(f, (x, y, zz), (0, -58, 0), e))
            ancho = max(1.0, len(txt) / 9); pila = lambda *cs: F.unir(*[lados(J(c, l), 6.6 - .12 * j, 4.4 - .62 * j, 4.4 + .1 * j, (.47 - .02 * j) / ancho) for j, (c, l) in enumerate(cs)])
            o(n + 'j0', pila((F.AMARILLO, F.LADO_ORO), (F.AZUL, F.VIOLETA), (F.ROSA, F.VIOLETA), (F.CIAN, F.AZUL))); o(n + 'j1', pila((F.ROSA, F.VIOLETA), (F.VIOLETA, F.AZUL), (F.AMARILLO, F.LADO_ORO), (F.VERDE, F.AZUL)))
            o(n + 'j2', pila((F.ROJO, F.LADO_ORO), (F.VIOLETA, F.AZUL), (F.ROSA, F.VIOLETA), (F.AMARILLO, F.LADO_ORO))); o(n + 'av', F.avion(9), (0, 7, -14), solido=True)
            def chorro(q): s = q.choice((-1, 1)); u = q.random() ** .8; return (s * (2.3 + 1.6 * u) + q.gauss(0, .22 + .5 * u), -5.6 * u + q.gauss(0, .2), -1 - 9 * u + q.gauss(0, .3))
            def cola(q): w = q.random(); return q.choice((-2.8, -1.5, 1.5, 2.8)) * (1 + .5 * w) + q.gauss(0, .1 + .35 * w), -.4 + q.gauss(0, .1 + .35 * w), -1 - 13 * w
            o(n + 'ch', F.montones(420, chorro, (19, 19, 0, 1), 71, (.22, .62), 30), (0, 7, -14)); o(n + 'es', F.montones(420, cola, (2, 2, 3, 11, 19), 77, (.1, .3), 60), (0, 7, -14))
            o(n + 'nb', F.montones(480, lambda q: [q.uniform(-.5, .5) * c for c in (24, 4, 22)], (19, 19, 7), 24, (.3, .8)), (0, 3.5, 6))
            seq = [0, 1, 2, 1, 2]; paso = int(largo) / len(seq)
            for j, k in enumerate(seq): p(int(t - 80 + j * paso), '%sj%d' % (n, k), int(t - 80 + (j + 1) * paso))
            v = min(2380, int(largo)); p(t - 80, n + 'av', t + v - 80, desde=(0, 5.2, -9), a=(0, 6.6, 24)); p(t - 80, n + 'es', t + int(v * 1.5), desde=(0, 5.2, -9), a=(0, 7.3, 40.9))
            p(t + 200, n + 'ch', t + v + 400, desde=(0, 5.0, -6.6), a=(0, 6.6, 28)); p(t + 900, n + 'nb', max(t + 1000, z + 400), desde=(0, 6.5, 0), a=(0, 1.2, 9), giro=(0, 50, 0))
        elif tipo == 'blanco': _blanco(S, F, np, n, t, z, txt); blancos.append((t, z))
        elif tipo == 'estelas':
            rgb = ESTELA.get(prm.get('color'), ESTELA['rosa']); quien = prm.get('quien') or 'vocalist'
            col, _ = _par(F, prm.get('color'))
            for j, h in enumerate(('Bone_Palm_R', 'Bone_Palm_L') if quien != 'drummer' else ('Bone_Hand_Index_Top_R', 'Bone_Hand_Index_Top_L')):
                modo = prm.get('modo') or 'luz'
                if modo == 'prueba': modo = 'cinta' if j == 0 else 'luz'          # para probar en el juego: mano derecha cinta, izquierda luz
                if modo == 'puntos': S.estela(t, z, quien, h, rgb); continue          # las de antes: particulas sueltas
                if modo == 'cinta':          # cintas del juego (textureribbontrail) que siguen la mano: sin ver en el juego todavia
                    S.estela(t, z, quien, h, rgb, cinta=dict(ancho=.022, historia=22, vida=(.7, 1.0), ritmo=5.0, rango=(.07, .07, .07), punta=.25)); continue
                # luz: muchas particulas chiquitas por segundo que quedan donde salieron y se apagan rapido; seguidas dibujan la estela
                # (como pintar con luz). 3 hilos: cada particula sale un poco corrida de la mano, y un hilo claro en el medio
                # como en el video de BH2: una hoja de luz ancha que se afina hacia la cola, con el centro casi blanco
                S.estela(t, z, quien, h, rgb, cinta=dict(tira=False, sigue=0.0, ancho=.16, punta=.1, vida=(.22, .34), ritmo=700.0, rango=(.02, .02, .02), textura='PH_RadialGlow_01'))
                S.estela(t, z, quien, h, tuple(min(255, c // 3 + 175) for c in rgb), cinta=dict(tira=False, sigue=0.0, ancho=.06, punta=.15, vida=(.18, .26), ritmo=500.0, textura='PH_RadialGlow_01'))
        elif tipo == 'cinta_guitarra':
            rgb = ESTELA.get(prm.get('color'), ESTELA['rosa']); quien = prm.get('quien') or 'guitarist'
            hu = prm.get('hueso') or 'Bone_Palm_L'          # la mano del mastil (el esqueleto no tiene hueso en la punta)
            S.estela(t, z, quien, hu, rgb, cinta=dict(tira=False, sigue=0.0, ancho=.22, punta=.5, vida=(.9, 1.3), ritmo=260.0, rango=(.04, .04, .04), textura='PH_Smoke_SinglePuff_Blend_02'))
            S.estela(t, z, quien, hu, tuple(min(255, c // 2 + 128) for c in rgb), cinta=dict(tira=False, sigue=0.0, ancho=.12, punta=.3, vida=(.8, 1.1), ritmo=320.0, textura='PH_RadialGlow_01'))
        elif tipo == 'luz_manos':
            rgb = ESTELA.get(prm.get('color'), ESTELA['cian']); quien = prm.get('quien') or 'vocalist'
            for h in ('Bone_Palm_R', 'Bone_Palm_L') if quien != 'drummer' else ('Bone_Hand_Index_Top_R', 'Bone_Hand_Index_Top_L'):
                # una bola de luz blanca azulada en cada mano, con un destello de estrella encima (video de BH2)
                S.estela(t, z, quien, h, rgb, cinta=dict(tira=False, sigue=0.0, ancho=.34, vida=(.1, .16), ritmo=220.0, punta=.8, textura='PH_RadialGlow_01'))
                S.estela(t, z, quien, h, (235, 245, 255), cinta=dict(tira=False, sigue=0.0, ancho=.14, vida=(.08, .12), ritmo=200.0, punta=.9, textura='PH_RadialGlow_01'))
                S.estela(t, z, quien, h, (200, 230, 255), cinta=dict(tira=False, sigue=0.0, ancho=.5, vida=(.06, .1), ritmo=40.0, punta=1.0, textura='JOW_Flare02'))
        elif tipo == 'cintas':
            quien = prm.get('quien') or 'vocalist'; c2 = F.ROSA if col == F.VERDE else F.VERDE; pasos = 6; paso = 90
            n = 'cin%d_' % col; hechos = S.__dict__.setdefault('hechos', set())          # las mismas cintas sirven para todas las veces
            if n not in hechos:
                hechos.add(n)
                for k in range(pasos): o('%sk%d' % (n, k), cintas(F, np, (col, col, c2), 360 / pasos * k / 3, 5))
            for j, a in enumerate(range(t, z, paso)): p(a, '%sk%d' % (n, j % pasos), min(a + paso, z), pegar=(quien, None))
        elif tipo == 'chispazo':
            quien = prm.get('quien') or 'vocalist'; fr = 5; paso = max(40, int(largo) // fr)
            # en el video sale del microfono que levanta el cantante; los demas, de la mano
            h = prm.get('hueso') or ('Bone_Mic_Microphone' if quien == 'vocalist' else 'Bone_Palm_R' if quien != 'drummer' else 'Bone_Hand_Index_Top_R')
            n = 'chz%d_' % col; hechos = S.__dict__.setdefault('hechos', set())
            if n not in hechos:
                hechos.add(n)
                for k in range(fr): o('%sx%d' % (n, k), chispazo(F, np, col, (k + 1) / fr, 9))
            # chispitas electricas en la mano (cintas cortitas que salen para todos lados) y al final la explosion de rayitas (cintas largas)
            rgb = ESTELA.get(prm.get('color'), ESTELA['verde']); tiro = max(t, z - 450)
            # 1) chispitas verdes alrededor del microfono, 2) un fogonazo blanco rosado grande, 3) astillas verdes que salen volando
            if tiro - t > 200: S.estela(t, tiro, quien, h, rgb, cinta=dict(tira=False, sigue=0.0, ancho=.07, vida=(.08, .2), ritmo=220.0, rapidez=(.4, 1.2), abre=180.0, radia=True, punta=.3, rango=(.05, .05, .05), textura='JOW_Spark01'))
            S.estela(tiro, min(z, tiro + 180), quien, h, (255, 215, 255), cinta=dict(tira=False, sigue=0.0, ancho=1.4, vida=(.15, .3), ritmo=300.0, punta=1.6, textura='PH_RadialGlow_01'))
            S.estela(tiro, min(z, tiro + 120), quien, h, (255, 255, 255), cinta=dict(tira=False, sigue=0.0, ancho=.7, vida=(.1, .2), ritmo=200.0, punta=1.4, textura='JOW_Flare02'))
            S.estela(tiro, min(z, tiro + 220), quien, h, rgb, cinta=dict(tira=False, sigue=0.0, ancho=.12, vida=(.3, .6), ritmo=900.0, rapidez=(3.0, 7.0), abre=200.0, radia=True, fuerza=(0, -2, 0), punta=.3, textura='JOW_Spark01'))
            paso = max(40, (z - tiro) // fr)
            for k in range(fr): p(tiro + k * paso, '%sx%d' % (n, k), tiro + (k + 1) * paso, pegar=(quien, h))
        elif tipo == 'monedas':
            yy, xx = np.mgrid[-32:32, -32:32]; m = ((xx + .5) ** 2 + (yy + .5) ** 2 < 31 ** 2).astype(np.uint8) * 255; m[((xx + .5) ** 2 + (yy + .5) ** 2 < 22 ** 2) & ((xx + .5) ** 2 + (yy + .5) ** 2 > 18 ** 2)] = 0
            cara, canto = (F.LETRA, F.LADO) if prm.get('color') == 'cobre' else (F.AMARILLO, F.LADO_ORO)          # cobre: las monedas de un centavo del video
            mo = F.de_mascara(m, .34, cara, .05, canto, 1.2)
            for j in range(2):
                nm = '%sm%d' % (n, j); o(nm, F.nube(mo, 70, (13, 7, 7), 81 + i * 3 + j, (.7, 1.25), 180), (0, 11, 0), solido=True)
                p(t + j * int(largo) // 3, nm, z, desde=(0, 11 + 3 * j, 1), a=(0, -6, 1.5))
        elif tipo == 'dibujo':
            png = (plan.get('dibujos') or {}).get(prm.get('imagen') or '')
            if not png: continue
            import dibujo
            o(n + 'd', dibujo.forma(png, float(prm.get('alto') or 3)), (0, 4.6, -2), solido=bool(prm.get('opaco'))); m = prm.get('mueve') or 'aparece'
            if m == 'vuela': p(t, n + 'd', z, desde=(0, 4.4, -5), a=(0, 4.6, 30))
            elif m == 'flota': S.flota(n + 'd', t, z, (0, 4.6, -2))
            elif m == 'salta': S.salta(t, n + 'd', z, (0, 2.9, -1.5), (0, 3, -1.4))
            else: p(t, n + 'd', z, desde=(0, 4.6, -2.6), a=(0, 4.6, -1.6))
        elif tipo == 'captura':
            izq = prm.get('lado', 'izq') == 'izq'; S.captura(t, z, prm.get('quien') or 'guitarist', izq, 245 if izq else 660)
        elif tipo == 'palabras': _palabras(S, F, np, n, letra, t, z)
        elif tipo == 'pila':
            Y = lambda w, a, c, l: F.texto(w, a, c, l, .12)
            o(n + 'p', F.unir(*[F.mover(Y(txt, a, c, l), (x, y, .1 * j)) for j, (a, c, l, x, y) in enumerate(((1.5, F.AMARILLO, F.LADO_ORO, -.8, 2.6), (1, F.AMARILLO, F.LADO_ORO, 2, 1.1), (.7, F.CIAN, F.AZUL, -3.9, 1.4),
                                                                                                         (1, F.LETRA, F.LADO, -2, -.1), (.7, F.ROJO, F.LADO, 2.8, -.5), (.9, F.ROSA, F.VIOLETA, .6, -1.6)))]), (0, 5.3, -1.8)); p(t, n + 'p', z, a=(0, 5, 1.2))
    S = S0
    for a, z in blancos: S.luces(plan, a - 130, z)          # la sala en siluetas mientras dura el blanco
    tomas = sorted([(int(x['a']), int(x['z']), tuple((k[0], tuple(k[1]), tuple(k[2])) + tuple(k[3:]) for k in x['claves'])) for x in plan.get('tomas_escena') or [] if len(x.get('claves') or []) >= 2], key=lambda x: x[0])
    S.tomas = []
    for x in tomas:          # dos tomas encimadas: la que empieza despues corta a la anterior
        if S.tomas and S.tomas[-1][1] > x[0]: S.tomas[-1] = (S.tomas[-1][0], x[0], S.tomas[-1][2])
        if S.tomas and S.tomas[-1][1] - S.tomas[-1][0] < 100: S.tomas.pop()
        S.tomas.append(x)
    S.sin_huecos()


def _doble(F, f):
    P, T, I = f; return F.unir((P, T, I), (P, T, np_rev(I)))


def np_rev(I): return I[:, ::-1]


def cintas(F, np, cols, desde, semilla):
    """Tres cintas anchas en espiral alrededor del cuerpo (el musico queda en el centro, los pies en 0); se apagan hacia la cola. desde = angulo del cuadro."""
    import math, random as _r
    q = _r.Random(semilla); fs = []
    for j, c in enumerate(cols):
        a0 = math.radians(desde + j * 120 + q.uniform(-15, 15)); y0 = .45 + .5 * j; r = .62 + .1 * j
        g = np.linspace(0, math.radians(-210), 14); pts = [(r * math.sin(a0 + x), y0 + .55 * math.sin(x * 1.3 + j) + .35 * (-x / math.pi), r * math.cos(a0 + x)) for x in g]
        P, T, I = F.trazo(pts, .2 - .03 * j, c, afina=(.6, .05)); T = F.uv(c + F.HUMO, np.repeat(np.linspace(0, 1, len(P) // 2), 2)); fs.append(_doble(F, (P, T, I)))
    return F.unir(*fs)


def chispazo(F, np, col, u, semilla):
    """Un cuadro de la explosion de rayitas (u de 0 a 1): salen del centro y se alejan, cada vez mas finas."""
    import random as _r
    q = _r.Random(semilla); fs = []
    for k in range(24):
        d = np.array([q.gauss(0, 1) for _ in range(3)]); d /= np.linalg.norm(d) + 1e-9; v = q.uniform(.5, 1); r1 = (.04 + .5 * u) * v; r0 = r1 * (.35 + .4 * u)
        fs.append(_doble(F, F.trazo([tuple(d * r0), tuple(d * (r0 + r1) / 2), tuple(d * r1)], .025 * (1.2 - u * .7), F.BLANCO if k % 4 == 0 else col)))
    return F.unir(*fs)


def destello(F, np, col, largo=.2):
    """Un destello de luz que se ve desde cualquier lado: puntas finas en los tres planos y un centro blanco."""
    fs = []
    for k, ang in enumerate(np.linspace(0, np.pi, 6, endpoint=False)):
        for plano in range(3):
            d = np.array([np.cos(ang), np.sin(ang), 0.0]); d = np.roll(d, plano); l = largo * (1 if k % 2 == 0 else .55)
            P, T, I = F.trazo([tuple(-d * l), (0, 0, 0), tuple(d * l)], .028, col if k % 2 else F.BLANCO); fs += [(P, T, I), (P, T, np.asarray(I)[:, ::-1])]          # las dos caras
    return F.unir(*fs)


def _palabras(S, F, np, n, letra, t0, t1):
    pal = []
    for t, w in letra:
        if not t0 <= t < t1: continue
        if pal and (w.startswith('=') or pal[-1][1].endswith('-')): pal[-1][1] = pal[-1][1].rstrip('-') + w.lstrip('=')
        else: pal.append([t, w])
    pal = [(t, w.strip('=-+#^ ')) for t, w in pal if w.strip('=-+#^ ')][:8]
    if not pal: return
    alto = .85; fs = [F.texto(w, alto, F.CREMA, F.LADO, .1, grosor=5) for _, w in pal]; k = len(pal); anc = [float(np.ptp(f[0][:, 0])) for f in fs]; x = -(sum(anc) + .35 * (k - 1)) / 2
    if sum(anc) > 14: e = 14 / sum(anc); fs = [F.mover(f, esc=e) for f in fs]; anc = [a * e for a in anc]; x = -(sum(anc) + .35 * (k - 1)) / 2
    for i, ((t, w), f, an) in enumerate(zip(pal, fs, anc)):
        q = (x + an / 2, 5 + .42 * alto * (k - 1) - i * .84 * alto, 0); x += an + .35; m = '%sw%d' % (n, i); S.objeto(m, f, q); S.pone(t - 60, m, t1, a=(q[0] * 1.12, q[1] + .25, q[2] + 2.6))


def _blanco(S, F, np, n, t, z, txt):
    """El tramo blanco de Song 2: media esfera blanca detras de la banda (mas cerca que las paredes de cualquier sala) y los dibujos encima."""
    import escenas_video as E
    o, p = S.objeto, S.pone; P, T, I = E.esfera(True, 5.2); P = np.asarray(P); I = np.asarray(I).reshape(-1, 3); I = I[P[I][:, :, 2].mean(1) < .3]
    o(n + 'fondo', (P, F.uv(F.GRIS, np.full(len(P), .45)), I), (0, 1.5, 0), solido=True)
    q = lambda *ps: [((x - 527) * .0166, -.35 + (257 - y) * .0166, 0) for x, y in ps]; D = (0, 0, -4.6); P2, T2, I2 = F.texto(txt, 2.5, F.AMARILLO, F.LADO_ORO, 0); T2 = T2.copy(); T2[:, 1] = .62
    o(n + 'woo', F.mover((P2, T2, I2), (0, 1.35, -8.5)))
    s = lambda a, b, k, an, col, dx, dy: [F.trazo(q((a[0] + j * dx, a[1] + j * dy), ((a[0] + b[0]) / 2 + j * dx, (a[1] + b[1]) / 2 - 6 + j * dy), (b[0] + j * dx * .4, b[1] + j * dy * .4)), an, col) for j in range(k)]
    o(n + 't1', F.unir(F.trazo(q((300, 268), (380, 258), (460, 264), (520, 252)), .13, F.VERDE), F.trazo(q((560, 262), (660, 266), (760, 258)), .14, F.VERDE), F.trazo(q((575, 255), (680, 258), (800, 250)), .1, F.AMARILLO)), D)
    o(n + 't2', F.unir(*s((365, 240), (500, 205), 4, .12, F.ROJO, 12, 7), *s((565, 205), (700, 238), 4, .12, F.ROJO, 10, 7), F.trazo(q((215, 218), (320, 240), (440, 236), (520, 212)), .14, F.CIAN), F.trazo(q((590, 195), (680, 225), (790, 214)), .13, F.LETRA)), D)
    o(n + 't3', F.unir(F.trazo(F.ovalo(*q((342, 170))[0][:2], 2.6, .85, 0, 215, -35, 13), .24, F.AZUL, (.9, .1)), F.trazo(F.ovalo(*q((365, 285))[0][:2], 1.3, .5, .02, 20, 380, 11), .12, F.VERDE),
                       *s((238, 232), (300, 335), 5, .1, F.ROJO, 11, 2), *s((845, 212), (768, 335), 5, .1, F.ROJO, -10, 3), F.trazo(q((600, 118), (680, 108), (742, 138), (690, 165)), .14, F.CIAN)), D)
    pp = lambda x, y: ((x - 527) * .0245, -.3 + (264 - y) * .0245)
    o(n + 'rosa', F.unir(F.mover(F.mancha(6.2, F.ROSA, 21, 34), (*pp(250, 184), .05)), F.mover(F.mancha(1.5, F.ROSA, 22, 14), (*pp(424, 72), .05))), D)
    o(n + 'verde', F.unir(F.mover(F.mancha(6.6, F.VERDE, 33, 44), (*pp(552, 52), .1)), F.mover(F.mancha(1.7, F.VERDE, 34, 14), (*pp(392, 92), .1))), D)
    o(n + 'violeta', F.unir(F.mover(F.mancha(3.6, F.VIOLETA, 45, 22), (*pp(852, 150), .15), esc=(.85, 1.25, 1)), F.mover(F.mancha(1.1, F.VIOLETA, 46, 8), (*pp(757, 158), .15))), D)
    C = np.array([0, .55, -6.5]); R = lambda g, r: tuple(C + [r * math.cos(math.radians(g)), r * math.sin(math.radians(g)) * .8, r * .42]); fs = []
    for a, b in ((174, 157), (150, 145), (139, 124), (89, 82), (77, 71), (41, 33), (28, 20), (12, 6)):
        V = np.array([R(a, .6), R(b, .6), R(b, 24), R(a, 24)]); fs.append((V, F.uv(F.BLANCO, np.full(4, .1)), np.array([(0, 1, 2), (0, 2, 3)])))
        for g in (a, b): w = .16; V = np.array([R(g - w, .6), R(g + w, .6), R(g + w, 24), R(g - w, 24)]) + [0, 0, .04]; fs.append((V, F.uv(F.NEGRO, np.zeros(4)), np.array([(0, 1, 2), (0, 2, 3)])))
    o(n + 'rayos', F.unir(*fs))
    e = (z - t) / 3600; at = lambda ms: int(t + ms * e)          # los tiempos del video, estirados al largo elegido
    p(t - 200, n + 'fondo', z + 60); p(at(130), n + 'woo', at(2050), desde=(0, -1.6, -27), a=(0, 0, 0), dur=330)
    for k, d in (('t1', 200), ('t2', 400), ('t3', 640)): p(at(d), n + k, z + 60)
    for k, d, x, y in (('rosa', 950, -6.8, 1.7), ('verde', 1230, .5, 4.7), ('violeta', 1640, 8, 2.5)): p(at(d), n + k, z + 60, desde=(x * .7, y * .7, -27), a=(0, 0, -4.6), dur=170)
    p(at(2340), n + 'rayos', z + 60)


EVENTOS = ('esc_objeto', 'esc_fuera', 'esc_limpiar')


def autorizar(sid):
    """El juego solo corre los guiones de una cancion que estan en g_valid_script_events; Ultimate Edition suma los "event:#XXXXXXXX" de los songs.txt
    de sus carpetas imported-songs-* (valen para todas las canciones). Los pone en la linea de esta cancion si es importada, si no en la primera que haya.
    Devuelve el songs.txt tocado, o None si no hay ninguna carpeta de canciones importadas."""
    import oficiales, escenas_video as E
    ev = ['event:#%08X' % E.K(n) for n in EVENTOS]; v = oficiales.pak_importada(sid); fs = ([v.parent / 'songs.txt'] if v else []) + [c / 'songs.txt' for c in oficiales.carpetas_importadas()]
    for f in fs:
        if not f.is_file(): continue
        ls = f.read_text('utf8', 'replace').splitlines(); quiero = sid.lower() if v and f.parent == v.parent else None
        for i, x in enumerate(ls):
            w = x.split()
            if not w or w[0].startswith('#') or (quiero and w[0].lower() != quiero): continue
            if all(e in w for e in ev): return f
            ls[i] = ' '.join(w + [e for e in ev if e not in w]); f.write_text('\n'.join(ls) + '\n', 'utf8', newline='\n'); return f
    return None


def construir(info, plantilla, sid, plan):
    """rb3_pak.construir con los efectos: la cancion y su escena (est['_escena'])."""
    import escena_objetos as EO, escenas_video as E, rb3_pak
    if plan.get('escenas'): raise ValueError('Los efectos 3D de escena y las escenas de video (Fondo 360, Sphere, Cubo...) no van juntos en la misma canción: dejá unos u otros.')
    if plan.get('modelos_3d'):
        from taller_materiales import EscenaModelos
        from taller_modelos import add_objects
        S = EscenaModelos(sid)
        add_objects(S, plan)
    else:
        S = EO.Escena(sid)
    aplicar(S, plan)
    if not S.obj and not S.tomas and not S.evs: q = copy.deepcopy(plan); q['efectos'] = []; q['tomas_escena'] = []; q['modelos_3d'] = []; return rb3_pak.construir(info, plantilla, sid, q)
    if not S.obj: S.objeto('esc_nada', _formas().caja(0, -50, 0, .01, .01, .01, 0))          # la escena necesita al menos un objeto
    base = pathlib.Path(getattr(sys, '_MEIPASS', None) and sys.executable or __file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='ghwor_efectos_') as d:
        S.carpeta = pathlib.Path(d); q = copy.deepcopy(plan); q['efectos'] = []; q['tomas_escena'] = []; q['modelos_3d'] = []
        antes = {k: getattr(E, k) for k in ('exportar', 'capas', 'ventanas', 'leer_ska')}; b = [0, 1000, 'fondo', dict(img='x', quien='gbvd', letra='v')]; q['escenas'] = [b]; leer = E.leer_ska
        E.exportar = S.exportar; E.capas = S.capas; E.ventanas = lambda pl, dur=None: [(a, z, b) for a, z, _ in S.tomas]; E.leer_ska = lambda k: S.skas.get(E.U(k)) or leer(k)
        try: pak, est, qs = rb3_pak.construir(info, plantilla, sid, q)
        finally:
            for k, f in antes.items(): setattr(E, k, f)
    esc = est.get('_escena')
    if esc and len(esc) > TOPE_ESCENA: raise ValueError('Los efectos de escena pesan %.2f MB y el juego carga hasta %.2f MB: sacá algunos (los que más pesan: humo, brillos, chispas, avión, tramo blanco).' % (len(esc) / 1e6, TOPE_ESCENA / 1e6))
    est['efectos'] = len(plan.get('efectos') or []) + len(plan.get('modelos_3d') or []); est['escenas'] = 0
    return pak, est, qs
