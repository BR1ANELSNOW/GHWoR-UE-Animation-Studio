"""Notas de voz sacadas de la pista de voz separada (para el chart de voz de "Crear chart").

Tono por cuadro con YIN (de Cheveigne y Kawahara 2002) sobre la voz a 16 kHz, cuadros de 10 ms; despues se juntan los cuadros con tono
parejo en notas (un semitono de tolerancia) y se cortan donde el volumen cae (entre silabas). Solo numpy; el audio se lee con ffmpeg.
Devuelve [(inicio_s, fin_s, nota_midi)]: el charter las acomoda a la grilla y el usuario las corrige.
"""
import pathlib, subprocess

import numpy as np

HZ = 16000
SALTO = 160                     # 10 ms
VENT = 512                      # 32 ms: alcanza para 63 Hz
UMBRAL = 0.15                   # YIN: por debajo, el cuadro tiene tono claro
TONO_MIN, TONO_MAX = 36, 84     # rango de notas de voz de WoR / Rock Band


def leer(archivo, ffmpeg='ffmpeg'):
    r = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(archivo), '-ac', '1', '-ar', str(HZ), '-f', 'f32le', '-'], capture_output=True)
    if r.returncode != 0 or not r.stdout: raise ValueError('No se pudo leer %s' % pathlib.Path(archivo).name)
    return np.frombuffer(r.stdout, np.float32)


def tono(x):
    """(f0 Hz o 0, volumen) por cuadro de 10 ms."""
    n = max(0, (len(x) - 2 * VENT) // SALTO); f0 = np.zeros(n, np.float32); rms = np.zeros(n, np.float32)
    tmin, tmax = int(HZ / 1000.0), int(HZ / 65.0)
    for c0 in range(0, n, 2048):                                    # de a tandas, para no llenar la memoria
        idx = np.arange(c0, min(n, c0 + 2048)) * SALTO
        fr = x[idx[:, None] + np.arange(2 * VENT)[None, :]].astype(np.float64)
        a = fr[:, :VENT]; rms[c0:c0 + len(idx)] = np.sqrt((a * a).mean(1))
        F = np.fft.rfft(fr, 4 * VENT); A = np.fft.rfft(a, 4 * VENT)
        cruz = np.fft.irfft(np.conj(A) * F, 4 * VENT)[:, :VENT]         # sum x_j x_{j+tau}
        e0 = (a * a).sum(1)[:, None]
        c2 = np.cumsum(fr * fr, 1)
        etau = c2[:, VENT - 1:2 * VENT - 1] - np.concatenate([np.zeros((len(idx), 1)), c2[:, :VENT - 1]], 1)   # sum x_{j+tau}^2, j<VENT
        d = np.maximum(e0 + etau - 2 * cruz, 0.0); d[:, 0] = 0
        acum = np.cumsum(d[:, 1:], 1); tau = np.arange(1, VENT)
        cm = np.ones_like(d); cm[:, 1:] = d[:, 1:] * tau / np.maximum(acum, 1e-12)
        for i in range(len(idx)):
            fila = cm[i, tmin:tmax]; bajo = np.nonzero(fila < UMBRAL)[0]
            if not len(bajo): continue
            t = bajo[0]
            while t + 1 < len(fila) and fila[t + 1] < fila[t]: t += 1
            T = t + tmin
            if 1 <= T < VENT - 1:                                    # interpolacion parabolica
                y0, y1, y2 = cm[i, T - 1], cm[i, T], cm[i, T + 1]; den = y0 - 2 * y1 + y2
                T = T + (0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0)
            f0[c0 + i] = HZ / T
    return f0, rms


def notas(archivo, ffmpeg='ffmpeg', min_s=0.08):
    """[(inicio_s, fin_s, nota midi)] de la voz."""
    x = leer(archivo, ffmpeg)
    f0, rms = tono(x)
    if not len(f0): return []
    ref = float(np.percentile(rms[rms > 0], 90)) if np.any(rms > 0) else 1.0
    suena = (rms > ref * 0.08) & (f0 > 0)
    m = np.where(suena, 69 + 12 * np.log2(np.maximum(f0, 1e-3) / 440.0), np.nan)
    sm = m.copy()                                                    # mediana de 5 cuadros: saca los saltos de octava sueltos
    for i in range(len(m)):
        v = m[max(0, i - 2):i + 3]; v = v[~np.isnan(v)]
        sm[i] = np.median(v) if len(v) >= 3 and not np.isnan(m[i]) else np.nan
    out = []; ini = None; vals = []
    def cerrar(fin):
        if ini is not None and (fin - ini) * SALTO / HZ >= min_s:
            n = int(round(float(np.median(vals))))
            while n < TONO_MIN: n += 12
            while n > TONO_MAX: n -= 12
            out.append([ini * SALTO / HZ, fin * SALTO / HZ, n])
    pico = 0.0
    for i, v in enumerate(sm):
        if np.isnan(v):
            cerrar(i); ini = None; vals = []; pico = 0.0; continue
        corte = ini is not None and (abs(v - float(np.median(vals[-8:]))) > 0.9 or (rms[i] < pico * 0.35 and i > 0 and rms[i] < rms[i - 1]))
        if corte: cerrar(i); ini = None; vals = []; pico = 0.0
        if ini is None: ini = i
        vals.append(v); pico = max(pico, float(rms[i]))
    cerrar(len(sm))
    junt = []                                                       # misma nota con un hueco de menos de 30 ms: es la misma silaba
    for a in out:
        if junt and a[2] == junt[-1][2] and a[0] - junt[-1][1] < 0.03: junt[-1][1] = a[1]
        else: junt.append(a)
    if junt:                                                        # saltos de octava: lejos del centro de la voz, se acercan de a 12
        med = float(np.median([a[2] for a in junt]))
        for a in junt:
            while a[2] - med > 9 and a[2] - 12 >= TONO_MIN: a[2] -= 12
            while med - a[2] > 9 and a[2] + 12 <= TONO_MAX: a[2] += 12
    return [tuple(a) for a in junt]
