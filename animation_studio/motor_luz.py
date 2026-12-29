"""Motor de iluminacion de la vista 3D, hecho como el de Warriors of Rock:

- Luces: las "fotos" (snapshots) del .snp de la sala (luces_sala.py). Las notas de luces de la cancion eligen el ambiente (71-84), la nota 58 pasa a la
  siguiente foto del ambiente, 40-53 dan el tiempo de mezcla entre fotos, 62-69 fuerzan un color (las fotos de color de la sala), 61 lo quita,
  60 prende/apaga el estrobo, 90-97 los focos de cada musico y 98-105 su color.
- Sombreado por pixel: color (ranura 1), normales ATI2 (ranura 0) y especular (ranura 2) en el orden de WoR; focos con cono y caida como los guarda el juego.
- Sombras: mapa de profundidad desde el foco principal sobre la banda.
- Niebla por distancia, bloom (brillo que se derrama) y mapeo de tonos al final.
"""
import math, os

import numpy as np

MAX_LUCES = 48
SOMBRA_TAM = int(os.environ.get('STUDIO_SOMBRA', '2048'))
BLOOM = float(os.environ.get('STUDIO_BLOOM', '0.55'))
EXPOSICION = float(os.environ.get('STUDIO_EXPOSICION', '1.0'))
AO = float(os.environ.get('STUDIO_AO', '0.0'))          # oclusion ambiental en pantalla (0 = apagada)
GI = float(os.environ.get('STUDIO_GI', '0.0'))           # iluminacion global en pantalla: rebote del color de lo que rodea a cada punto (0 = apagada)
RADIO_AO = float(os.environ.get('STUDIO_RADIO_AO', '0.9'))
FUERZA_LUZ = float(os.environ.get('STUDIO_FUERZA_LUZ', '1.0'))          # color * intensidad, como las manda el juego

AMBIENTES = {84: 'intro', 83: 'blackout', 82: 'flare', 81: 'strobe', 80: 'wash', 79: 'prelude', 78: 'exposition', 77: 'risingaction', 76: 'tension', 75: 'climax',
             74: 'fallingaction', 73: 'resolution', 72: 'pyro', 71: 'silhouette'}
PARECIDOS = {'risingaction': ('tension', 'exposition'), 'fallingaction': ('resolution', 'prelude'), 'silhouette': ('silhouettes', 'blackout'), 'wash': ('exposition',), 'flare': ('strobe', 'climax'),
             'pyro': ('climax',), 'intro': ('prelude', 'menu')}
COLOR_NOTA = {62: 'blanco', 63: 'magenta', 64: 'violeta', 65: 'azul', 66: 'verde', 67: 'amarillo', 68: 'naranja', 69: 'rojo'}
MEZCLA = {40: 0, 41: 0.05, 42: 0.1, 43: 0.15, 44: 0.2, 45: 0.25, 46: 0.3, 47: 0.4, 48: 0.5, 49: 0.6, 50: 0.7, 51: 0.8, 52: 0.9, 53: 1.0}
MEZCLA_SALA = 0.35
FOCO_MUSICO = {97: ('v', 1), 96: ('v', 0), 95: ('g', 1), 94: ('g', 0), 93: ('b', 1), 92: ('b', 0), 91: ('d', 1), 90: ('d', 0)}


def _nombres_ambientes():
    from qblib import key
    out = {}
    for m in set(AMBIENTES.values()) | {'silhouettes', 'menu'}:
        out[key(m)] = (m, 0)
        for i in range(60): out[key('%s%02d' % (m, i))] = (m, i)
    return out


_NOM = None


def ambientes_de_sala(zona):
    """{ambiente: [luces de cada foto, en orden]} y {color: luces} de la sala."""
    global _NOM
    import luces_sala as LS
    if _NOM is None: _NOM = _nombres_ambientes()
    F = LS.fotos_zona(zona); amb = {}
    try: amb = mapa_de_sala(zona, F['todas'])
    except Exception:
        import traceback; F['error_mapa'] = traceback.format_exc()
    if amb: return amb, F['colores']
    for h, luces in F['ambientes']:
        m = _NOM.get(h)
        if m: amb.setdefault(m[0], []).append((m[1], luces))
    amb = {k: [l for _, l in sorted(v, key=lambda x: x[0])] for k, v in amb.items()}
    if not amb and F['ambientes']: amb['intro'] = [F['ambientes'][0][1]]
    return amb, F['colores']


def mapa_de_sala(zona, todas):
    """{ambiente: [luces de cada foto]} segun <zona>_lightshow_mapping, la tabla con la que el juego elige las fotos de cada ambiente
    (nivel good de la actuacion). Vacio si la sala no la trae. Si la sala esta instalada mas de una vez, vale la tabla que mas ambientes resuelve."""
    import escenario as ES, mk_camaras_juego as MC
    from qblib import key
    claves = {key(m): m for m in set(AMBIENTES.values()) | {'menu'}}; campo = key('snapshots')
    mejor = {}
    for v in (v for p in ES.paks_zona(zona) for v in MC.secciones_zona(zona, p.parent).values()):
        d = MC.campos(v); mios = {claves[k]: MC.campos(x) for k, x in d.items() if k in claves}
        if len(mios) < 5: continue
        amb = {}
        for m, niveles in mios.items():
            fotos = MC.campos(niveles.get(key('good'), niveles.get(key('medium')))).get(campo)
            fotos = fotos[2] if isinstance(fotos, tuple) and fotos[0] == 'array' else [fotos]
            l = [todas[f & 0xffffffff] for f in fotos if isinstance(f, int) and (f & 0xffffffff) in todas]
            if l: amb[m] = l
        if len(amb) > len(mejor): mejor = amb
        if len(mejor) == len(claves): break
    return mejor


def _fotos(amb, nombre):
    for n in (nombre,) + PARECIDOS.get(nombre, ()) + ('exposition', 'prelude', 'intro', 'climax'):
        if amb.get(n): return amb[n]
    return next(iter(amb.values()), [[]])


def secuencia(luces_notas, t_ms):
    """Recorre las notas de luces hasta t: (ambiente, indice de foto, ms del ultimo cambio, mezcla en s, foto anterior (amb, idx), color forzado,
    estrobo, focos de musicos {letra: on}, color de focos)."""
    amb, idx, t_cambio, mezcla, previa = 'intro', 0, -1e9, MEZCLA_SALA, None
    forz = None; estrobo = False; focos = {}; color_focos = None; mezcla_sig = None
    for t, v in sorted(luces_notas, key=lambda x: x[0]):
        if t > t_ms: break
        n = (v >> 16) & 0xff
        if n in MEZCLA: mezcla_sig = MEZCLA[n]; continue
        if n == 39: mezcla_sig = None; continue
        if n in AMBIENTES:
            previa = (amb, idx); amb, idx, t_cambio = AMBIENTES[n], 0, t; mezcla = MEZCLA_SALA if mezcla_sig is None else mezcla_sig
        elif n in (58, 57):
            previa = (amb, idx); idx += 1; t_cambio = t; mezcla = MEZCLA_SALA if mezcla_sig is None else mezcla_sig
        elif n in COLOR_NOTA: forz = COLOR_NOTA[n]
        elif n == 61: forz = None
        elif n == 60: estrobo = not estrobo
        elif n in FOCO_MUSICO: l, on = FOCO_MUSICO[n]; focos[l] = bool(on)
        elif 98 <= n <= 105: color_focos = COLOR_NOTA.get(n - 36)
    return amb, idx, t_cambio, mezcla, previa, forz, estrobo, focos, color_focos


LEJOS = 5000.0


def _luz_gl(l, escala=1.0):
    """Una luz del juego en el formato de los uniformes: (pos+tipo, dir+especular, color*intensidad, r0, r1, cos exterior, cos interior).
    Las direccionales van como un punto lejisimo en contra de su direccion, sin caida."""
    c = np.asarray(l['color'], float) * l['int'] * escala * FUERZA_LUZ; k = l['esp'] / l['int'] if abs(l['int']) > 1e-4 else 0.0
    if l.get('tipo') == 'dir':
        d = np.asarray(l['dir'], float); return (np.array([*(-d * LEJOS), 1.0]), np.array([*d, k]), c, (LEJOS * 2, LEJOS * 4, -1.0, 1.0))
    omni = l['tipo'] == 'point' if l.get('tipo') else l['a1'] < 1.0
    a1 = min(359.0, max(1.0, l['a1'])); a0 = min(a1 - 0.01, max(0.0, l['a0']))
    r1 = l['r1'] if l['r1'] > 0.05 else 30.0
    return (np.array([*l['pos'], 1.0 if omni else 0.0]), np.array([*l['dir'], k]), c, (l['r0'], r1, math.cos(math.radians(a1 / 2)), math.cos(math.radians(a0 / 2))))


def es_dir(x):
    """True si la luz (formato de _luz_gl) es direccional: en los personajes esas van por pixel (g_dirLight0-3) y las demas por vertice."""
    return x[3][0] >= LEJOS


class Show:
    """Calcula las luces de la sala en cada instante de la cancion."""
    def __init__(self, zona):
        self.zona = zona
        try: self.amb, self.colores = ambientes_de_sala(zona)
        except Exception: self.amb, self.colores = {}, {}

    def foto(self, amb, idx):
        f = _fotos(self.amb, amb)
        return f[idx % len(f)] if f else []

    def luces(self, luces_notas, t_ms, actores=None):
        """El cuadro de luz: dict(luces (de la sala), de_grupo (luces y ambiente de un grupo de mallas), banda {letra: luces de ese musico}, amb_banda {letra: rgb}, principal (indice de la
        luz de la sala que da sombra), apagon, estrobo...). Cada luz ilumina a su grupo; las de tipo ambient se suman aparte."""
        amb, idx, tc, mezcla, previa, forz, estrobo, focos, color_focos = secuencia(luces_notas, t_ms)
        k = 1.0 if mezcla <= 0 else min(1.0, max(0.0, (t_ms - tc) / 1000.0 / mezcla))
        lista = [(l, k, 0) for l in self.foto(amb, idx) if l['clase'] == 'luz']
        if previa is not None and k < 1.0: lista += [(l, 1.0 - k, 1) for l in self.foto(*previa) if l['clase'] == 'luz']
        if forz and forz in self.colores:                          # color forzado: esas luces toman lo que dice la foto del color
            cl = {l['nombre']: l for l in self.colores[forz] if l['clase'] == 'luz'}; lista = [(cl.get(l['nombre'], l), w, n) for l, w, n in lista]
        apagon = amb == 'blackout'
        if estrobo and int(t_ms / 83.0) % 2: lista = [(l, w * 0.08, n) for l, w, n in lista]             # estrobo: destellos de ~1/12 s
        ROL = {'g': 'guitarist', 'b': 'bassist', 'v': 'vocalist', 'd': 'drummer'}
        out = []; banda = {l: [] for l in ROL}; amb_banda = {l: np.zeros(3) for l in ROL}; sala = []; amb_sala = []; con_amb = set()
        for l, w, n in lista:
            if w <= 0.01 or l['int'] == 0: continue
            g = l.get('grupos') or (); a_quien = [x for x, r in ROL.items() if not g or {'band', 'combo', 'allgroups', r} & set(g)]
            en_sala = not g or bool(set(g) - {'band', *ROL.values()})          # la marca ExcludeLevel no las apaga: en la cueva del juego se ven sobre la roca
            if l.get('tipo') == 'ambient':
                c = np.asarray(l['color'], float) * l['int'] * w * FUERZA_LUZ
                if en_sala: amb_sala.append((g, c, n, np.asarray(l['pos'], float)[:3]))
                for x in a_quien:
                    if (x, n) not in con_amb: con_amb.add((x, n)); amb_banda[x] = amb_banda[x] + c          # el shader recibe un solo ambiente: el primero del grupo
                continue
            gl_ = _luz_gl(l, w)
            if en_sala: sala.append((g, gl_)); out.append(gl_)
            for x in a_quien: banda[x].append(gl_)
        if actores:                                                # focos de cada musico: un cenital estrecho blanco (o del color pedido)
            cf = np.ones(3)
            if color_focos and color_focos in self.colores:
                cl = [l for l in self.colores[color_focos] if l['clase'] == 'luz']
                if cl: cf = np.mean([l['color'] for l in cl], axis=0); cf = cf / max(1e-3, cf.max())
            for letra, on in focos.items():
                if on and letra in actores:
                    a = np.asarray(actores[letra], float)
                    foco_ = ((np.array([a[0], a[1] + 9.0, a[2] + 2.5, 0.0]), np.array([*(-np.array([0, 9.0, 2.5]) / np.linalg.norm([0, 9.0, 2.5])), 1.0]), cf * 1.6, (8.0, 16.0, math.cos(math.radians(11)), math.cos(math.radians(7))))); sala.append((('allgroups',), foco_)); out.append(foco_); banda[letra].append(foco_)
        # orden: primero las que mas iluminan cerca de la banda
        cen = np.mean([np.asarray(v, float) for v in actores.values()], axis=0) if actores else np.zeros(3)
        def peso(x):
            p, d, c, par = x; dist = np.linalg.norm(p[:3] - cen); return -float(np.abs(c).sum()) * max(0.0, 1.0 - max(0.0, dist - par[0]) / max(0.1, par[1] - par[0]) * 0.8 + 0.2)
        out.sort(key=peso); out = out[:MAX_LUCES]

        def ambiente_de(g, foto):
            """El shader recibe un solo ambiente: el del primer grupo de la malla que tenga uno; si ese grupo tiene varios, el mas cercano a la banda."""
            for x in (*g, 'allgroups', None):
                k_ = [(float(np.linalg.norm(p - cen)), i, c) for i, (n, c, f, p) in enumerate(amb_sala) if f == foto and (x in n if x is not None else not n)]
                if k_: return min(k_, key=lambda y: y[:2])[2]
            return np.zeros(3)

        def de_grupo(g):
            """(luces, rgb de ambiente) de las mallas que estan en los grupos g."""
            va = lambda x: not x or 'allgroups' in x or bool(set(x) & set(g))
            return sorted((x for n, x in sala if va(n)), key=peso)[:MAX_LUCES], sum((ambiente_de(g, foto) for foto in (0, 1)), np.zeros(3))
        principal = -1
        for i, (p, d, c, par) in enumerate(out):                   # sombra: el foco (no relleno ni omni) mas fuerte sobre la banda
            if p[3] < 0.5 and par[2] > 0.5 and np.linalg.norm(p[:3] - cen) < par[1] * 1.3 and d[1] < -0.2: principal = i; break
        if principal < 0:
            for i, (p, d, c, par) in enumerate(out):
                if p[3] < 0.5 and d[1] < -0.2: principal = i; break
        return dict(luces=out, banda=banda, amb_banda=amb_banda, de_grupo=de_grupo, principal=principal, apagon=apagon, estrobo=estrobo, ambiente=amb, foto=idx, forzado=forz)


# ------------------------------------------------------------------ shaders
FS = """#version 330 core
in vec3 vn; in vec3 vc; in vec2 vt; in vec3 vw; layout(location=0) out vec4 o; layout(location=1) out vec4 o2;
uniform mat4 vistaV;                                 // vista de la camara: normal y profundidad para la oclusion y el rebote
uniform sampler2D tex; uniform sampler2D nrmMapa; uniform sampler2D espMapa; uniform sampler2D sombraMapa;
uniform int usaTex; uniform int usaNrm; uniform int usaEsp; uniform int tinte; uniform int sombra;
uniform int clase;                                   // 0 escenario (luz horneada + luces), 1 personaje, 2 sin luz (fondos de escenas), 3 publico
uniform vec3 camPos; uniform vec3 nieblaColor; uniform vec2 nieblaRango; uniform float nieblaMax;
uniform vec3 ambiente; uniform float horneada; uniform float dinamica;
uniform int nL; uniform vec4 Lpos[48]; uniform vec4 Ldir[48]; uniform vec3 Lcol[48]; uniform vec4 Lpar[48];
uniform int sombraLuz; uniform mat4 sombraVP; uniform float sombraTam;
// compatibilidad con el dibujo de escenas de video y otros que todavia ponen estos
uniform vec3 luzColor; uniform float luzAmbiente; uniform vec3 luzDir;

float sombreado(vec3 p, vec3 nrm) {
    vec4 s = sombraVP * vec4(p + nrm * 0.03, 1.0); vec3 q = s.xyz / s.w * 0.5 + 0.5;
    if (q.x <= 0.0 || q.x >= 1.0 || q.y <= 0.0 || q.y >= 1.0 || q.z >= 1.0) return 1.0;
    float acc = 0.0; float px = 1.0 / sombraTam; float bias = 0.0012;
    for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) acc += (q.z - bias > texture(sombraMapa, q.xy + vec2(x, y) * px * 1.5).r) ? 0.0 : 1.0;
    return acc / 9.0;
}

// focos de la sala sobre un punto, con las cuentas del vertex shader del juego: caida lineal con la distancia al cuadrado, cono lineal, N.L sin relleno
vec3 luces_vertice(vec3 N, vec3 p) {
    vec3 s = vec3(0.0);
    for (int i = 0; i < nL; i++) {
        vec3 d = Lpos[i].xyz - p; float d2 = dot(d, d); float r0 = Lpar[i].x, r1 = Lpar[i].y;
        float at = clamp((r1 * r1 - d2) / max(r1 * r1 - r0 * r0, 0.01), 0.0, 1.0); if (at <= 0.0) continue;
        vec3 L = d * inversesqrt(max(d2, 1e-8));
        if (Lpos[i].w < 0.5) at *= clamp((dot(-L, Ldir[i].xyz) - Lpar[i].z) / max(Lpar[i].w - Lpar[i].z, 1e-4), 0.0, 1.0);
        at *= clamp(dot(N, L), 0.0, 1.0); if (at <= 0.0) continue;
        if (i == sombraLuz) at *= sombreado(p, N);
        s += Lcol[i] * at;
    }
    return s;
}

void main() {
    o2 = vec4(0.5, 0.5, 0.0, 1.0);                     // salida 1: normal xy de la camara, profundidad, alfa 1 (la mezcla la deja tal cual)
    if (sombra == 1) { o = vec4(0.0, 0.0, 0.0, 0.0); return; }
    vec3 base = vc; float a = 1.0;
    if (usaTex == 1) { vec4 t = texture(tex, vt); if (t.a < 0.05) discard; base = (tinte == 1) ? t.rgb * vc : t.rgb; a = t.a; }
    if (tinte == 2) base = (usaTex == 1) ? base : vec3(1.0);
    base = pow(max(base, vec3(0.0)), vec3(2.2));                       // texturas en sRGB: luz en espacio lineal como el juego
    if (clase == 2) { o = vec4(base * (luzAmbiente > 0.0 ? luzColor * luzAmbiente : vec3(1.0)), a); return; }
    vec3 N = normalize(vn); if (!gl_FrontFacing) N = -N;
    if (usaNrm == 1) {                                                  // normales de la ranura 0 (ATI2: xy, z reconstruida) con marco tangente por derivadas
        vec3 dp1 = dFdx(vw), dp2 = dFdy(vw); vec2 du1 = dFdx(vt), du2 = dFdy(vt);
        vec3 T = dp1 * du2.y - dp2 * du1.y; vec3 B = dp2 * du1.x - dp1 * du2.x;
        float inv = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
        vec2 xy = texture(nrmMapa, vt).rg * 2.0 - 1.0; float z = sqrt(max(0.0, 1.0 - dot(xy, xy)));
        vec3 nn = normalize(T * inv * xy.x + B * inv * xy.y + N * z);
        if (!any(isnan(nn))) N = nn;
    }
    { vec3 nv_ = normalize(mat3(vistaV) * N); if (nv_.z < 0.0) nv_ = -nv_; o2 = vec4(nv_.xy * 0.5 + 0.5, max(-(vistaV * vec4(vw, 1.0)).z, 0.001), 1.0); }
    float espMask = (usaEsp == 1) ? dot(texture(espMapa, vt).rgb, vec3(0.333)) : (clase == 1 ? 0.25 : 0.08);
    float brillo = (clase == 1) ? 28.0 : 18.0;
    vec3 V = normalize(camPos - vw); vec3 dif = vec3(0.0); vec3 esp = vec3(0.0);
    for (int i = 0; i < nL; i++) {
        vec3 L; float at = 1.0;
        vec3 d = Lpos[i].xyz - vw; float dist = length(d); L = d / max(dist, 1e-4);
        at = 1.0 - clamp((dist - Lpar[i].x) / max(Lpar[i].y - Lpar[i].x, 0.01), 0.0, 1.0); at *= at;
        if (Lpos[i].w < 0.5) at *= smoothstep(Lpar[i].z, Lpar[i].w, dot(-L, Ldir[i].xyz));
        if (at <= 0.0) continue;
        if (i == sombraLuz) at *= sombreado(vw, N);
        if (clase == 1 && L.y < -0.05) at *= 0.2;                       // personajes: las luces de piso (desde abajo) pegan poco; mandan los focos de arriba
        float nl = max(dot(N, L), 0.0);
        if (clase == 0) nl = 0.25 + 0.75 * nl;                        // escenario: mucha geometria sin normales buenas
        dif += Lcol[i] * nl * at;
        vec3 H = normalize(L + V); esp += Lcol[i] * pow(max(dot(N, H), 0.0), brillo) * at * (0.35 + Ldir[i].w);
    }
    vec3 col;
    if (clase == 0) {
        vec3 hor = vc;
        if (usaJuego == 1) {                                             // el shader del juego ya sumo la luz de la sala (c200) y los focos
            col = base;
        } else col = base * (pow(max(hor, vec3(0.0)), vec3(2.2)) * horneada + ambiente + dif * dinamica) + esp * espMask * dinamica;
    } else if (clase == 3) {
        col = pow(max(vc, vec3(0.0)), vec3(2.2)) * (ambiente * 0.6 + dif * 0.04);
    } else {
        float hemi = mix(0.2, 1.0, clamp(N.y * 0.5 + 0.5, 0.0, 1.0));          // ambiente de personaje desde arriba: poco de abajo y de atras
        vec3 dc = dif * 0.35; dc = dc / (1.0 + 0.45 * max(max(dc.r, dc.g), dc.b));   // muchas luces juntas no queman la ropa clara
        col = base * (ambiente * 0.7 * hemi + dc) + esp * espMask * 0.25;
    }
    if (any(isnan(col)) || any(isinf(col))) col = vec3(0.0);
    col = min(max(col, vec3(0.0)), vec3(64.0));
    float f = clamp((length(vw - camPos) - nieblaRango.x) / max(nieblaRango.y - nieblaRango.x, 0.1), 0.0, 1.0) * nieblaMax;
    o = vec4(mix(col, pow(nieblaColor, vec3(2.2)), f), a);
}
"""

VS_SOMBRA = """#version 330 core
layout(location=0) in vec3 p; layout(location=4) in vec3 hueso; layout(location=5) in vec3 peso; layout(location=6) in vec4 tela;
uniform mat4 mvp; uniform int piel; uniform vec4 huesos[768];
void main() {
    vec3 q = p;
    if (piel == 1) {
        vec4 a = vec4(0.0), b = vec4(0.0), d = vec4(0.0);
        for (int i = 0; i < 3; i++) { int h = int(hueso[i] + 0.5) * 3; a += peso[i] * huesos[h]; b += peso[i] * huesos[h + 1]; d += peso[i] * huesos[h + 2]; }
        q = vec3(dot(a, vec4(p, 1.0)), dot(b, vec4(p, 1.0)), dot(d, vec4(p, 1.0)));
        if (tela.w > 0.5) q = tela.xyz;
    }
    gl_Position = mvp * vec4(q, 1.0);
}
"""
FS_SOMBRA = """#version 330 core
out vec4 o; void main() { o = vec4(gl_FragCoord.z, 0.0, 0.0, 1.0); }
"""
VS_PANTALLA = """#version 330 core
layout(location=0) in vec2 p; out vec2 uv;
void main() { uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }
"""
FS_BRILLO = """#version 330 core
in vec2 uv; out vec4 o; uniform sampler2D img; uniform float umbral;
void main() { vec3 c = texture(img, uv).rgb; if (any(isnan(c))) c = vec3(0.0); float l = max(c.r, max(c.g, c.b)); o = vec4(c * max(l - umbral, 0.0) / max(l, 1e-4), 1.0); }
"""
FS_BLUR = """#version 330 core
in vec2 uv; out vec4 o; uniform sampler2D img; uniform vec2 paso;
void main() {
    vec3 c = texture(img, uv).rgb * 0.227027;
    c += (texture(img, uv + paso * 1.3846).rgb + texture(img, uv - paso * 1.3846).rgb) * 0.316216;
    c += (texture(img, uv + paso * 3.2308).rgb + texture(img, uv - paso * 3.2308).rgb) * 0.070270;
    o = vec4(c, 1.0);
}
"""
FS_AO = """#version 330 core
// oclusion ambiental y rebote de luz en pantalla: 16 muestras en un disco alrededor de cada punto (posicion desde la profundidad de la camara)
in vec2 uv; out vec4 o; uniform sampler2D img; uniform sampler2D nd; uniform vec4 rect; uniform vec2 foc; uniform float radio; uniform vec2 res;
vec3 posv(vec2 q, float d) { vec2 n = ((q - rect.xy) / rect.zw) * 2.0 - 1.0; return vec3(n.x * d / foc.x, n.y * d / foc.y, -d); }
void main() {
    vec4 c = texture(nd, uv);
    if (c.b <= 0.001) { o = vec4(0.0, 0.0, 0.0, 1.0); return; }
    vec2 nx = c.xy * 2.0 - 1.0; vec3 n = vec3(nx, sqrt(max(0.0, 1.0 - dot(nx, nx)))); vec3 p = posv(uv, c.b);
    float r = min(radio * foc.y / c.b * 0.5 * rect.w, 0.12);
    float a0 = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) * 6.2831853;
    float oc = 0.0; vec3 gi = vec3(0.0);
    for (int i = 0; i < 16; i++) {
        float t = (float(i) + 0.5) / 16.0; float an = a0 + float(i) * 2.3999632;
        vec2 q = uv + vec2(cos(an) * res.y / res.x, sin(an)) * r * sqrt(t);
        vec4 s = texture(nd, q); if (s.b <= 0.001) continue;
        vec3 v = posv(q, s.b) - p; float l2 = dot(v, v); float inv = inversesqrt(l2 + 1e-4);
        float fall = clamp(1.0 - l2 / (radio * radio * 4.0), 0.0, 1.0);
        float nv = dot(n, v);
        oc += max(nv - 0.01 * c.b, 0.0) / (l2 + 0.02) * fall;
        vec2 sx = s.xy * 2.0 - 1.0; vec3 sn = vec3(sx, sqrt(max(0.0, 1.0 - dot(sx, sx))));
        gi += texture(img, q).rgb * max(nv * inv, 0.0) * max(dot(sn, -v) * inv, 0.0) * fall;
    }
    float ao = pow(clamp(1.0 - oc * radio * 0.25, 0.0, 1.0), 1.5);
    o = vec4(min(gi / 16.0 * 4.0, vec3(8.0)), ao);
}
"""
FS_BLUR4 = """#version 330 core
in vec2 uv; out vec4 o; uniform sampler2D img; uniform vec2 paso;
void main() {
    vec4 c = texture(img, uv) * 0.227027;
    c += (texture(img, uv + paso * 1.3846) + texture(img, uv - paso * 1.3846)) * 0.316216;
    c += (texture(img, uv + paso * 3.2308) + texture(img, uv - paso * 3.2308)) * 0.070270;
    o = c;
}
"""
FS_FINAL = """#version 330 core
in vec2 uv; out vec4 o; uniform sampler2D img; uniform sampler2D bloom; uniform sampler2D aogi; uniform sampler2D lut; uniform float usaLut; uniform float saturacion; uniform float fuerza; uniform float expo; uniform float kao; uniform float kgi;
void main() {
    vec4 g = texture(aogi, uv);
    vec3 c = texture(img, uv).rgb * mix(1.0, g.a, kao) + g.rgb * kgi + texture(bloom, uv).rgb * fuerza;
    c *= expo;
    c = pow(max(c, vec3(0.0)), vec3(1.0 / 2.2));                       // sin curva propia: el juego recorta y pasa por la saturacion y la tabla de la sala
    c = clamp(mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, saturacion), 0.0, 1.0);
    if (usaLut > 0.5) {
        float b = c.b * 31.0; float b0 = floor(b); vec2 q = vec2((c.r * 31.0 + 0.5) / 1024.0, (c.g * 31.0 + 0.5) / 32.0);
        c = mix(texture(lut, q + vec2(b0 / 32.0, 0.0)).rgb, texture(lut, q + vec2(min(b0 + 1.0, 31.0) / 32.0, 0.0)).rgb, b - b0);
    }
    o = vec4(c, 1.0);
}
"""


def mira(desde, hacia, arriba=(0, 1, 0)):
    f = np.asarray(hacia, float) - np.asarray(desde, float); f /= (np.linalg.norm(f) + 1e-9)
    up = np.asarray(arriba, float)
    if abs(np.dot(f, up)) > 0.98: up = np.array([0.0, 0.0, 1.0])
    r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    V = np.eye(4); V[0, :3] = r; V[1, :3] = u; V[2, :3] = -f; V[:3, 3] = -V[:3, :3] @ np.asarray(desde, float)
    return V


def perspectiva_y(fovy, aspecto, cerca, lejos):
    f = 1.0 / math.tan(math.radians(fovy) / 2); M = np.zeros((4, 4)); M[0, 0] = f / aspecto; M[1, 1] = f
    M[2, 2] = -(lejos + cerca) / (lejos - cerca); M[2, 3] = -2 * lejos * cerca / (lejos - cerca); M[3, 2] = -1.0
    return M


def matriz_sombra(luz, centro):
    """Vista-proyeccion del foco que da sombra, encuadrando la banda."""
    p, d, c, par = luz
    pos = p[:3]; cen = np.asarray(centro, float)
    dist = float(np.linalg.norm(cen - pos))
    ang = max(25.0, min(80.0, 2 * math.degrees(math.atan2(5.5, max(dist, 0.5)))))          # que entren los cuatro musicos
    return perspectiva_y(ang, 1.0, max(0.3, dist - 12.0), dist + 12.0) @ mira(pos, cen)


class RecursosGL:
    """FBOs y programas del motor (sombra, escena HDR, bloom). Se crean con el contexto de la vista activo."""
    def __init__(self, vista):
        from PySide6 import QtOpenGL
        self.QO = QtOpenGL; self.v = vista; self.ok = False; self.error = ''
        try:
            def prog(vs, fs):
                p = QtOpenGL.QOpenGLShaderProgram(vista)
                if not p.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Vertex, vs) or not p.addShaderFromSourceCode(QtOpenGL.QOpenGLShader.Fragment, fs) or not p.link(): raise RuntimeError(p.log())
                return p
            self.p_sombra = prog(VS_SOMBRA, FS_SOMBRA); self.p_brillo = prog(VS_PANTALLA, FS_BRILLO); self.p_blur = prog(VS_PANTALLA, FS_BLUR); self.p_final = prog(VS_PANTALLA, FS_FINAL)
            self.p_ao = prog(VS_PANTALLA, FS_AO); self.p_blur4 = prog(VS_PANTALLA, FS_BLUR4); self.cam_ao = None
            self.quad_vao = QtOpenGL.QOpenGLVertexArrayObject(vista); self.quad_vao.create()
            self.quad = QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer); self.quad.create(); self.quad.bind()
            q = np.array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1], np.float32); self.quad.allocate(q.tobytes(), q.nbytes)
            self.quad_vao.bind(); self.p_final.bind(); self.p_final.enableAttributeArray(0); self.p_final.setAttributeBuffer(0, 0x1406, 0, 2, 8); self.p_final.release(); self.quad_vao.release(); self.quad.release()
            F = QtOpenGL.QOpenGLFramebufferObject; fmt = QtOpenGL.QOpenGLFramebufferObjectFormat()
            fmt.setAttachment(F.Depth); fmt.setInternalTextureFormat(0x822E)          # GL_R32F
            self.sombra = F(SOMBRA_TAM, SOMBRA_TAM, fmt); self.tam = (0, 0); self.hdr = None
            self.loc = {}
            self.ok = self.sombra.isValid()
        except Exception as ex: self.error = repr(ex)

    def _fbo(self, w, h, profundidad):
        F = self.QO.QOpenGLFramebufferObject; fmt = self.QO.QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(F.Depth if profundidad else F.NoAttachment); fmt.setInternalTextureFormat(0x881A)          # GL_RGBA16F
        if profundidad: fmt.setSamples(0)
        return F(w, h, fmt)

    def preparar(self, W, H):
        """FBO de la escena (HDR) del tamano de la vista y dos de bloom a un cuarto."""
        if self.tam != (W, H) or self.hdr is None:
            self.hdr = self._fbo(W, H, True); bw, bh = max(2, W // 4), max(2, H // 4)
            self.b1 = self._fbo(bw, bh, False); self.b2 = self._fbo(bw, bh, False)
            from PySide6 import QtOpenGL as _G          # normal y profundidad de la camara (para la oclusion y el rebote): textura propia en la salida 1
            T = _G.QOpenGLTexture(_G.QOpenGLTexture.Target2D); T.setFormat(_G.QOpenGLTexture.RGBA16F); T.setSize(W, H); T.setMipLevels(1); T.allocateStorage()
            T.setMinMagFilters(_G.QOpenGLTexture.Nearest, _G.QOpenGLTexture.Nearest); T.setWrapMode(_G.QOpenGLTexture.ClampToEdge); self.nd = T
            self.hdr.bind(); self.v.gl.glFramebufferTexture2D(0x8D40, 0x8CE1, 0x0DE1, T.textureId(), 0); self.hdr.release()
            aw, ah = max(2, W // 2), max(2, H // 2); self.ao1 = self._fbo(aw, ah, False); self.ao2 = self._fbo(aw, ah, False)
            gl = self.v.gl
            for f in (self.hdr, self.b1, self.b2, self.ao1, self.ao2):
                gl.glBindTexture(0x0DE1, f.texture()); gl.glTexParameteri(0x0DE1, 0x2801, 0x2601); gl.glTexParameteri(0x0DE1, 0x2800, 0x2601)
                gl.glTexParameteri(0x0DE1, 0x2802, 0x812F); gl.glTexParameteri(0x0DE1, 0x2803, 0x812F)
            gl.glBindTexture(0x0DE1, self.sombra.texture()); gl.glTexParameteri(0x0DE1, 0x2801, 0x2600); gl.glTexParameteri(0x0DE1, 0x2800, 0x2600)
            gl.glTexParameteri(0x0DE1, 0x2802, 0x812F); gl.glTexParameteri(0x0DE1, 0x2803, 0x812F); gl.glBindTexture(0x0DE1, 0)
            self.tam = (W, H)

    def _pasada(self, prog, destino, tex, w, h, **uni):
        gl = self.v.gl
        if destino is None: self.QO.QOpenGLFramebufferObject.bindDefault(); gl.glBindFramebuffer(0x8D40, self.v.defaultFramebufferObject())
        else: destino.bind()
        gl.glViewport(*([0, 0, w, h] if destino is not None else self._vp_final))
        prog.bind(); gl.glActiveTexture(0x84C0); gl.glBindTexture(0x0DE1, tex); gl.glUniform1i(prog.uniformLocation('img'), 0); u_ = 1
        for k, v in uni.items():
            if isinstance(v, tuple) and len(v) == 4: gl.glUniform4f(prog.uniformLocation(k), *[float(x) for x in v])
            elif isinstance(v, tuple): gl.glUniform2f(prog.uniformLocation(k), float(v[0]), float(v[1]))
            elif isinstance(v, int) and k.startswith('tex_'):
                gl.glActiveTexture(0x84C0 + u_); gl.glBindTexture(0x0DE1, v); prog.setUniformValue1i(prog.uniformLocation(k[4:]), u_); u_ += 1; gl.glActiveTexture(0x84C0)
            else: gl.glUniform1f(prog.uniformLocation(k), float(v))
        self.quad_vao.bind(); gl.glDrawArrays(0x4, 0, 6); self.quad_vao.release(); prog.release()

    def poner_imagen(self, tabla, saturacion):
        """Tabla de color (RGBA 32 x 1024) y saturacion de la sala (imagen_sala.py)."""
        from PySide6 import QtGui
        if getattr(self, 'lut', None) is not None: self.lut.destroy()
        self.lut = None; self.saturacion = float(saturacion)
        if tabla is None: return
        a = np.ascontiguousarray(tabla); im = QtGui.QImage(a.tobytes(), a.shape[1], a.shape[0], a.shape[1] * 4, QtGui.QImage.Format_RGBA8888)
        T = self.QO.QOpenGLTexture; t = T(im, T.DontGenerateMipMaps); t.setMinMagFilters(T.Linear, T.Linear); t.setWrapMode(T.ClampToEdge); self.lut = t

    def terminar(self, vp_final, fondo=(0.0, 0.0, 0.0)):
        """Bloom (brillo -> blur horizontal -> vertical, dos vueltas) y mezcla final con mapeo de tonos en la pantalla del widget."""
        gl = self.v.gl; self._vp_final = vp_final
        gl.glDisable(0x0B71); gl.glDisable(0x0BE2); gl.glDisable(0x0B44); gl.glDepthMask(False)
        bw, bh = self.b1.width(), self.b1.height()
        self._pasada(self.p_brillo, self.b1, self.hdr.texture(), bw, bh, umbral=0.9)
        for _ in range(2):
            self._pasada(self.p_blur, self.b2, self.b1.texture(), bw, bh, paso=(1.0 / bw, 0.0))
            self._pasada(self.p_blur, self.b1, self.b2.texture(), bw, bh, paso=(0.0, 1.0 / bh))
        aw, ah = self.ao1.width(), self.ao1.height(); kao, kgi = AO, GI
        if self.cam_ao is not None and (kao > 0 or kgi > 0) and getattr(self, 'nd', None) is not None:
            rect, foc = self.cam_ao
            self._pasada(self.p_ao, self.ao1, self.hdr.texture(), aw, ah, tex_nd=int(self.nd.textureId()), rect=rect, foc=foc, radio=RADIO_AO, res=(float(aw), float(ah)))
            self._pasada(self.p_blur4, self.ao2, self.ao1.texture(), aw, ah, paso=(1.0 / aw, 0.0))
            self._pasada(self.p_blur4, self.ao1, self.ao2.texture(), aw, ah, paso=(0.0, 1.0 / ah))
        else: kao, kgi = 0.0, 0.0
        extra = dict(tex_lut=int(self.lut.textureId())) if getattr(self, 'lut', None) is not None else {}
        self._pasada(self.p_final, None, self.hdr.texture(), 0, 0, tex_bloom=self.b1.texture(), tex_aogi=self.ao1.texture(), usaLut=1.0 if extra else 0.0, saturacion=getattr(self, 'saturacion', 1.0), **extra, fuerza=BLOOM, expo=EXPOSICION, kao=kao, kgi=kgi)
        for u_ in (3, 2, 1, 0): gl.glActiveTexture(0x84C0 + u_); gl.glBindTexture(0x0DE1, 0)
        gl.glActiveTexture(0x84C0); gl.glBindTexture(0x0DE1, 0); gl.glDepthMask(True); gl.glEnable(0x0B71); gl.glEnable(0x0BE2)
