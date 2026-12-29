"""Shaders del juego en la vista 3D: lee la biblioteca de materiales de la copia del usuario (data\\compressed\\FXFILES\\MaterialLibrary.bin.xen),
desensambla el microcodigo Xenos de cada plantilla de material y lo traduce a GLSL. Nada se guarda ni se empaqueta: se lee al abrir la sala.

Formato (medido en WoR):
- MaterialLibrary: CHNK -> 'MATL'. Cada shader es un contenedor 0x102A1100 (pixel) / 0x102A1101 (vertice): cabecera de 8 palabras; en +h[1] el
  microcodigo (con +info[0] bytes de constantes literales delante), en +h[6] el bloque de info (literales, entradas y salidas), en +h[5] donde van las
  literales (01 RR 00 NN: NN floats desde el registro RR). La tabla de constantes es un CTAB de D3D9 (nombres -> registro) despues de la ruta .updb.
- El shader '<plantilla>_Default' es el que pinta la sala. Los parametros del material (.scn, bloque de material +0x7c) van en c0.. en el orden de
  registro y las texturas en s0.. en el orden de sampler.
- Entradas del vertice (D3DDECLUSAGE): 0 posicion, 3 normal, 5 texcoord, 6 tangente, 7 binormal, 10 color. El texcoord 0x2k es la uv del mapa de luz.
"""
import struct, re, pathlib, math
import numpy as np

import os
LUZ_NEUTRA = float(os.environ.get('STUDIO_LUZ_JUEGO', '2.0'))      # luz ambiente (c200) que reciben los shaders del juego: el relleno neutro de los mapas de luz es gris 0.5
USOS = {0: 'P', 3: 'N', 5: 'T', 6: 'TG', 7: 'BN', 10: 'C', 1: 'BW', 2: 'BI'}
_LIB = None


def _cstr(b, o): return b[o:b.index(b'\0', o)].decode('latin1')


def bits(v, o, n): return (v >> o) & ((1 << n) - 1)


class Shader:
    pass


class Biblioteca:
    def __init__(self, ruta=None):
        import juego, chnk
        from qblib import key
        ruta = ruta or (juego.datos() / 'compressed' / 'FXFILES' / 'MaterialLibrary.bin.xen')
        b = pathlib.Path(ruta).read_bytes()
        if b[:4] == b'CHNK': b = chnk.unpack(b)
        self.b = b; self.por_nombre = {}
        for m in re.finditer(rb'\x10\x2a\x11[\x00\x01]', b):
            s = m.start()
            try: sh = self._leer(s)
            except Exception: continue
            if sh is not None: self.por_nombre[(sh.nombre, sh.ps)] = sh
        # plantilla (crc del nombre) -> nombre, por los shaders '<nombre>_Default'
        self.plantillas = {}
        for (n, ps) in self.por_nombre:
            if ps and n.endswith('_Default'):
                self.plantillas[key(n[:-8])] = n[:-8]

    def _leer(self, s):
        b = self.b; h = struct.unpack_from('>8I', b, s)
        p = b.find(b'.updb\0', s, s + 400)
        if p < 0: return None
        q = b.rfind(b'\\', s, p); sh = Shader(); sh.nombre = b[q + 1:p].decode('latin1'); sh.ps = b[s + 3] == 0
        info = b[s + h[6]:s + h[1]]; lit = struct.unpack_from('>I', info, 0)[0]; ul = struct.unpack_from('>I', info, 4)[0]
        u = b[s + h[1] + lit:s + h[1] + lit + ul]
        sh.w = struct.unpack('>%dI' % (len(u) // 4), u[:len(u) // 4 * 4])
        # literales
        sh.lit = {}
        if h[5] and lit:
            blk = b[s + h[5]:s + h[6]]; fl = struct.unpack('>%df' % (lit // 4), b[s + h[1]:s + h[1] + lit])
            for k in range(0, len(blk) - 3, 4):
                if blk[k] == 1 and blk[k + 2] == 0 and blk[k + 3] and blk[k + 3] % 4 == 0 and blk[k + 3] <= len(fl):
                    reg, nf = blk[k + 1], blk[k + 3]; base = len(fl) - nf if nf < len(fl) else 0
                    for j in range(nf // 4): sh.lit[reg + j] = fl[base + 4 * j:base + 4 * j + 4]
                    break
            if not sh.lit and len(fl) >= 4:
                pass
        # CTAB
        sh.ctab = []
        c = b.find(b'\x00\x00\x00\x1c', p, p + 80)
        while 0 <= c < p + 80:
            sz, cr, ver, n, inf = struct.unpack_from('>5I', b, c)
            if ver in (0xffff0300, 0xfffe0300) and n < 300: break
            c = b.find(b'\x00\x00\x00\x1c', c + 1, p + 80)
        else: c = -1
        if c >= 0:
            for i in range(n):
                no, rs, ri, rc, _, ti, dv = struct.unpack_from('>IHHHHII', b, c + inf + 20 * i)
                sh.ctab.append((_cstr(b, c + no), rs, ri, rc))
        # entradas y salidas
        D = struct.unpack('>%dI' % (len(info) // 4), info[:len(info) // 4 * 4])
        sh.entradas = []; sh.salidas = []
        if not sh.ps:
            try:
                i = D.index(0x290, 7); nin = D[i - 2]
                for k in range(nin):
                    e = D[i + 1 + k]; sh.entradas.append((bits(e, 12, 4), bits(e, 16, 4), bits(e, 20, 4)))    # (uso, indice, marca 2 = mapa de luz)
                k = i + 1 + nin
                while k < len(D) and bits(D[k], 4, 4) in (5, 10) and bits(D[k], 12, 4) != 1:
                    sh.salidas.append((bits(D[k], 8, 4), D[k] & 0xFF, bits(D[k], 12, 4))); k += 1        # (registro o#, semantica, mascara)
            except ValueError: pass
        else:
            for k in range(len(D) - 1, 7, -1):
                if bits(D[k], 4, 4) in (5, 10) and D[k] >> 16 == 0: sh.salidas.append((bits(D[k], 8, 4), D[k] & 0xFF, bits(D[k], 12, 4)))
                else: break
            sh.salidas.reverse()                                                    # (registro r#, semantica, mascara)
        return sh

    def material(self, crc):
        """(pixel shader, vertex shader) de la plantilla, o None si no esta."""
        n = self.plantillas.get(crc)
        if not n: return None
        ps = self.por_nombre.get((n + '_Default', True)); vs = self.por_nombre.get((n + '_Default', False))
        if ps is None or vs is None: return None
        return ps, vs


def biblioteca():
    global _LIB
    if _LIB is None: _LIB = Biblioteca()
    return _LIB


# ----------------------------------------------------------------------------------------------- microcodigo

def instrucciones(w):
    """Lista de (tipo, datos) del flujo de control: ('exec', fin, cond, [(fetch?, palabras)...]), ('jmp', ...), etc."""
    cf = []; i = 0; lim = len(w) // 3
    while i < lim:
        d = w[3 * i:3 * i + 3]
        a0, a1 = d[0], d[1] & 0xFFFF; b0, b1 = (d[1] >> 16) | ((d[2] << 16) & 0xFFFFFFFF), d[2] >> 16
        for x0, x1 in ((a0, a1), (b0, b1)):
            op = bits(x1, 12, 4); cf.append((op, x0, x1))
            if op in (1, 2, 3, 4, 5, 6, 13, 14) and bits(x0, 12, 3): lim = min(lim, bits(x0, 0, 12))
        i += 1
    return cf


C4 = 'xyzw'


class Traductor:
    """Traduce un pixel shader Xenos a una funcion GLSL vec4 nombre(vec4 entradas...)."""

    def __init__(self, sh, nparam, glob):
        self.profundidad = any(a == 'g_sampDepthBuffer' for a, rs, ri, rc in sh.ctab)
        self.sh = sh; self.nparam = nparam; self.glob = glob; self.usa_tex = set(); self.usados = set()

    def const(self, i):
        if i == 160 and 200 in self.glob: return 'Gk[%d]' % self.glob[200]          # g_ambientLightColor_PS
        if 152 <= i <= 155 and i not in self.sh.lit and self.profundidad: return 'vec4(0.0, 0.0, -9.999, 10.0)'          # g_invProjMat: 1/z = d*A + B, de 0.1 a 1000
        if i in self.sh.lit: return 'vec4(%s)' % ', '.join(repr(float(x)) if math.isfinite(x) else '0.0' for x in self.sh.lit[i])
        if i < self.nparam: return 'Mt[%d]' % i
        if i in self.glob: self.usados.add(i); return 'Gk[%d]' % self.glob[i]
        return 'vec4(0.0)'

    def src(self, reg, sel, swz, neg, absc, comps):
        if sel: base = 'r[%d]' % (reg & 63); ab = reg & 0x80
        else: base = self.const(reg); ab = absc
        s = '%s.%s' % (base if not base.startswith('vec4(') else '(' + base + ')', ''.join(C4[((swz >> (2 * c)) + c) & 3] for c in comps))
        if ab: s = 'abs(%s)' % s
        return '(-%s)' % s if neg else s

    def alu(self, w, out):
        d0, d1, d2 = w
        vd, absc, sd, exp_, vm, sm, vcl, scl, sop = bits(d0, 0, 6), bits(d0, 7, 1), bits(d0, 8, 6), bits(d0, 15, 1), bits(d0, 16, 4), bits(d0, 20, 4), bits(d0, 24, 1), bits(d0, 25, 1), bits(d0, 26, 6)
        s3w, s2w, s1w, n3, n2, n1, pc, pr = bits(d1, 0, 8), bits(d1, 8, 8), bits(d1, 16, 8), bits(d1, 24, 1), bits(d1, 25, 1), bits(d1, 26, 1), bits(d1, 27, 1), bits(d1, 28, 1)
        r3, r2, r1, vop, sel3, sel2, sel1 = bits(d2, 0, 8), bits(d2, 8, 8), bits(d2, 16, 8), bits(d2, 24, 5), bits(d2, 29, 1), bits(d2, 30, 1), bits(d2, 31, 1)
        A = lambda: self.src(r1, sel1, s1w, n1, absc, (0, 1, 2, 3)); B = lambda: self.src(r2, sel2, s2w, n2, absc, (0, 1, 2, 3)); Cc = lambda: self.src(r3, sel3, s3w, n3, absc, (0, 1, 2, 3))
        L = []
        vmm = (vm & ~sm) if exp_ else vm
        v = None
        if vop == 0: v = '%s + %s' % (A(), B())
        elif vop == 1: v = '%s * %s' % (A(), B())
        elif vop == 2: v = 'max(%s, %s)' % (A(), B())
        elif vop == 3: v = 'min(%s, %s)' % (A(), B())
        elif vop == 4: v = 'vec4(equal(%s, %s))' % (A(), B())
        elif vop == 5: v = 'vec4(greaterThan(%s, %s))' % (A(), B())
        elif vop == 6: v = 'vec4(greaterThanEqual(%s, %s))' % (A(), B())
        elif vop == 7: v = 'vec4(notEqual(%s, %s))' % (A(), B())
        elif vop == 8: v = 'fract(%s)' % A()
        elif vop == 9: v = 'trunc(%s)' % A()
        elif vop == 10: v = 'floor(%s)' % A()
        elif vop == 11: v = '%s * %s + %s' % (A(), B(), Cc())
        elif vop == 12: v = 'mix(%s, %s, vec4(equal(%s, vec4(0.0))))' % (Cc(), B(), A())
        elif vop == 13: v = 'mix(%s, %s, vec4(greaterThanEqual(%s, vec4(0.0))))' % (Cc(), B(), A())
        elif vop == 14: v = 'mix(%s, %s, vec4(greaterThan(%s, vec4(0.0))))' % (Cc(), B(), A())
        elif vop == 15: v = 'vec4(dot(%s, %s))' % (A(), B())
        elif vop == 16: v = 'vec4(dot((%s).xyz, (%s).xyz))' % (A(), B())
        elif vop == 17: v = 'vec4(dot((%s).xy, (%s).xy) + (%s).x)' % (A(), B(), Cc())
        elif vop == 18: v = 'cubo(%s, %s)' % (A(), B())
        elif vop == 19: v = 'vec4(max(max(%s.x, %s.y), max(%s.z, %s.w)))' % ((('(' + A() + ')'),) * 4)
        elif vop in (20, 21, 22, 23):
            cmp_ = {20: '==', 21: '!=', 22: '>', 23: '>='}[vop]
            a, b_ = A(), B()
            L.append('p = ((%s).w %s 0.0 && (%s).x %s 0.0);' % (a, '==', b_, cmp_))
            v = 'vec4(((%s).w == 0.0 && (%s).x %s 0.0) ? 0.0 : ((%s).x %s 0.0 ? 0.0 : 1.0))' % (a, b_, cmp_, b_, cmp_) if False else 'vec4(p ? 0.0 : 1.0)'
        elif vop in (24, 25, 26, 27):
            cmp_ = {24: 'equal', 25: 'greaterThan', 26: 'greaterThanEqual', 27: 'notEqual'}[vop]
            L.append('if (any(%s(%s, %s))) discard;' % (cmp_, A(), B())); v = 'vec4(any(%s(%s, %s)) ? 1.0 : 0.0)' % (cmp_, A(), B())
        elif vop == 28: v = 'vec4(1.0, (%s).y * (%s).y, (%s).z, (%s).w)' % (A(), B(), A(), B())
        elif vop == 29: v = 'max(%s, %s)' % (A(), B())
        # escalar
        s = None; S1 = lambda: self.src(r3, sel3, s3w, n3, absc, (3,)); S2a = lambda: self.src(r3, sel3, s3w, n3, absc, (3,)); S2b = lambda: self.src(r3, sel3, s3w, n3, absc, (0,))
        if sop in (0, 2, 4, 5, 6, 23, 24, 25):
            a, b_ = S2a(), S2b()
            s = {0: '%s + %s', 2: '%s * %s', 4: '%s * %s', 5: 'max(%s, %s)', 6: 'min(%s, %s)', 23: 'max(%s, %s)', 24: 'max(%s, %s)', 25: '%s - %s'}[sop] % (a, b_)
            if sop == 4: s = '((%s) == -3.402823e38 || isinf(ps) || isnan(ps) || ps <= 0.0 ? -3.402823e38 : %s * ps)' % (b_, a)
        elif sop == 1: s = '%s + ps' % S1()
        elif sop == 3: s = '%s * ps' % S1()
        elif sop == 7: s = '(%s == 0.0 ? 1.0 : 0.0)' % S1()
        elif sop == 8: s = '(%s > 0.0 ? 1.0 : 0.0)' % S1()
        elif sop == 9: s = '(%s >= 0.0 ? 1.0 : 0.0)' % S1()
        elif sop == 10: s = '(%s != 0.0 ? 1.0 : 0.0)' % S1()
        elif sop == 11: s = 'fract(%s)' % S1()
        elif sop == 12: s = 'trunc(%s)' % S1()
        elif sop == 13: s = 'floor(%s)' % S1()
        elif sop == 14: s = 'exp2(%s)' % S1()
        elif sop in (15, 16): s = 'log2(max(%s, 1e-37))' % S1()          # sin infinitos: en la consola 0 por lo que sea da 0; aca daba NaN y la pieza salia blanca
        elif sop in (17, 18, 19): x = S1(); s = '(1.0 / (%s == 0.0 ? 1e-37 : %s))' % (x, x)
        elif sop in (20, 21, 22): s = 'inversesqrt(max(%s, 1e-37))' % S1()
        elif sop == 26: s = '%s - ps' % S1()
        elif sop in (27, 28, 29, 30):
            cmp_ = {27: '==', 28: '!=', 29: '>', 30: '>='}[sop]; L.append('p = (%s %s 0.0);' % (S1(), cmp_)); s = '(p ? 0.0 : 1.0)'
        elif sop == 31: x = S1(); L.append('p = (%s == 0.0);' % x); s = '(%s == 0.0 ? 1.0 : (%s == 1.0 ? 0.0 : %s))' % (x, x, x)
        elif sop == 32: x = S1(); L.append('p = (%s - 1.0 <= 0.0);' % x); s = '(p ? 0.0 : %s - 1.0)' % x
        elif sop == 33: L.append('p = false;'); s = '3.402823e38'
        elif sop == 34: x = S1(); L.append('p = (%s == 0.0);' % x); s = x
        elif sop in (35, 36, 37, 38, 39):
            cmp_ = {35: '== 0.0', 36: '> 0.0', 37: '>= 0.0', 38: '!= 0.0', 39: '== 1.0'}[sop]; x = S1()
            L.append('if (%s %s) discard;' % (x, cmp_)); s = '(%s %s ? 1.0 : 0.0)' % (x, cmp_)
        elif sop == 40: s = 'sqrt(%s)' % S1()
        elif 42 <= sop <= 47:
            t = (sop & 1) | (sel3 << 1) | (s3w & 0x3C)
            a = self.const(r3); a = '%s(%s).%s' % ('-' if n3 else '', a, C4[((s3w >> 6) + 3) & 3])
            b_ = '%sr[%d].%s' % ('-' if n3 else '', t, C4[(s3w + 0) & 3])
            if absc: a, b_ = 'abs(%s)' % a, 'abs(%s)' % b_
            s = {42: '%s * %s', 43: '%s * %s', 44: '%s + %s', 45: '%s + %s', 46: '%s - %s', 47: '%s - %s'}[sop] % (a, b_)
        elif sop == 48: s = 'sin(%s)' % S1()
        elif sop == 49: s = 'cos(%s)' % S1()
        smm = (sm & ~vm) if exp_ else sm
        cond = ('if (%sp) ' % ('' if pc else '!')) if pr else ''
        pre = []
        if v is not None: pre.append('tv = %s;' % v + (' tv = clamp(tv, 0.0, 1.0);' if vcl else ''))
        if s is not None and sop != 50: pre.append('ts = %s;' % s + (' ts = clamp(ts, 0.0, 1.0);' if scl else ''))
        dst = lambda r, e: ('oc' if (e and r == 0) else ('od' if e else 'r[%d]' % r))
        wr = []
        if v is not None and vmm:
            for c in range(4):
                if vmm >> c & 1: wr.append('%s.%s = tv.%s;' % (dst(vd, exp_), C4[c], C4[c]))
        if s is not None and sop != 50 and smm:
            t_ = vd if exp_ else sd
            for c in range(4):
                if smm >> c & 1: wr.append('%s.%s = ts;' % (dst(t_, exp_), C4[c]))
        if exp_ and vm & sm:
            for c in range(4):
                if (vm & sm) >> c & 1: wr.append('%s.%s = 1.0;' % (dst(vd, 1), C4[c]))
        if s is not None and sop != 50: wr.append('ps = ts;')
        body = ' '.join(L + pre + wr)
        if body: out.append(cond + '{ ' + body + ' }')

    def fetch(self, w, out):
        d0, d1, d2 = w
        op = bits(d0, 0, 5); sr = bits(d0, 5, 6); dr = bits(d0, 12, 6); ci = bits(d0, 20, 5); ssw = bits(d0, 26, 6)
        dsw = bits(d1, 0, 12); pr = bits(d1, 31, 1); pc = bits(d2, 31, 1)
        if op != 1: return
        dim = bits(d2, 14, 2)
        coord = 'r[%d].%s' % (sr, ''.join(C4[bits(ssw, 2 * i, 2)] for i in range(3)))
        if dim in (0, 1): val = 'mt(%d, (%s).xy)' % (ci, coord); self.usa_tex.add(ci)
        else: val = 'vec4(0.0, 0.0, 0.0, 1.0)'
        wr = []
        for c in range(4):
            x = bits(dsw, 3 * c, 3)
            if x == 7: continue
            wr.append('r[%d].%s = %s;' % (dr, C4[c], ('tf.' + C4[x]) if x < 4 else ('0.0' if x == 4 else '1.0')))
        cond = ('if (%sp) ' % ('' if pc else '!')) if pr else ''
        if wr: out.append(cond + '{ tf = %s; %s }' % (val, ' '.join(wr)))

    def glsl(self, nombre):
        w = self.sh.w; cf = instrucciones(w); casos = []
        for k, (op, x0, x1) in enumerate(cf):
            L = []
            if op in (1, 2, 3, 4, 5, 6, 13, 14):
                adr, cnt, seq = bits(x0, 0, 12), bits(x0, 12, 3), bits(x0, 16, 12)
                cuerpo = []
                for j in range(cnt):
                    ww = w[3 * (adr + j):3 * (adr + j) + 3]
                    if len(ww) < 3: break
                    (self.fetch if bits(seq, 2 * j, 1) else self.alu)(ww, cuerpo)
                if op in (3, 4): cond = 'if (false) '            # constantes booleanas: el juego casi nunca las usa en las salas; apagadas
                elif op in (5, 6, 13, 14): cond = 'if (%sp) ' % ('' if bits(x1, 10, 1) else '!')
                else: cond = ''
                L.append(cond + '{ ' + ' '.join(cuerpo) + ' }')
                if op in (2, 4, 6, 14): L.append('return oc;')
            elif op == 11:
                adr = bits(x0, 0, 13); inc = bits(x0, 13, 1); prd = bits(x0, 14, 1)
                if inc: L.append('pc = %d; continue;' % adr)
                elif prd: L.append('if (%sp) { pc = %d; continue; }' % ('' if bits(x1, 10, 1) else '!', adr))
                else: L.append('if (%s) { pc = %d; continue; }' % ('false' if bits(x1, 10, 1) else 'true', adr))
            elif op == 10: L.append('return oc;')
            casos.append((k, L))
        sal = []
        sal.append('vec4 %s(vec4 i0, vec4 i1, vec4 i2, vec4 i3, vec4 i4, vec4 i5, vec4 i6, vec4 i7, vec4 i8, vec4 i9) {' % nombre)
        sal.append('  vec4 r[32]; r[0]=i0; r[1]=i1; r[2]=i2; r[3]=i3; r[4]=i4; r[5]=i5; r[6]=i6; r[7]=i7; r[8]=i8; r[9]=i9;')
        sal.append('  for (int k = 10; k < 32; k++) r[k] = vec4(0.0);')
        sal.append('  vec4 oc = vec4(0.0, 0.0, 0.0, 1.0); vec4 od = vec4(0.0); vec4 tv; vec4 tf; float ts = 0.0; float ps = 0.0; bool p = false; int pc = 0;')
        if any(op == 11 for op, _, _ in cf):
            sal.append('  for (int vuelta = 0; vuelta < 64; vuelta++) { switch (pc) {')
            for k, L in casos: sal.append('   case %d: %s' % (k, ' '.join(L)))
            sal.append('   default: return oc; }} return oc;')
        else:
            for k, L in casos:
                if L: sal.append('  ' + ' '.join(L))
            sal.append('  return oc;')
        sal.append('}')
        return '\n'.join(sal)


# ----------------------------------------------------------------------------------------------- vertex shader: que lleva cada interpolador

def entradas_ps(ps, vs):
    """Para cada registro de entrada r# del pixel shader: lista de 4 expresiones GLSL (por componente) que reemplazan lo que calcula el vertex shader
    del juego. Se sigue el flujo de datos del vertex shader: copia de un texcoord -> la uv de esa ranura; del color -> color de vertice;
    de la normal -> normal del mundo; de la posicion -> posicion del mundo; de tangente/binormal -> marco tangente; luces del vertice -> 0."""
    # registros del VS: por componente, conjunto de (entrada, comp)
    R = {}
    vf = 0; ents = vs.entradas
    outs = {}
    cf = instrucciones(vs.w)
    w = vs.w
    def get(reg, sel, swz, comps, nconst):
        res = []
        for c in comps:
            cc = ((swz >> (2 * c)) + c) & 3
            if sel: res.append(R.get((reg & 63, cc), frozenset()))
            else: res.append(frozenset([('K', reg)]))
        return res
    for op, x0, x1 in cf:
        if op not in (1, 2, 3, 4, 5, 6, 13, 14): continue
        adr, cnt, seq = bits(x0, 0, 12), bits(x0, 12, 3), bits(x0, 16, 12)
        for j in range(cnt):
            d0, d1, d2 = w[3 * (adr + j):3 * (adr + j) + 3]
            if bits(seq, 2 * j, 1):
                if bits(d0, 0, 5) == 0:
                    dr = bits(d0, 12, 6); dsw = bits(d1, 0, 12)
                    e = ents[vf] if vf < len(ents) else (99, 0, 0)
                    for c in range(4):
                        x = bits(dsw, 3 * c, 3)
                        if x < 4: R[(dr, c)] = frozenset([(e, x)])
                        elif x in (4, 5): R[(dr, c)] = frozenset()
                    vf += 1
                continue
            vd, sd, exp_, vm, sm = bits(d0, 0, 6), bits(d0, 8, 6), bits(d0, 15, 1), bits(d0, 16, 4), bits(d0, 20, 4)
            s3w, s2w, s1w = bits(d1, 0, 8), bits(d1, 8, 8), bits(d1, 16, 8)
            r3, r2, r1, vop, sel3, sel2, sel1 = bits(d2, 0, 8), bits(d2, 8, 8), bits(d2, 16, 8), bits(d2, 24, 5), bits(d2, 29, 1), bits(d2, 30, 1), bits(d2, 31, 1)
            sop = bits(d0, 26, 6)
            n = 3 if vop in (11, 12, 13, 14, 17) else (1 if vop in (8, 9, 10, 19) else 2)
            srcs = [(r1, sel1, s1w), (r2, sel2, s2w), (r3, sel3, s3w)][:n]
            ops = [get(r, sl, sw, (0, 1, 2, 3), 0) for r, sl, sw in srcs]
            if vop in (15, 16, 17, 19, 18):
                todo = frozenset().union(*[x for o in ops for x in (o[:3] if vop == 16 else o)])
                vres = [todo] * 4
            else:
                vres = [frozenset().union(*[o[c] for o in ops]) for c in range(4)]
            if 42 <= sop <= 47:
                t = (sop & 1) | (sel3 << 1) | (s3w & 0x3C)
                sres = frozenset([('K', r3)]) | R.get((t, s3w & 3), frozenset())
            elif sop == 50: sres = None
            else:
                g = get(r3, sel3, s3w, (3, 0), 0); sres = g[0] | g[1]
            vmm = (vm & ~sm) if exp_ else vm; smm = (sm & ~vm) if exp_ else sm
            for c in range(4):
                if vmm >> c & 1:
                    if exp_: outs[(vd, c)] = vres[c]
                    else: R[(vd, c)] = vres[c]
                if sres is not None and smm >> c & 1:
                    if exp_: outs[(vd, c)] = sres
                    else: R[(sd, c)] = sres
    # semantica de cada salida del VS -> registro o#
    sem_vs = {sem: o for o, sem, m in vs.salidas}
    res = {}
    for r, sem, m in ps.salidas:
        o = sem_vs.get(sem)
        exprs = []
        for c in range(4):
            dep = outs.get((o, c), frozenset()) if o is not None else frozenset()
            exprs.append(clasificar(dep, c))
        res[r] = exprs
    return res


def clasificar(dep, c):
    ent = [d for d in dep if d[0] != 'K']
    usos = {d[0][0] for d in ent}
    ks = [d[1] for d in dep if d[0] == 'K']
    if not ent: return '0.0'
    if usos <= {5}:
        e, comp = next((x for x in sorted(ent) if x[1] & 1 == c & 1), sorted(ent)[0])          # con la uv girada o movida por el tiempo depende de las dos: la suya
        idx = e[1]
        return 'tcK(%d).%s' % (idx, 'xy'[comp & 1])
    if usos <= {10}: return 'vcol.%s' % C4[sorted(ent)[0][1]]
    if 0 in usos and 3 in usos: return 'vlz.%s' % C4[c] if c < 3 and any(164 <= k <= 205 for k in ks) else '0.0'      # focos calculados por vertice (motor_luz.luces_vertice)
    if usos <= {3} or usos <= {3, 6, 7} and 3 in usos and len(usos) == 1: return 'Nw.%s' % C4[c % 3] if c < 3 else '1.0'
    if usos <= {6}: return 'Tw.%s' % C4[c % 3] if c < 3 else '1.0'
    if usos <= {7}: return 'Bw.%s' % C4[c % 3] if c < 3 else '1.0'
    if usos <= {0}: return 'vw4.%s' % C4[c]
    if 3 in usos: return 'Nw.%s' % C4[c % 3] if c < 3 else '1.0'
    return '0.0'


# ----------------------------------------------------------------------------------------------- programa para una sala

GLOBALES = [161, 162, 163, 164, 165, 166, 167, 168, 169, 200, 201, 202, 203, 240, 241, 242, 243, 117]


def lm_indice(vs):
    """Indice de texcoord de la uv del mapa de luz en el vertex shader (entrada marcada 0x2k), o -1."""
    for uso, idx, marca in vs.entradas:
        if uso == 5 and marca in (2, 3): return idx
    return -1


def sombras_de_relleno(r):
    """Materiales sin la textura de su mapa de luz: va blanca, que es no oscurecer nada (la unidad quedaba con la textura de otro material).
    Con «Luces» apagado, ademas, luz_juego deja la sala a un nivel que se vea segun lo oscuros que sean sus mapas."""
    import numpy as np
    T, J = r.get('tex', {}), r.get('juego', {}); lib = biblioteca(); medias = {}; donde = []
    for mk, (t, ks, pa) in J.items():
        m = lib.material(t)
        if m is None: continue
        for n, rs, ri, rc in m[0].ctab:
            if rs == 3 and n == 'm_sampShadowMap':
                k = ks[ri] if ri < len(ks) else 0
                if k in T:
                    if k not in medias: medias[k] = float(np.asarray(T[k])[..., :3].astype(np.float32).mean()) / 255.0
                else: k = None                                            # sin mapa de sombra: la unidad quedaba con la textura de otro material
                donde.append((mk, ri, k))
    reales = [v for v in medias.values() if v < 0.9]
    if reales:                                                            # exposicion de la sala: las de dia traen la luz horneada mucho mas clara
        med = float(np.median(reales)); r['luz_juego'] = float(min(LUZ_NEUTRA, max(0.7, LUZ_NEUTRA * EXPOSICION / max(med, 1e-3))))
    if all(k is not None for mk, ri, k in donde): return
    BLANCO = 0x5E0B4A00; T[BLANCO] = np.full((4, 4, 4), 255, np.uint8)
    for mk, ri, k in donde:
        if k is None:
            r.setdefault('relleno', set()).add(mk)
            t, ks, pa = J[mk]; ks = list(ks) + [0] * (ri + 1 - len(ks)); ks[ri] = BLANCO; J[mk] = (t, ks, pa)


def params_en_registro(plantilla, pa):
    """Parametros del material puestos en su registro. En los HairShader* el archivo trae m_psEdgeSpecularPower primero y los demas detras: c0 es el
    segundo del archivo. Medido en los cuatro musicos por defecto: asi cada color, ancho y mezcla cae en el registro que nombra su CTAB."""
    lib = biblioteca(); n = lib.plantillas.get(plantilla) or ''; m = lib.material(plantilla) if n.startswith('Hair') else None
    k = next((ri for nom, rs, ri, rc in m[0].ctab if nom == 'm_psEdgeSpecularPower'), 0) if m else 0
    if not k or len(pa) <= k: return pa
    return np.concatenate([pa[1:k + 1], pa[:1], pa[k + 1:]])


def de_personajes():
    """Plantillas de piel y pelo de los personajes (SkinShader*, HairShader*)."""
    return {c for c, n in biblioteca().plantillas.items() if n.startswith(('Skin', 'Hair'))}


def preparar(plantillas):
    """GLSL con una funcion por plantilla usada en la sala y la tabla de despacho. Devuelve (codigo, {plantilla: (id, info)})."""
    lib = biblioteca(); glob = {g: i for i, g in enumerate(GLOBALES)}
    funcs = []; info = {}; ids = 0
    for crc in sorted(plantillas):
        m = lib.material(crc)
        if m is None: continue
        ps, vs = m
        npar = 1 + max([ri + rc - 1 for n, rs, ri, rc in ps.ctab if rs == 2 and n.startswith('m_')] or [-1])
        samp = {ri: n for n, rs, ri, rc in ps.ctab if rs == 3}
        try:
            tr = Traductor(ps, max(npar, 0), glob); f = tr.glsl('mat_%08x' % crc)
            ent = entradas_ps(ps, vs)
        except Exception:
            continue
        ids += 1
        args = []
        for k in range(10):
            if k in ent: args.append('vec4(%s)' % ', '.join(ent[k]))
            else: args.append('vec4(0.0)')
        if lib.plantillas[crc].startswith(('Skin', 'Hair')):              # personajes: lo que el vertex shader saca de constantes (oclusion, blanco) vale 1
            args = ['vec4(1.0)' if x_ == 'vec4(vw4.x, 0.0, 0.0, 0.0)' else x_ for x_ in args]
        if tr.profundidad:                                                # bordes suaves (agua, humo): la posicion en pantalla; el fondo cuenta como lejos
            args = ['vec4(0.0, 0.0, gl_FragCoord.z, 1.0)' if x_ == 'vec4(vw4.x, vw4.y, vw4.z, vw4.w)' else x_ for x_ in args]
        info[crc] = dict(id=ids, nombre=lib.plantillas[crc], args=args, samplers=samp, npar=npar, lm=lm_indice(vs), glsl=f)
        funcs.append(f)
    desp = ['vec4 material_juego(int id) {']
    for crc, d in info.items(): desp.append('  if (id == %d) return mat_%08x(%s);' % (d['id'], crc, ', '.join(d['args'])))
    desp.append('  return vec4(1.0);', ); desp.append('}')
    return '\n\n'.join(funcs) + '\n\n' + '\n'.join(desp), info


DECL = """
in vec4 vtA; in vec4 vtB; in vec4 vtC; in vec4 vca;
uniform int usaJuego; uniform int matId; uniform vec4 Mt[16]; uniform vec4 Gk[18];
uniform sampler2D T0; uniform sampler2D T1; uniform sampler2D T2; uniform sampler2D T3; uniform sampler2D T4; uniform sampler2D T5; uniform sampler2D T6; uniform sampler2D T7;
vec3 Nw; vec3 Tw; vec3 Bw; vec4 vw4; vec4 vcol; vec3 vlz;
vec2 tcK(int k) { if (k == 0) return vtA.xy; if (k == 1) return vtA.zw; if (k == 2) return vtB.xy; if (k == 3) return vtB.zw; if (k == 4) return vtC.xy; return vtC.zw; }
vec4 mt(int s, vec2 uv) {
    if (s == 0) return texture(T0, uv); if (s == 1) return texture(T1, uv); if (s == 2) return texture(T2, uv); if (s == 3) return texture(T3, uv);
    if (s == 4) return texture(T4, uv); if (s == 5) return texture(T5, uv); if (s == 6) return texture(T6, uv); if (s == 7) return texture(T7, uv);
    if (s == 15) {                                       // g_sampSkinLookup = tex\\SFX\\SkinLookup64x64_dnc.dds de global.pak (guitar_startup_spawned la fija), escrita exacta:
        float x = clamp(uv.x, 0.0, 1.0); float c = cos(3.14159265 * x); float y = clamp(uv.y, 0.0, 1.0);    // R transicion (pico en 0.5), G sombra (x<0.5), B luz (x>0.5), A borde
        return vec4(1.0 - c * c, x < 0.5 ? c * c : 0.0, x > 0.5 ? c * c : 0.0, 0.094 + 0.906 * sin(1.5707963 * min(y / 0.72, 1.0)));
    }
    return vec4(1.0);
}
vec4 cubo(vec4 a, vec4 b) { return vec4(0.0); }
"""

USO = """
    if (usaJuego == 1) {                                 // shader del juego (microcodigo de la MaterialLibrary traducido): color de la superficie
        Nw = normalize(vn); if (!gl_FrontFacing) Nw = -Nw; vw4 = vec4(vw, 1.0); vcol = vec4(vc * ((clase == 1 || clase == 2) ? 1.0 : __VCJ__), vca.a);
        vec3 dp1 = dFdx(vw), dp2 = dFdy(vw); vec2 du1 = dFdx(vtA.xy), du2 = dFdy(vtA.xy);
        vec3 T_ = dp1 * du2.y - dp2 * du1.y; vec3 B_ = dp2 * du1.x - dp1 * du2.x;
        Tw = normalize(T_ + vec3(1e-6, 0.0, 0.0)); Bw = normalize(B_ + vec3(0.0, 0.0, 1e-6));
        vlz = luces_vertice(Nw, vw) * __LZV__;          // sala y personajes: point y spot (g_pointLight/g_spotLight del vertex shader)
        vec4 g = material_juego(matId);
        if (any(isnan(g)) || any(isinf(g))) g = vec4(base, a);
        g = clamp(g, vec4(0.0), vec4(TOPE_JUEGO, TOPE_JUEGO, TOPE_JUEGO, 16.0));          // lamparitas y emisivos: sin quemar la imagen
        if (g.a < 0.05) discard;
        if (clase == 1) {                                // personajes: el shader del juego ya los ilumina con las luces de la sala (luces_personaje): sin otra luz encima
            vec3 cj = pow(clamp(g.rgb, vec3(0.0), vec3(1.0)), vec3(2.2));
            o = vec4(cj, min(g.a, 1.0)); return;
        }
        if (clase == 2) g.rgb = min(g.rgb, vec3(1.0));
        base = g.rgb; a = min(g.a, 1.0);
    }
"""

EXPOSICION = float(os.environ.get('STUDIO_EXPOSICION', '0.25'))   # nivel de mapa de sombra que va con la escala de luz normal
TOPE_JUEGO = float(os.environ.get('STUDIO_TOPE_JUEGO', '1.6'))
BORDE_PIEL = float(os.environ.get('STUDIO_BORDE_PIEL', '0.12'))          # ancho del borde de la piel (rampa sintetica)
ANCLA_DECL = 'uniform vec3 luzColor;'
ANCLA_HOR = '        vec3 hor = vc;'
VC_NEUTRO = float(os.environ.get('STUDIO_VC_JUEGO', '1.0'))         # el vertex shader del juego pasa el color de vertice tal cual
LUZ_VERTICE = float(os.environ.get('STUDIO_LUZ_VERTICE', '1.0'))
ANCLA_USO = '    base = pow(max(base, vec3(0.0)), vec3(2.2));'


EXPO_PIEL = float(os.environ.get('STUDIO_EXPO_PIEL', '1.0'))           # escala de las luces de la sala al pasarlas a la piel del juego
ESP_PIEL = float(os.environ.get('STUDIO_ESP_PIEL', '1.0'))             # escala del brillo especular de las luces de la piel


def luces_personaje(L, pos, amb, cam):
    """Las constantes globales de luz de la piel del juego (Gk, 18 vec4) para un musico en pos, como las arma el juego:
    c161 direccion de la luz principal, c162 su color difuso, c163 su color especular; c164/165, c166/167, c168/169 direccion y color especular de
    otras tres; c200 + c201/202/203 (por eje x, y, z) = ambiente con la luz difusa del resto; c240-243 la inversa de la vista (c243 = camara).
    L = las luces 'dir' del musico (motor_luz.es_dir; las point y spot van por vertice) [(pos+tipo, dir+extra, rgb, (r0, r1, cono0, cono1))]. Las direcciones van como viaja la luz (el shader usa -dir)."""
    import numpy as np
    G = np.zeros((18, 4), np.float32); pos = np.asarray(pos, np.float32)
    cs = []
    for lp, ld, lc, lpar in L:                                             # misma caida que el vertex shader del juego (motor_luz.luces_vertice)
        d = np.asarray(lp[:3], np.float32) - pos; dist = float(np.linalg.norm(d))
        if dist < 1e-4: continue
        Ld = d / dist; at = min(max((lpar[1] ** 2 - dist ** 2) / max(lpar[1] ** 2 - lpar[0] ** 2, 0.01), 0.0), 1.0)
        if lp[3] < 0.5: at *= min(max((float(np.dot(-Ld, np.asarray(ld[:3], np.float32))) - lpar[2]) / max(lpar[3] - lpar[2], 1e-4), 0.0), 1.0)
        if at <= 1e-4: continue
        c = np.asarray(lc, np.float32) * at * EXPO_PIEL; cs.append((float(c.max()), Ld, c, float(ld[3])))
    cs.sort(key=lambda x: -x[0])
    sh0 = np.asarray(amb, np.float32).copy(); sh = np.zeros((3, 3), np.float32)
    for k, (_, Ld, c, e) in enumerate(cs):
        if k > 0: sh0 = sh0 + c * 0.32; sh += np.outer(Ld, c) * 0.5          # difusa de las demas luces en el ambiente (lobulo coseno)
    if cs:
        _, Ld, c, e = cs[0]; G[0, :3] = -Ld; G[1, :3] = c; G[2, :3] = c * e * ESP_PIEL
    for k, (i_d, i_c) in enumerate(((3, 4), (5, 6), (7, 8))):
        if k + 1 < len(cs): _, Ld, c, e = cs[k + 1]; G[i_d, :3] = -Ld; G[i_c, :3] = c * e * ESP_PIEL
        else: G[i_d, :3] = (0.0, -1.0, 0.0)
    G[9, :3] = sh0; G[10, :3] = sh[0]; G[11, :3] = sh[1]; G[12, :3] = sh[2]; G[9, 3] = 1.0
    G[13:17] = cam; G[17] = 0.0
    return G


def fs_con_juego(fs, codigo=None):
    """El sombreado de la vista 3D con las funciones de los shaders del juego (o una vacia si todavia no hay sala)."""
    if codigo is None: codigo = 'vec4 material_juego(int id) { return vec4(1.0); }'
    if ANCLA_DECL not in fs or ANCLA_USO not in fs: return fs
    fs = fs.replace(ANCLA_DECL, DECL.replace('BORDE_PIEL', '%.3f' % max(BORDE_PIEL, 1e-3)) + '\n' + codigo + '\n' + ANCLA_DECL, 1).replace('__VCJ__', '%.4f' % VC_NEUTRO)
    fs = fs.replace(ANCLA_HOR, '        vec3 hor = (usaJuego == 1) ? vec3(1.0) : vc;', 1)
    return fs.replace(ANCLA_USO, USO.replace('__VCJ__', '%.4f' % VC_NEUTRO).replace('__LZV__', '%.4f' % LUZ_VERTICE).replace('TOPE_JUEGO', '%.3f' % TOPE_JUEGO) + ANCLA_USO, 1)
