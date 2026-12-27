"""El baterista como lo arma Warriors of Rock (arbol de animacion ef16ec16/e8d402f0), a partir de las drums_notes de la cancion.

  pose fija     drum_<izq><der> (cuerpo) + drum_<izq><der>_ik (objetivos de las manos) + drum_fingers (dedos, pies, pedales). Hay una por cada
                par de piezas: h1 hi-hat, s1 redoblante, t1 t2 t3 toms, c1 c2 c3 platos; primero la mano izquierda. Al cambiar de pieza la mano usa
                todo el hueco entre sus dos golpes, con curva suave: el cuerpo sale 150 ms antes y llega 150 ms despues; el objetivo, 72 ms.
  se le suma    giro = base x diferencia, traslacion = base + diferencia: drum_loop_generic_100, el pie y, por mano, la mezcla continua de
                drum_<par>_{q,m,s}hit_{l,r} segun el hueco, los tres en la misma fase (0 = impacto, 1 = impacto siguiente) y con su fuerza.
  fase          lineal entre dos golpes; si el hueco pasa de 2433 ms sube hasta 0,4521, espera y completa justo para el que viene.
  IK            cada brazo va al objetivo solo en la medida de su fuerza de IK: pegado en el impacto, suelto (pose + diferencia) al esperar.
                Esa soltura es la que da la velocidad de la nota (byte alto del valor, 0-127).
Script 22266dd3/473164c7; constantes 4f73986b, e9d21e04, 71aeedb1, 0db13bf6, bd771b5a, 10406079.
Todo se lee de la copia del juego del usuario; no se empaqueta nada.
"""
import bisect
import struct

import numpy as np

import core
from qblib import key

ID = np.array([0.0, 0.0, 0.0, 1.0])
RAPIDO, MEDIO, LENTO = 166.66, 533.33, 2433.33          # hueco (ms) de cada tipo de golpe a toda velocidad; a velocidad 0, rapido y medio duran el doble
ESPERA, TOPE = 0.4521, 0.9041                            # fase donde espera un golpe largo y donde esta mas levantado
ESPERA_CORTO, TOPE_CORTO = 0.125, 0.68                   # lo mismo en un golpe medio
PIE_LENTO, PIE_ESPERA, PIE_FUERZA = 1533.33, 0.391, 0.92
ADELANTO_CUERPO, ADELANTO_OBJETIVO = 150.0, 72.0
VELOCIDAD = 0x77 / 127.0                                 # la que escribe el exportador cuando arma las notas
# lo que se mueve de la bateria al pegarle (e7a6db30/88439652): 21 cuadros desde el impacto
DE_LA_PIEZA = {'h1': 'gh_drum_cymbal_hh_closed', 's1': 'gh_drum_snare', 't1': 'gh_drum_tom_1', 't2': 'gh_drum_tom_2',
               'c1': 'gh_drum_cymbal_1', 'c2': 'gh_drum_cymbal_2', 'c3': 'gh_drum_cymbal_3_1', None: 'gh_drum_kick'}
INICIAL = ('s1', 't3')        # el juego arranca en S1T3
PATADA = 30
# notas de drums_notes: la mano izquierda es n y la derecha n + 30
PIEZA = {1: 't3', 2: 't3', 3: 't2', 4: 't1', 5: 's1', 6: 's1', 7: 's1', 8: 's1', 9: 'h1', 10: 'h1', 11: 'h1', 12: 'c3', 13: 'c1', 14: 'c1',
         15: 'c2', 16: 'c1', 17: 'c1', 18: 'c2'}
# sin drums_notes se deduce del chart: bit -> (pieza, mano preferida)
DE_CHART = {2: ('s1', 'l'), 4: ('h1', 'r'), 8: ('t2', 'r'), 1: ('t3', 'r'), 16: ('c1', 'r')}


def suave(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def mezclar(a, b, f):
    """nlerp por el camino corto, para arreglos (128,4)."""
    s = np.where((a * b).sum(1, keepdims=True) < 0, -1.0, 1.0)
    q = a * (1 - f) + b * s * f
    return q / (np.linalg.norm(q, axis=1, keepdims=True) + 1e-12)


def golpes_de(notas, chart=()):
    """{'l': [(ms, pieza, velocidad)], 'r': [...], 'pie': [...]} de drums_notes [(ms, valor)]; si no hay, del chart [(ms, mascara)]."""
    out = {'l': [], 'r': [], 'pie': []}
    for t, v in notas:
        n = (int(v) >> 16) & 0xff; vel = min(1.0, ((int(v) >> 24) & 0xff) / 127.0)
        if n == PATADA: out['pie'].append((int(t), None, vel))
        elif n in PIEZA: out['l'].append((int(t), PIEZA[n], vel))
        elif n - 30 in PIEZA: out['r'].append((int(t), PIEZA[n - 30], vel))
    if not (out['l'] or out['r']):
        out['pie'] = []
        ult = {'l': -9999, 'r': -9999}
        for t, m in sorted(chart):
            usadas = set()
            if m & 32: out['pie'].append((int(t), None, VELOCIDAD))
            for bit, (pieza, mano) in DE_CHART.items():
                if not m & bit: continue
                if mano in usadas or t - ult[mano] < RAPIDO: mano = 'l' if mano == 'r' else 'r'
                if mano in usadas: continue
                usadas.add(mano); ult[mano] = t; out[mano].append((int(t), pieza, VELOCIDAD))
    return {k: sorted({x[0]: x for x in v}.values(), key=lambda x: x[0]) for k, v in out.items()}


class Coreografia:
    """(giros (128,4), traslaciones (128,3)) locales del baterista en un instante."""

    def __init__(self, archivo, sk):
        self.archivo, self.sk = archivo, sk
        self._fijas, self._poses, self._difs = {}, {}, {}
        self.fijar_golpes({'l': [], 'r': [], 'pie': []})
        self.pose_fija(*INICIAL)          # si faltan los archivos del juego, falla aca y no al dibujar

    def fijar_golpes(self, golpes):
        self.golpes = golpes
        self.tiempos = {k: [x[0] for x in v] for k, v in golpes.items()}

    def _capa(self, nombre):
        if nombre not in self._fijas:
            d = self.archivo.leer(key(nombre))
            if not d: raise ValueError('el juego no trae ' + nombre)
            po, = struct.unpack_from('>I', d, 0x18)
            qp, tp = struct.unpack_from('>2I', d, 0x78)
            m = struct.unpack_from('>4I', d, po + 4)
            hs = np.array([b for b in range(128) if m[b // 32] >> (b % 32) & 1], dtype=int)
            Q = np.frombuffer(d, '>f4', 512, qp).reshape(128, 4).astype(np.float64)
            T = np.frombuffer(d, '>f4', 512, tp).reshape(128, 4)[:, :3].astype(np.float64)
            self._fijas[nombre] = hs, Q[hs], T[hs]
        return self._fijas[nombre]

    def pose_fija(self, izq, der):
        """(cuerpo, objetivos) del par: cada uno (giros, traslaciones), con su mascara de huesos aparte para mezclarlos por separado."""
        par = izq + der
        if par not in self._poses:
            q0 = np.array(self.sk.rest_q, dtype=np.float64); t0 = np.zeros((128, 3))
            hs, Q, T = self._capa('drum_fingers')
            q0[hs] = Q; t0[hs] = T
            capas = []
            for nombre in ('drum_' + par, 'drum_%s_ik' % par):
                hs, Q, T = self._capa(nombre)
                q, t = q0.copy(), t0.copy(); q[hs] = Q; t[hs] = T
                capas.append((q, t))
            self._poses[par] = capas, self._capa('drum_%s_ik' % par)[0]
        return self._poses[par]

    def diferencia(self, nombre):
        """(cuadros, giros, traslaciones) de una animacion diferencia, con las claves ya ordenadas; None si el juego no la trae."""
        if nombre not in self._difs:
            d = self.archivo.leer(key(nombre))
            c = core.Clip.from_ska(d) if d else None
            if c is not None:
                def pistas(de):
                    out = []
                    for b, ks in de.items():
                        if ks:
                            ts = sorted(ks); out.append((b, ts, [np.asarray(ks[x], dtype=np.float64) for x in ts]))
                    return out
                c = (c.frames, pistas(c.rot), pistas(c.trans))
            self._difs[nombre] = c
        return self._difs[nombre]

    def _donde(self, mano, ms, adelanto):
        """{pieza: peso} de la mano: los cambios de pieza se funden uno sobre otro."""
        G, T = self.golpes[mano], self.tiempos[mano]
        ini = INICIAL[0 if mano == 'l' else 1]
        i = bisect.bisect_right(T, ms + adelanto)           # G[:i] ya empezo su cambio al siguiente
        j = min(i, len(G) - 1)
        while j >= 0 and T[j] + adelanto > ms: j -= 1       # G[j] es el ultimo al que llego del todo
        pesos = {G[j][1] if j >= 0 else ini: 1.0}
        for n in range(j + 1, min(i + 1, len(G))):
            t1, a = G[n][:2]; t0 = T[n - 1] if n else t1 - 2000.0
            s = suave((ms - (t0 - adelanto)) / max(1.0, t1 - t0 + 2 * adelanto))
            if s <= 0: continue
            pesos = {k: p * (1 - s) for k, p in pesos.items()}
            pesos[a] = pesos.get(a, 0.0) + s
        return pesos

    def _base(self, ms):
        """Pose fija mezclada: el cuerpo y los objetivos de las manos cambian de pieza con distinto adelanto."""
        res = []; mascara = None
        for capa, adelanto in ((0, ADELANTO_CUERPO), (1, ADELANTO_OBJETIVO)):
            L, R = self._donde('l', ms, adelanto), self._donde('r', ms, adelanto)
            Q = T = ref = None
            for izq, pl in L.items():
                for der, pr in R.items():
                    p = pl * pr
                    if p < 1e-4: continue
                    capas, mascara = self.pose_fija(izq, der)
                    q, t = capas[capa]
                    if Q is None: ref = q; Q = q * p; T = t * p
                    else: Q += q * (p * np.where((q * ref).sum(1, keepdims=True) < 0, -1.0, 1.0)); T += t * p
            res.append((Q / (np.linalg.norm(Q, axis=1, keepdims=True) + 1e-12), T))
        (q, t), (qo, to) = res
        q[mascara] = qo[mascara]; t[mascara] = to[mascara]
        return q, t

    def _fase(self, quien, ms, lento, espera):
        """(fase 0..1, hueco, indice del golpe que viene)."""
        T = self.tiempos[quien]; i = bisect.bisect_right(T, ms)
        antes = T[i - 1] if i else None
        sig = T[i] if i < len(T) else None
        if antes is not None and sig is not None and sig - antes <= lento:
            return (ms - antes) / float(max(1, sig - antes)), float(max(1, sig - antes)), i
        p = min(espera, (ms - antes) / lento) if antes is not None else espera
        if sig is not None: p = max(p, 1.0 - (sig - ms) / lento)
        return p, float(sig - antes) if antes is not None and sig is not None else 1e9, i

    def _golpe(self, mano, ms):
        """dict(fase, mezcla q-m-s, fuerza del golpe, fuerza de IK, par) de una mano, como lo calcula el juego en cada cuadro."""
        p, hueco, i = self._fase(mano, ms, LENTO, ESPERA)
        G = self.golpes[mano]
        v = G[i][2] if i < len(G) else 0.7
        v0 = G[i - 1][2] if i else 0.7
        rapido = RAPIDO * (2 - v); medio = MEDIO * (2 - v)
        w = min(1.0, hueco / rapido)
        if hueco < rapido: x = 0.0
        elif hueco < medio: x = 0.5 * (hueco - rapido) / (medio - rapido)
        elif hueco < LENTO: x = 0.5 + 0.5 * (hueco - medio) / (LENTO - medio)
        else: x = 1.0
        a = max(0.0, 2 * x - 1)
        h = ESPERA * a + ESPERA_CORTO * (1 - a); c = TOPE * a + TOPE_CORTO * (1 - a)
        e = 1 - p / c * v if p < c else 1 - (1 - (p - c) / (1 - c)) * v
        if x < 0.5:
            ik = (1 - 2 * x) + e * 2 * x
            f = min(1.0, w * (1 + (1 - 2 * x) * (1 - (v0 * (1 - p) + v * p))))
        else:
            z = 1 - p / h if p < h else (1 - (c - p) / (c - h)) * (1 - v) if p < c else e
            ik = e * (1 - a) + z * a
            f = w
        ik = min(1.0, max(0.0, ik))
        # el par del clip: adonde va esta mano y donde esta la otra cuando esta pega
        otra = 'r' if mano == 'l' else 'l'
        a_donde = G[min(i, len(G) - 1)][1] if G else INICIAL[0 if mano == 'l' else 1]
        j = bisect.bisect_right(self.tiempos[otra], G[i][0] if i < len(G) else ms)
        la_otra = self.golpes[otra][j - 1][1] if j else INICIAL[0 if otra == 'l' else 1]
        par = a_donde + la_otra if mano == 'l' else la_otra + a_donde
        return dict(fase=p, x=x, fuerza=f, ik=ik * ik, par=par, propia=a_donde + a_donde)       # curva del nodo de IK: 1 - u^2 del lado suelto

    def pose(self, ms):
        """(giros, traslaciones, fuerza de IK de los brazos (izquierdo, derecho))."""
        q, t = self._base(ms)

        def muestra(nombre, fase=None, cuadro=None):
            c = self.diferencia(nombre)
            if c is None: return {}, {}
            f = fase * (c[0] - 1) if cuadro is None else cuadro
            out = {}, {}
            for n in (0, 1):
                for b, ts, vs in c[1 + n]:
                    j = bisect.bisect_right(ts, f) - 1
                    if j < 0: x = vs[0]
                    elif j >= len(ts) - 1: x = vs[-1]
                    else:
                        u = (f - ts[j]) / float(ts[j + 1] - ts[j]); s = vs[j + 1]
                        if n == 0 and float(vs[j] @ s) < 0: s = -s
                        x = vs[j] + (s - vs[j]) * u
                    if n == 0 and x[3] < 0: x = -x
                    out[n][b] = x
            return out

        def sumar(partes, fuerza=1.0):
            """Aplica como diferencia la mezcla de partes [(peso, (giros, traslaciones))], escalada por su fuerza."""
            giros, tras = {}, {}
            for peso, (dq, dt) in partes:
                for b, d in dq.items(): giros[b] = giros.get(b, 0.0) + (d - ID) * peso
                for b, d in dt.items(): tras[b] = tras.get(b, 0.0) + d * peso
            for b, d in giros.items():
                d = ID + d * fuerza; q[b] = core.qmul(q[b], d / np.linalg.norm(d))
            for b, d in tras.items(): t[b] += d * fuerza

        iks = {}
        for mano in ('r', 'l'):                             # orden del arbol: derecha, izquierda, balanceo, pie
            g = self._golpe(mano, ms); iks[mano] = g['ik']
            par = g['par']
            if self.diferencia('drum_%s_mhit_%s' % (par, mano)) is None: par = g['propia']          # el juego no trae golpes para ese par
            x = g['x']; a = max(0.0, 2 * x - 1)
            pesos = (max(0.0, 1 - 2 * x), 2 * x if x < 0.5 else 1 - a, a)
            sumar([(p, muestra('drum_%s_%shit_%s' % (par, k, mano), g['fase'])) for k, p in zip('qms', pesos) if p > 1e-3], g['fuerza'])
        sumar([(1.0, muestra('drum_loop_generic_100', cuadro=(ms * 0.06) % 1280))])
        if self.golpes['pie']:
            sumar([(1.0, muestra('drum_foot_qhit_r', self._fase('pie', ms, PIE_LENTO, PIE_ESPERA)[0]))], PIE_FUERZA)
        movidas = set()
        for quien in ('l', 'r', 'pie'):
            T = self.tiempos[quien]; i = bisect.bisect_right(T, ms) - 1
            while i >= 0 and ms - T[i] < 340:
                _, pieza, vel = self.golpes[quien][i]; i -= 1
                if pieza in movidas or pieza not in DE_LA_PIEZA: continue
                movidas.add(pieza)
                sumar([(1.0, muestra(DE_LA_PIEZA[pieza], cuadro=(ms - T[i + 1]) * 0.06))], 0.5 + 0.5 * vel)
        return q, t, (iks['l'], iks['r'])
