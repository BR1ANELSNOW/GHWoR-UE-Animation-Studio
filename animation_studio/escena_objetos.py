"""Objetos 3D propios ENCIMA de la sala durante una cancion de GHWoR: Ultimate Edition (letras, avion, cintas, pintura...).

Viajan en <id>_scene.pak.xen (docs/technical/song-scenes.md del juego). Sus nodos no nacen al cargar: los crean, mueven y sacan los guiones de la misma
escena (GUIONES), que la cancion llama desde sus eventos. Todo se cuenta desde donde canta el cantante (Y arriba, el publico en +Z) y el juego lo pone en la
sala que se elija. Un guion aparte (song2_guion.py) llena Escena con objeto / pone / toma."""
import copy, math, pathlib, struct, subprocess, sys
A = pathlib.Path(getattr(sys, '_MEIPASS', None) or pathlib.Path(__file__).resolve().parent)
for _d in (A, A / 'vendor'):
    if str(_d) not in sys.path: sys.path.insert(0, str(_d))
import numpy as np
import formas3d as F, escenas_video as E, escenario, rb3_pak, qbfile, oficiales, juego, camaras as CM, luces as L
from qblib import key
U, K, C = E.U, E.K, E.C
QBC = A / 'vendor' / 'qbc' / 'qbc.exe'          # compilador de guiones: el del codigo del juego (qbc.cpp)
CAMBIO_SOLA = 0xe6711f44          # nombre de scene_swap de la vista suelta (E.SOLA)

GUIONES = '''
// Lo que sale en la pantalla, en 2D, cuando aparece el nombre de la cancion: rayas blancas que se tiñen y se estiran ($esc_trazos: de a 8 numeros).
script esc_pantalla
if ( <paso> = 99 )
    // el cartel del nombre sale antes de que arranque la cancion: se saca, y el paso 90 lo vuelve a pedir en el momento de la salpicadura
    KillSpawnedScript name = #3C3A3173
    if ScreenElementExists id = #43823ACA
        DestroyScreenElement id = #43823ACA
    endif
    return
endif
if ( <paso> = 0 )
    if ScreenElementExists id = esc_hud
        DestroyScreenElement id = esc_hud
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = esc_hud
        pos = (0.0,0.0)
        z_priority = 450
    }
    CreateScreenElement {
        type = ContainerElement
        parent = esc_hud
        id = esc_hud_lineas
        pos = (0.0,0.0)
    }
    CreateScreenElement {
        type = ContainerElement
        parent = esc_hud
        id = esc_hud_mancha
        pos = (0.0,0.0)
    }
    RunScriptOnScreenElement id = esc_hud #376DA86A params = { time = 5.5 }
    return
endif
if NOT ScreenElementExists id = esc_hud
    return
endif
if ( <paso> = 90 )
    KillSpawnedScript name = #3C3A3173
    if ScreenElementExists id = #43823ACA
        DestroyScreenElement id = #43823ACA
    endif
    SpawnScriptNow #3C3A3173 id = #4B674556
    esc_hud_mancha : SE_SetProps alpha = 0 time = 0.8
    return
endif
if ( <paso> = 91 )
    esc_hud_lineas : SE_SetProps alpha = 0 time = 0.4
    return
endif
if ( <paso> = 92 )
    esc_hud : SE_SetProps alpha = 0 time = 0.5
    return
endif
GetArraySize $esc_trazos
i = 0
begin
    if ( ( $esc_trazos [ <i> ] ) = <paso> )
        color = ( $esc_trazos [ ( <i> + 1 ) ] )
        if ( <color> = 0 )
            rgba = [ 70 235 60 255 ]
        elseif ( <color> = 1 )
            rgba = [ 40 225 225 255 ]
        elseif ( <color> = 2 )
            rgba = [ 250 205 60 255 ]
        else
            rgba = [ 30 150 130 255 ]
        endif
        padre = esc_hud
        if ( ( $esc_trazos [ ( <i> + 7 ) ] ) = 1 )
            padre = esc_hud_lineas
        endif
        if ( ( $esc_trazos [ ( <i> + 7 ) ] ) = 2 )
            padre = esc_hud_mancha
        endif
        CreateScreenElement {
            type = SpriteElement
            parent = <padre>
            texture = white
            rgba = <rgba>
            just = [ left center ]
            #4837E397 = [ left top ]
            pos = ( ( (1.0,0.0) * ( $esc_trazos [ ( <i> + 2 ) ] ) ) + ( (0.0,1.0) * ( $esc_trazos [ ( <i> + 3 ) ] ) ) )
            dims = ( ( (1.0,0.0) * ( $esc_trazos [ ( <i> + 4 ) ] ) ) + ( (0.0,1.0) * ( $esc_trazos [ ( <i> + 5 ) ] ) ) )
            rot_angle = ( $esc_trazos [ ( <i> + 6 ) ] )
            scale = (0.0,1.0)
            z_priority = 450
        }
        <id> : SE_SetProps scale = (1.0,1.0) time = 0.09
    endif
    i = ( <i> + 8 )
repeat ( <array_size> / 8 )
endscript

// La captura de un musico, congelada y con marco blanco, que entra y se va de costado. Es el retrato de la sala de banda del juego (band_viewport_%i):
// una segunda camara que lo mira, en un elemento de la pantalla; apagada, queda con la ultima imagen.
script esc_captura
if ( <captura> = 0 )
    if ScreenElementExists id = <caja>
        KillCamAnim name = <camara>
        DestroyScreenElement id = <caja>
    endif
    if NOT CompositeObjectExists name = <quien>
        return
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = <caja>
        pos = (-2000.0,0.0)
        z_priority = 0.05
    }
    CreateScreenElement {
        type = SpriteElement
        parent = <caja>
        texture = white
        rgba = [ 0 0 0 255 ]
        just = [ left top ]
        #4837E397 = [ left top ]
        pos = (0.0,0.0)
        dims = (416.0,720.0)
        z_priority = 0.04
    }
    CreateScreenElement {
        type = ViewportElement
        parent = <caja>
        id = <vista>
        texture = <imagen>
        dims = (416.0,720.0)
        just = [ left top ]
        pos = (0.0,0.0)
        z_priority = 0.05
        style = #35EA312A
        capability = $#37FB55C9
        blend = diffuse
        rgba = [ 128 128 128 255 ]
        alpha = 1
    }
    ApplyVenueToneMap_Default viewport = <vista>
    esc_marco caja = <caja> pos = (0.0,0.0) dims = (416.0,5.0)
    esc_marco caja = <caja> pos = (0.0,715.0) dims = (416.0,5.0)
    esc_marco caja = <caja> pos = (0.0,0.0) dims = (5.0,720.0)
    esc_marco caja = <caja> pos = (411.0,0.0) dims = (5.0,720.0)
    PlayIGCCam {
        name = <camara>
        viewport = <vista>
        LockTo = <quien>
        LockToBone = Control_Root
        pos = <lugar>
        quat = (0.7071,0.7071,0.0)
        fov = 45
        lookat = <quien>
        lookatbone = Bone_Neck
        screenoffset = (0.0,-0.1)
        #A6672775 = 0.9
        play_hold
    }
    return
endif
if NOT ScreenElementExists id = <caja>
    return
endif
if ( <captura> = 1 )
    SetViewportProperties viewport = <vista> active = false
    return
endif
if ( <captura> = 2 )
    <caja> : SE_SetProps pos = <desde>
    <caja> : SE_SetProps pos = <hasta> time = <tiempo> motion = ease_out
    return
endif
if ( <captura> = 3 )
    <caja> : SE_SetProps pos = <hasta> time = <tiempo> motion = ease_in
    return
endif
ScreenFX_ClearFXInstances viewport = <vista>
KillCamAnim name = <camara>
DestroyScreenElement id = <caja>
endscript

script esc_marco
CreateScreenElement {
    type = SpriteElement
    parent = <caja>
    texture = white
    rgba = [ 255 255 255 255 ]
    just = [ left top ]
    #4837E397 = [ left top ]
    pos = <pos>
    dims = <dims>
    z_priority = 0.07
}
endscript

script esc_objeto
if GotParam estela
    if ( <estela> = 0 )
        DestroyParticlesByGroupID #87FA53ED = <grupo>
        return
    endif
    if CompositeObjectExists name = <quien>
        esc_estela_crear <...>
    endif
    return
endif
if GotParam captura
    esc_captura <...>
    return
endif
if GotParam paso
    esc_pantalla paso = <paso>
    return
endif
if NOT GotParam name
    return
endif
if GotParam publico
    modelos = ( $#A3D00150 )
    if NOT ( <modelos> = none )
        GetArraySize <modelos>
        vista = ( ( <modelos> [ ( <array_size> - 1 ) ] ) . id )
        SetSearchAllAssetContexts
        CreateViewportTextureOverride id = esc_publico_vista viewportid = <vista> texture = esc_publico texdict = TEXDICT
        SetSearchAllAssetContexts off
        <name> = <cuatro>
        if ( <array_size> > 4 )
            <name> = <ocho>
        endif
    endif
endif
if NOT IsCreated <name>
    Create name = <name>
endif
if NOT ObjectExists id = <name>
    return
endif
if GotParam desde
    <name> : Obj_SetPosition position = ( $ARREGLO [ <desde> ] . pos )
endif
if GotParam meta
    <name> : Obj_MoveToPos ( $ARREGLO [ <meta> ] . pos ) time = <tiempo>
endif
if GotParam giro
    <name> : Obj_Rotate relative = <giro> time = <tiempo>
endif
if GotParam pegar
    if CompositeObjectExists name = <pegar>
        if GotParam hueso
            <name> : Obj_LockToObject { #2BFC2486 = <pegar> Bone = <hueso> (0.0,0.0,0.0) }
        else
            <name> : Obj_LockToObject { #2BFC2486 = <pegar> (0.0,0.0,0.0) }
        endif
    endif
endif
endscript

script esc_fuera
if GotParam publico
    SetSearchAllAssetContexts
    DestroyViewportTextureOverride id = esc_publico_vista
    SetSearchAllAssetContexts off
endif
if IsCreated <name>
    if ObjectExists id = <name>
        <name> : Obj_LockToObject off
    endif
    kill name = <name>
endif
endscript

script esc_limpiar
GetArraySize $esc_objetos
i = 0
begin
    esc_fuera name = ( $esc_objetos [ <i> ] )
    i = ( <i> + 1 )
repeat <array_size>
endscript
'''


def _mirar(desde, hacia):
    """Cuaternion (x, y, z; w positivo) de una camara en desde que mira hacia (la identidad mira a -Z)."""
    f = np.subtract(hacia, desde).astype(float); f /= np.linalg.norm(f); z = -f; x = np.cross([0, 1.0, 0], z); x /= np.linalg.norm(x); y = np.cross(z, x); m = np.stack([x, y, z], 1)
    w = math.sqrt(max(0.0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2; q = ((m[2, 1] - m[1, 2]) / (4 * w), (m[0, 2] - m[2, 0]) / (4 * w), (m[1, 0] - m[0, 1]) / (4 * w))
    return tuple(round(float(v), 5) for v in q)


class Antes(int):
    """Un tiempo negativo (antes de que arranque la cancion): se guarda sin signo, como va en el archivo, pero se ordena como negativo."""
    __lt__ = lambda a, b: int(a) - 2 ** 32 < (int(b) - 2 ** 32 if isinstance(b, Antes) else int(b))
    __gt__ = lambda a, b: int(a) - 2 ** 32 > (int(b) - 2 ** 32 if isinstance(b, Antes) else int(b))


_PARTICULA = {}
BASE_ESTELA = 0x307c3d78          # las particulas que el juego suelta de la cabeza de los musicos: muchas por segundo (las chispas 0xA18A1C2F casi no se ven)


def particula_estela(hueso, rgb):
    """Los parametros de particulas de la estela: los de las chispas que el juego pone en los musicos (BASE_ESTELA, leidos del juego del usuario),
    atados a ese hueso, sin fuerza ni velocidad (quedan donde salieron: la estela), mas seguidas, chicas y de ese color."""
    if 'base' not in _PARTICULA:
        d = juego.datos() / 'compressed' / 'PAK'; pak = oficiales.plano((d / 'qb.pak.xen').read_bytes()); pab = oficiales.plano((d / 'qb.pab.xen').read_bytes()); o = 0
        while o + 32 <= len(pak):
            e = struct.unpack_from('>8I', pak, o); o += 32
            if e[0] == 0x2cb3ef3b: break
            q = pab[e[1]:e[1] + e[2]]
            if struct.pack('>I', BASE_ESTELA) not in q: continue
            try: h, ss = qbfile.read(q)
            except Exception: continue
            st = next((s[3] for s in ss if U(s[1]) == BASE_ESTELA), None)
            if st is not None: _PARTICULA['base'] = st; break
        else: raise ValueError('No encontré en tu juego las partículas de los músicos (hacen falta para las estelas).')
    st = copy.deepcopy(_PARTICULA['base']); fl = lambda v: struct.unpack('>I', struct.pack('>f', v))[0]; r, g, b = rgb; c = (r << 24) | (g << 16) | (b << 8)
    cambia = {K('bone'): key(hueso), 0x99a9b716: 0xffffffff, 0x6289dd76: 0, 0x5af81309: ('array', 66816, [(65536, .13, .13), (65536, .03, .03)], None, 0), 0x68977cd7: (65536, 0.0, 0.0, 0.0), 0x7f261953: (65536, 0.0, 0.0, 0.0), 0x89ff6813: (65536, .4, .55), 0x8e9a640e: fl(140.0), 0x76ed4742: (65536, 0.0, .03),
              0xba9bbc65: ('array', 65792, [c, c | 255, c | 255, c | 230, c | 170, c | 110, c | 50, c], None, 0)}
    st[2][:] = [(t, i, cambia.get(U(i), v)) for t, i, v in st[2]]
    return st


def particula_cinta(hueso, rgb, ancho=.05, historia=24, vida=(.9, 1.0), ritmo=4.0, textura='JOW_Spark01', sigue=1.0, rapidez=(0.0, 0.0), abre=0.0, fuerza=(0.0, 0.0, 0.0), radia=False, rango=(0.0, 0.0, 0.0), punta=.5, tira=True):
    """Estela continua (como BH2_LightStreaks del video New Look Montage): las particulas del juego de tipo textureribbontrail (las de
    GP_FX_Tesla_Sparks_01 o GP_FX_Spit_Small_01) dibujan una cinta por los ultimos `historia` lugares de cada una. Con `sigue` = 1
    (FollowEmitter) la particula va con el hueso y su cinta dibuja el camino de la mano. Con rapidez, radia y fuerza: chispas con cola.
    tira=False: particulas comunes (un brillo pegado a la mano)."""
    st = particula_estela(hueso, rgb); fl = lambda v: struct.unpack('>I', struct.pack('>f', v))[0]
    cambia = {0x7321a8d6: key('textureribbontrail') if tira else next(v for t, i, v in st[2] if U(i) == 0x7321a8d6), 0xd8458fb4: int(historia), 0x58e36b35: fl(sigue), 0x89ff6813: (65536, float(vida[0]), float(vida[1])), 0x8e9a640e: fl(ritmo),
              0x76ed4742: (65536, float(rapidez[0]), float(rapidez[1])), 0x5af81309: ('array', 66816, [(65536, ancho, ancho), (65536, ancho * punta, ancho * punta)], None, 0),
              0x68977cd7: (65536,) + tuple(float(v) for v in fuerza), 0x912bb546: (65536, 0.0, 0.0, 0.0), 0x61b30828: fl(abre), 0xaa813ee8: fl(0.0), 0x36322e0f: (65536,) + tuple(float(v) for v in rango)}
    def material(v):
        v = copy.deepcopy(v); v[2][:] = [(t, i, key(textura) if U(i) == 0x13120e30 else key('add') if U(i) == 0xdd6bb3d5 else x) for t, i, x in v[2]]; return v
    st[2][:] = [(t, i, material(v) if U(i) == 0xfde348d3 else cambia.get(U(i), v)) for t, i, v in st[2]]
    if radia: st[2].append((68864, 0, key('Radiate')))
    return st


def dxt5(im):
    """(ancho, alto, DXT5 teselado como lo lee la placa de la consola)"""
    import io, texturas
    w, h = im.size; b = io.BytesIO(); im.save(b, 'DDS', pixel_format='DXT5'); bw, bh = w // 4, h // 4
    blk = np.frombuffer(b.getvalue(), np.uint8, bw * bh * 16, 128).reshape(bh, bw, 8, 2)[..., ::-1].reshape(bh, bw, 16); ys, xs = np.mgrid[0:bh, 0:bw]
    out = np.zeros((bw * bh, 16), np.uint8); out[texturas._tiled(xs, ys, bw, 4)] = blk; return w, h, out.tobytes()


def texturas_de(d, quiero, nuevas):
    """Como escenas_video._tex; las imagenes con transparencia van en DXT5."""
    una = E._dxt1; con = [k for k, im in nuevas.items() if im.mode == 'RGBA']
    E._dxt1 = lambda im: dxt5(im) if im.mode == 'RGBA' else una(im)
    try: t = bytearray(E._tex(d, quiero, nuevas))
    finally: E._dxt1 = una
    W = lambda p: struct.unpack_from('>I', t, p)[0]; ini = W(8)
    for i in range(struct.unpack_from('>H', t, 6)[0]):
        f = ini + 40 * i
        if W(f + 4) in con: struct.pack_into('>I', t, f + 20, 0x01080500); g = W(f + 28); struct.pack_into('>I', t, g + 32, W(g + 32) & ~0x3f | 0x14)
    return bytes(t)


class Escena:
    def __init__(self, sid): self.sid = sid; self.zona = sid + '_scene'; self.obj = []; self.evs = []; self.tomas = []; self.lejanas = []; self.metas = []; self.skas = {}; self.solidos = set(); self.gente = set(); self.dobles = set(); self.trazos = [0] * 8

    # ---- lo que usa el guion
    def objeto(self, nombre, forma, pos=(0, 0, 0), vista=None, solido=False):
        if solido or vista is not None: self.solidos.add(nombre)
        self.obj.append((nombre, forma, tuple(pos), vista)); return nombre

    def publico(self, t, hasta, dibujado, cuatro, ocho):
        """El publico de la sala, con la textura donde el juego lo va animando: 4 personas en fila (salas de WoR) u 8 en dos filas (importadas). Sin publico en la sala, el dibujado."""
        self.evs.append((int(t), 'esc_objeto', {'name': K(dibujado), 'publico': 1, 'cuatro': K(cuatro), 'ocho': K(ocho)})); self.evs += [(int(hasta), 'esc_fuera', {'name': K(n)}) for n in (dibujado, cuatro)] + [(int(hasta), 'esc_fuera', {'name': K(ocho), 'publico': 1})]

    def meta(self, p):
        p = tuple(float(x) for x in p)
        if p not in self.metas: self.metas.append(p)
        return self.metas.index(p)

    def pone(self, t, n, hasta=None, desde=None, a=None, dur=None, giro=None, pegar=None):
        """Aparece en t y se va en hasta; puede arrancar en otro lugar, viajar y girar (grados); pegar = (musico, hueso): queda atado a ese hueso."""
        p = {'name': K(n)}
        if pegar is not None:
            p['pegar'] = K(pegar[0])
            if pegar[1]: p['hueso'] = K(pegar[1])
        if desde is not None: p['desde'] = self.meta(desde)
        if a is not None: p['meta'] = self.meta(a)
        if giro is not None: p['giro'] = tuple(giro)
        if a is not None or giro is not None: p['tiempo'] = (dur if dur is not None else hasta - t) / 1000
        self.evs.append((int(t), 'esc_objeto', p))
        if hasta is not None: self.evs.append((int(hasta), 'esc_fuera', {'name': K(n)}))

    def salta(self, t, n, hasta, pos, a=None, alto=1.0):
        """Sale de abajo del piso, se pasa de largo, cae, rebota y se acomoda (medido cuadro por cuadro en el video); despues sigue despacio hasta a."""
        x, y, z = pos; pasos = ((0, -3.6), (100, -.1), (200, .95), (250, 1.0), (340, 0), (440, -1.1), (540, -.25), (610, .18), (690, 0)); t = int(t)
        for (t0, y0), (t1, y1) in zip(pasos, pasos[1:]): self.pone(t + t0, n, desde=(x, y + y0 * alto, z) if not t0 else None, a=(x, y + y1 * alto, z), dur=t1 - t0)
        if a is not None: self.pone(t + 690, n, a=a, dur=hasta - t - 690)
        self.evs.append((int(hasta), 'esc_fuera', {'name': K(n)}))

    def flota(self, n, t0, t1, pos=(0, 0, 0), paso=1700, fase=0):
        """Queda flotando sin parar entre t0 y t1."""
        vuelta = [tuple(np.add(pos, p)) for p in ((.5, .45, .3), (-.1, -.1, -.3), (-.55, .4, .2), (.1, -.15, 0))]; t = int(t0); i = fase; self.pone(t, n, desde=vuelta[(i - 1) % 4], a=vuelta[i % 4], dur=paso)
        while t + paso < t1: t += paso; i += 1; self.pone(t, n, a=vuelta[i % 4], dur=paso)
        self.evs.append((int(t1), 'esc_fuera', {'name': K(n)}))

    def pantalla(self, t, paso):
        """Un paso de los dibujos 2D del titulo (esc_pantalla)."""
        self.evs.append((int(t), 'esc_objeto', {'paso': paso}))

    def captura(self, t, hasta, quien, izquierda, desde, entra=400, sale=500, lugar=(1.5, 1.5, 0.1), otra=False, mira=(0.0, 1.4, 0.0)):
        """La imagen congelada de un musico en un costado: aparece en t (en la x desde, de 0 a 1280), se corre hasta su borde y en hasta se va para afuera."""
        l = 'izq' if izquierda else 'der'; n = {'caja': K('esc_cap_' + l), 'vista': K('esc_cap_vista_' + l), 'camara': K('esc_cap_camara_' + l)}; ev = lambda q, c, **p: self.evs.append((int(q), 'esc_objeto', dict(captura=c, **n, **p)))
        ev(t - 600, 0, imagen=K('viewport%d' % (not izquierda)), quien=K(quien), **({'sin_cam': 1} if lugar is None else {'lugar': tuple(float(v) for v in lugar), 'giro': _mirar(lugar, mira)}), **({'otra': 1} if otra else {})); ev(t - 60, 1); ev(t, 2, desde=(desde, 0), hasta=(0 if izquierda else 1280 - 416, 0), tiempo=entra / 1000)
        ev(hasta, 3, hasta=(-440 if izquierda else 1300, 0), tiempo=sale / 1000); ev(hasta + sale + 120, 4)

    def estela(self, t, hasta, quien, hueso, color, cinta=None):
        """Estela de luz que sigue un hueso del musico (como BH2_LightStreaks del prototipo de Band Hero 2): un sistema de particulas del juego
        atado a la mano, que deja las particulas en el mundo y se van apagando. color = (r, g, b)."""
        es = self.__dict__.setdefault('estelas', []); i = len(es); es.append((hueso, tuple(int(c) for c in color), dict(cinta) if cinta else None)); g = K('esc_estela_%d' % i)
        self.evs.append((int(t), 'esc_objeto', {'estela': 1, 'quien': K(quien), 'hueso': K(hueso), 'grupo': g, 'cual': i})); self.evs.append((int(hasta), 'esc_objeto', {'estela': 0, 'grupo': g}))

    def raya(self, paso, color, puntos, ancho, capa=0):
        """Trazos de la pantalla (1280 x 720) que unen esos puntos; capa 1 = lineas, 2 = salpicadura, 0 = dibujos."""
        for (x, y), (u, v) in zip(puntos, puntos[1:]): self.trazos += [paso, color] + [int(round(q)) for q in (x, y, math.hypot(u - x, v - y) + ancho * .4, ancho, math.degrees(math.atan2(v - y, u - x)))] + [capa]

    def sin_huecos(self, menos=1100):
        """Entre dos tomas seguidas no entra otra camara: la primera se estira hasta la segunda."""
        self.tomas.sort(key=lambda x: x[0]); self.tomas = [(a, b[0] if b and 0 < b[0] - z < menos else z, c) for (a, z, c), b in zip(self.tomas, self.tomas[1:] + [None])]

    def toma(self, a, z, *claves): self.tomas.append((int(a), int(z), claves))          # claves: (0..1, donde, adonde mira, campo visual[, inclinacion en grados])

    def cambio(self, t, nombre): self.evs.append((int(t), 'scene_swap', {'name': nombre}))

    def vidas(self):
        """[(nombre, desde, hasta, t del viaje, lugar inicial, meta, dur, giro)] para la vista previa."""
        out = []; casa = {K(n): (n, p) for n, _, p, _ in self.obj}; abierto = {}
        for t, g, p in sorted(self.evs, key=lambda x: (x[0], x[1] != 'esc_fuera')):
            if g not in ('esc_objeto', 'esc_fuera') or 'name' not in p: continue
            sigue = None
            if p['name'] in abierto: v = abierto.pop(p['name']); v[2] = t; out.append(v); u = min(1, (t - v[1]) / v[5]) if v[5] else 1; sigue = v[3] if v[4] is None else tuple(np.add(np.multiply(v[3], 1 - u), np.multiply(v[4], u)))
            if g == 'esc_objeto': n, c = casa[p['name']]; abierto[p['name']] = [n, t, 1e9, self.metas[p['desde']] if 'desde' in p else sigue or c, self.metas[p['meta']] if 'meta' in p else None, p.get('tiempo', 0) * 1000, p.get('giro')]
        return out + list(abierto.values())

    # ---- .scn: las mallas de Z_TestRH cambiadas por las nuestras, con el material de la esfera (no recibe luz) y la paleta
    def scn(self, d):
        e = 0xc00; W = lambda o: struct.unpack_from('>I', d, o)[0]
        if W(e + 0x4c) != 13 or W(e + 0x80) != 0xb60: raise ValueError('La sala de prueba de la demo (Z_TestRH) no es la que conozco.')
        sec0, box0, v200, mal0 = e + 0x90, e + W(e + 0x74), e + W(e + 0x7c), e + 0xb60; m0 = mal0 + 11 * 144; n = len(self.obj); cab = bytearray(d[:e]); W2 = lambda q: struct.unpack_from('>I', cab, q)[0]
        lugar = {}; p = 144
        for _ in range(struct.unpack_from('>H', cab, 130)[0]): lugar[W2(p)] = (p, W2(p + 0x94)); p += W2(p + 0x94)
        texs = escenario.leer_materiales(bytes(d)); esf = W(m0 + 0x50); q, tam = lugar[esf]; libre, vidrio = [k for k, (a, t) in lugar.items() if t == tam and k != esf][:2]
        quedan = set(texs[esf][1]); otras = {t for m, (_, ts) in texs.items() if m != esf for t in ts} - quedan; piso = texs[esf][1][0]
        for x in range(0x80, e, 4):
            if W2(x) in otras: struct.pack_into('>I', cab, x, piso)          # los materiales que no se usan, con una textura que este
        for k, tx in ((libre, 'esc_paleta'), (vidrio, 'esc_vidrio')): z = lugar[k][0]; cab[z + 8:z + tam] = cab[q + 8:q + tam]; struct.pack_into('>I', cab, z + W2(q + 0x8c), K(tx))
        z = lugar[vidrio][0]; struct.pack_into('>I', cab, z + 0x9c, 0); struct.pack_into('>I', cab, z + 0xa8, 3); struct.pack_into('>I', cab, z + 0xb8, 0x00020000); gente = 0xbee2d097; struct.pack_into('>I', cab, lugar[gente][0] + W2(lugar[gente][0] + 0x8c), K('esc_publico'))          # 0xa8: 0 opaco, 1 suma, 3 mezcla con el alfa; las salas del juego lo llevan con 0x9c en 0
        secs, boxes, v20, mallas, datos = (bytearray() for _ in range(5)); ini = (0x90 + n * (96 + 96 + 20 + 144 + 4 + 4 + 4) + 31) // 32 * 32
        for i, (nom, (P, T, I), pos, vista) in enumerate(self.obj):
            P = np.asarray(P, float); I = np.asarray(I); solido = nom in self.solidos
            if solido: I = np.concatenate([I, I[:, ::-1]])          # de los dos lados
            elif nom in self.dobles: J = I[np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])[:, 2] > 1e-9]; I = np.concatenate([J, J[:, ::-1]])          # iconos: tambien se ven desde el escenario
            else: I = I[np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])[:, 1 if nom.endswith('piso') else 2] > -1e-9]; I = I[np.argsort(P[I][:, :, 2].mean(1), kind='stable')]          # solo lo que mira al publico, de atras para adelante
            I = I.reshape(-1); nv = len(P); T = np.asarray(T) * (1 if solido or nom in self.gente else .25)          # la hoja translucida es de 4 x 4 paletas
            if nv > 65000: raise ValueError('%s: %d vertices' % (nom, nv))
            lo, hi = P.min(0), P.max(0); cen = (lo + hi) / 2; rad = float(np.linalg.norm(P - cen, axis=1).max())
            V = np.zeros(nv, [('p', '>f4', 3), ('n', '>u4', 2), ('t', '>f2', 2)]); V['p'] = P; V['n'] = (0x7fc00000, 0xff000000 if nom in self.gente else 0xffffffff); V['t'] = T
            b = bytes(32) + V.tobytes(); b += bytes(-len(b) % 32); x = bytes(32) + I.astype('>u2').tobytes(); x += bytes(-len(x) % 32); m = bytearray(d[m0:m0 + 144]); struct.pack_into('>4f', m, 0, *cen, rad); donde = ini + len(datos)
            for c, v in ((0x10, donde), (0x14, 0x18000000 | nv), (0x30, donde + len(b)), (0x3c, len(I) * 2), (0x50, gente if nom in self.gente else libre if solido else vidrio), (0x78, len(I)), (0x7c, nv << 16)): struct.pack_into('>I', m, c, v)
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

    def guiones(self, carpeta):
        """Secciones qb de los guiones, compilados."""
        # cada estela con su estructura global, pasada como el juego pasa las suyas (params_Script = $GP_FX_...): con ( $esc_estelas [ <cual> ] ) no salia nada
        crear = 'script esc_estela_crear\n' + ''.join('if ( <cual> = %d )\n    CreateParticleSystem name = <grupo> #0830ECAF = <quien> Bone = <hueso> #96CE2EA5 = $esc_estela_p%d #87FA53ED = <grupo>\nendif\n' % (i, i) for i in range(len(getattr(self, 'estelas', None) or []))) + 'endscript\n'
        f = pathlib.Path(carpeta) / 'guiones.q'; f.write_text(crear + GUIONES.replace('ARREGLO', self.zona + '_NodeArray').replace('TEXDICT', '#%08X' % U(key('songs\\%s.tex' % self.zona))), encoding='utf8', newline='\n'); r = subprocess.run([str(QBC), str(f)], capture_output=True, text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode: raise ValueError('guiones: ' + r.stderr)
        out = []
        for ln in r.stdout.split('\n'):
            if ln.strip(): n, k, crc, cod = ln.split(); c = bytes.fromhex(cod); out.append((0x200700, int(k, 16), ('script', int(crc, 16), len(c), c)))
        return out

    def paquete(self, carpeta):
        b = E._leer(E.PIEZAS[0]); z0 = K('z_testrh'); z1 = key(self.zona); todas = rb3_pak.filas(b); fl = [(e, d) for e, d in todas if U(e[5]) == z0]; uno = lambda t: next((e, d) for e, d in fl if U(e[0]) == U(t))
        (es, s), (et, tex), (eq, nqb), (ei, _), (ec, col) = uno(key('.scn')), uno(key('.tex')), uno(key('.nqb')), uno(E.INDICE), uno(E.COL)
        s, quiero = self.scn(s); tex = texturas_de(tex, quiero, {K('esc_paleta'): F.paleta(), K('esc_vidrio'): F.paleta_vidrio(), K('esc_publico'): F.Image.new('RGBA', (128, 128))}); h, ss = qbfile.read(nqb); NOM, POS = K('name'), K('pos')
        arr = next(x for x in ss if U(x[1]) == K('z_testrh_nodearray'))[3]; molde = next(n for n in arr[2] if U(C(n)[NOM]) == E.OBJETOS[2]); nace = K('createdatstart')
        def nodo(nombre, pos, vista=None):
            n = copy.deepcopy(molde); n[2][:] = [x for x in n[2] if not (U(x[1]) == 0 and U(x[2]) == nace) and (vista is not None or U(x[1]) != E.VISTA)]
            E.poner(n, NOM, key(nombre)); E.poner(n, POS, (C(n)[POS][0],) + tuple(float(v) for v in pos))
            if vista is not None: E.poner(n, E.VISTA, E.lista(C(n)[E.VISTA], [vista]))
            return n
        nodos = [nodo('esc_meta_%d' % i, p) for i, p in enumerate(self.metas)] + [nodo(n, p, v) for n, _, p, v in self.obj]          # primero las metas: los guiones las piden por numero
        nombres = [U(C(n)[NOM]) for n in nodos]
        if len(set(nombres)) != len(nombres): raise ValueError('hay objetos con el mismo nombre')
        orden = sorted(range(len(nodos)), key=lambda j: nombres[j]); doc = lambda ext: key('songs\\%s%s' % (self.zona, ext)); secs = []; tipo = ss[0][0]
        cambia = {'z_testrh_nodearray': nodos, 'z_testrh_nodearray_sortednames': [nombres[j] for j in orden], 'z_testrh_nodearray_sortedindices': orden}
        for x in ss: n = next(a for a in cambia if K(a) == U(x[1])); secs.append((x[0], key(n.replace('z_testrh', self.zona)), doc('.nqb'), ('array', x[3][1], cambia[n]) + tuple(x[3][3:]), True))
        for i, (h_, c_, k_) in enumerate(getattr(self, 'estelas', None) or []): secs.append(((tipo & ~0xff00) | 0x0a00, K('esc_estela_p%d' % i), doc('.nqb'), particula_cinta(h_, c_, **k_) if k_ else particula_estela(h_, c_), True))
        secs.append((tipo, K('esc_objetos'), doc('.nqb'), ('array', 68864, [K(o[0]) for o in self.obj], None, 0), True)); secs.append((tipo, K('esc_trazos'), doc('.nqb'), ('array', 65792, [U(q) for q in self.trazos], None, 0), True)); g = self.guiones(carpeta)
        for j, (t, k, v) in enumerate(g): secs.append((t, k, doc('.nqb'), v, j < len(g) - 1))
        nqb = qbfile.write(h, secs); idx = struct.pack('>5I', K(self.zona + '_nodearray'), 1, U(z1), 0, len(nodos)) + struct.pack('>%dH' % len(nodos), *range(len(nodos)))
        def fila(e, ext, padre): e = list(e); e[3] = e[5] = z1; e[4] = doc(ext); e[6] = padre; return e
        out = [(fila(ei, '.idx', 0), idx), (fila(et, '.tex', 0), tex), (fila(es, '.scn', doc('.tex')), s), (fila(ec, '.col', doc('.scn')), col), (fila(eq, '.nqb', doc('.scn')), nqb)]; n = len(todas); fe = list(struct.unpack_from('>8I', b, n * 32)); fo = n * 32 + fe[1]
        return E._empaquetar(out, [32, 4096, 4096, 32, 32], (fe, b[fo:fo + fe[2]]) if fe[2] else None)

    # ---- camaras
    def toma_en(self, t):
        """(posicion, giro, campo visual) de la toma propia de ese instante, o None."""
        for a, z, cl in self.tomas:
            if a <= t < z: return self._toma(cl, (t - a) / (z - a))
        return None

    @staticmethod
    def _toma(cl, u):
        j = next(k for k in range(len(cl) - 1) if u <= cl[k + 1][0] + 1e-9); x, y = cl[j], cl[j + 1]; w = (u - x[0]) / (y[0] - x[0]); w = w * w * (3 - 2 * w); p, q = (np.add(np.multiply(x[k], 1 - w), np.multiply(y[k], w)) for k in (1, 2))
        f = (q - p) / np.linalg.norm(q - p); r = np.cross([0, 1.0, 0], f); r /= np.linalg.norm(r); g = math.radians(cl[j][4] * (1 - w) + cl[j + 1][4] * w) if len(x) > 4 and len(y) > 4 else 0; h = np.cross(f, r); r, h = r * math.cos(g) + h * math.sin(g), h * math.cos(g) - r * math.sin(g); return p, np.stack([r, h, f], 1), float(x[3] * (1 - w) + y[3] * w)

    # ---- lo que rb3_pak y oficiales piden de escenas_video
    def exportar(self, sid, plan, dur):
        def campo(n, v):
            i = key(n)
            if isinstance(v, float): return (66048, i, struct.unpack('>I', struct.pack('>f', v))[0])
            if isinstance(v, tuple) and len(v) == 2: return (66816, i, (65536,) + tuple(float(x) for x in v))
            if isinstance(v, tuple): return (67072, i, (65536,) + tuple(float(x) for x in v))
            return (68864 if n in ('name', 'cuatro', 'ocho', 'caja', 'vista', 'camara', 'imagen', 'quien', 'hueso', 'grupo', 'pegar') else 65792, i, v)
        ev = lambda t, g, p: ('struct', 256, [(65792, E.TIME, Antes(U(int(t))) if t < 0 else int(t)), (68864, E.KIND, K(g)), (68096, E.PAR, ('struct', 256, [campo(a, v) for a, v in p.items()], 0))], 0)
        cat, skas = E.catalogo(); molde = cat['solo'][0]['clase']; clases = []; evs = [ev(min([0] + [x[0] for x in self.evs]), 'esc_limpiar', {'x': 0})] + [ev(*x) for x in sorted(self.evs, key=lambda x: (x[0], x[1] == 'esc_objeto'))]
        for i, (a, z, cl) in enumerate(self.tomas):
            s = (z - a) / 1000; m = [(u * s,) + self._toma(cl, u) for u in np.linspace(0, 1, max(2, int(s * 12)))]; k = K('%s_camara_%d' % (sid, i)); self.skas[k] = CM.fijar_toma(skas[E.CAM_CERCA], m, s + .3)
            c = copy.deepcopy(molde); c[2][:] = [x for x in c[2] if U(x[1]) != E.EV]; E.poner(C(c)[E.CAMS][2][0], E.ANIM, k); cid = key('%s_toma_%d' % (sid, i)); clases.append((cid, c))          # solo la camara: la banda sigue con lo suyo
            evs.append(('struct', 256, [(65792, E.TIME, a), (68864, E.KIND, E.BODY), (68096, E.PAR, ('struct', 256, [(68864, E.CLIP, cid), (65792, E.INI, 0), (65792, E.FIN, int(s * 30))], 0))], 0))
        return clases, evs, set(self.skas), self.paquete(self.carpeta), [(a, z) for a, z, _ in self.tomas]

    def capas(self, plan, cortes, mom):
        def afuera(l):
            l = [tuple(c) for c in l]
            for a, z, _ in self.tomas:
                o = []
                for c in l:
                    i, f = c[0], c[0] + c[1]
                    if f <= a or i >= z: o.append(c); continue
                    if i < a: o.append((i, a - i) + c[2:])
                    if f > z: o.append((z, f - z) + c[2:])
                l = o
            return l
        tomas = self.tomas; self.tomas = tomas + [(a, z, None) for a, z, _ in self.lejanas]          # las lejanas son camaras de la sala: tapan los cortes de la cancion y entran como cortes
        def partes(a, z, n):          # cada corte original dentro del tramo sigue siendo un corte (ahi cambian las animaciones): solo cambia la camara, alternando
            ts = sorted({a, z} | {c[0] for c in cortes if a < c[0] < z} | {c[0] + c[1] for c in cortes if a < c[0] + c[1] < z}); otra = {30: 29, 29: 30}.get(n, n)
            return [(x, y - x, (n, otra)[i % 2]) + tuple(cortes[0][3:]) for i, (x, y) in enumerate(zip(ts, ts[1:]))]
        try: c = sorted(afuera(cortes) + [q for a, z, n in self.lejanas for q in partes(a, z, n)]); m = afuera(mom)
        finally: self.tomas = tomas
        return c, sorted(afuera(m) + [(a, z - a, rb3_pak.nota_de_ranura(0)) for a, z, _ in self.tomas])

    def luces(self, plan, a, z, nota=71):
        """Ese ambiente de luz entre a y z (71 = Siluetas); despues vuelve el que habia."""
        antes = next((x for x in sorted(plan['luces'], reverse=True) if x[0] <= a and 73 <= (x[1] >> 16 & 255) <= 84), None)
        plan['luces'] = sorted([x for x in plan['luces'] if not a - 60 <= x[0] < z] + [[a - 40, L.valor(40)], [a - 20, L.valor(nota)]] + ([[z, antes[1]]] if antes else []))

    def armar(self, info, plan, salida):
        """Escribe b<id>_song.pak.xen y <id>_scene.pak.xen en la carpeta."""
        self.carpeta = salida = pathlib.Path(salida); self.tomas.sort(key=lambda x: x[0])
        for (a, z, _), (a2, _, _) in zip(self.tomas, self.tomas[1:]):
            if z > a2: raise ValueError('tomas encimadas: %d-%d y %d' % (a, z, a2))
        antes = {n: getattr(E, n) for n in ('exportar', 'capas', 'ventanas', 'leer_ska')}; b = [0, 1000, 'fondo', dict(img='x', quien='gbvd', letra='v')]; plan['escenas'] = [b]; leer = E.leer_ska
        E.exportar = self.exportar; E.capas = self.capas; E.ventanas = lambda plan, dur=None: [(a, z, b) for a, z, _ in self.tomas]; E.leer_ska = lambda k: self.skas.get(U(k)) or leer(k)
        try: pak, est, _ = rb3_pak.construir(info, None, self.sid, plan)
        finally:
            for n, f in antes.items(): setattr(E, n, f)
        esc = est['_escena']; (salida / ('b%s_song.pak.xen' % self.sid)).write_bytes(pak); (salida / ('%s_scene.pak.xen' % self.sid)).write_bytes(esc)
        print('cancion %.2f MB%s | escena %.2f MB | %d objetos, %d metas, %d eventos, %d tomas' % (len(pak) / 1e6, ' EXCEDIDA' if est.get('pak_excedido') else '', len(esc) / 1e6, len(self.obj), len(self.metas), len(self.evs), len(self.tomas)))
        return pak, esc
