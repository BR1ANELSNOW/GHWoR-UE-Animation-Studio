"""Que camara pone Warriors of Rock en cada instante de una cancion, con las reglas de sus scripts (qb ce6492e4: 09e5711e, a5bb57bb, 1590418e).

Vale con el mod 'Camaras del Studio (sin azar)' prendido (sin el, el juego sortea la toma y la duracion).

Reglas:
  - hay dos listas en el .perf: cortes normales y camaras de momento. Un momento gana si empieza antes o junto con el corte normal que sigue,
    y se come los cortes normales que empiezan antes de su final (menos 100 ms).
  - la variante es int(inicio del corte / 1000) % cantidad de tomas, tambien cuando la toma se repite.
  - cuando un corte termina y no hay otro, el juego vuelve a arrancar la MISMA toma cada 3 s (o hasta la proxima nota de luz 57/58, si cae entre
    2 y 6 s).
  - cuando se acaban los cortes normales, los momentos que quedan ya no mandan la camara.
"""
import bisect
from collections import namedtuple

MARGEN_MOMENTO = 100
# la toma general (nota 30) que arranca justo cuando termina una camara de momento no sale: el juego repite la del momento
# (logs 364 y 366: 39290, 105910, 115013). Un corte comun en el mismo borde si sale (15440, 33980) y la 30 despues de un corte comun tambien (51190).
NOTA_RELLENO = 30
LARGO_MINIMO = 200
SIN_LARGO = 3000

# Log 709 (27-11): CLIP y el script de camara arrancan con el mismo GetSongTimeMS,
# pero PlayIGCCam aparece 25-27 ms despues. La vista tiene que mostrar ese mismo
# orden: primero cambia el cuerpo y un tick de script despues cambia la toma.
DEMORA_CAMARA_MS = 25

# ini..fin: cuando se ve; largo: en cuanto hace su recorrido; corte: inicio del corte que la pidio (define la variante); repetida: la puso el juego
Tramo = namedtuple('Tramo', 'ini fin largo nota corte momento repetida')


def elegidos(cortes, momentos):
    """Los cortes que el juego llega a disparar: [(inicio, largo, nota, es de momento)]."""
    C = sorted(tuple(c[:3]) for c in cortes)
    M = sorted(tuple(c[:3]) for c in momentos)
    out, i, j = [], 0, 0
    while i < len(C):
        if j < len(M) and M[j][0] <= C[i][0]:
            t, largo, nota = M[j]
            out.append((t, largo, nota, True))
            j += 1
            while i < len(C) and (C[i][0] < t + largo - MARGEN_MOMENTO or (C[i][0] <= t + largo and C[i][2] == NOTA_RELLENO)):
                i += 1
        else:
            out.append(C[i] + (False,))
            i += 1
    return out


def tramos(cortes, momentos, luces=(), duracion=0):
    """Lista de Tramo en orden, con las repeticiones que agrega el juego. luces = [(ms, valor comprimido)]."""
    E = elegidos(cortes, momentos)
    marcas = sorted(int(t) for t, v in luces if (int(v) >> 16) & 0xff in (57, 58))
    out = []
    for k, (t, largo, nota, mom) in enumerate(E):
        hasta = max(t, E[k + 1][0]) if k + 1 < len(E) else max(int(duracion), t + largo)
        ini = t
        dur = largo if largo > LARGO_MINIMO else SIN_LARGO
        repetida = False
        while ini < hasta:
            if repetida or largo <= LARGO_MINIMO:
                dur = SIN_LARGO
                p = bisect.bisect_right(marcas, ini + SIN_LARGO)
                if p < len(marcas) and 2000 < marcas[p] - ini < 6000:
                    dur = marcas[p] - ini
            fin = min(ini + dur, hasta)
            out.append(Tramo(ini, fin, dur, nota, t, mom, repetida))
            ini = fin
            repetida = True
    return out


def en(lista, ms):
    """El Tramo logico que pide el evento en ese instante, o None."""
    i = bisect.bisect_right(lista, ms, key=lambda x: x.ini) - 1
    return lista[i] if i >= 0 and ms < lista[i].fin else None


def tiempo_camara(ms):
    """Reloj de la toma visible; el cuerpo sigue usando el reloj normal del plan."""
    return max(0, int(ms) - DEMORA_CAMARA_MS)


def en_visible(lista, ms):
    """La toma que el juego llega a mostrar: su cambio visible sale un tick despues."""
    return en(lista, tiempo_camara(ms))
