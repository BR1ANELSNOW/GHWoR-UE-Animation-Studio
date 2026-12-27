import struct
import numpy as np
import escena_objetos as EO
from qblib import key as K

class EscenaModelos(EO.Escena):
    """Escena con un material mas: el atlas de fondos de 360 (atm_fondos), sin luz, para las esferas 'atm_cielo_*'."""
    def __init__(self, sid):
        super().__init__(sid); self.cuerpos = {}; self.texs = {}; self.mat = {}; self.alfa = set()          # toma -> animacion; textura -> imagen; objeto -> textura

    def scn(self, d):
        e = 0xc00; W = lambda o: struct.unpack_from('>I', d, o)[0]
        if W(e + 0x4c) != 13 or W(e + 0x80) != 0xb60: raise ValueError('La sala de prueba de la demo (Z_TestRH) no es la que conozco.')
        sec0, box0, v200, mal0 = e + 0x90, e + W(e + 0x74), e + W(e + 0x7c), e + 0xb60; m0 = mal0 + 11 * 144; n = len(self.obj); cab = bytearray(d[:e]); W2 = lambda q: struct.unpack_from('>I', cab, q)[0]
        lugar = {}; p = 144
        for _ in range(struct.unpack_from('>H', cab, 130)[0]): lugar[W2(p)] = (p, W2(p + 0x94)); p += W2(p + 0x94)
        import escenario
        texs = escenario.leer_materiales(bytes(d)); esf = W(m0 + 0x50); q, tam = lugar[esf]; libres = [k for k, (a, t) in lugar.items() if t == tam and k != esf]
        nombres = ['esc_paleta'] + sorted(self.texs)
        if len(libres) < len(nombres): raise ValueError('no hay lugar para %d materiales' % len(nombres))
        ranura = dict(zip(nombres, libres)); libre = ranura['esc_paleta']
        quedan = set(texs[esf][1]); otras = {t for m, (_, ts) in texs.items() if m != esf for t in ts} - quedan; piso = texs[esf][1][0]
        for x in range(0x80, e, 4):
            if W2(x) in otras: struct.pack_into('>I', cab, x, piso)
        for tx, k in ranura.items():
            z = lugar[k][0]; cab[z + 8:z + tam] = cab[q + 8:q + tam]; struct.pack_into('>I', cab, z + W2(q + 0x8c), K(tx))
            if tx in self.alfa: struct.pack_into('>I', cab, z + 0x9c, 0); struct.pack_into('>I', cab, z + 0xa8, 3); struct.pack_into('>I', cab, z + 0xb8, 0x00020000)          # mezcla con el alfa (como esc_vidrio)
        secs, boxes, v20, mallas, datos = (bytearray() for _ in range(5)); ini = (0x90 + n * (96 + 96 + 20 + 144 + 4 + 4 + 4) + 31) // 32 * 32
        for i, (nom, (P, T, I), pos, vista) in enumerate(self.obj):
            P = np.asarray(P, float); I = np.asarray(I).reshape(-1, 3); cielo = nom.startswith('atm_cielo'); mat = ranura[self.mat.get(nom, 'esc_paleta')]
            if nom.startswith(('atm_piano', 'atm_banco')): I = np.concatenate([I, I[:, ::-1]])          # el piano, de los dos lados (las salas van como en el juego)
            I = I.reshape(-1); nv = len(P); T = np.asarray(T, float)
            if nv > 65000: raise ValueError('%s: %d vertices' % (nom, nv))
            lo, hi = P.min(0), P.max(0); cen = (lo + hi) / 2; rad = float(np.linalg.norm(P - cen, axis=1).max())
            V = np.zeros(nv, [('p', '>f4', 3), ('n', '>u4', 2), ('t', '>f2', 2)]); V['p'] = P; V['n'] = (0x7fc00000, 0xffffffff); V['t'] = T
            b = bytes(32) + V.tobytes(); b += bytes(-len(b) % 32); x = bytes(32) + I.astype('>u2').tobytes(); x += bytes(-len(x) % 32); m = bytearray(d[m0:m0 + 144]); struct.pack_into('>4f', m, 0, *cen, rad); donde = ini + len(datos)
            for c, v in ((0x10, donde), (0x14, 0x18000000 | nv), (0x30, donde + len(b)), (0x3c, len(I) * 2), (0x50, mat), (0x78, len(I)), (0x7c, nv << 16)): struct.pack_into('>I', m, c, v)
            mallas += m; datos += b + x
            s = bytearray(d[sec0 + 11 * 96:sec0 + 12 * 96]); struct.pack_into('>I', s, 4, K(nom)); struct.pack_into('>4f', s, 64, *cen, rad); secs += s
            h = bytearray(d[box0 + 11 * 96:box0 + 12 * 96]); struct.pack_into('>I', h, 0, n * 96); struct.pack_into('>3f', h, 16, *lo); struct.pack_into('>3f', h, 32, *hi); struct.pack_into('>2I', h, 0x48, i, 1); boxes += h
            v20 += d[v200 + 11 * 20:v200 + 12 * 20]
        datos += bytes(-(e + ini + len(datos)) % 4096); cuerpo = bytearray(d[e:e + 0x90]); o = 0x90; tab = [o]
        for l in (96, 96, 20, 144, 4, 4): o += n * l; tab.append(o)
        fin = ini + len(datos); todo = np.concatenate([np.asarray(P) + pos for _, (P, _, _), pos, _ in self.obj]); lo, hi = todo.min(0), todo.max(0); c = (lo + hi) / 2
        struct.pack_into('>3f', cuerpo, 0, *lo); struct.pack_into('>3f', cuerpo, 16, *hi); struct.pack_into('>4f', cuerpo, 32, *c, float(np.linalg.norm(hi - c)))
        for c, v in ((0x4c, n), (0x6c, n), (0x70, tab[0]), (0x74, tab[1]), (0x7c, tab[2]), (0x80, tab[3]), (0x8c, tab[4]), (0x48, tab[5]), (0x50, tab[6]), (0x78, fin), (0x3c, fin + W(e + 0x3c) - W(e + 0x78))): struct.pack_into('>I', cuerpo, c, v)
        out = bytes(cuerpo + secs + boxes + v20 + mallas) + b'\xea' * (4 * n) + b''.join(struct.pack('>I', i) for i in range(n)) + b'\xff' * (4 * n); out += b'\xaa' * (ini - len(out))
        return bytes(cab) + out + bytes(datos) + d[e + W(e + 0x78):], quedan

    def paquete(self, carpeta):
        """Como Escena.paquete, con la paleta de esta cancion y el atlas de los fondos."""
        viejo = EO.texturas_de
        def texturas(d, quiero, nuevas): nuevas = dict(nuevas); nuevas.update({K(n): im for n, im in self.texs.items()}); return viejo(d, quiero, nuevas)
        EO.texturas_de = texturas
        try: return super().paquete(carpeta)
        finally: EO.texturas_de = viejo

