"""Que hace cada nota de luces de WoR. Sale de la tabla del juego (qb dcdbe346, seccion 104dfb2e): cada nota llama a un script con parametros.
Los nombres que el juego guarda como numero se recuperaron probando palabras (wash, risingaction, fallingaction, front_1.., snapshotchange, strobetoggle).

Valor de una nota de luces en el plan: 0xVVNNDDDD = velocidad (0x64), nota, duracion en ms.
"""
GRUPOS = [('cuadro', 'Cuadros de luces', '#27d3c3'), ('ambiente', 'Ambientes', '#c77dff'), ('foco', 'Focos de los músicos', '#ffd166'), ('color_foco', 'Color de los focos', '#ff8fa3'),
          ('color', 'Color forzado del escenario', '#ff6b6b'), ('piro', 'Pirotecnia', '#ff9f1c'), ('mezcla', 'Tiempo de mezcla entre cuadros', '#8d99ae'), ('otro', 'Sin identificar', '#6c757d')]
COLORES = {62: 'blanco', 63: 'magenta', 64: 'violeta', 65: 'azul', 66: 'verde', 67: 'amarillo', 68: 'naranja', 69: 'rojo'}
MEZCLA = {40: 0, 41: 0.05, 42: 0.1, 43: 0.15, 44: 0.2, 45: 0.25, 46: 0.3, 47: 0.4, 48: 0.5, 49: 0.6, 50: 0.7, 51: 0.8, 52: 0.9, 53: 1.0}

NOMBRES = {
    58: ('cuadro', 'Siguiente cuadro de luces'), 57: ('cuadro', 'Cambio de cuadro (variante)'), 60: ('cuadro', 'Estrobo: encender / apagar'), 56: ('otro', 'Evento 56'),
    84: ('ambiente', 'Intro'), 83: ('ambiente', 'Apagón'), 82: ('ambiente', 'Destello'), 81: ('ambiente', 'Estrobo'), 80: ('ambiente', 'Baño de luz'), 79: ('ambiente', 'Preludio'),
    78: ('ambiente', 'Exposición'), 77: ('ambiente', 'Subida'), 76: ('ambiente', 'Tensión'), 75: ('ambiente', 'Clímax'), 74: ('ambiente', 'Bajada'), 73: ('ambiente', 'Resolución'),
    72: ('ambiente', 'Pirotecnia (ambiente)'), 71: ('ambiente', 'Siluetas'),
    97: ('foco', 'Foco del cantante: encender'), 96: ('foco', 'Foco del cantante: apagar'), 95: ('foco', 'Foco del guitarrista: encender'), 94: ('foco', 'Foco del guitarrista: apagar'),
    93: ('foco', 'Foco del bajista: encender'), 92: ('foco', 'Foco del bajista: apagar'), 91: ('foco', 'Foco del baterista: encender'), 90: ('foco', 'Foco del baterista: apagar'),
    61: ('color', 'Quitar el color forzado'), 39: ('mezcla', 'Mezcla: la del escenario'), 37: ('piro', 'Pirotecnia genérica'), 19: ('piro', 'Pirotecnia especial'),
    88: ('otro', 'Parámetro 88: encender'), 87: ('otro', 'Parámetro 87: apagar'), 107: ('otro', 'Efecto 107 (rojo)'),
}
for n, c in COLORES.items():
    NOMBRES[n] = ('color', 'Color forzado: ' + c); NOMBRES[n + 36] = ('color_foco', 'Focos en ' + c)
for n, s in MEZCLA.items(): NOMBRES[n] = ('mezcla', 'Mezcla: %s' % ('corte seco' if s == 0 else ('%g s' % s).replace('.', ',')))
for base, zona in ((35, 'frente'), (31, 'arriba'), (27, 'medio'), (23, 'fondo')):
    for i in range(4): NOMBRES[base - i] = ('piro', 'Pirotecnia: %s %d' % (zona, i + 1))

COLOR_GRUPO = {g: c for g, _, c in GRUPOS}


def nombre(nota):
    return NOMBRES.get(nota, ('otro', 'Nota %d' % nota))[1]


def color(nota):
    return COLOR_GRUPO[NOMBRES.get(nota, ('otro', ''))[0]]


def por_grupo():
    """[(titulo, [(nota, nombre)])] en el orden de GRUPOS."""
    out = []
    for g, titulo, _ in GRUPOS:
        l = sorted([(n, v[1]) for n, v in NOMBRES.items() if v[0] == g], key=lambda x: (-x[0] if g in ('ambiente', 'foco', 'piro') else x[0]))
        if l: out.append((titulo, l))
    return out


def valor(nota, dur=100):
    return 0x64000000 | (nota << 16) | max(1, min(65535, int(dur)))


COLOR_FORZADO = {62: (1.0, 1.0, 1.0), 63: (0.94, 0.31, 1.0), 64: (0.64, 0.31, 0.91), 65: (0.08, 0.52, 0.97), 66: (0.26, 0.89, 0.38), 67: (0.99, 0.89, 0.24), 68: (0.97, 0.56, 0.22), 69: (1.0, 0.0, 0.0)}


def estado(luces, t_ms):
    """Estado de las luces en un instante: color forzado (notas 62-69; 61 lo quita), apagon (83) y destello (82), a partir de las notas de la fila 'Luces WoR'."""
    color = (1.0, 0.95, 0.82); apagon = False; destello = False
    for t, v in sorted(luces, key=lambda x: x[0]):
        if t > t_ms: break
        n = (v >> 16) & 0xff
        if n in COLOR_FORZADO: color = COLOR_FORZADO[n]
        elif n == 61: color = (1.0, 0.95, 0.82)
        elif n == 83: apagon = True; destello = False
        elif n == 82: apagon = False; destello = True
        elif 71 <= n <= 84: apagon = False; destello = False
    return dict(color=color, apagon=apagon, destello=destello)
