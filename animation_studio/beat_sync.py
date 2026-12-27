"""Sincronizacion automatica del tempo para cartear (Custom Song Chart): del audio salen los pulsos y de ahi el mapa de tempo.

Como lo hacen los charters de Rock Band / Guitar Hero / Clone Hero: el chart se escribe en ticks (192 por negra en .chart) y el
mapa de tempo (SyncTrack) dice cuanto dura cada negra; si el mapa sigue a la banda, la grilla cae justo en los golpes y las notas
quedan en su lugar. Aca se hace solo:
  1. envolvente de ataques (flujo espectral del STFT en bandas mel aproximadas),
  2. tempo global por autocorrelacion de la envolvente (preferencia por 80-170 BPM),
  3. seguimiento de pulsos por programacion dinamica (Ellis 2007): cada pulso cae en un ataque y a un periodo del anterior,
  4. compas: la fase de 4 pulsos donde pegan mas los graves (bombo) es el 1,
  5. mapa: si el tempo es parejo, un solo BPM (como un tema grabado con click); si no, un BPM por negra (tema tocado en vivo).
Solo numpy. El audio se decodifica con ffmpeg (el mismo del resto del Studio).
"""
import pathlib, subprocess, shutil, sys

import numpy as np

HZ = 22050
SALTO = 256                      # muestras por cuadro de la envolvente (~11.6 ms)
VENTANA = 2048
_BASE = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).resolve().parent))
_INCLUIDO = _BASE / 'vendor' / 'ffmpeg' / 'ffmpeg.exe'
FFMPEG = str(_INCLUIDO) if _INCLUIDO.is_file() else shutil.which('ffmpeg') or 'ffmpeg'


def cargar(archivos, hz=HZ):
    """Uno o varios audios (pistas sueltas de la misma cancion) -> mezcla mono float32. Los mas cortos se completan con silencio."""
    pistas = []
    for a in archivos:
        r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', str(a), '-ac', '1', '-ar', str(hz), '-f', 'f32le', '-'], capture_output=True)
        if r.returncode != 0 or not r.stdout: raise ValueError('No se pudo leer el audio %s:\n%s' % (pathlib.Path(a).name, r.stderr.decode('utf8', 'replace')[-400:]))
        pistas.append(np.frombuffer(r.stdout, np.float32))
    n = max(len(p) for p in pistas); x = np.zeros(n, np.float32)
    for p in pistas: x[:len(p)] += p
    return x


def envolvente(x, hz=HZ):
    """Fuerza de ataque por cuadro (flujo espectral positivo, log-compresion) y energia de graves (bombo) por cuadro."""
    n = 1 + max(0, (len(x) - VENTANA)) // SALTO
    if n < 8: return np.zeros(1), np.zeros(1)
    idx = np.arange(VENTANA)[None, :] + SALTO * np.arange(n)[:, None]
    ven = np.hanning(VENTANA).astype(np.float32)
    E = []; G = []
    for i in range(0, n, 2048):                                  # por bloques: una cancion entera no entra de una
        S = np.abs(np.fft.rfft(x[idx[i:i + 2048]] * ven, axis=1)).astype(np.float32)
        E.append(S); G.append(S[:, 1:int(150 * VENTANA / hz)].sum(1))
    S = np.concatenate(E); graves = np.concatenate(G)
    # bandas aproximadamente mel (40) para que los agudos no manden
    f = np.fft.rfftfreq(VENTANA, 1.0 / hz); mel = 2595 * np.log10(1 + f / 700.0)
    bordes = np.linspace(mel[1], mel[-1], 41); banda = np.clip(np.searchsorted(bordes, mel) - 1, 0, 39)
    M = np.zeros((len(S), 40), np.float32)
    for b in range(40): M[:, b] = S[:, banda == b].sum(1)
    M = np.log1p(100 * M)
    flujo = np.maximum(0, np.diff(M, axis=0, prepend=M[:1])).sum(1)
    flujo -= _media_movil(flujo, 32); flujo = np.maximum(flujo, 0)
    return flujo / (flujo.std() + 1e-9), graves / (graves.max() + 1e-9)


def _media_movil(v, w):
    k = np.ones(w) / w; return np.convolve(v, k, mode='same')


def tempo_global(env, hz=HZ, bpm_min=60.0, bpm_max=220.0):
    """Periodo (en cuadros) del pulso: autocorrelacion de la envolvente con peso log-normal centrado en 120 BPM."""
    fps = hz / float(SALTO); e = env - env.mean()
    n = len(e); F = np.fft.rfft(e, 2 * n); ac = np.fft.irfft(F * np.conj(F))[:n]
    lags = np.arange(n); bpm = 60.0 * fps / np.maximum(lags, 1)
    peso = np.exp(-0.5 * (np.log2(bpm / 120.0) / 0.9) ** 2); peso[(bpm < bpm_min) | (bpm > bpm_max)] = 0
    # cada candidato suma tambien sus multiplos (2x y 4x el periodo): el pulso real tiene eco en los compases
    puntaje = ac * peso
    for m in (2, 4):
        sub = np.zeros(n); sub[:n // m] = ac[::m][:n // m]; puntaje[:n // m] += 0.5 * sub[:n // m] * peso[:n // m]
    lag = int(np.argmax(puntaje[1:]) + 1)
    # refinamiento sub-cuadro (parabola)
    if 1 < lag < n - 1:
        a, b, c = puntaje[lag - 1], puntaje[lag], puntaje[lag + 1]; d = (a - c) / (2 * (a - 2 * b + c) + 1e-12)
        return lag + float(np.clip(d, -0.5, 0.5))
    return float(lag)


def pulsos(env, periodo, rigidez=300.0):
    """Programacion dinamica: los pulsos caen en ataques fuertes y a ~un periodo uno del otro."""
    n = len(env); per = periodo
    local = np.convolve(env, np.exp(-0.5 * (np.arange(-int(per), int(per) + 1) * 32.0 / per) ** 2), mode='same')
    puntos = np.zeros(n); atras = -np.ones(n, int)
    ventana = np.arange(-int(round(2 * per)), -int(round(per / 2)))
    txcost = -rigidez * np.log(-ventana / per) ** 2
    for i in range(n):
        j = i + ventana; ok = j >= 0
        if not ok.any(): puntos[i] = local[i]; continue
        cand = txcost[ok] + puntos[j[ok]]; k = int(np.argmax(cand))
        puntos[i] = local[i] + cand[k]; atras[i] = j[ok][k]
    # fin: el mejor puntaje en el ultimo periodo
    finales = np.arange(max(0, n - int(per) - 1), n); i = int(finales[np.argmax(puntos[finales])])
    b = []
    while i >= 0: b.append(i); i = atras[i]
    b = np.array(b[::-1], float)
    # afinar cada pulso al pico de ataque mas cercano (+-1/8 de periodo) con interpolacion
    out = []
    r = max(1, int(per / 8))
    for x in b.astype(int):
        a0, a1 = max(0, x - r), min(n, x + r + 1); k = a0 + int(np.argmax(env[a0:a1]))
        out.append(k if env[k] > 0.5 * env[x] + 1e-9 else x)
    return np.array(out, float)


def regularizar(t, tol=0.012):
    """Tiempos de pulso (s) -> pulsos suavizados. Si caben en una recta (tempo fijo, error < tol), se devuelve la recta."""
    t = np.asarray(t, float)
    if len(t) < 4: return t, True
    i = np.arange(len(t)); A = np.vstack([i, np.ones_like(i)]).T
    # ajuste robusto: dos pasadas descartando los peores
    m = np.ones(len(t), bool)
    for _ in range(3):
        p, q = np.linalg.lstsq(A[m], t[m], rcond=None)[0]; r = np.abs(t - (p * i + q)); m = r < max(tol, np.percentile(r, 80))
    recta = p * i + q
    if np.median(np.abs(t - recta)) < tol * 0.5 and np.percentile(np.abs(t - recta), 90) < tol * 1.5: return recta, True
    # tempo variable: mediana movil de los periodos (saca saltos sueltos) y se reintegra desde el primer pulso
    d = np.diff(t); dm = np.array([np.median(d[max(0, k - 3):k + 4]) for k in range(len(d))])
    malo = np.abs(d - dm) > 0.15 * dm; d[malo] = dm[malo]
    return np.concatenate([[t[0]], t[0] + np.cumsum(d)]), False


def tempo_fijo(env, per, hz=HZ, margen=0.04):
    """Tempo fijo (cancion grabada con click) que mejor calza en TODA la cancion: peine de pulsos de periodo P sobre la envolvente de ataques.
    Para cada P se suma la envolvente con fase e^(-2 pi i t / P): el modulo dice cuanto calzan los ataques y el angulo donde cae el primer pulso.
    Devuelve (bpm, t0 en s del primer pulso, 0 <= t0 < periodo). Precision de milesimas de BPM (sub-cuadro), no la del cuadro de 11,6 ms."""
    fps = hz / float(SALTO); t = (np.arange(len(env)) + VENTANA / 2.0 / SALTO) / fps; e = env.astype(np.float64)
    bpm0 = 60.0 * fps / per
    def puntaje(bpms):
        out = []
        for b in bpms:
            w = 2 * np.pi * b / 60.0; out.append(np.sum(e * np.exp(-1j * w * t)))
        return np.array(out)
    bs = np.arange(bpm0 * (1 - margen), bpm0 * (1 + margen), 0.02); S = puntaje(bs); b = bs[int(np.argmax(np.abs(S)))]
    for paso in (0.002, 0.0002):                                  # afinar alrededor del mejor
        bs = np.arange(b - 12 * paso, b + 12 * paso, paso); S = puntaje(bs); k = int(np.argmax(np.abs(S))); b = bs[k]
    P = 60.0 / b; t0 = (-np.angle(S[k]) / (2 * np.pi) * P) % P
    return float(b), float(t0)


def grilla_fija(env, graves, bpm, duracion, hz=HZ, tramo=20.0):
    """Grilla de tempo fijo con ese BPM, ubicada donde mejor calza en toda la cancion.
    Devuelve (pulsos s, fase del compas, desvio maximo ms: cuanto se corre la cancion de esa grilla en algun tramo de 20 s)."""
    fps = hz / float(SALTO); t = (np.arange(len(env)) + VENTANA / 2.0 / SALTO) / fps; e = np.asarray(env, np.float64)
    P = 60.0 / bpm; w = 2 * np.pi / P; S = np.sum(e * np.exp(-1j * w * t)); t0 = (-np.angle(S) / (2 * np.pi) * P) % P
    desvio = 0.0
    for a in np.arange(0, t[-1], tramo):
        m = (t >= a) & (t < a + tramo)
        if e[m].sum() < 1e-6: continue
        Sm = np.sum(e[m] * np.exp(-1j * w * t[m])); tm = (-np.angle(Sm) / (2 * np.pi) * P) % P
        if abs(Sm) < 0.08 * e[m].sum(): continue                        # tramo sin pulso claro (intro, final, silencio): no se mide
        desvio = max(desvio, abs(((tm - t0 + P / 2) % P) - P / 2))
    pul = t0 + P * np.arange(int((duracion - t0) / P) + 2)
    return [float(v) for v in pul], fase_compas(pul, graves, hz), desvio * 1000.0


def medio_tiempo(b, per, graves, env):
    """Si el seguimiento enganchó el contratiempo (musica con acento en el "y": cumbia, reggae, ska), los graves pegan mas en el
    medio entre pulsos que en los pulsos: se corre medio periodo."""
    n = len(graves); ix = b.astype(int); mid = (b + per / 2.0).astype(int); ok = mid < n
    if ok.sum() < 8: return b
    gb, gm = graves[ix[ok]].mean(), graves[mid[ok]].mean()
    return b + per / 2.0 if gm > 1.15 * gb else b


def fase_compas(tiempos, graves, hz=HZ, por_compas=4):
    """Cual de los primeros por_compas pulsos es el 1: donde mas pegan los graves en promedio."""
    fps = hz / float(SALTO); g = []
    for f in range(por_compas):
        sel = tiempos[f::por_compas]; ix = np.clip((sel * fps).astype(int), 0, len(graves) - 1)
        g.append(graves[ix].mean() if len(ix) else 0)
    return int(np.argmax(g))


def analizar(archivos, progreso=None, rigidez=300.0):
    """Audios -> dict(pulsos=[s...], bpm, fijo, fase, duracion, onda=(picos por cuadro para dibujar), hz_onda)."""
    def avance(t):
        if progreso: progreso(t)
    avance('Leyendo el audio…'); x = cargar(archivos)
    avance('Buscando los ataques…'); env, graves = envolvente(x)
    avance('Calculando el tempo…'); per = tempo_global(env)
    avance("Siguiendo el pulso…"); b = pulsos(env, per, rigidez)
    if len(b) > 8: per = float(np.median(np.diff(b))); b = pulsos(env, per, rigidez)          # segunda pasada con el periodo que siguio de verdad
    fps = HZ / float(SALTO)
    b = medio_tiempo(b, per, graves, env)
    t = (b + VENTANA / 2.0 / SALTO) / fps                      # el cuadro i cubre [i*SALTO, i*SALTO+VENTANA]: su instante es el centro
    t, fijo = regularizar(t)
    fase = fase_compas(t, graves)
    per_s = float(np.median(np.diff(t))) if len(t) > 1 else 0.5
    # tempo fijo de toda la cancion y cuanto calza con los pulsos seguidos (fraccion a menos de 30 ms de la grilla fija)
    try:
        bf, t0 = tempo_fijo(env, per_s * fps); P = 60.0 / bf
        dist = np.abs(((np.asarray(t) - t0 + P / 2) % P) - P / 2); calza = float(np.mean(dist < 0.03)) if len(t) else 0.0
        tf = t0 + P * np.arange(int((len(x) / float(HZ) - t0) / P) + 2); fase_f = fase_compas(tf, graves)
    except Exception: bf, t0, calza, fase_f = 60.0 / per_s, float(t[0]) if len(t) else 0.0, 0.0, fase
    # onda para la vista: pico absoluto por bloque de 1/200 s
    blo = HZ // 200; m = len(x) // blo
    onda = np.abs(x[:m * blo]).reshape(m, blo).max(1) if m else np.zeros(1)
    return dict(pulsos=[float(v) for v in t], bpm=60.0 / per_s, fijo=fijo, fase=fase, duracion=len(x) / float(HZ),
                bpm_fijo=bf, t0_fijo=t0, calza_fijo=calza, fase_fijo=fase_f, env=env.astype(np.float32), graves=graves.astype(np.float32),
                onda=(onda / (onda.max() + 1e-9)).astype(np.float32), hz_onda=200.0)


# ---- mapa de tempo en ticks (.chart: 192 por negra)
def mapa_tempo(pulsos_s, fase=0, res=192, por_compas=4):
    """Pulsos (s) -> ([(tick, bpm)], [(tick, numerador)], tiempos de cada negra). El tick 0 es el segundo 0.

    fase = indice del primer pulso que es un 1 de compas. Antes de el se agregan pulsos hacia atras al mismo periodo hasta el 0
    (compas de entrada); el tramo que sobra entre el 0 y el primer pulso es una negra mas, salvo que sea muy corto (se junta con
    la siguiente si esa no es el 1)."""
    t = [float(x) for x in pulsos_s]
    if len(t) < 2: return [(0, 120.0)], [(0, por_compas)], t
    fase = fase if 0 <= fase < len(t) - 2 else 0
    p = t[fase + 1] - t[fase]; t = t[fase:]; uno = 0               # indice del primer 1 de compas dentro de t
    while t[0] - p > 0.02: t.insert(0, t[0] - p); uno += 1
    if uno > 0 and t[0] < 0.5 * p: t = t[1:]; uno -= 1            # pulso de entrada demasiado pegado al 0: se junta con el tramo inicial
    if t[0] > 1e-4: t = [0.0] + t; uno += 1
    tempos = []
    for i in range(len(t) - 1):
        bpm = 60.0 / max(1e-3, t[i + 1] - t[i])
        if not tempos or abs(tempos[-1][1] - bpm) > 0.005: tempos.append((i * res, round(bpm, 3)))
    entrada = uno % por_compas
    firmas = [(0, por_compas)] if entrada == 0 else [(0, entrada), (res * entrada, por_compas)]
    return tempos, firmas, t


class Grilla:
    """Conversion tick <-> segundos con un mapa de tempo [(tick, bpm)]."""
    def __init__(self, tempos, res=192, inicio=0.0):
        """inicio = segundo del audio donde cae el tick 0 (negativo: el chart arranca antes que el audio, que se rellena con silencio)."""
        self.res = res; self.tk = []; self.s = []; self.bpm = []; s = float(inicio)
        for i, (tk, bpm) in enumerate(tempos):
            if i: s += (tk - self.tk[-1]) / res * 60.0 / self.bpm[-1]
            self.tk.append(tk); self.s.append(s); self.bpm.append(bpm)

    def seg(self, tick):
        i = max(0, np.searchsorted(self.tk, tick, 'right') - 1)
        return self.s[i] + (tick - self.tk[i]) / self.res * 60.0 / self.bpm[i]

    def tick(self, seg):
        i = max(0, np.searchsorted(self.s, seg, 'right') - 1)
        return self.tk[i] + (seg - self.s[i]) * self.bpm[i] / 60.0 * self.res
