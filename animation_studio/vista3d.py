"""Vista previa 3D con la placa de video (OpenGL 3.3): el escenario real de WoR (geometria de los .scn de la zona) y los musicos animados,
vistos desde una camara del juego (posicion, giro y zoom reales de la nota) o desde una camara libre que se orbita con el raton.

Mundo del juego: Y arriba, la banda mira hacia +Z (el publico esta en +Z). Sin texturas ni luces del juego: un color por objeto con sombreado simple.
"""
import ctypes, math, os, time

DEPURAR = bool(os.environ.get('VISTA3D_DEPURAR'))


def paso(t):
    if DEPURAR: print('[vista3d]', t, flush=True)

import numpy as np
from PySide6 import QtCore, QtGui, QtOpenGL, QtOpenGLWidgets, QtWidgets

import camara_real as CR

ESCALA_VC = float(os.environ.get('STUDIO_ESCALA_VC', '1.0'))
PUBLICO = os.environ.get('STUDIO_PUBLICO', '1') == '1'
FISICAS = os.environ.get('STUDIO_FISICAS', '1') == '1'          # pelo y ropa con el .clt del juego
BANO_COLOR = float(os.environ.get('STUDIO_BANO', '0.45'))          # cuanto tine el color del show al escenario y a la banda
NIEBLA = float(os.environ.get('STUDIO_NIEBLA', '0'))          # los shaders del juego no tienen niebla
LUZ_HORNEADA = os.environ.get('STUDIO_HORNEADA', '1') == '1'
OCULTAR_SIN_MATERIAL = os.environ.get('STUDIO_TARJETAS', '0') == '0'
HORNEADA = float(os.environ.get('STUDIO_HORNEADA_K', '1.0'))          # luz horneada del escenario (color de vertice)
DINAMICA = float(os.environ.get('STUDIO_DINAMICA', '1.0'))          # cuanto suman las luces de la cancion sobre el escenario
HAZ = float(os.environ.get('STUDIO_HAZ', '0'))          # luz horneada del escenario: el color de vertice tal cual
import escenario as ES

GL_COLOR, GL_DEPTH, GL_TRIANGLES, GL_FLOAT, GL_UINT, GL_DEPTH_TEST, GL_BLEND = 0x4000, 0x100, 0x4, 0x1406, 0x1405, 0xB71, 0x0BE2
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
GL_ACTIVE_TEXTURE, GL_TEXTURE0 = 0x0E0E, 0x84C0
VS = """#version 330 core
layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec3 c; layout(location=3) in vec2 t;
layout(location=4) in vec3 hueso; layout(location=5) in vec3 peso; layout(location=6) in vec4 tela;
layout(location=8) in vec4 ta; layout(location=9) in vec4 tb; layout(location=10) in vec4 tc; layout(location=11) in vec4 ca;
uniform mat4 mvp; uniform int piel; uniform vec4 huesos[768];
out vec3 vn; out vec3 vc; out vec2 vt; out vec3 vw; out vec4 vtA; out vec4 vtB; out vec4 vtC; out vec4 vca;
void main() {
    vec3 q = p; vec3 m = n;
    if (piel == 1) {                                         // 256 matrices de 3 filas: 0-127 el cuerpo, 128-255 sus instrumentos
        vec4 a = vec4(0.0), b = vec4(0.0), d = vec4(0.0);
        for (int i = 0; i < 3; i++) {
            int h = int(hueso[i] + 0.5) * 3;
            a += peso[i] * huesos[h]; b += peso[i] * huesos[h + 1]; d += peso[i] * huesos[h + 2];
        }
        q = vec3(dot(a, vec4(p, 1.0)), dot(b, vec4(p, 1.0)), dot(d, vec4(p, 1.0)));
        m = vec3(dot(a.xyz, n), dot(b.xyz, n), dot(d.xyz, n));
        if (tela.w > 0.5) q = tela.xyz;                      // vertice de tela (pelo, falda): lo mueve la fisica
    }
    gl_Position = mvp * vec4(q, 1.0); vn = m; vc = c; vt = t; vw = q; vtA = ta; vtB = tb; vtC = tc; vca = ca;
    if (piel == 1) { vtA = vec4(t, t); vtB = vec4(t, t); vtC = vec4(t, t); vca = vec4(1.0); }      // personajes: una sola uv para todas las ranuras
}
"""
VS_LUZ = """#version 330 core
layout(location=0) in vec3 p; layout(location=1) in float t;
uniform mat4 mvp; out float tt;
void main() { gl_Position = mvp * vec4(p, 1.0); tt = t; }
"""
FS_LUZ = """#version 330 core
in float tt; out vec4 o; uniform vec4 colorLuz;
void main() { o = vec4(colorLuz.rgb, colorLuz.a * pow(1.0 - tt, 1.7)); }
"""
from motor_luz import FS          # sombreado de WoR: luces de la sala, normales, especular, sombras y niebla (motor_luz.py)
import shaders_juego as SJ        # shaders de la MaterialLibrary del juego traducidos a GLSL (color de cada superficie de la sala)
FS = SJ.fs_con_juego(FS)
import motor_luz as ML


def perspectiva(fov_x_grados, aspecto, cerca=0.1, lejos=600.0):
    """Proyeccion OpenGL a partir del campo visual HORIZONTAL (el que guarda el juego)."""
    t = math.tan(math.radians(max(4.0, min(140.0, fov_x_grados))) / 2.0); f = 1.0 / (t / aspecto)          # fovy: tan(fy/2) = tan(fx/2) / aspecto
    M = np.zeros((4, 4)); M[0, 0] = 1.0 / t; M[1, 1] = f; M[2, 2] = -(lejos + cerca) / (lejos - cerca); M[2, 3] = -2 * lejos * cerca / (lejos - cerca); M[3, 2] = -1.0
    return M


def vista_de(C, R):
    """Matriz mundo -> camara para una camara en C con matriz de giro R (columnas: derecha-ish, arriba = col. 1, adelante = col. 2)."""
    f = R[:, 2]; u = R[:, 1]; r = np.cross(f, u); V = np.eye(4); V[0, :3] = r; V[1, :3] = u; V[2, :3] = -f; V[:3, 3] = -V[:3, :3] @ np.asarray(C, dtype=float)
    return V


def _caja(c, ex, ey, ez, color):
    """Triangulos de una caja centrada en c con semiejes ex, ey, ez (vectores): filas pos(3) normal(3) color(3)."""
    out = []
    for eje, o1, o2 in ((ex, ey, ez), (ey, ez, ex), (ez, ex, ey)):
        n = eje / (np.linalg.norm(eje) + 1e-9)
        for sg in (1, -1):
            f = c + sg * eje; q = [f - o1 - o2, f + o1 - o2, f + o1 + o2, f - o1 + o2]
            for t in ((0, 1, 2), (0, 2, 3)):
                for k in t: out.append(np.concatenate([q[k], sg * n, color]))
    return out


def instrumento(G, bajo=False):
    """Guitarra o bajo simple sobre los huesos del instrumento del esqueleto del juego (112 cuerpo, 113 mastil), en el marco del modelo."""
    p0 = G[112][:3, 3]; p1 = G[113][:3, 3]
    if len(G) > 127 and 0.15 < np.linalg.norm(G[126][:3, 3] - p0) < 0.9: p1 = G[126][:3, 3]
    elif len(G) > 114 and np.linalg.norm(G[114][:3, 3] - p0) > 0.15: p1 = G[114][:3, 3]          # el mastil pasa por la mano del traste (objetivo 126)
    n = p1 - p0; L = np.linalg.norm(n)
    if L < 1e-4: return np.zeros((0, 9), np.float32)
    n = n / L; ref = G[112][:3, 0]
    u = np.cross(n, ref)
    if np.linalg.norm(u) < 1e-3: u = np.cross(n, G[112][:3, 1])
    u /= np.linalg.norm(u); w = np.cross(u, n)                     # u: grosor (frente del cuerpo), w: ancho
    largo_mastil = max(0.45 if not bajo else 0.6, L + 0.12)
    cuerpo = _caja(p0 - n * 0.05, n * 0.21, w * 0.17, u * 0.03, np.array([0.55, 0.08, 0.06] if not bajo else [0.10, 0.12, 0.35]))
    mastil = _caja(p0 + n * (largo_mastil / 2 + 0.1), n * (largo_mastil / 2), w * 0.028, u * 0.018, np.array([0.30, 0.18, 0.08]))
    pala = _caja(p0 + n * (largo_mastil + 0.16), n * 0.07, w * 0.045, u * 0.015, np.array([0.12, 0.10, 0.09]))
    return np.array(cuerpo + mastil + pala, np.float32)


class Vista3D(QtOpenGLWidgets.QOpenGLWidget):
    """Widget OpenGL: modo 'juego' (camara de la nota activa) o 'libre' (orbitar con el raton)."""
    def __init__(self, escena):
        super().__init__(); self.escena = escena; self.ok = True; self.error = ''; self.modo = 'libre'; self.zona = None; self.zona_pend = None; self.geo = None
        self.az, self.el, self.dist, self.obj = 0.0, 0.22, 13.0, np.array([0.0, 1.2, 2.0]); self._pos = None; self.info = ''
        self.cull = 'ccw'; self.texturas = True; self.luces_on = True; self.n_focos = 0; self.modelos = {}; self.tex_pers = {}; self.tex_gl = {}; self.lotes = []; self.setMinimumSize(380, 250); self.setMaximumSize(4096, 2304); self.setMouseTracking(False); self.ult_ms = 0.0

    def soltar(self):
        """Antes de cambiar de cancion: borra de la placa de video lo de este editor con su contexto activo. Si lo borraba Python mas tarde,
        sin contexto, el Studio se cerraba solo."""
        if getattr(self, 'gl', None) is None: return
        self.makeCurrent(); vistos = set()

        def borrar(x):
            if isinstance(x, (QtOpenGL.QOpenGLTexture, QtOpenGL.QOpenGLBuffer, QtOpenGL.QOpenGLVertexArrayObject)): x.destroy()
            elif isinstance(x, (dict, list, tuple)) and id(x) not in vistos:
                vistos.add(id(x))
                for y in list(x.values()) if isinstance(x, dict) else x: borrar(y)
        for k, x in list(self.__dict__.items()):
            if isinstance(x, (dict, list, tuple, QtOpenGL.QOpenGLTexture, QtOpenGL.QOpenGLBuffer, QtOpenGL.QOpenGLVertexArrayObject)): borrar(x)
        self.tex_gl = {}; self.tex_pers = {}; self.modelos = {}; self.mallas = {}; self.lotes = []; self.ok = False; self.gl = None; self.doneCurrent()

    # ---- datos
    def poner_zona(self, zona):
        self.zona_pend = zona; self.update()

    def _cargar_zona(self):
        """Lee el escenario (geometria, materiales y texturas) y lo deja en la placa de video, agrupado por textura."""
        zona = self.zona_pend; self.zona_pend = None
        CR.usar_zona(zona)          # posiciones de actores y camaras de este venue
        for t in self.tex_gl.values(): t.destroy()
        self.tex_gl = {}
        r = ES.cargar_completo(zona); P, F, MK, UV, M = r['P'], r['F'], r['MK'], r['UV'], r['M']
        self.luz_juego = SJ.LUZ_NEUTRA; import luces_sala; self.mapa_luz = luces_sala.fotos_zona(zona).get('mapa_luz', (0.0, 3.0))
        try: SJ.sombras_de_relleno(r); self.luz_juego = r.get('luz_juego', SJ.LUZ_NEUTRA)                                    # mapas de sombra blancos de relleno: al nivel de los de verdad de la sala
        except Exception: pass
        vis = ~np.isin(MK, list(r.get('ocultas', ())))                  # pantallas de video sin su textura dinamica
        if OCULTAR_SIN_MATERIAL: vis &= MK != 0                        # tarjetas del publico (vertices de 16 bytes, sin material ni uv): en el juego ahi va la gente
        LG = r['LG'][vis]; F, MK, M = F[vis], MK[vis], M[vis]; n = len(F); self.grupos_luz = r['grupos']
        if self.texturas:
            td = np.array([r['difusa'].get(int(m), 0) for m in MK], dtype=np.uint64)
        else:
            td = np.zeros(len(MK), dtype=np.uint64)
        # shaders del juego: un lote por material (parametros y texturas propios)
        self.mat_juego = {}; mj = np.zeros(len(MK), dtype=np.uint64); self.info_juego = {}
        if self.texturas and r.get('juego'):
            try:
                self.juego_sala = dict(r['juego']); self.tpl_pers = set(); cod, info = SJ.preparar({tpl for tpl, ks, pa in r['juego'].values()}); self.info_juego = info
                if info and self._programa_juego(cod):
                    for mk, (tpl, ks, pa) in r['juego'].items():
                        if tpl in info: self.mat_juego[mk] = (info[tpl]['id'], ks, pa)
                    mj = np.array([int(m) if int(m) in self.mat_juego else 0 for m in MK], dtype=np.uint64)
            except Exception as ex:
                import traceback; self.error_shaders_juego = traceback.format_exc()
        orden = np.lexsort((td, mj, LG)); LG = LG[orden]; F = F[orden]; td = td[orden]; M = M[orden]; mj = mj[orden]
        # normales por vertice (promedio de caras adyacentes) para sombreado suave
        A = P[F[:, 1]] - P[F[:, 0]]; B = P[F[:, 2]] - P[F[:, 0]]; Ntri = np.cross(A, B)
        N = np.zeros((len(P), 3), np.float32)
        np.add.at(N, F[:, 0], Ntri); np.add.at(N, F[:, 1], Ntri); np.add.at(N, F[:, 2], Ntri)
        nrm = np.linalg.norm(N, axis=1, keepdims=True); N = N / (nrm + 1e-9)
        # color por vertice = luz horneada del escenario (sale del juego); va multiplicado por la textura
        Cv = r.get('C') if r.get('C') is not None and len(r['C']) == len(P) else np.ones((len(P), 3), np.float32)
        Cv = np.clip(Cv * ESCALA_VC, 0.0, 4.0) if LUZ_HORNEADA else np.ones_like(Cv)
        if LUZ_HORNEADA:                                             # sin textura y sin luz horneada: gris medio (en blanco puro tapaban el escenario)
            sin_tex = np.zeros(len(P), bool); tri_sin = ~np.isin(r['MK'], list(r['difusa'].keys())); sin_tex[r['F'][tri_sin].ravel()] = True
            Cv = Cv.copy(); Cv[sin_tex & (Cv.min(1) >= 0.999)] = 0.38
            if self.mat_juego:                                       # shaders del juego: color de vertice blanco puro = sin luz horneada; el juego lo toma como neutro (no x2)
                for mk_ in set(self.mat_juego) & r.get('relleno', set()):        # solo los que no traen su mapa de sombra
                    v_ = np.unique(r['F'][r['MK'] == mk_].ravel())
                    if len(v_) and Cv[v_].min() >= 0.999: Cv[v_] = 1.0 / SJ.VC_NEUTRO
        TCj = r.get('TC') if r.get('TC') is not None and len(r['TC']) == len(P) else np.tile(UV, (1, 6))
        Aj = r.get('A') if r.get('A') is not None and len(r['A']) == len(P) else np.ones(len(P), np.float32)
        CAj = np.concatenate([np.ones((len(P), 3), np.float32), Aj[:, None]], 1)
        datos = np.concatenate([P[F].reshape(-1, 3), N[F].reshape(-1, 3), Cv[F].reshape(-1, 3), UV[F].reshape(-1, 2), TCj[F].reshape(-1, 12), CAj[F].reshape(-1, 4)], 1).astype(np.float32)   # pos, normal, color, uv, uv por texcoord del juego, alfa
        self.n_escenario = 1 << 40
        if PUBLICO:                                                  # el publico: figuras en las sombras del piso, sin textura, al final
            try:
                a_ = CR.datos().get('actores', {}); cen = np.mean([a_[k] for k in 'gbv' if k in a_], axis=0) if a_ else np.zeros(3)
                Pp, Fp, Cp = ES.publico(zona, cen)
                if len(Fp):
                    Ap = Pp[Fp[:, 1]] - Pp[Fp[:, 0]]; Bp = Pp[Fp[:, 2]] - Pp[Fp[:, 0]]; Nt = np.cross(Ap, Bp); Nt /= (np.linalg.norm(Nt, axis=1, keepdims=True) + 1e-9)
                    dp = np.concatenate([Pp[Fp].reshape(-1, 3), np.repeat(Nt, 3, axis=0), Cp[Fp].reshape(-1, 3) * 0.8, np.zeros((len(Fp) * 3, 2), np.float32), np.zeros((len(Fp) * 3, 12), np.float32), np.ones((len(Fp) * 3, 4), np.float32)], 1).astype(np.float32)
                    self.n_escenario = len(datos); datos = np.concatenate([datos, dp]); td = np.concatenate([td, np.zeros(len(Fp), td.dtype)]); LG = np.concatenate([LG, np.full(len(Fp), -2)]); mj = np.concatenate([mj, np.zeros(len(Fp), mj.dtype)]); n = len(td)
            except Exception as ex: self.error_publico = repr(ex)
        self.lotes = []; ini = 0
        while ini < n:
            fin = ini
            while fin < n and td[fin] == td[ini] and mj[fin] == mj[ini] and LG[fin] == LG[ini] and (fin == ini or fin * 3 != self.n_escenario): fin += 1
            kd = int(td[ini]); km = int(mj[ini])
            self.lotes.append((ini * 3, (fin - ini) * 3, kd, km, int(LG[ini])))
            for kd in (kd,) + (tuple(self.mat_juego[km][1]) if km else ()):
              if kd and kd not in self.tex_gl and kd in r['tex']:
                a = np.ascontiguousarray(r['tex'][kd]); img = QtGui.QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888).copy()
                t = QtOpenGL.QOpenGLTexture(img, QtOpenGL.QOpenGLTexture.GenerateMipMaps); t.setWrapMode(QtOpenGL.QOpenGLTexture.Repeat)
                t.setMinMagFilters(QtOpenGL.QOpenGLTexture.LinearMipMapLinear, QtOpenGL.QOpenGLTexture.Linear); t.setMaximumAnisotropy(8.0); self.tex_gl[kd] = t
            ini = fin
        self.mat_extra = {}                                          # textura de color -> (normales ranura 0, especular ranura 2)
        for mk, kd in r['difusa'].items():
            kn = r['normales'].get(mk, 0); ke = r['especular'].get(mk, 0)
            if kd in self.mat_extra: continue
            self.mat_extra[kd] = (kn if kn in r['tex'] else 0, ke if (ke in r['tex'] and ke != kd) else 0)
            for k in self.mat_extra[kd]:
                if k and k not in self.tex_gl:
                    a = np.ascontiguousarray(r['tex'][k]); img = QtGui.QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888).copy()
                    t = QtOpenGL.QOpenGLTexture(img, QtOpenGL.QOpenGLTexture.GenerateMipMaps); t.setWrapMode(QtOpenGL.QOpenGLTexture.Repeat)
                    t.setMinMagFilters(QtOpenGL.QOpenGLTexture.LinearMipMapLinear, QtOpenGL.QOpenGLTexture.Linear); self.tex_gl[k] = t
        self.show_luz = ML.Show(zona)
        if getattr(self, 'motor', None) is not None and self.motor.ok:
            try:
                import imagen_sala as IS
                ruta, sat = IS.ajustes(zona); self.motor.poner_imagen(IS.tabla(ruta, zona) if ruta else None, sat)
            except Exception:
                import traceback; self.error_imagen = traceback.format_exc(); self.motor.poner_imagen(None, 1.0)
        self._cargar_focos(zona)
        if self.geo is None: self.geo = {}
        self.geo['vbo'].bind(); self.geo['vbo'].allocate(datos.tobytes(), datos.nbytes); self.geo['vbo'].release(); self.geo['n'] = n * 3; self.zona = zona
        D = CR.datos(); a = D.get('actores', {})
        if a: self.obj = np.mean([a[k] for k in 'gbv' if k in a], axis=0) + np.array([0, 1.2, 0])

    # ---- OpenGL
    def initializeGL(self):
        try:
            self.gl = QtOpenGL.QOpenGLFunctions_3_3_Core()
            if not self.gl.initializeOpenGLFunctions(): raise RuntimeError('OpenGL 3.3 no disponible')
            self.prog = QtOpenGL.QOpenGLShaderProgram(self)
            if not self.prog.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Vertex, VS) or not self.prog.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Fragment, FS) or not self.prog.link():
                raise RuntimeError(self.prog.log())
            self.prog_luz = QtOpenGL.QOpenGLShaderProgram(self)
            if not self.prog_luz.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Vertex, VS_LUZ) or not self.prog_luz.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Fragment, FS_LUZ) or not self.prog_luz.link():
                raise RuntimeError(self.prog_luz.log())
            self.haz = {'vao': QtOpenGL.QOpenGLVertexArrayObject(self), 'vbo': QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer), 'n': 0, 'listo': False}
            self.haz['vao'].create(); self.haz['vbo'].create()
            self.geo = {'vao': QtOpenGL.QOpenGLVertexArrayObject(self), 'vbo': QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer), 'n': 0}
            self.geo['vao'].create(); self.geo['vbo'].create()
            self.mus = {'vao': QtOpenGL.QOpenGLVertexArrayObject(self), 'vbo': QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer)}
            self.mus['vao'].create(); self.mus['vbo'].create()
            self.mallas = {}; self.ubic = {}
            self.gl.glEnable(GL_DEPTH_TEST)
            self.gl.glEnable(GL_BLEND); self.gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            self.motor = ML.RecursosGL(self)
            if not self.motor.ok: self.error_motor = self.motor.error
        except Exception as ex:
            self.ok = False; self.error = '%s\n%s' % (ex, self.placa())
        self.anotar()

    def placa(self):
        """Placa de video y version de OpenGL, para el registro."""
        try:
            f = QtGui.QOpenGLContext.currentContext().functions(); return ' | '.join(str(f.glGetString(x)) for x in (0x1F00, 0x1F01, 0x1F02))
        except Exception as ex: return 'sin contexto OpenGL (%s)' % ex

    def anotar(self):
        """Escribe en vista3d.log cada error nuevo de la vista (al lado de personajes.log)."""
        ya = self.__dict__.setdefault('_anotados', set())
        nuevos = [(k, str(v)) for k, v in list(vars(self).items()) if k.startswith('error') and v and (k, str(v)) not in ya]
        if not nuevos: return
        import datetime, juego
        ya.update(nuevos)
        try:
            with (juego.AJUSTES.parent / 'vista3d.log').open('a', encoding='utf8') as f:
                f.write('%s sala %s | %s\n' % (datetime.datetime.now().isoformat(timespec='seconds'), self.zona_pend or self.zona, self.__dict__.setdefault('_placa', self.placa())))
                for k, v in nuevos: f.write('  %s: %s\n' % (k, v))
        except OSError: pass

    def _cargar_focos(self, zona):
        """Un cono translucido por foco del escenario (apice en el foco, abre hacia donde apunta)."""
        try: focos = ES.luces_zona(zona)
        except Exception: focos = []
        seg = 14; verts = []
        for f in focos:
            P0 = np.array(f['pos'], dtype=float); D = np.array(f['dir'], dtype=float); D /= (np.linalg.norm(D) + 1e-9); L = float(min(max(f['rango'], 8.0), 40.0)); rad = L * math.tan(math.radians(max(8.0, min(f['ang'], 70.0)) / 2.0))
            a = np.cross(D, [0, 1, 0]); a = a / np.linalg.norm(a) if np.linalg.norm(a) > 1e-3 else np.array([1.0, 0, 0]); b = np.cross(D, a); anillo = [P0 + D * L + rad * (math.cos(2 * math.pi * k / seg) * a + math.sin(2 * math.pi * k / seg) * b) for k in range(seg + 1)]
            for k in range(seg): verts += [(*P0, 0.0), (*anillo[k], 1.0), (*anillo[k + 1], 1.0)]
        datos = np.array(verts, dtype=np.float32).reshape(-1, 4)
        self.haz['vbo'].bind(); self.haz['vbo'].allocate(datos.tobytes(), max(datos.nbytes, 4)); self.haz['vbo'].release(); self.haz['n'] = len(datos); self.haz['listo'] = False; self.n_focos = len(focos)

    def _subir_focos(self, color, intensidad):
        """Hasta 16 focos del escenario (los mas cercanos a la banda) como luces reales sobre el escenario y los musicos."""
        pr = self.prog; focos = getattr(self, '_focos_luz', None)
        if focos is None or getattr(self, '_focos_zona', None) != self.zona:
            try: todos = ES.luces_zona(self.zona)
            except Exception: todos = []
            D = CR.datos(); a = D.get('actores', {}); c = np.mean([a[k] for k in 'gbv' if k in a], axis=0) if a else np.zeros(3)
            todos = sorted(todos, key=lambda f: float(np.linalg.norm(np.array(f['pos']) - c)))[:16]
            focos = []
            for f in todos:
                Dd = np.array(f['dir'], dtype=float); Dd /= (np.linalg.norm(Dd) + 1e-9); ang = max(34.0, min(f['ang'] * 1.6, 90.0))
                focos.append((np.array(f['pos'], dtype=float), Dd, math.cos(math.radians(ang / 2.0)), math.cos(math.radians(ang / 2.0 * 0.6)), float(min(max(f['rango'], 10.0), 45.0) * 1.3)))
            self._focos_luz = focos; self._focos_zona = self.zona
        pr.setUniformValue(self._loc('nFocos'), len(focos) if self.luces_on else 0)
        pr.setUniformValue(self._loc('fColor'), QtGui.QVector3D(*[float(x) for x in color])); pr.setUniformValue(self._loc('fInt'), float(intensidad))
        for i, (P0, Dd, co, ci, rg) in enumerate(focos):
            pr.setUniformValue(self._loc('fPos[%d]' % i), QtGui.QVector3D(*[float(x) for x in P0]))
            pr.setUniformValue(self._loc('fDir[%d]' % i), QtGui.QVector3D(*[float(x) for x in Dd]))
            pr.setUniformValue(self._loc('fPar[%d]' % i), QtGui.QVector3D(co, ci, rg))

    def _estado_luz(self):
        """(color rgb, intensidad) de la luz de la cancion bajo el cabezal (mismo calculo que los haces)."""
        import luces as LZ
        est = LZ.estado(*self._luces_activas())
        try:
            zs = ES.estados_luz(self.zona); forz = est['color'] in LZ.COLOR_FORZADO.values()
            if forz:
                k_ = next(k for k, c in LZ.COLOR_FORZADO.items() if c == est['color'])
                if LZ.COLORES[k_] in zs['colores']: est['color'] = zs['colores'][LZ.COLORES[k_]]
            elif 0xe5fa3adf in zs['ambientes']: est['color'] = zs['ambientes'][0xe5fa3adf]
        except Exception: pass
        c = np.array(est['color'], dtype=float); c = c / max(1e-3, float(c.max())) if c.max() > 0 else np.ones(3)
        return c, (0.0 if est['apagon'] else (2.6 if est['destello'] else 1.7))

    def _juego_personajes(self):
        """Suma al programa los shaders de piel y pelo que usan los musicos cargados (todos juntos no entran en la placa)."""
        if not getattr(self, 'info_juego', None) or not getattr(self, 'juego_sala', None): return
        import personajes
        nec = set()
        for g in self.mallas.values():
            ch = personajes._CACHE.get(g['firma'][0]) if g else None
            if ch: nec |= {t for t, ks, pa in (ch.get('juego') or {}).values()}
        nec &= SJ.de_personajes()
        if not nec - self.tpl_pers: return
        self.tpl_pers |= nec
        try:
            cod, info = SJ.preparar({t for t, ks, pa in self.juego_sala.values()} | self.tpl_pers)
            if info and self._programa_juego(cod):
                self.info_juego = info
                self.mat_juego = {mk: (info[t]['id'], ks, pa) for mk, (t, ks, pa) in self.juego_sala.items() if t in info}
                for vao, vbo, paso in ((self.geo['vao'], self.geo['vbo'], 108),): self._atributos(vao, vbo, paso)
        except Exception:
            import traceback; self.error_shaders_juego = traceback.format_exc()

    def _programa_juego(self, codigo):
        """Vuelve a armar el programa principal con las funciones de los shaders del juego que usa la sala (las ubicaciones de atributos son fijas)."""
        pr = QtOpenGL.QOpenGLShaderProgram(self)
        if pr.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Vertex, VS) and pr.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Fragment, SJ.fs_con_juego(ML.FS, codigo)) and pr.link():
            self.prog = pr; self.ubic = {}; return True
        self.error_shaders_juego = pr.log()[:2000]; return False

    def _atributos(self, vao, vbo, paso=44):
        """Enlaza posicion, normal y color (3 floats cada uno) y uv (2 floats): 44 bytes por vertice con el VAO. Se usan los ayudantes de Qt: los punteros crudos de PySide no dibujan."""
        vao.bind(); vbo.bind(); self.prog.bind()
        for loc, off, n in ((0, 0, 3), (1, 12, 3), (2, 24, 3), (3, 36, 2)) + (((8, 44, 4), (9, 60, 4), (10, 76, 4), (11, 92, 4)) if paso == 108 else ()):
            self.prog.enableAttributeArray(loc); self.prog.setAttributeBuffer(loc, GL_FLOAT, off, n, paso)
        self.prog.release(); vao.release(); vbo.release()

    def _loc(self, nombre):
        """Ubicacion de un uniforme del programa principal: preguntarla cada vez cuesta 2 ms por cuadro."""
        if nombre not in self.ubic: self.ubic[nombre] = self.prog.uniformLocation(nombre)
        return self.ubic[nombre]

    def modelo_de(self, letra):
        """Personaje elegido para el rol (clave de personajes.fichas), o Judy si el elegido no se puede leer."""
        import personajes
        clave = self.modelos.get(letra) or personajes.por_defecto(letra)
        for c in (clave, 'Judy_1'):
            r = personajes.cargar(c, self.escena.sk) if self.escena.sk is not None else None
            if r is not None: return c, r
        return None, None

    def _cara(self, m, t, tramos=None):
        """Pone en la marioneta del cantante la pose facial del lipsync (el mismo .ska que se exporta) en el instante t (ms); fuera de los tramos vuelve a la pose original."""
        import core, ska_wt2wor as S
        cache = self.__dict__.setdefault('_clips_cara', {}); ed = self.escena.ed
        if not hasattr(m, '_cara0'): m._cara0 = {}
        act = None
        for i, (t0, sk) in enumerate(ed.plan.get('face', []) if tramos is None else tramos):
            if t0 <= t < t0 + 40000:
                try:
                    c = cache.get((id(sk), i)) or cache.setdefault((id(sk), i), core.Clip.from_ska(sk))
                except Exception: continue
                if t < t0 + c.frames / core.FPS * 1000: act = (t0, c); break
        for b in list(m._cara0):
            if act is None or b not in act[1].rot: m.rot[b], m.tr[b] = m._cara0.pop(b)
        if act is None: return
        t0, c = act; f = (t - t0) / 1000.0 * core.FPS; ident = np.array([0, 0, 0, 1.0])
        for b in set(c.rot) | set(c.trans):
            if b not in m._cara0: m._cara0[b] = (m.rot.get(b), m.tr.get(b))
            if b in c.rot: m.rot[b] = ([0], [c.sample_rot(b, f, ident)])
            if b in c.trans: m.tr[b] = ([0], [c.sample_trans(b, f, np.zeros(3))])

    def _malla(self, letra, clave, ch, piezas):
        """Geometria quieta de un musico y sus instrumentos, subida una sola vez: la deforma el shader con la paleta de huesos."""
        firma = (clave, id(ch), id(piezas) if piezas else 0)
        g = self.mallas.get(letra)
        if g and g['firma'] == firma: return g
        import utileria
        mq, J = ch['mq'], ch['J']; f = ch['F'].ravel()
        col = J['col'][ch['F']].reshape(-1, 3) if 'col' in J else np.full((len(f), 3), 0.62)
        filas = [np.concatenate([mq.p[f], mq.n[f], col, self.uv_personaje(J['uv'])[f], mq.bi[f, :3], mq.w[f, :3]], 1).astype(np.float32)]
        lotes = list(ch['lotes']); ini = len(f); con_modelo = False
        try:
            for k in piezas:
                a = utileria.armar(k)
                if not a: continue
                P, N, uv, c, hs, ls = a
                w = np.zeros((len(P), 3)); w[:, 0] = 1.0
                filas.append(np.concatenate([P[:, :3], N, c, uv, np.repeat(hs[:, None] + 128, 3, axis=1), w], 1).astype(np.float32))
                lotes += [(ini + i, n, t) for i, n, t in ls]; ini += len(P); con_modelo = True
        except Exception as ex: self.error_utileria = repr(ex)
        if g is None:
            g = self.mallas[letra] = {'vao': QtOpenGL.QOpenGLVertexArrayObject(self), 'vbo': QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer)}
            g['vao'].create(); g['vbo'].create()
        datos = np.concatenate(filas)
        g['vbo'].bind(); g['vbo'].allocate(datos.tobytes(), datos.nbytes); g['vbo'].release()
        g['vao'].bind(); g['vbo'].bind(); self.prog.bind()
        for loc, off, n in ((0, 0, 3), (1, 12, 3), (2, 24, 3), (3, 36, 2), (4, 44, 3), (5, 56, 3)):
            self.prog.enableAttributeArray(loc); self.prog.setAttributeBuffer(loc, GL_FLOAT, off, n, 68)
        if 'tvbo' not in g: g['tvbo'] = QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer); g['tvbo'].create()
        g['tela'] = np.zeros((len(datos), 4), np.float32); g['tvbo'].bind(); g['tvbo'].allocate(g['tela'].tobytes(), g['tela'].nbytes)
        self.prog.enableAttributeArray(6); self.prog.setAttributeBuffer(6, GL_FLOAT, 0, 4, 16); g['tvbo'].release()
        g['vao'].release(); g['vbo'].release()
        g.update(firma=firma, n=len(datos), lotes=lotes, con_modelo=con_modelo, esquinas=f, tela_on=False)
        return g

    def _tela(self, letra, clave, ch, g, M, A3):
        """Fisica de tela del personaje (su .clt del juego): mueve pelo y ropa y deja las posiciones en el atributo 6 de sus vertices."""
        if not FISICAS: return
        cache = self.__dict__.setdefault('telas', {})
        if (letra, clave) not in cache:
            t = None
            try:
                import personajes, tela as TL
                clt, skin = personajes.archivos_tela(clave)
                if clt and skin: t = TL.Tela(clt, skin, ch['J'], ch.get('bind'))
                if t is not None and t.ok:
                    t.esq = np.flatnonzero(np.isin(g['esquinas'], t.vert)); pos = {v: k for k, v in enumerate(t.vert)}
                    t.esq_rec = np.array([pos[v] for v in g['esquinas'][t.esq]], int)
                else: t = None
            except Exception as ex: self.error_tela = repr(ex); t = None
            cache[(letra, clave)] = t
        t = cache[(letra, clave)]
        if t is None: return
        import time as _t
        ahora = _t.perf_counter(); dt = ahora - getattr(t, 'reloj', ahora); t.reloj = ahora
        t.paso(M, dt)
        mq = ch['mq']; v = t.vert; P = mq.p[v]; piel = np.zeros((len(v), 3))
        for j in range(3):
            Mb = M[mq.bi[v, j]]; piel += mq.w[v, j][:, None] * (np.einsum('nij,nj->ni', Mb[:, :3, :3], P) + Mb[:, :3, 3])
        _, W = t.vertices(A3, piel)
        g['tela'][:] = 0; g['tela'][t.esq, :3] = W[t.esq_rec]; g['tela'][t.esq, 3] = 1.0
        g['tvbo'].bind(); g['tvbo'].write(0, g['tela'].tobytes(), g['tela'].nbytes); g['tvbo'].release()

    def _base_escena(self):
        """Lugar y giro del cantante en la sala: desde ahi se cuentan las cosas de una escena de video."""
        D = CR.datos(); g = CR.giro_de('v'); M = np.eye(4); M[:3, :3] = np.eye(3) if g is None else g; M[:3, 3] = np.array(D['actores']['v'], dtype=float); return M

    def _dibujar_escena(self, b, MVP):
        """La esfera de colores, el cubo o el fondo de 360 grados de la escena de video que esta en el cabezal."""
        import escenas_video as EVD
        gl = self.gl; tipo = b[2]; B = self.__dict__.setdefault('esc_gl', {}); T = self.__dict__.setdefault('esc_tex', {}); cosas = []
        if tipo in EVD.CON_FONDO: cosas.append(('esfera_z' if tipo == 'cubo' else 'esfera_y', b[3].get('img'), EVD.CENTRO if tipo == 'cubo' else (0, 1.2, 3)))
        if tipo in EVD.ESFERAS: cosas.append(('esfera_y', None, EVD.ESFERA))
        if tipo == 'cubo': cosas.append(('cubo', None, EVD.CENTRO))
        for x, v in (('luzColor', QtGui.QVector3D(1, 1, 1)), ('luzAmbiente', 1.0), ('nieblaMax', 0.0)): self.prog.setUniformValue(self._loc(x), v)
        for x in ('nFocos', 'sombra', 'tinte', 'piel'): self.prog.setUniformValue1i(self._loc(x), 0)
        cull = gl.glIsEnabled(0x0B44); gl.glDisable(0x0B44); gl.glActiveTexture(GL_TEXTURE0); base = self._base_escena()
        for forma, img, pos in cosas:
            if forma not in B:
                if forma == 'cubo':
                    q = np.array([[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]], float); P = np.concatenate([np.insert(q * 1.26, e, s * 1.26, axis=1) for e in range(3) for s in (-1, 1)]); uv = np.tile((q + 1) / 2, (6, 1)) * .5
                else: P, uv, I = EVD.esfera(forma == 'esfera_y'); P, uv = P[I], uv[I]
                d = np.zeros((len(P), 11), np.float32); d[:, :3] = P; d[:, 4] = 1; d[:, 6:9] = 1; d[:, 9:] = uv
                o = {'vao': QtOpenGL.QOpenGLVertexArrayObject(self), 'vbo': QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer), 'n': len(d)}
                o['vao'].create(); o['vbo'].create(); o['vbo'].bind(); o['vbo'].allocate(d.tobytes(), d.nbytes); o['vbo'].release(); self._atributos(o['vao'], o['vbo']); self.prog.bind(); B[forma] = o
            dat = (self.escena.ed.plan.get('fondos') or {}).get(img); ef = None if img else b[3].get('efecto'); kt = (img, id(dat), ef)
            if kt not in T:
                im = EVD.imagen(self.escena.ed.plan, img) if img else EVD.colores(ef); w, h = im.size; crudo = im.convert('RGBA').tobytes()
                t = QtOpenGL.QOpenGLTexture(QtGui.QImage(crudo, w, h, w * 4, QtGui.QImage.Format_RGBA8888).copy(), QtOpenGL.QOpenGLTexture.GenerateMipMaps)
                t.setWrapMode(QtOpenGL.QOpenGLTexture.Repeat); t.setMinMagFilters(QtOpenGL.QOpenGLTexture.LinearMipMapLinear, QtOpenGL.QOpenGLTexture.Linear); T[kt] = t
            M = np.eye(4); M[:3, 3] = np.array(pos, float) - np.array(EVD.CERO, float); o = B[forma]
            self.prog.setUniformValue(self._loc('mvp'), QtGui.QMatrix4x4(*(MVP @ base @ M).ravel().tolist())); self.prog.setUniformValue1i(self._loc('tex'), 0); self.prog.setUniformValue1i(self._loc('usaTex'), 1)
            T[kt].bind(0); o['vao'].bind(); gl.glDrawArrays(GL_TRIANGLES, 0, o['n']); o['vao'].release()
        gl.glBindTexture(0x0DE1, 0); self.prog.setUniformValue1i(self._loc('usaTex'), 0); self.prog.setUniformValue(self._loc('mvp'), QtGui.QMatrix4x4(*MVP.ravel().tolist()))
        if cull: gl.glEnable(0x0B44)

    def _musico(self, rol, letra):
        """dict(malla, paleta de 256 huesos ya en el mundo del juego, clave y datos del personaje, altura del piso y, sin modelo de
        instrumento, la guitarra de cajas) del musico en su animacion actual."""
        ed = self.escena.ed; D = CR.datos()
        if not getattr(ed, 'ver_modelo', True) or letra not in D.get('actores', {}): return None
        clave, ch = self.modelo_de(letra)
        if ch is None: return None
        import escenas_video as EVD
        esc = self.escena.escena_video()
        if esc and letra not in EVD.visibles(esc[0]): return None
        self.escena.sk_char = ch.get('sk')
        try: m, fr, _ = (self.escena.animacion(rol) if rol != 'd' else self.escena.animacion_bateria()) or (None, 0, '')
        finally: self.escena.sk_char = None
        if m is not None and rol == ed.ROL_V: self._cara(m, ed.linea.play)
        elif m is not None and letra in (ed.plan.get('coros') or {}): self._cara(m, ed.linea.play, ed.plan['coros'][letra].get('face', []))          # coros
        G = m.matrices(fr) if m is not None else ch['bind']; base = m.base if m is not None else np.zeros(2)
        marca = self.escena.marca(letra)
        if marca not in D['actores']: marca = letra
        giro = CR.giro_de(marca)
        # CR.a_mundo hecho matriz
        A = np.eye(4); A[:3, :3] = [[0, -1, 0], [0, 0, 1], [-1, 0, 0]]
        if giro is not None: A[:3, :3] = giro @ A[:3, :3]
        donde = np.array(D['actores'][marca], dtype=float); ev = self.escena.en_escena(letra)
        if ev and ev[2] in EVD.CARAS:                                    # parado en su cara del cubo
            p_, g_ = EVD.CARAS[ev[2]]; E = self._base_escena(); A[:3, :3] = E[:3, :3] @ CR.mat_q(g_) @ np.array([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], float)
            donde = E[:3, 3] + E[:3, :3] @ (np.array(p_, float) - np.array(EVD.CERO, float))
        A[:3, 3] = donde - A[:3, :3] @ np.array([base[0], base[1], 0.0])
        import utileria
        piezas = []; M = np.zeros((256, 4, 4))
        if m is not None:
            try: M[128:] = A @ utileria.paleta(G, letra == 'd'); piezas = utileria.piezas_de(clave, letra)
            except Exception as ex: self.error_utileria = repr(ex)
        libres = bool(esc and EVD.manos_libres(esc[0], letra)) or bool((self.escena.__dict__.get('_momento_de', {}).get(letra) or {}).get('manos_libres'))
        if libres: piezas = []
        M[:128] = A @ (G @ ch['mq'].Binv)
        g = self._malla(letra, clave, ch, piezas); cajas = None
        try: self._tela(letra, clave, ch, g, M[:128], A[:3, :3])
        except Exception as ex: self.error_tela = repr(ex)
        if not g['con_modelo'] and m is not None and getattr(m, 'guitarra', False) and len(G) > 113 and not libres:
            try:
                ins = instrumento(G, letra == 'b')
                cajas = np.concatenate([ins[:, :3] @ A[:3, :3].T + A[:3, 3], ins[:, 3:6] @ A[:3, :3].T, ins[:, 6:9], np.zeros((len(ins), 2))], 1).astype(np.float32)
            except Exception: pass
        return dict(g=g, paleta=M[:, :3, :].astype(np.float32).ravel(), clave=clave, ch=ch, piso=float(D['actores'][letra][1]) + 0.012, cajas=cajas)

    def uv_personaje(self, uv):
        """UV de los modelos de personaje: u va de 0 a 32767 (15 bits) y v esta invertido."""
        modo = os.environ.get('VISTA3D_UV', 'D'); u = uv[:, 0]; v = uv[:, 1]
        if modo == 'A': return np.stack([u * 2, 1 - v], 1)
        if modo == 'B': return np.stack([u * 2, v], 1)
        if modo == 'C': return np.stack([u, 1 - v], 1)
        return uv

    def _textura_personaje(self, clave, tk, ch):
        k = (clave, tk)
        if k not in self.tex_pers:
            a = np.ascontiguousarray(ch['tex'][tk]); img = QtGui.QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888).copy()
            t = QtOpenGL.QOpenGLTexture(img, QtOpenGL.QOpenGLTexture.GenerateMipMaps); t.setWrapMode(QtOpenGL.QOpenGLTexture.Repeat)
            t.setMinMagFilters(QtOpenGL.QOpenGLTexture.LinearMipMapLinear, QtOpenGL.QOpenGLTexture.Linear); t.setMaximumAnisotropy(8.0); self.tex_pers[k] = t
        return self.tex_pers[k]

    def _camara(self, aspecto_ventana):
        """(matriz de vista, fov horizontal, rectangulo 16:9 si es la camara del juego)."""
        if self.modo == 'juego':
            ed = self.escena.ed
            enfoque = self._camara_enfoque(aspecto_ventana)
            te = getattr(ed, 'toma_escena', None); te = te(int(getattr(ed.linea, 'play', 0))) if te else None
            if te is None and ed.plan.get('tomas_escena'):          # como el juego: mientras dura un efecto con camara propia, filma esa camara
                import tomas_escena as TE_; te = TE_.en(ed.plan['tomas_escena'], int(getattr(ed.linea, 'play', 0)))
            if te is not None: self.info = 'Cámara de la escena (Song 2) · editándola'; return vista_de(te[0], te[1]), te[2], True
            if enfoque is not None: return enfoque
            nota = self.escena.nota_activa()
            pr = self.escena.camara_propia() if nota is None else None
            pl = getattr(ed, 'prev_lib', None)
            if pl and pr is None:
                self.info = 'NO SIRVE: el juego no puede usar esta cámara (sin animación compatible o fuera del escenario)'; self.no_sirve = True
                return vista_de(np.array([0.0, -50.0, 0.0]), np.eye(3)), 60.0, True
            if pr is not None:
                C, R, fov = pr[0]; self.info = ('Vista previa: cámara con animación' if pl else 'Cámara con animación') + (' · ' + pl[0][2] if pl else ''); return vista_de(C, R), fov, True
            r = self.escena.resolver_camara(nota) if nota is not None else None
            if r is not None and r[0] is not None:
                C, R, fov = r[0]; self.info = 'Cámara %s%s' % (self.escena.ed.nombre_cam(nota), r[1]); return vista_de(C, R), fov, True
            if r is not None and r[0] is None:
                self.info = 'Cámara %s%s' % (self.escena.ed.nombre_cam(nota), r[1]); self.no_sirve = True
                return vista_de(np.array([0.0, -50.0, 0.0]), np.eye(3)), 60.0, True          # como en el juego: no hay toma (pantalla vacia)
            self.info = 'Sin cámara del juego activa: vista libre'
        else: self.info = 'Vista libre · arrastrá para orbitar, rueda para acercar, botón derecho para desplazar'
        cx = self.obj + self.dist * np.array([math.cos(self.el) * math.sin(self.az), math.sin(self.el), math.cos(self.el) * math.cos(self.az)])
        f = self.obj - cx; f /= np.linalg.norm(f); r = np.cross(f, [0, 1, 0]); r /= (np.linalg.norm(r) + 1e-9); u = np.cross(r, f)
        V = np.eye(4); V[0, :3] = r; V[1, :3] = u; V[2, :3] = -f; V[:3, 3] = -V[:3, :3] @ cx
        return V, 2 * math.degrees(math.atan(math.tan(math.radians(30.0)) * aspecto_ventana)), False

    def _camara_enfoque(self, aspecto):
        """Al elegir una animacion (o un momento sin camara) en la biblioteca: camara de frente que sigue a quien se mueve."""
        e = self.escena; ed = e.ed
        pv = getattr(ed, 'prev', None); pm = getattr(ed, 'prev_mom', None)
        A = CR.datos().get('actores', {})
        if pv:
            letra = {ed.ROL_G: 'g', ed.ROL_B: 'b', ed.ROL_V: 'v'}.get(pv[0])
            if letra not in A: return None
            P = np.array(A[letra], dtype=float); g = CR.giro_de(letra)
            try:
                m, fr, _ = e.animacion(pv[0])
                if m is not None: P = CR.a_mundo(np.atleast_2d(m.pose(fr)[2][4]), m.base, P, g)[0]; P[1] = A[letra][1]
            except Exception: pass
            frente = g[:, 2] if g is not None else np.array([0.0, 0.0, 1.0])
            C = P + frente * 3.4 + np.array([0, 1.4, 0]); mira = P + np.array([0, 0.95, 0]); fov = 62.0
            self.info = 'Vista previa de la animación, de frente (no es una cámara del juego)'
        elif pm and not e.cam_momento_activa():
            P = np.mean([A[k] for k in 'gbv' if k in A], axis=0)
            C = P + np.array([0, 2.0, 7.0]); mira = P + np.array([0, 1.0, 0]); fov = 70.0
            self.info = 'Vista previa del momento (no cambia la cámara)'
        else:
            return None
        f = mira - C; f /= np.linalg.norm(f); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); u = np.cross(r, f)
        R = np.eye(3); R[:, 2] = f; R[:, 1] = u; R[:, 0] = np.cross(u, f)
        return vista_de(C, R), fov, True

    def _luces_activas(self):
        ed = self.escena.ed; pl = getattr(ed, 'prev_luz', None)
        if pl is None: return ed.plan.get('luces', []), ed.linea.play
        return [(0, pl)], 1

    def paintGL(self):
        self.escena.en_cuadro = {}
        try: self._pintar()
        finally: self.escena.en_cuadro = None
        try: self._pintar_efectos()
        except Exception as ex: self.error_efectos = repr(ex)

    # ---- letras y dibujos de los efectos de escena: un recuadro donde van a quedar, que se arrastra para acomodarlo
    def _a_pantalla(self, P):
        MVP, vx, vy, vw, vh, H, dpr = self._proy; c = MVP @ np.array([P[0], P[1], P[2], 1.0])
        if c[3] <= 0.05: return None
        n = c[:3] / c[3]; return QtCore.QPointF((vx + (n[0] + 1) / 2 * vw) / dpr, (H - (vy + (n[1] + 1) / 2 * vh)) / dpr)

    def efectos_visibles(self):
        '''[(bloque, poligono en pantalla)] de las letras y dibujos que se ven en el cabezal (y el elegido en el panel aunque no se vea).'''
        import efectos_escena as EE
        ed = self.escena.ed; t = int(getattr(ed.linea, 'play', 0)); pv = getattr(ed, 'pvideo', None); elegido = pv.ef_actual() if pv else None; out = []
        if getattr(self, '_proy', None) is None: return out
        for b in ed.plan.get('efectos') or []:
            if not (b[0] <= t < b[0] + b[1] or b is elegido): continue
            lg = EE.lugar(b)
            if lg is None: continue
            (x, y, z), w, h = lg; pts = [self._a_pantalla((x + sx * w, y + sy * h, z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if any(q is None for q in pts): continue
            out.append((b, QtGui.QPolygonF(pts)))
        return out

    def _pintar_efectos(self):
        vis = self.efectos_visibles()
        if not vis: return
        import efectos_escena as EE
        pv = getattr(self.escena.ed, 'pvideo', None); elegido = pv.ef_actual() if pv else None
        gl = self.gl; gl.glDisable(0x0B71); gl.glDisable(0x0B44); gl.glDisable(0x0C11); gl.glDepthMask(True)          # QPainter necesita el estado limpio (sin profundidad ni descarte de caras)
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        for b, pol in vis:
            sel = b is elegido or b is getattr(self, '_arrastre_ef', (None,))[0]; col = QtGui.QColor('#f7b538')
            f = QtGui.QColor(col); f.setAlpha(90 if sel else 45); p.setBrush(f); p.setPen(QtGui.QPen(col, 3 if sel else 2, QtCore.Qt.SolidLine if sel else QtCore.Qt.DashLine)); p.drawPolygon(pol)
            r = pol.boundingRect(); txt = EE.texto_de(b).rsplit('  ·  ', 1)[0]
            p.setPen(QtGui.QColor('#ffffff')); p.drawText(r, QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, txt + ('\n(arrastrá para ubicarlo · Shift: más cerca/lejos)' if sel else ''))
        p.end()

    def _efecto_en(self, pos):
        for b, pol in reversed(self.efectos_visibles()):
            if pol.containsPoint(pos, QtCore.Qt.OddEvenFill): return b
        return None

    def _arrastrar_efecto(self, pos):
        b, p0, pos0 = self._arrastre_ef; import efectos_escena as EE
        MVP, vx, vy, vw, vh, H, dpr = self._proy; d = pos - pos0
        P = np.array(EE.ANCLA[b[2]][0], float) + np.array(p0)          # donde estaba al empezar a arrastrar
        a, ax, ay = self._a_pantalla(P), self._a_pantalla(P + (1, 0, 0)), self._a_pantalla(P + (0, 1, 0))
        if a is None or ax is None or ay is None: return
        def por_px(q):
            v = np.array([q.x() - a.x(), q.y() - a.y()]); return v / max(1e-6, (v @ v))          # metros por pixel en ese eje
        if self._arrastre_shift: nuevo = np.array(p0) + (0, 0, d.y() * 0.03)
        else: nuevo = np.array(p0) + (np.array([d.x(), d.y()]) @ por_px(ax), 0, 0) + (0, np.array([d.x(), d.y()]) @ por_px(ay), 0)
        b[3]['pos'] = [round(float(v), 2) for v in nuevo]; self.escena.ed.sucio = True
        pv = getattr(self.escena.ed, 'pvideo', None)
        if pv: pv.mostrar_lugar(b)

    def _pintar(self):
        if not self.ok:
            return
        try:
            paso('paintGL'); t0 = time.time(); gl = self.gl; dpr = self.devicePixelRatioF(); W = max(2, int(self.width() * dpr)); H = max(2, int(self.height() * dpr))
            if self.zona_pend is not None: self._cargar_zona(); self._atributos(self.geo['vao'], self.geo['vbo'], 108)
            self._juego_personajes()
            cull = os.environ.get('VISTA3D_CULL', self.cull)
            if cull in ('cw', 'ccw'): gl.glEnable(0x0B44); gl.glCullFace(0x0405); gl.glFrontFace(0x0900 if cull == 'cw' else 0x0901)
            else: gl.glDisable(0x0B44)
            V, fov, juego = self._camara(W / float(H)); vx, vy, vw, vh = 0, 0, W, H
            if juego:
                vw = min(W, int(H * 16 / 9.0)); vh = int(vw * 9 / 16.0); vx = (W - vw) // 2; vy = (H - vh) // 2
            paso('camara %s' % juego); MVP = perspectiva(fov, vw / float(vh)) @ V
            self._proy = (MVP, vx, vy, vw, vh, H, dpr)
            ed = self.escena.ed; esc_v = self.escena.escena_video()          # escena de video: en lugar de la sala
            mot = getattr(self, 'motor', None); usa_motor = bool(mot is not None and mot.ok) and os.environ.get('STUDIO_MOTOR', '1') == '1'
            # luces de la sala en este instante (fotos del .snp elegidas por las notas de luces de la cancion)
            A_ = CR.datos().get('actores', {}); cen = np.mean([A_[k] for k in 'gbv' if k in A_], axis=0) if A_ else np.zeros(3)
            cuadro = {'luces': [], 'principal': -1, 'apagon': False}
            if self.luces_on and getattr(self, 'show_luz', None) is not None and not esc_v:
                try: cuadro = self.show_luz.luces(*self._luces_activas(), actores={k: A_[k] for k in 'gbvd' if k in A_})
                except Exception as ex: self.error_luces = repr(ex)
            self.cuadro_luz = cuadro
            mus = [] if not getattr(ed, 'ver_modelo', True) else [(rol, letra, self._musico(rol, letra)) for rol, letra in ((ed.ROL_G, 'g'), (ed.ROL_B, 'b'), (ed.ROL_V, 'v'), ('d', 'd'))]
            mus = [x for x in mus if x[2] is not None]
            # 1) sombra: profundidad desde el foco principal (escenario + musicos)
            SVP = None
            if usa_motor and cuadro['principal'] >= 0 and not esc_v:
                SVP = ML.matriz_sombra(cuadro['luces'][cuadro['principal']], cen + np.array([0, 1.0, 0]))
                ps = mot.p_sombra; mot.sombra.bind(); gl.glViewport(0, 0, ML.SOMBRA_TAM, ML.SOMBRA_TAM); gl.glClearColor(1, 1, 1, 1); gl.glClear(GL_COLOR | GL_DEPTH)
                gl.glDisable(GL_BLEND); gl.glDisable(0x0B44); ps.bind(); ls_ = mot.loc.setdefault('s', (ps.uniformLocation('mvp'), ps.uniformLocation('piel'), ps.uniformLocation('huesos[0]')))
                ps.setUniformValue(ls_[0], QtGui.QMatrix4x4(*SVP.ravel().tolist())); ps.setUniformValue1i(ls_[1], 0)
                if self.geo['n']: self.geo['vao'].bind(); gl.glDrawArrays(GL_TRIANGLES, 0, self.geo['n']); self.geo['vao'].release()
                ps.setUniformValue1i(ls_[1], 1)
                for rol, letra, d in mus:
                    d['g']['vao'].bind(); gl.glUniform4fv(ls_[2], 768, d['paleta']); gl.glDrawArrays(GL_TRIANGLES, 0, d['g']['n']); d['g']['vao'].release()
                ps.setUniformValue1i(ls_[1], 0); ps.release(); mot.sombra.release(); gl.glEnable(GL_BLEND)
            # 2) escena en HDR (fbo del motor) o directo a la pantalla si el motor no se pudo crear
            if usa_motor:
                mot.preparar(W, H); mot.hdr.bind(); gl.glDrawBuffers(2, [0x8CE0, 0x8CE1]); gl.glDisablei(0x0BE2, 1)          # color + normal/profundidad (sin mezcla)
                Pm = perspectiva(fov, vw / float(vh)); mot.cam_ao = ((vx / float(W), vy / float(H), vw / float(W), vh / float(H)), (float(Pm[0, 0]), float(Pm[1, 1])))
            if cull in ('cw', 'ccw'): gl.glEnable(0x0B44)
            gl.glViewport(0, 0, W, H); gl.glClearColor(0.0, 0.0, 0.0, 0.0); gl.glClear(GL_COLOR | GL_DEPTH)
            gl.glViewport(vx, vy, vw, vh)
            pr = self.prog; pr.bind(); lm = self._loc('mvp'); M_mvp = QtGui.QMatrix4x4(*[float(x) for x in MVP.ravel()]); pr.setUniformValue(lm, M_mvp)
            pr.setUniformValue(self._loc('vistaV'), QtGui.QMatrix4x4(*[float(x) for x in np.asarray(V, float).ravel()]))
            Cam = -V[:3, :3].T @ V[:3, 3]; pr.setUniformValue(self._loc('camPos'), QtGui.QVector3D(*[float(x) for x in Cam]))
            pr.setUniformValue(self._loc('nieblaColor'), QtGui.QVector3D(0.05, 0.05, 0.09)); pr.setUniformValue(self._loc('nieblaRango'), QtGui.QVector2D(18.0, 170.0))
            pr.setUniformValue(self._loc('nieblaMax'), NIEBLA if self.luces_on else 0.0)
            L = cuadro['luces']

            def poner_luces(L_):
                n_ = min(len(L_), ML.MAX_LUCES); L_ = L_[:n_]
                if n_:
                    for k_, (u_, f_) in enumerate((('Lpos[0]', gl.glUniform4fv), ('Ldir[0]', gl.glUniform4fv), ('Lcol[0]', gl.glUniform3fv), ('Lpar[0]', gl.glUniform4fv))): f_(self._loc(u_), n_, np.array([x[k_] for x in L_], np.float32).ravel())
                pr.setUniformValue1i(self._loc('nL'), n_)
                if cuadro['principal'] >= 0: pr.setUniformValue1i(self._loc('sombraLuz'), next((i_ for i_, x in enumerate(L_) if x is L[cuadro['principal']]), -1) if SVP is not None else -1)
            poner_luces(L); amb_c = np.zeros(3)
            if not self.luces_on: amb_c = np.full(3, 0.55)
            pr.setUniformValue(self._loc('ambiente'), QtGui.QVector3D(*[float(x) for x in amb_c]))
            pr.setUniformValue(self._loc('horneada'), (0.0 if cuadro['apagon'] else HORNEADA) if self.luces_on else 0.0); pr.setUniformValue(self._loc('dinamica'), DINAMICA)
            pr.setUniformValue1i(self._loc('sombraLuz'), cuadro['principal'] if SVP is not None else -1)
            if SVP is not None:
                pr.setUniformValue(self._loc('sombraVP'), QtGui.QMatrix4x4(*SVP.ravel().tolist())); pr.setUniformValue(self._loc('sombraTam'), float(ML.SOMBRA_TAM))
                gl.glActiveTexture(GL_TEXTURE0 + 4); gl.glBindTexture(0x0DE1, mot.sombra.texture()); gl.glActiveTexture(GL_TEXTURE0)
            for nombre_, u_ in (('tex', 0), ('nrmMapa', 2), ('espMapa', 3), ('sombraMapa', 4)): pr.setUniformValue1i(self._loc(nombre_), u_)
            pr.setUniformValue1i(self._loc('sombra'), 0); pr.setUniformValue1i(self._loc('usaNrm'), 0); pr.setUniformValue1i(self._loc('usaEsp'), 0)
            if esc_v: pr.setUniformValue1i(self._loc('clase'), 2); self._dibujar_escena(esc_v[0], MVP); pr.bind()
            extra = getattr(self, 'mat_extra', {})

            def maps(kd):
                kn, ke = extra.get(kd, (0, 0)) if self.texturas else (0, 0)
                for k_, u_, nombre_ in ((kn, 2, 'usaNrm'), (ke, 3, 'usaEsp')):
                    ok_ = bool(k_ and k_ in self.tex_gl); pr.setUniformValue1i(self._loc(nombre_), int(ok_))
                    if ok_: gl.glActiveTexture(GL_TEXTURE0 + u_); self.tex_gl[k_].bind(u_)
                gl.glActiveTexture(GL_TEXTURE0)
            if self.geo['n'] and not esc_v:
                self.geo['vao'].bind(); pr.setUniformValue1i(self._loc('clase'), 0)
                lt = self._loc('usaTex'); pr.setUniformValue1i(self._loc('tinte'), 2 if LUZ_HORNEADA else 0)
                n_pub = len(self.lotes)
                # shaders del juego: texturas en las unidades 5-12, constantes de luz neutras (la luz la pone el Studio), camara en c240-c243
                luj = self._loc('usaJuego'); lid = self._loc('matId'); lmt = self._loc('Mt[0]')
                for k_ in range(8): pr.setUniformValue1i(self._loc('T%d' % k_), 5 + k_)
                Gk = np.zeros((18, 4), np.float32); Gk[SJ.GLOBALES.index(200), :3] = amb_c if self.luces_on else getattr(self, 'luz_juego', SJ.LUZ_NEUTRA)      # el mapa de luz neutro del juego es gris 0.5: la luz de la sala vale ~2
                Gk[SJ.GLOBALES.index(117), :2] = self.mapa_luz          # segunda pasada de la luz horneada (materiales DualLightmap)
                try: Gk[13:17] = np.linalg.inv(V).T
                except Exception: pass
                gl.glUniform4fv(self._loc('Gk[0]'), 18, Gk.ravel());
                # opacos (escriben profundidad), despues transparentes (mezcla, sin escribir profundidad)
                de_grupo = {}; lg_puesto = None
                for pasada in (0, 1):
                    gl.glDepthMask(pasada == 0)
                    for primero, cuenta, kd, km, lg in self.lotes:
                        if lg != lg_puesto and self.luces_on and 'de_grupo' in cuadro:          # cada malla con las luces de su grupo, como el juego
                            lg_puesto = lg
                            if lg not in de_grupo: de_grupo[lg] = cuadro['de_grupo'](('crowd',) if lg == -2 else self.grupos_luz[lg] if lg >= 0 else ())
                            Lg, amb_c = de_grupo[lg]; poner_luces(Lg); Gk[SJ.GLOBALES.index(200), :3] = amb_c; gl.glUniform4fv(self._loc('Gk[0]'), 18, Gk.ravel())
                            pr.setUniformValue(self._loc('ambiente'), QtGui.QVector3D(*[float(x) for x in amb_c]))
                        con_tex = bool(kd and kd in self.tex_gl) or bool(km)
                        if pasada == 1 and not con_tex: continue
                        if km:
                            mid, ks, pa = self.mat_juego[km]; gl.glUniform1i(luj, 1); gl.glUniform1i(lid, mid)
                            if len(pa): gl.glUniform4fv(lmt, min(len(pa), 16), np.ascontiguousarray(pa[:16], np.float32).ravel())
                            for k_, kt in enumerate(ks):
                                if kt and kt in self.tex_gl: gl.glActiveTexture(GL_TEXTURE0 + 5 + k_); self.tex_gl[kt].bind(5 + k_)
                            gl.glActiveTexture(GL_TEXTURE0)
                        else: gl.glUniform1i(luj, 0)
                        pr.setUniformValue1i(lt, int(bool(kd and kd in self.tex_gl) and not km)); maps(kd)
                        pr.setUniformValue1i(self._loc('clase'), 0 if (kd or primero < getattr(self, 'n_escenario', 1 << 40)) else 3)
                        gl.glActiveTexture(GL_TEXTURE0)
                        if kd and kd in self.tex_gl: self.tex_gl[kd].bind(0)
                        else: gl.glBindTexture(0x0DE1, 0)
                        gl.glDrawArrays(GL_TRIANGLES, primero, cuenta)
                gl.glDepthMask(True); gl.glUniform1i(luj, 0)
                for k_ in range(8): gl.glActiveTexture(GL_TEXTURE0 + 5 + k_); gl.glBindTexture(0x0DE1, 0)
                gl.glActiveTexture(GL_TEXTURE0 + 0); gl.glBindTexture(0x0DE1, 0)
                self.geo['vao'].release(); pr.setUniformValue1i(lt, 0); pr.setUniformValue1i(self._loc('usaNrm'), 0); pr.setUniformValue1i(self._loc('usaEsp'), 0)
            pr.setUniformValue1i(self._loc('tinte'), 0)
            paso('escenario dibujado')
            lt = self._loc('usaTex')
            # musicos: las mismas luces de la sala (con su sombra), sombreado de personaje
            if self.escena.ed.plan.get('modelos_3d'):
                import taller_modelos
                taller_modelos.draw(self, MVP)
            pr.setUniformValue(self._loc('nieblaMax'), 0.0); pr.setUniformValue1i(self._loc('tinte'), 1); pr.setUniformValue1i(self._loc('clase'), 1 if self.luces_on else 2)
            pr.setUniformValue(self._loc('luzColor'), QtGui.QVector3D(1.0, 0.97, 0.94)); pr.setUniformValue(self._loc('luzAmbiente'), 1.0)
            pr.setUniformValue1i(self._loc('sombraLuz'), -1)                    # la sombra es de la luz de la sala, no de las de la banda
            import utileria
            piel, huesos = self._loc('piel'), self._loc('huesos[0]')
            for rol, letra, d in mus:
                g, ch, clave = d['g'], d['ch'], d['clave']
                pr.bind(); g['vao'].bind(); pr.setUniformValue1i(piel, 1)
                if self.luces_on:                                  # cada musico con las luces de su grupo
                    poner_luces([x for x in cuadro.get('banda', {}).get(letra, []) if not ML.es_dir(x)]); pr.setUniformValue(self._loc('ambiente'), QtGui.QVector3D(*[float(x) for x in cuadro.get('amb_banda', {}).get(letra, np.zeros(3))]))
                info_j = getattr(self, 'info_juego', {}) if (self.texturas and os.environ.get('STUDIO_PIEL_JUEGO', '1') == '1') else {}
                if info_j:                                         # piel del juego: la direccion de la luz solo arma la rampa; el color de la luz lo pone el Studio
                    try:                                           # luces de la sala para este musico, como las arma el juego (shaders_juego.luces_personaje)
                        Vi = np.linalg.inv(V); tr_ = d['paleta'].reshape(-1, 3, 4)[:, :, 3]; tr_ = tr_[np.abs(tr_).sum(1) > 1e-6]
                        pos_ = np.median(tr_, axis=0) if len(tr_) else Cam
                        amb_p = np.asarray(cuadro.get('amb_banda', {}).get(letra, np.zeros(3)), np.float32) if self.luces_on else np.full(3, 0.55, np.float32)
                        Gp = SJ.luces_personaje([x for x in cuadro.get('banda', {}).get(letra, []) if ML.es_dir(x)] if self.luces_on else [], pos_, amb_p, Vi.T)
                    except Exception:
                        Gp = np.zeros((18, 4), np.float32); Gp[9] = 1.0
                    gl.glUniform4fv(self._loc('Gk[0]'), 18, Gp.ravel())
                    for k_ in range(8): pr.setUniformValue1i(self._loc('T%d' % k_), 5 + k_)
                gl.glUniform4fv(huesos, 768, d['paleta'])
                gl.glActiveTexture(GL_TEXTURE0 + 0)
                for primero, cuenta, tk in g['lotes']:
                    pr.setUniformValue1i(lt, int(tk != 0)); pr.setUniformValue1i(self._loc('usaNrm'), 0); pr.setUniformValue1i(self._loc('usaEsp'), 0)
                    if isinstance(tk, tuple):
                        self._textura_personaje(('pieza', tk[0]), tk[1], utileria.pieza(tk[0])).bind(0)
                    elif tk and tk in (ch.get('juego') or {}) and ch['juego'][tk][0] in info_j:
                        tpl_, ks_, pa_ = ch['juego'][tk]; gl.glUniform1i(self._loc('usaJuego'), 1); gl.glUniform1i(self._loc('matId'), info_j[tpl_]['id']); pr.setUniformValue1i(lt, 0)
                        if len(pa_): gl.glUniform4fv(self._loc('Mt[0]'), min(len(pa_), 16), np.ascontiguousarray(pa_[:16], np.float32).ravel())
                        for k_, kt in enumerate(ks_):
                            if kt and kt in ch['tex']: gl.glActiveTexture(GL_TEXTURE0 + 5 + k_); self._textura_personaje(clave, kt, ch).bind(5 + k_)
                        gl.glActiveTexture(GL_TEXTURE0); self._textura_personaje(clave, tk, ch).bind(0)
                    elif tk and tk in ch['tex']:
                        self._textura_personaje(clave, tk, ch).bind(0)
                        kn, ke = (ch.get('mat_extra') or {}).get(tk, (0, 0))
                        for k_, u_, nombre_ in ((kn, 2, 'usaNrm'), (ke, 3, 'usaEsp')):
                            if k_ and k_ in ch['tex'] and self.texturas:
                                gl.glActiveTexture(GL_TEXTURE0 + u_); self._textura_personaje(clave, k_, ch).bind(u_); pr.setUniformValue1i(self._loc(nombre_), 1)
                        gl.glActiveTexture(GL_TEXTURE0)
                    else:
                        gl.glBindTexture(0x0DE1, 0)
                    gl.glDrawArrays(GL_TRIANGLES, primero, cuenta); gl.glUniform1i(self._loc('usaJuego'), 0)
                g['vao'].release(); pr.setUniformValue1i(piel, 0)
                gl.glBindTexture(0x0DE1, 0); pr.setUniformValue1i(lt, 0)
                c = d['cajas']
                if c is not None and len(c):
                    self.mus['vbo'].bind(); self.mus['vbo'].allocate(c.tobytes(), c.nbytes); self.mus['vbo'].release()
                    if not self.mus.get('listo'): self._atributos(self.mus['vao'], self.mus['vbo']); self.mus['listo'] = True; pr.bind()
                    pr.setUniformValue1i(self._loc('tinte'), 1); self.mus['vao'].bind(); gl.glDrawArrays(GL_TRIANGLES, 0, len(c)); self.mus['vao'].release()
            pr.setUniformValue1i(self._loc('usaNrm'), 0); pr.setUniformValue1i(self._loc('usaEsp'), 0); pr.setUniformValue1i(self._loc('tinte'), 0); pr.setUniformValue1i(self._loc('clase'), 0)
            pr.release()
            # haces visibles de los focos encendidos (aditivos: el bloom los hace brillar)
            if usa_motor: gl.glDrawBuffer(0x8CE0)          # los haces solo suman color
            if self.luces_on and L and not esc_v:
                if HAZ > 0: self._dibujar_haces(L, MVP)          # conos visibles: apagados (los focos iluminan la sala de verdad)
            if usa_motor:
                mot.hdr.release(); mot.terminar((0, 0, W, H))
                if cull in ('cw', 'ccw'): gl.glEnable(0x0B44)
            self.ult_ms = (time.time() - t0) * 1000.0
        except Exception as ex:
            import traceback; self.error = repr(ex); self.error_pila = traceback.format_exc()
        self.anotar()

    def _dibujar_haces(self, L, MVP):
        """Cono translucido por cada foco estrecho encendido, con su color (como los volumenes de luz del juego)."""
        seg = 14; verts = []; cols = []
        for p, d, c, par in L:
            if p[3] > 0.5 or par[2] < 0.95 or float(np.max(c)) < 0.05: continue          # ni omnis ni rellenos anchos
            P0 = p[:3]; D = d[:3] / (np.linalg.norm(d[:3]) + 1e-9); Lg = float(min(max(par[1], 6.0), 30.0)); rad = Lg * math.tan(math.acos(max(-0.99, min(0.999, par[2]))))
            a_ = np.cross(D, [0, 1, 0]); a_ = a_ / np.linalg.norm(a_) if np.linalg.norm(a_) > 1e-3 else np.array([1.0, 0, 0]); b_ = np.cross(D, a_)
            anillo = [P0 + D * Lg + rad * (math.cos(2 * math.pi * k / seg) * a_ + math.sin(2 * math.pi * k / seg) * b_) for k in range(seg + 1)]
            for k in range(seg): verts += [(*P0, 0.0), (*anillo[k], 1.0), (*anillo[k + 1], 1.0)]
            cols.append((len(verts) - seg * 3, seg * 3, c))
        if not verts: return
        datos = np.array(verts, dtype=np.float32); gl = self.gl
        self.haz['vbo'].bind(); self.haz['vbo'].allocate(datos.tobytes(), datos.nbytes); self.haz['vbo'].release()
        self.prog_luz.bind(); self.prog_luz.setUniformValue(self.prog_luz.uniformLocation('mvp'), QtGui.QMatrix4x4(*[float(x) for x in MVP.ravel()]))
        if not self.haz['listo']:
            self.haz['vao'].bind(); self.haz['vbo'].bind(); self.prog_luz.enableAttributeArray(0); self.prog_luz.setAttributeBuffer(0, GL_FLOAT, 0, 3, 16)
            self.prog_luz.enableAttributeArray(1); self.prog_luz.setAttributeBuffer(1, GL_FLOAT, 12, 1, 16); self.haz['vao'].release(); self.haz['vbo'].release(); self.haz['listo'] = True
        gl.glEnable(GL_BLEND); gl.glBlendFunc(GL_SRC_ALPHA, 1); gl.glDepthMask(False); gl.glDisable(0x0B44)
        lc = self.prog_luz.uniformLocation('colorLuz'); self.haz['vao'].bind()
        for ini, n, c in cols:
            self.prog_luz.setUniformValue(lc, QtGui.QVector4D(float(c[0]), float(c[1]), float(c[2]), HAZ)); gl.glDrawArrays(GL_TRIANGLES, ini, n)
        self.haz['vao'].release(); gl.glDepthMask(True); gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA); self.prog_luz.release()

    # ---- raton: orbitar, desplazar, acercar
    def mousePressEvent(self, e):
        self._arrastre_ef = None
        if e.button() == QtCore.Qt.LeftButton:
            try: b = self._efecto_en(e.position())
            except Exception: b = None
            if b is not None:
                ed = self.escena.ed; ed.push(); pv = getattr(ed, 'pvideo', None)
                if pv: pv.seleccionar(b)
                self._arrastre_ef = (b, list((list(b[3].get('pos') or (0, 0, 0)) + [0, 0, 0])[:3]), e.position()); self._arrastre_shift = bool(e.modifiers() & QtCore.Qt.ShiftModifier)
                self._pos = None; self.update(); return
        self._pos = e.position(); self._boton = e.button()
    def mouseReleaseEvent(self, e):
        self._pos = None
        if getattr(self, '_arrastre_ef', None): self._arrastre_ef = None; self.update()
    def mouseMoveEvent(self, e):
        if getattr(self, '_arrastre_ef', None):
            self._arrastrar_efecto(e.position()); self.update(); return
        if self._pos is None: return
        d = e.position() - self._pos; self._pos = e.position()
        if self.modo == 'juego': self.cambiar_modo('libre')
        if self._boton == QtCore.Qt.LeftButton: self.az -= d.x() * 0.008; self.el = max(-1.4, min(1.45, self.el + d.y() * 0.008))
        else:
            r = np.array([math.cos(self.az), 0, -math.sin(self.az)]); self.obj = self.obj - r * d.x() * self.dist * 0.0016 + np.array([0, 1, 0]) * d.y() * self.dist * 0.0016
        self.update()
    def wheelEvent(self, e):
        if self.modo == 'juego': self.cambiar_modo('libre')
        self.dist = max(0.5, min(150.0, self.dist * (0.88 if e.angleDelta().y() > 0 else 1 / 0.88))); self.update()
    def mouseDoubleClickEvent(self, e): self.az, self.el, self.dist = 0.0, 0.22, 13.0; self.update()

    def cambiar_modo(self, m):
        self.modo = m
        if hasattr(self, 'al_cambiar_modo'): self.al_cambiar_modo(m)
        self.update()
